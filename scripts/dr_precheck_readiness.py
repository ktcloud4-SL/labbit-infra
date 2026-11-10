#!/usr/bin/env python3
"""Prepare/verify a local preflight handoff. Never authenticate, query or deploy.

This checks local configuration and bytes only. It never grants DR authorization.
"""
import argparse
import ast
import copy
from email.parser import BytesParser
import json
from pathlib import Path
import re
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'aws/lambda')]
import package_dr_precheck as package
from dr_precheck import contract as c, workflow
from dr_precheck.delivery_adapter import valid_plan, context
from dr_precheck.storage import FileStore, S3Store

SCHEMA = 'labbit.dr.offline-readiness-plan.v1-proposal'
FILES = ('plan.json', 'identity-request.json', 'replica-request.json', 'precheck-request.json',
         'aws-read-policy.json', 'kubernetes-read-roles.json', 'deployment.auto.tfvars.json',
         'lambda.zip', 'lambda.zip.manifest.json')
MAX_ZIP = 40*1024*1024


def read_json(path, limit=c.MAX_BYTES):
    with Path(path).open('rb') as handle: raw=handle.read(limit+1)
    if not 0 < len(raw) <= limit: raise ValueError('INPUT_SIZE_INVALID')
    def pairs(items):
        result={}
        for key,value in items:
            if key in result: raise ValueError('DUPLICATE_JSON_KEY')
            result[key]=value
        return result
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('NONFINITE_JSON')))


def validate_plan(plan):
    if (not isinstance(plan,dict) or set(plan)!={'schema_version','request','delivery_plan','evidence_store','deployment'}
            or plan['schema_version']!=SCHEMA): raise ValueError('INVALID_OFFLINE_PLAN')
    request=plan['request']
    if (not isinstance(request,dict) or set(request)!={'mode','run_id','plan_ref','max_age_seconds','replica_policy','target'}
            or request['mode']!='READ_ONLY' or request['target'].get('stage')!='prepared'
            or not valid_plan(plan['delivery_plan'],request['target'])): raise ValueError('INVALID_PREPARED_REQUEST')
    # Reuse the actual executor's validation without reserving an operational RUN.
    with tempfile.TemporaryDirectory() as directory:
        workflow.begin(request,'offline-input-validation',FileStore(directory))
    store=plan['evidence_store']
    if not isinstance(store,dict) or set(store)!={'bucket','prefix','kms_key_arn'}: raise ValueError('INVALID_STORE')
    S3Store(None,store['bucket'],store['prefix'])  # Constructor validates strings; makes no request.
    kms=store['kms_key_arn']; account=request['target']['account_id']
    if kms is not None and (not isinstance(kms,str) or re.fullmatch(
            rf'arn:aws:kms:ap-northeast-3:{account}:key/[A-Za-z0-9-]+',kms) is None): raise ValueError('INVALID_KMS_KEY')
    deployment=plan['deployment']
    if (not isinstance(deployment,dict) or set(deployment)!={'name','log_retention_days'}
            or not isinstance(deployment['name'],str) or re.fullmatch(r'labbit-dr-[a-z0-9-]{1,28}',deployment['name']) is None
            or type(deployment['log_retention_days']) is not int
            or deployment['log_retention_days'] not in (1,3,5,7,14,30,60,90)): raise ValueError('INVALID_DEPLOYMENT')
    return copy.deepcopy(plan)


def read_policy(target):
    account=target['account_id']; region=target['region']
    return {'Version':'2012-10-17','Statement':[
        {'Effect':'Allow','Action':['rds:DescribeDBInstances'],
         'Resource':f"arn:aws:rds:{region}:{account}:db:{target['db_instance_id']}"},
        {'Effect':'Allow','Action':['eks:DescribeCluster'],
         'Resource':f"arn:aws:eks:{region}:{account}:cluster/{target['eks_cluster_name']}"},
        {'Effect':'Allow','Action':['cloudwatch:GetMetricStatistics'],'Resource':'*',
         'Condition':{'StringEquals':{'aws:RequestedRegion':region}}}]}


