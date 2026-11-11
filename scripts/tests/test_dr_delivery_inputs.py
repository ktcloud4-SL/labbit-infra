"""Pinned Git objects and synthetic Kubernetes reads; no cloud access."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import dr_delivery_inputs as d
from dr_precheck_executor import synthetic_request


class DeliveryInputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.git('init', '-q')
        self.git('config', 'user.email', 'synthetic@example.invalid')
        self.git('config', 'user.name', 'Synthetic')
        self.apps = {}
        for role in d.ROLES:
            app = {'metadata': {'name': role, 'namespace': 'argocd'}, 'spec': {
                'destination': {'server': 'https://kubernetes.default.svc', 'namespace': 'labbit'},
                'source': {'repoURL': d.REPO_URLS[0], 'targetRevision': 'main', 'path': 'charts/common-app',
                           'helm': {'valueFiles': [f'../../environments/aws-osaka/apps/{role}-values.yaml']}}}}
            self.apps[role] = app
            self.write(f'apps/aws-osaka/{role}.yaml', app)
            self.write(f'environments/aws-osaka/apps/{role}-values.yaml', {
                'replicaCount': 0, 'image': {'repository': f'ghcr.io/ktcloud4-sl/{role}', 'tag': 'sha-123abcd'},
                'imagePullSecrets': [{'name': 'ghcr-secret'}],
                'secretFileMounts': [{'csi': {'volumeAttributes': {'secretProviderClass': 'db-provider'}}}]})
        self.commit()
        base = synthetic_request('delivery-inputs')
        self.request = {k: copy.deepcopy(base[k]) for k in ('run_id', 'target', 'plan_ref')}
        self.request['target']['gitops_revision'] = self.git('rev-parse', 'HEAD').strip()

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.repo, stderr=subprocess.DEVNULL).decode()

    def write(self, path, obj):
        path = self.repo / path; path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj), encoding='utf-8')

    def commit(self):
        self.git('add', '.'); self.git('commit', '-qm', 'synthetic')

    def test_pinned_git_ignores_dirty_worktree_and_never_authorizes(self):
        self.write('environments/aws-osaka/apps/backend-values.yaml', {'replicaCount': 999})
        result = d.prepare(self.repo, self.request)
        self.assertEqual(result['delivery_plan']['workloads']['backend']['replicas'], 0)
        self.assertEqual(len(result['git_source_sha256']), 4)
        self.assertEqual(result['delivery_plan']['workloads']['backend']['secret_refs'], ['db-provider', 'ghcr-secret'])
        self.assertTrue(all(x['query_state'] == 'NOT_QUERIED' for x in result['queries']))
        self.assertEqual(result['execution_gate'], 'HOLD')
        self.assertFalse(result['runtime_adapter_connected'])
        self.assertFalse(result['recovery_authorized'])

    def test_missing_commit_and_unsupported_helm_override_rejected(self):
        bad = copy.deepcopy(self.request); bad['target']['gitops_revision'] = 'f' * 40
        with self.assertRaises(RuntimeError): d.prepare(self.repo, bad)
        self.apps['backend']['spec']['source']['helm']['parameters'] = [{'name': 'replicaCount', 'value': '5'}]
        self.write('apps/aws-osaka/backend.yaml', self.apps['backend']); self.commit()
        bad['target']['gitops_revision'] = self.git('rev-parse', 'HEAD').strip()
        with self.assertRaises(ValueError): d.prepare(self.repo, bad)

    def test_active_profile_cannot_reuse_zero_replica_plan(self):
        self.request['target']['stage'] = 'active'
        with self.assertRaises(ValueError): d.prepare(self.repo, self.request)

    def reader(self, resource, namespace, role):
        if resource == 'applications.argoproj.io':
            obj = copy.deepcopy(self.apps[role])
            obj['status'] = {'sync': {'revision': self.request['target']['gitops_revision'], 'status': 'Synced'},
                             'health': {'status': 'Healthy'}}
            obj['SECRET_VALUE'] = 'DO_NOT_CAPTURE'
            return obj
        if resource == 'pods': return {'items': []}
        return {'metadata': {'name': role, 'namespace': namespace, 'generation': 2},
                'spec': {'replicas': 0, 'template': {'spec': {'containers': [{'name': 'common-app',
                    'image': f'ghcr.io/ktcloud4-sl/{role}:sha-123abcd', 'env': [{'value': 'DO_NOT_CAPTURE'}]}]}}},
                'status': {'observedGeneration': 1, 'readyReplicas': 5}}

    def test_reads_allowlisted_fields_and_does_not_accept_stale_generation(self):
        result = d.prepare(self.repo, self.request, reader=self.reader)
        app = result['observations']['apps']['backend']
        self.assertTrue(app['source_matches_pinned'])
        self.assertIsNone(app['ready_replicas'])
        self.assertFalse(app['secret_mount_verified'])
        self.assertNotIn('DO_NOT_CAPTURE', json.dumps(result))
        self.assertTrue(all(x['query_state'] == 'OBSERVED' for x in result['queries']))

    def test_query_failure_and_identity_mismatch_leave_safe_gaps(self):
        def reader(resource, namespace, role):
            if resource == 'deployment': raise RuntimeError('DO_NOT_CAPTURE')
            if resource == 'pods': return {'items': []}
            return {'metadata': {'name': 'wrong', 'namespace': namespace}}
        result = d.prepare(self.repo, self.request, reader=reader)
        self.assertEqual(result['observations']['apps'], {})
        self.assertEqual(sum(x['query_state'] == 'QUERY_FAILED' for x in result['queries']), 4)
        self.assertNotIn('DO_NOT_CAPTURE', json.dumps(result))

    def test_kubectl_uses_explicit_context_get_only_and_no_secret_read(self):
        with patch.object(d, 'bounded', return_value=b'{}') as command:
            reader = d.kubectl_reader('kubectl', self.request['target'])
            reader('deployment', 'labbit', 'backend')
            args = command.call_args.args[0]
            self.assertIn('arn:aws:eks:ap-northeast-3:000000000000:cluster/synthetic-osaka-eks', args)
            self.assertEqual(args[-5:], ['get', 'deployment', 'backend', '-o', 'json'])
            self.assertIn('--request-timeout=15s', args)

    def test_bounded_read_discards_provider_stderr_and_enforces_exit_status(self):
        with self.assertRaises(RuntimeError):
            d.bounded([sys.executable, '-c', 'import sys; print("secret",file=sys.stderr); sys.exit(2)'])
        with self.assertRaises(RuntimeError):
            d.bounded([sys.executable, '-c', f'print("x" * {d.LIMIT + 1})'])


if __name__ == '__main__': unittest.main()
