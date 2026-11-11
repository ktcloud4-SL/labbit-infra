"""Slack sender boundary tests. Fake SDK/HTTPS only; never send a real message."""
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'aws/lambda'), str(ROOT/'scripts')]
from dr_precheck import slack_delivery as s, notifications as n, workflow as w, contract as c, handlers
from dr_precheck.storage import FileStore, S3Store
from dr_precheck_executor import synthetic_request


class SlackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = FileStore(self.temp.name)
        self.account = '000000000000'
        self.settings = {'schema_version':s.SCHEMA,'transport':'SLACK_WEBHOOK','timeout_seconds':5,
                         'routes':{r:f'arn:aws:secretsmanager:ap-northeast-3:{self.account}:secret:labbit/osaka/dr-precheck/{r}-Ab1234' for r in s.ROUTES}}
        self.started = w.begin(synthetic_request('slack-live-test','all-pass'), 'synthetic-slack-execution', self.store)
        self.key = self.started['notification']['notice_key']
        # Fake secret built from fragments; not a credential or real webhook.
        self.url = 'https://' + 'hooks.slack.com' + '/services/' + 'T00000000/B00000000/' + '0'*24
        self.secret = {'ARN':self.settings['routes']['info'],'VersionStages':['AWSCURRENT'],
                       'SecretString':json.dumps({'webhook_url':self.url})}
        self.context = SimpleNamespace(invoked_function_arn=f'arn:aws:lambda:ap-northeast-3:{self.account}:function:labbit-dr-test-slack-delivery')
        self.env = {'DR_SLACK_DELIVERY_ENABLED':'true','DR_NOTIFY_ACCOUNT_ID':self.account,
                    'DR_SLACK_SETTINGS_JSON':json.dumps(self.settings)}

    def deliver(self, transport=None):
        return s.deliver(self.store,self.key,self.settings,self.account,transport=transport)

    def replace_notice(self, **changes):
        notice=json.loads(self.store.get(self.key));notice.update(changes)
        (Path(self.temp.name)/self.key).write_bytes(c.encoded(notice))

    def test_disabled_handler_never_initializes_store_secrets_or_http(self):
        with patch.dict('os.environ',{},clear=True), patch('dr_precheck.storage.configured_store') as store, patch.object(s,'WebhookTransport') as transport:
            result=handlers.slack_notification_handler({},None)
        self.assertEqual(result['status'],'DISABLED');store.assert_not_called();transport.assert_not_called()

    def test_handler_scope_config_and_event_validation_before_store(self):
        cases=[({'notice_key':self.key,'webhook_url':'private'},self.context,self.env),
               ({'notice_key':self.key},SimpleNamespace(invoked_function_arn=self.context.invoked_function_arn.replace('ap-northeast-3','ap-northeast-2')),self.env),
               ({'notice_key':self.key},self.context,{**self.env,'DR_SLACK_SETTINGS_JSON':'{}'})]
        for event,context,env in cases:
            with self.subTest(event=event), patch.dict('os.environ',env,clear=True), patch('dr_precheck.storage.configured_store') as store:
                with self.assertRaisesRegex(RuntimeError,'^DR_PRECHECK_TASK_FAILED$'):
                    handlers.slack_notification_handler(event,context)
                store.assert_not_called()

    def test_settings_require_exact_same_account_osaka_routes_and_bounded_timeout(self):
        cases=[{'transport':'MOCK_ONLY'},{'timeout_seconds':True},{'timeout_seconds':11},{'webhook_url':'private'},
               {'routes':{'info':self.settings['routes']['info']}},
               {'routes':{**self.settings['routes'],'info':self.settings['routes']['info'].replace('ap-northeast-3','ap-northeast-2')}},
               {'routes':{**self.settings['routes'],'info':self.settings['routes']['info'].replace(self.account,'111111111111')}}]
        for change in cases:
            with self.subTest(change=change),self.assertRaises(ValueError):s.settings({**self.settings,**change},self.account)

    def test_webhook_url_host_scheme_path_queries_and_duplicate_keys_are_rejected(self):
        urls=[self.url.replace('https:','http:'),self.url.replace('hooks.slack.com','127.0.0.1'),self.url+'?x=1',self.url+'#x',
              self.url.replace('hooks.slack.com','hooks.slack.com.evil'),self.url.replace('hooks.slack.com','user@hooks.slack.com'),
              self.url.replace('/services/','/%73ervices/'),self.url.replace('hooks.slack.com','hooks.slack.com:443')]
        for url in urls:
            with self.subTest(url=url),self.assertRaises(ValueError):s.webhook_path(json.dumps({'webhook_url':url}))
        for raw in ['{}','[]','{"webhook_url":1}','{"webhook_url":"x","webhook_url":"y"}',json.dumps({'webhook_url':self.url,'channel':'private'}),'x'*4097]:
            with self.assertRaises(ValueError):s.webhook_path(raw)
        self.assertEqual(s.webhook_path(self.secret['SecretString']),self.url.removeprefix('https://hooks.slack.com'))

    def fake_http(self, status=200, chunks=None, retry=None):
        connection=Mock();response=Mock(status=status)
        response.read1.side_effect=chunks if chunks is not None else [b'ok',b'']
        response.getheader.return_value=retry
        connection.getresponse.return_value=response
        return connection,response

    def test_http_posts_json_with_verified_tls_no_redirect_or_proxy(self):
        connection,response=self.fake_http()
        with patch.object(s.http.client,'HTTPSConnection',return_value=connection) as factory:
            result=s.post('/services/synthetic',{'text':'HOLD'},5)
        self.assertEqual(result,{'status_code':200,'body':'ok'})
        factory.assert_called_once();self.assertEqual(factory.call_args.args,('hooks.slack.com',))
        context=factory.call_args.kwargs['context']
        self.assertTrue(context.check_hostname);self.assertEqual(context.verify_mode,s.ssl.CERT_REQUIRED)
        args,kwargs=connection.request.call_args
        self.assertEqual(args,('POST','/services/synthetic'));self.assertEqual(json.loads(kwargs['body']),{'text':'HOLD'})
        connection.close.assert_called_once()

    def test_response_body_is_bounded_and_raw_response_is_discarded(self):
        connection,response=self.fake_http(chunks=[b'p'*256]*4+[b'p'])
        with patch.object(s.http.client,'HTTPSConnection',return_value=connection):result=s.post('/synthetic',{'text':'HOLD'},5)
        self.assertEqual(result,{'status_code':200});self.assertEqual(response.read1.call_count,5)
        self.assertEqual(response.read1.call_args.args,(1,));connection.close.assert_called_once()

    def test_http_retry_after_validation_and_redirect_never_followed(self):
        for code,delay,expected in [(429,'30',30),(429,'86401',None),(429,'-1',None),(429,'private',None),(302,None,None)]:
            connection,response=self.fake_http(status=code,chunks=[b'private',b''],retry=delay)
            with patch.object(s.http.client,'HTTPSConnection',return_value=connection) as factory:
                result=s.post('/synthetic',{'text':'HOLD'},5)
            self.assertEqual(result.get('retry_after_seconds'),expected);self.assertNotIn('private',json.dumps(result))
            self.assertEqual(factory.call_count,1);self.assertEqual(connection.request.call_count,1)

    def test_http_timeout_closes_connection_and_checks_remaining_deadline(self):
        connection,response=self.fake_http()
        with patch.object(s.http.client,'HTTPSConnection',return_value=connection),patch.object(s.time,'monotonic',side_effect=[0,6]):
            with self.assertRaises(TimeoutError):s.post('/synthetic',{'text':'HOLD'},5)
        connection.request.assert_not_called();connection.close.assert_called_once()

    def test_secrets_current_version_exact_arn_and_sdk_no_retries(self):
        client=Mock();client.get_secret_value.return_value=self.secret
        with patch('boto3.client',return_value=client) as factory, patch.object(s,'post',return_value={'status_code':200,'body':'ok'}) as post,patch.object(s.time,'sleep') as sleep:
            result=s.WebhookTransport()({'text':'HOLD'},route=self.secret['ARN'],timeout=5)
        self.assertEqual(result['body'],'ok');client.get_secret_value.assert_called_once_with(SecretId=self.secret['ARN'],VersionStage='AWSCURRENT')
        self.assertEqual(factory.call_args.kwargs['region_name'],'ap-northeast-3')
        self.assertEqual(factory.call_args.kwargs['endpoint_url'],'https://secretsmanager.ap-northeast-3.amazonaws.com')
        self.assertTrue(factory.call_args.kwargs['config'].ignore_configured_endpoint_urls)
        self.assertEqual(factory.call_args.kwargs['config'].retries['total_max_attempts'],1)
        self.assertEqual(post.call_args.args[0],self.url.removeprefix('https://hooks.slack.com'));sleep.assert_called_once_with(1.05)

    def test_bad_or_unavailable_secret_never_posts_or_exposes_provider_errors(self):
        for response in [None,{**self.secret,'ARN':'foreign'},{**self.secret,'VersionStages':['AWSPREVIOUS']},
                         {**self.secret,'SecretString':'private-provider-value'}]:
            client=Mock()
            if response is None:client.get_secret_value.side_effect=RuntimeError('private-provider-value')
            else:client.get_secret_value.return_value=response
            with patch('boto3.client',return_value=client),patch.object(s,'post') as post:
                with self.assertRaisesRegex(n.NotSentError,'^SLACK_CONFIGURATION_UNAVAILABLE$') as error:
                    s.WebhookTransport()({},route=self.secret['ARN'],timeout=5)
                post.assert_not_called();self.assertNotIn('private',str(error.exception))

    def test_transport_post_error_still_paces_and_is_not_retried(self):
        client=Mock();client.get_secret_value.return_value=self.secret
        with patch('boto3.client',return_value=client),patch.object(s,'post',side_effect=TimeoutError('private')) as post,patch.object(s.time,'sleep') as sleep:
            result=self.deliver()
        self.assertEqual(result['status'],'UNKNOWN');self.assertEqual(post.call_count,1);sleep.assert_called_once_with(1.05)
        self.assertNotIn('private',json.dumps(result))

    def test_live_success_is_acceptance_only_hold_and_persistent_dedup(self):
        transport=Mock(return_value={'status_code':200,'body':'ok'})
        result=self.deliver(transport)
        self.assertEqual(result['status'],'SLACK_ACCEPTED');self.assertFalse(result['delivery_verified'])
        self.assertEqual(result['transport'],'SLACK_WEBHOOK');self.assertFalse(result['automatic_retry'])
        replay=s.deliver(FileStore(self.temp.name),self.key,self.settings,self.account,transport=transport)
        self.assertEqual(result,replay);self.assertEqual(transport.call_count,1)
        self.assertEqual(transport.call_args.kwargs['route'],self.secret['ARN'])
        self.assertIn('HOLD',transport.call_args.args[0]['text']);self.assertIn('SIMULATION',transport.call_args.args[0]['text'])

    def test_statuses_do_not_retry_after_rejection_rate_limit_or_response_loss(self):
        for index,(response,status) in enumerate([({'status_code':429,'retry_after_seconds':30},'RATE_LIMITED'),
                 ({'status_code':403},'REJECTED'),({'status_code':500},'UNKNOWN'),({'status_code':200,'body':'unexpected'},'UNKNOWN'),
                 (TimeoutError('private'),'UNKNOWN'),(n.NotSentError('SLACK_CONFIGURATION_UNAVAILABLE'),'NOT_SENT')]):
            self.key=w.begin(synthetic_request('slack-outcome-'+str(index),'all-pass'),'execution',self.store)['notification']['notice_key']
            transport=Mock(side_effect=response) if isinstance(response,Exception) else Mock(return_value=response)
            result=self.deliver(transport);self.assertEqual(result['status'],status)
            self.assertEqual(self.deliver(transport),result);self.assertEqual(transport.call_count,1)

    def test_notice_semantics_owner_route_and_hash_corruption_never_claim_or_send(self):
        original=self.store.get(self.key)
        for change in [{'owner':'a'*64},{'notice_id':'f'*64},{'mode':'READ_ONLY'},{'cloud_verified':True},
                       {'checks':[{'check_id':'TARGET_IDENTITY','status':'PASS'}]},{'route':'critical'},{'execution_gate':'GO'}]:
            (Path(self.temp.name)/self.key).write_bytes(original);self.replace_notice(**change)
            transport=Mock()
            with self.subTest(change=change),self.assertRaises(ValueError):self.deliver(transport)
            transport.assert_not_called();self.assertIsNone(self.store.get(self.key.replace('notice.json','claim.json')))

    def test_manifest_scope_mismatch_blocks_send(self):
        path=Path(self.temp.name)/'slack-live-test/manifest.json'
        original=path.read_bytes()
        for change in [{'account_id':'111111111111'},{'region':'ap-northeast-2'}]:
            d=json.loads(original);d['target'].update(change);path.write_bytes(c.encoded(d))
            transport=Mock()
            with self.assertRaises(ValueError):self.deliver(transport)
            transport.assert_not_called()

    def test_changed_notice_between_verification_and_claim_is_rejected(self):
        original=self.store.get
        count=0
        def get(key):
            nonlocal count
            raw=original(key)
            if key==self.key:
                count+=1
                if count==2:
                    d=json.loads(raw);d['created_at_utc']='changed';return c.encoded(d)
            return raw
        transport=Mock()
        with patch.object(self.store,'get',side_effect=get),self.assertRaisesRegex(ValueError,'NOTICE_CHANGED_BEFORE_CLAIM'):
            self.deliver(transport)
        transport.assert_not_called();self.assertIsNone(original(self.key.replace('notice.json','claim.json')))

    def test_claim_crash_and_result_store_failure_never_resend(self):
        transport=Mock(side_effect=KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):self.deliver(transport)
        self.assertEqual(self.deliver(transport)['status'],'UNKNOWN');self.assertEqual(transport.call_count,1)
        self.key=w.begin(synthetic_request('slack-store-failure','all-pass'),'execution',self.store)['notification']['notice_key']
        original=self.store.put_once
        def put(key,value):
            if key.endswith('/result.json'):raise OSError('private')
            return original(key,value)
        transport=Mock(return_value={'status_code':200,'body':'ok'})
        with patch.object(self.store,'put_once',side_effect=put),self.assertRaises(OSError):self.deliver(transport)
        self.assertEqual(self.deliver(transport)['status'],'UNKNOWN');self.assertEqual(transport.call_count,1)

    def test_fake_s3_and_lambda_handler_use_same_outbox_without_changing_workflow(self):
        from test_dr_precheck_executor import FakeS3
        store=S3Store(FakeS3(),'synthetic-dr-evidence','precheck')
        key=w.begin(synthetic_request('slack-handler','all-pass'),'execution',store)['notification']['notice_key']
        with patch.dict('os.environ',self.env,clear=True),patch('dr_precheck.storage.configured_store',return_value=store),patch.object(s,'post',return_value={'status_code':200,'body':'ok'}) as post,patch('boto3.client') as sdk,patch.object(s.time,'sleep'):
            sdk.return_value.get_secret_value.return_value=self.secret
            result=handlers.slack_notification_handler({'notice_key':key},self.context)
            self.assertEqual(result['status'],'SLACK_ACCEPTED')
            self.assertEqual(handlers.slack_notification_handler({'notice_key':key},self.context),result)
            self.assertEqual(post.call_count,1)


if __name__=='__main__':unittest.main()