def roles():
    return {'apiVersion':'v1','kind':'List','items':[
        {'apiVersion':'rbac.authorization.k8s.io/v1','kind':'Role',
         'metadata':{'name':'dr-precheck-read','namespace':'argocd'},'rules':[
             {'apiGroups':['argoproj.io'],'resources':['applications'],'resourceNames':['backend','web'],'verbs':['get']}]},
        {'apiVersion':'rbac.authorization.k8s.io/v1','kind':'Role',
         'metadata':{'name':'dr-precheck-read','namespace':'labbit'},'rules':[
             {'apiGroups':['apps'],'resources':['deployments'],'resourceNames':['backend','web'],'verbs':['get']},
             {'apiGroups':[''],'resources':['pods'],'verbs':['list']}]}]}


def documents(plan, folder):
    request=copy.deepcopy(plan['request']);target=request['target'];store=plan['evidence_store']
    identity={k:copy.deepcopy(request[k]) for k in ('run_id','plan_ref','target')}
    return {'plan.json':plan,'identity-request.json':identity,
        'replica-request.json':{**identity,'replica_policy':copy.deepcopy(request['replica_policy'])},
        # Delivery input does not exist before a real read. Do not invent hash/PASS.
        'precheck-request.json':request,
        'aws-read-policy.json':read_policy(target),'kubernetes-read-roles.json':roles(),
        'deployment.auto.tfvars.json':{'account_id':target['account_id'],'deployment_name':plan['deployment']['name'],
            'evidence_bucket':store['bucket'],'evidence_prefix':store['prefix'],'evidence_kms_key_arn':store['kms_key_arn'],
            'db_instance_id':target['db_instance_id'],'eks_cluster_name':target['eks_cluster_name'],
            'lambda_zip_path':(folder/'lambda.zip').as_posix(),'log_retention_days':plan['deployment']['log_retention_days']}}


def package_check(folder):
    path=folder/'lambda.zip'
    if not path.is_file() or path.stat().st_size>MAX_ZIP: raise ValueError('INVALID_PACKAGE_SIZE')
    manifest=read_json(folder/'lambda.zip.manifest.json',1024*1024)
    if (not isinstance(manifest,dict) or manifest.get('schema_version')!='labbit.dr.lambda-package.v1'
            or manifest.get('sdk_vendored') is not True or manifest.get('sdk_versions')!=package.SDK_VERSIONS
            or c.digest(path.read_bytes())!=manifest.get('sha256')
            or not isinstance(manifest.get('source_sha256'),dict)): raise ValueError('INVALID_PACKAGE_MANIFEST')
    expected={**{'dr_precheck/'+name:ROOT/'aws/lambda/dr_precheck'/name for name in package.FILES},
              **{'dr_preflight_contract/'+name:ROOT/'scripts/dr_preflight_contract'/name for name in package.PREDICATE_FILES}}
    with zipfile.ZipFile(path) as archive:
        members=archive.infolist()
        if (len(members)!=len({x.filename for x in members}) or sum(x.file_size for x in members)>256*1024*1024
                or set(archive.namelist())!=set(manifest['source_sha256'])
                or not set(expected).issubset(archive.namelist())): raise ValueError('INVALID_ZIP_MEMBERS')
        required={name+'/__init__.py' if name!='six.py' else name for name in package.SDK_PACKAGES}
        metadata={name:f"{name.replace('-','_')}-{version}.dist-info/METADATA" for name,version in package.SDK_VERSIONS.items()}
        if not (required|set(metadata.values())).issubset(archive.namelist()): raise ValueError('SDK_MEMBERS_MISSING')
        for name,path in metadata.items():
            data=BytesParser().parsebytes(archive.read(path),headersonly=True)
            if (data.get_all('Name') is None or len(data.get_all('Name'))!=1
                    or data['Name'].lower().replace('_','-')!=name
                    or data.get_all('Version')!=[package.SDK_VERSIONS[name]]): raise ValueError('SDK_VERSION_MISMATCH')
        for name in ('boto3','botocore'):
            module=ast.parse(archive.read(name+'/__init__.py'))
            values=[node.value.value for node in module.body if isinstance(node,ast.Assign)
                    and any(isinstance(x,ast.Name) and x.id=='__version__' for x in node.targets)
                    and isinstance(node.value,ast.Constant)]
            if values!=[package.SDK_VERSIONS[name]]: raise ValueError('SDK_VERSION_MISMATCH')
        for name,sha in manifest['source_sha256'].items():
            if c.digest(archive.read(name))!=sha: raise ValueError('PACKAGE_MEMBER_MISMATCH')
        for name,source in expected.items():
            if archive.read(name)!=source.read_bytes(): raise ValueError('PACKAGE_SOURCE_CHANGED')
    return manifest['sha256']


