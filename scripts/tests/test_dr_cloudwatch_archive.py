import base64
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import dr_cloudwatch_archive as tool

PLAN = (ROOT / 'runbooks/inputs/dr-cloudwatch-archive.plan.json').read_bytes()
TIME = '2026-11-13T00:00:00Z'


class ArchiveTests(unittest.TestCase):
    def run_capture(self, change=None, plan=PLAN):
        memory = tool.MemoryLogs(json.loads(plan))
        self.calls = []

        def reader(operation, params):
            self.calls.append((operation, params))
            raw = memory(operation, params)
            return change(operation, params, raw) if change else raw

        return tool.run(plan, reader, lambda: TIME)

    def verify(self, value):
        raw = tool.encode(value)
        return tool.verify(raw, tool.digest(raw), tool.digest(PLAN))

    def test_empty_pages_continue_until_same_forward_token(self):
        value = self.run_capture()
        self.assertEqual(len(self.calls), 5)
        self.assertEqual(value['pagination'], 'TERMINATED_FOR_OBSERVATION')
        self.assertEqual(value['event_count'], 4)
        self.assertEqual(len(value['expected_request_ids_seen']), 4)
        self.assertEqual(self.verify(value)['status'], 'PASS_SCOPED')

    def test_no_live_or_recovery_acceptance(self):
        value = self.run_capture()
        self.assertEqual(value['status'], 'NOT_VERIFIED')
        self.assertEqual(value['execution_gate'], 'HOLD')
        self.assertFalse(value['cloud_verified'])
        self.assertFalse(value['remote_archive_verified'])
        self.assertFalse(value['independent_qa_verified'])
        self.assertFalse(value['recovery_authorized'])
        self.assertEqual(len(value['remaining_not_verified']), 4)

    def test_fixed_window_no_unmask_no_date_stream_filter(self):
        self.run_capture()
        for operation, params in self.calls:
            if operation == 'GetLogEvents':
                self.assertEqual(params['endTime'] - params['startTime'], 1800000)
                self.assertTrue(params['startFromHead'])
                self.assertFalse(params['unmask'])
            else:
                self.assertNotIn('logStreamNamePrefix', params)
                self.assertEqual(params['orderBy'], 'LogStreamName')

    def test_original_bytes_preserved_including_whitespace_and_unicode(self):
        originals = []
        def change(op, params, raw):
            value = json.loads(raw)
            value['extra'] = '한글\n'
            changed = json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode() + b'  \n'
            originals.append(changed)
            return changed
        result = self.run_capture(change)
        self.assertEqual([base64.b64decode(x['response_base64']) for x in result['pages']], originals)
        self.verify(result)

    def test_identical_events_not_deduplicated(self):
        def change(op, params, raw):
            value = json.loads(raw)
            if value.get('events'):
                value['events'] = [value['events'][0]] * 2
            return tool.encode(value)
        self.assertEqual(self.run_capture(change)['event_count'], 2)

    def test_missing_request_ids_does_not_claim_coverage(self):
        def change(op, params, raw):
            value = json.loads(raw)
            if 'events' in value:
                value['events'] = []
            return tool.encode(value)
        value = self.run_capture(change)
        self.assertEqual(value['expected_request_ids_seen'], [])
        self.assertEqual(value['status'], 'NOT_VERIFIED')
        self.verify(value)  # Pagination consistency is explicitly narrower than coverage.

    def test_partial_reader_error_preserves_prior_bytes_and_redacts_exception(self):
        def change(op, params, raw):
            if op == 'GetLogEvents':
                raise RuntimeError('SECRET provider body')
            return raw
        value = self.run_capture(change)
        self.assertEqual(len(value['pages']), 2)
        self.assertEqual(value['reason_code'], 'READER_OR_PARSE_FAILED')
        self.assertNotIn('SECRET', tool.encode(value).decode())
        with self.assertRaises(tool.Rejected):
            self.verify(value)

    def test_malformed_response_preserved(self):
        value = self.run_capture(lambda *args: b'{bad json')
        self.assertEqual(base64.b64decode(value['pages'][0]['response_base64']), b'{bad json')
        self.assertEqual(value['pagination'], 'INCOMPLETE')

    def test_reader_rejected_exception_cannot_leak_provider_body(self):
        def change(*args):
            raise tool.Rejected('SYNTHETIC_PRIVATE_PROVIDER_BODY')
        value = self.run_capture(change)
        self.assertEqual(value['reason_code'], 'READER_OR_PARSE_FAILED')
        self.assertNotIn('PRIVATE_PROVIDER', tool.encode(value).decode())

    def test_describe_token_cycle_stops(self):
        def change(op, params, raw):
            value = json.loads(raw)
            if op == 'DescribeLogStreams' and 'nextToken' in params:
                value.update(logStreams=[], nextToken='list-1')
            return tool.encode(value)
        self.assertEqual(self.run_capture(change)['reason_code'], 'DESCRIBE_TOKEN_CYCLE')

    def test_event_token_cycle_stops(self):
        def change(op, params, raw):
            value = json.loads(raw)
            if op == 'GetLogEvents' and params.get('nextToken') == 'events-2':
                value['nextForwardToken'] = 'events-1'
            return tool.encode(value)
        self.assertEqual(self.run_capture(change)['reason_code'], 'EVENT_TOKEN_CYCLE')

    def test_limits_bound_calls_bytes_and_streams(self):
        for field, limit, expected in [('MAX_CALLS', 2, 'CALL_LIMIT'), ('MAX_BYTES', 20, 'BYTE_LIMIT'), ('MAX_STREAMS', 0, 'STREAM_LIMIT')]:
            with self.subTest(field=field), patch.object(tool, field, limit):
                value = self.run_capture()
                self.assertEqual(value['reason_code'], expected)
                self.assertEqual(value['pagination'], 'INCOMPLETE')

    def test_invalid_event_boundaries(self):
        for field, content in [('timestamp', 0), ('timestamp', 1794450600000), ('ingestionTime', True), ('message', None)]:
            def change(op, params, raw):
                value = json.loads(raw)
                if value.get('events'):
                    value['events'][0][field] = content
                return tool.encode(value)
            with self.subTest(field=field, content=content):
                self.assertEqual(self.run_capture(change)['reason_code'], 'EVENT_INVALID')

    def test_wrong_target_or_mutation_flag_rejected_before_calls(self):
        for key, value in [('account_id', '000000000000'), ('region', 'ap-northeast-2'), ('execute_aws_read', True), ('execute_upload', True), ('end_utc', '2026-11-12T02:00:00Z')]:
            plan = json.loads(PLAN)
            plan[key] = value
            with self.subTest(key=key), self.assertRaises(tool.Rejected):
                self.run_capture(plan=tool.encode(plan))
            self.assertEqual(self.calls, [])

    def test_external_hash_anchors_required(self):
        raw = tool.encode(self.run_capture())
        for outer, plan in [('0' * 64, tool.digest(PLAN)), (tool.digest(raw), '0' * 64)]:
            with self.assertRaises(tool.Rejected):
                tool.verify(raw, outer, plan)

    def test_tamper_not_hidden_by_rehashing_outer_bundle(self):
        original = self.run_capture()
        for mutate in [lambda x: x['pages'][2]['parameters'].update(unmask=True),
                       lambda x: x['pages'][0].update(sha256='0' * 64),
                       lambda x: x.update(event_count=99),
                       lambda x: x.update(execution_gate='PASS'),
                       lambda x: x['pages'].reverse(),
                       lambda x: x.update(observation_finished_utc='2026-11-12T00:00:00Z')]:
            value = deepcopy(original)
            mutate(value)
            with self.subTest(mutation=mutate), self.assertRaises(tool.Rejected):
                self.verify(value)

    def test_duplicate_json_key_and_missing_metadata_rejected(self):
        for raw in [b'{"logStreams":[],"logStreams":[]}', b'{"logStreams":[]}']:
            self.assertEqual(self.run_capture(lambda *args: raw)['pagination'], 'INCOMPLETE')

    def test_cli_synthetic_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as folder:
            output = str(Path(folder) / 'synthetic.json')
            args = ['simulate', '--plan', str(ROOT / 'runbooks/inputs/dr-cloudwatch-archive.plan.json'), '--output', output]
            with patch('builtins.print'):
                self.assertEqual(tool.main(args), 0)
                before = Path(output).read_bytes()
                self.assertEqual(tool.main(args), 2)
                self.assertEqual(Path(output).read_bytes(), before)
                self.assertEqual(tool.main(['verify', '--archive', output, '--sha256', tool.digest(before), '--plan-sha256', tool.digest(PLAN)]), 0)

    def test_no_streams_is_only_pagination_consistency(self):
        value = self.run_capture(lambda *args: tool.encode(dict(logStreams=[], ResponseMetadata=dict(HTTPStatusCode=200, RequestId='synthetic'))))
        self.assertEqual(value['streams'], [])
        self.assertEqual(value['status'], 'NOT_VERIFIED')
        self.verify(value)

    def test_page_larger_than_old_64k_storage_limit(self):
        def change(op, params, raw):
            value = json.loads(raw)
            value['synthetic_padding'] = 'x' * 70000
            return tool.encode(value)
        value = self.run_capture(change)
        self.assertGreater(value['pages'][0]['bytes'], 65536)
        self.verify(value)

    def test_duplicate_stream_and_missing_forward_token_fail_closed(self):
        for mode in ['duplicate', 'missing_token']:
            def change(op, params, raw):
                value = json.loads(raw)
                if mode == 'duplicate' and op == 'DescribeLogStreams' and 'nextToken' in params:
                    value['logStreams'] = [dict(logStreamName='synthetic-stream')]
                if mode == 'missing_token' and op == 'GetLogEvents':
                    value.pop('nextForwardToken')
                return tool.encode(value)
            with self.subTest(mode=mode):
                self.assertEqual(self.run_capture(change)['pagination'], 'INCOMPLETE')


if __name__ == '__main__':
    unittest.main()