def local_path(path):
    original=Path(path).absolute()
    root=(ROOT/'.local').resolve(); resolved=original.resolve()
    if not resolved.is_relative_to(root) or resolved==root: raise ValueError('OUTPUT_MUST_BE_UNDER_LOCAL')
    # Do not follow pre-existing redirected components when creating/reading a bundle.
    for item in (original,*original.parents):
        if item==ROOT: break
        if item.is_symlink() or item.is_junction(): raise ValueError('LINKED_BUNDLE_PATH')
    return resolved


def verify(folder):
    folder=local_path(folder)
    for path in folder.iterdir():
        if path.is_symlink() or path.is_junction() or not path.is_file(): raise ValueError('INVALID_BUNDLE_ENTRY')
    if {p.name for p in folder.iterdir()}!=set(FILES)|{'readiness.json'}: raise ValueError('INVALID_BUNDLE_FILES')
    record=read_json(folder/'readiness.json'); plan=validate_plan(read_json(folder/'plan.json'))
    if (not isinstance(record,dict) or record.get('schema_version')!='labbit.dr.offline-readiness.v1-proposal'
            or not isinstance(record.get('files'),dict) or set(record['files'])!=set(FILES)
            or record.get('execution_gate')!='HOLD' or record.get('recovery_authorized') is not False
            or record.get('cloud_verified') is not False): raise ValueError('INVALID_READINESS_RECORD')
    for name in FILES:
        path=folder/name;limit=MAX_ZIP if name=='lambda.zip' else 1024*1024
        if path.stat().st_size>limit or c.digest(path.read_bytes())!=record['files'][name]: raise ValueError('BUNDLE_HASH_MISMATCH')
    for name,value in documents(plan,folder).items():
        if (folder/name).read_bytes()!=c.encoded(value): raise ValueError('BUNDLE_PLAN_OR_DERIVED_FILE_CHANGED')
    package_check(folder)
    return {'preparation_status':'OFFLINE_BYTES_VERIFIED_ONLY','execution_gate':'HOLD',
            'recovery_authorized':False,'cloud_verified':False,'live_read_performed':False}


def prepare(plan, folder, sdk_dir):
    plan=validate_plan(plan);folder=local_path(folder)
    package.sdk_files(sdk_dir)  # Check pinned SDK before reserving output.
    folder.mkdir(parents=True,exist_ok=False)
    for name,value in documents(plan,folder).items():
        with (folder/name).open('xb') as handle:handle.write(c.encoded(value))
    package.build(folder/'lambda.zip',sdk_dir)
    package_check(folder)
    record={'schema_version':'labbit.dr.offline-readiness.v1-proposal','prepared_at_utc':c.stamp(c.utcnow()),
        'execution_gate':'HOLD','recovery_authorized':False,'cloud_verified':False,
        'files':{name:c.digest((folder/name).read_bytes()) for name in FILES},
        'unverified':['AWS_AUTHENTICATION','ACTUAL_TARGET_AND_REPLICA_STATE','LIVE_DELIVERY_INPUT',
                      'PLAN_APPROVAL','IAM_AND_RBAC','S3_KMS_RETENTION_AND_SEOUL_INDEPENDENCE',
                      'OBSERVATION_CLOCK','LAMBDA_AND_ASL_RUNTIME','ACTIVE_POD_DIGEST_AND_SECRET_BINDING']}
    # Last file is the completion marker; failed partial directories are never ready.
    with (folder/'readiness.json').open('xb') as handle:handle.write(c.encoded(record))
    return verify(folder)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    make=sub.add_parser('prepare');make.add_argument('--plan',type=Path,required=True)
    make.add_argument('--output',type=Path,required=True);make.add_argument('--sdk-dir',type=Path,required=True)
    check=sub.add_parser('verify');check.add_argument('--bundle',type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        result=prepare(read_json(args.plan),args.output,args.sdk_dir) if args.command=='prepare' else verify(args.bundle)
    except Exception:
        print(json.dumps({'preparation_status':'HOLD','reason_code':'OFFLINE_READINESS_FAILED',
            'execution_gate':'HOLD','recovery_authorized':False,'cloud_verified':False}));return 2
    print(json.dumps(result));return 0  # local bytes only, never business PASS or authorization


if __name__=='__main__':raise SystemExit(main())
