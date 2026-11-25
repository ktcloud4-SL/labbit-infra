import copy
from datetime import datetime, timedelta, timezone
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "aws/lambda"))
from dr_precheck import contract as c, handlers as h, workflow as w
from dr_precheck.storage import ConflictError, FileStore, S3Store


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


driver = module("dr_precheck_executor")
packager = module("package_dr_precheck")
NOW = datetime(2026, 11, 10, 4, tzinfo=timezone.utc)


class TasksTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = FileStore(self.temp.name)
        self.request = driver.synthetic_request("test-run", "all-pass")

    def start(self, request=None, execution="execution-one"):
        return w.begin(request or self.request, execution, self.store, now=NOW)["run"]

    def finish(self, handle, probe=None):
        for check in c.CHECKS:
            w.check_and_record(handle, check, self.store, now=NOW, probe=probe)
        return w.finalize(handle, self.store, now=NOW)["report"]

    def test_all_pass_is_only_human_review_and_nested_evidence_wire(self):
        handle = self.start()
        report = self.finish(handle)
        self.assertEqual(report["precheck_status"], "READY_FOR_HUMAN_REVIEW")
        self.assertEqual(report["review_status"], "CLAIMS_COMPLETE_FOR_HUMAN_REVIEW")
        self.assertEqual(report["evidence_review"], "LOCAL_BYTES_MATCH_CLAIMS_ONLY")
        self.assertEqual(report["execution_gate"], "HOLD")
        self.assertFalse(report["cloud_verified"])
        self.assertFalse(report["recovery_authorized"])
        for check in c.CHECKS:
            record = w.load_json(self.store, "test-run/checks/" + check + ".json")
            self.assertEqual(record["claim"]["target"], self.request["target"])
            self.assertIn("evidence", record["claim"])
            self.assertNotIn("evidence_ref", record["claim"])
            self.assertEqual(record["claim"]["evidence"]["sha256"], c.digest(self.store.get("test-run/evidence/" + check + ".json")))

    def test_default_and_fail_timeout_permission_scenarios(self):
        for scenario, status in (("not-verified", "NOT_VERIFIED"), ("fail", "FAIL"),
                                 ("timeout", "NOT_VERIFIED"), ("permission-denied", "NOT_VERIFIED")):
            request = driver.synthetic_request(scenario, scenario)
            report = self.finish(self.start(request))
            self.assertEqual(report["precheck_status"], "HOLD")
            self.assertEqual(report["checks"][1]["status"], status)
            self.assertEqual(report["execution_gate"], "HOLD")

    def test_begin_same_execution_idempotent_and_foreign_execution_or_plan_rejected(self):
        one = self.start()
        self.assertEqual(one, self.start())
        with self.assertRaises(ConflictError):
            self.start(execution="other-execution")
        changed = copy.deepcopy(self.request)
        changed["target"]["stage"] = "active"
        with self.assertRaises(ConflictError):
            self.start(changed)

    def test_check_retry_does_not_requery_but_finalize_rechecks_expiry(self):
        handle = self.start()
        self.finish(handle)
        with patch.object(w, "synthetic_probe", side_effect=AssertionError("must not query")):
            result = w.check_and_record(handle, c.CHECKS[0], self.store, now=NOW)
            self.assertEqual(result["status"], "PASS")
        final = w.finalize(handle, self.store, now=NOW + timedelta(seconds=301))["report"]
        self.assertEqual(final["precheck_status"], "HOLD")
        self.assertEqual(final["evidence_review"], "HOLD")

    def test_missing_checks_stay_hold_and_manifest_survives_interruption(self):
        handle = self.start()
        def stop(*args):
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            w.check_and_record(handle, c.CHECKS[0], self.store, now=NOW, probe=stop)
        report = w.finalize(handle, self.store, now=NOW)["report"]
        self.assertEqual(report["precheck_status"], "HOLD")
        self.assertEqual(w.load_json(self.store, "test-run/manifest.json")["execution_gate"], "HOLD")

    def test_foreign_handle_cannot_read_or_write_run(self):
        handle = self.start()
        handle["owner"] = "0" * 64
        for call in (lambda: w.finalize(handle, self.store), lambda: w.hold(handle, self.store),
                     lambda: w.check_and_record(handle, c.CHECKS[0], self.store)):
            with self.assertRaises(ValueError):
                call()

    def test_no_ttl_is_unverified_not_implicit_policy(self):
        self.request.pop("max_age_seconds")
        report = self.finish(self.start())
        self.assertEqual(report["precheck_status"], "HOLD")
        self.assertEqual(report["evidence_review"], "HOLD")
        self.assertIn("TTL_POLICY_UNSET", report["checks"][0]["contract_issues"])

    def test_wire_binding_or_metadata_invalid_keeps_evidence_review_hold(self):
        handle = self.start()
        self.finish(handle)
        path = Path(self.temp.name) / "test-run/checks/TARGET_IDENTITY.json"
        original = path.read_bytes()
        for field, value in (("run_id", "old-run"), ("source", "UNKNOWN"), ("observed_at_utc", None)):
            record = json.loads(original)
            record["claim"][field] = value
            path.write_bytes(c.encoded(record))
            report = w.finalize(handle, self.store, now=NOW)["report"]
            self.assertEqual(report["evidence_review"], "HOLD")
            self.assertEqual(report["precheck_status"], "HOLD")

    def test_evidence_deleted_or_corrupted_before_review(self):
        handle = self.start()
        self.finish(handle)
        path = Path(self.temp.name) / "test-run/evidence/TARGET_IDENTITY.json"
        path.write_bytes(b"tampered")
        result = w.finalize(handle, self.store, now=NOW)["report"]
        self.assertEqual(result["checks"][0]["status"], "FAIL")
        self.assertEqual(result["precheck_status"], "HOLD")
        path.unlink()
        result = w.finalize(handle, self.store, now=NOW)["report"]
        self.assertEqual(result["checks"][0]["status"], "NOT_VERIFIED")

    def test_report_write_failure_does_not_return_success(self):
        handle = self.start()
        self.finish(handle)
        with patch.object(self.store, "put_once", side_effect=OSError("TOKEN_DO_NOT_LOG")):
            with self.assertRaises(OSError):
                w.finalize(handle, self.store, now=NOW)

    def test_partial_evidence_write_then_retry_is_hold_not_overwrite(self):
        handle = self.start()
        real = self.store.put_once
        def fail_check(key, raw):
            if "/checks/" in key:
                raise OSError()
            return real(key, raw)
        with patch.object(self.store, "put_once", side_effect=fail_check):
            with self.assertRaises(OSError):
                w.check_and_record(handle, c.CHECKS[0], self.store, now=NOW)
        old = self.store.get("test-run/evidence/TARGET_IDENTITY.json")
        with self.assertRaises(ConflictError):
            w.check_and_record(handle, c.CHECKS[0], self.store, now=NOW + timedelta(seconds=1))
        self.assertEqual(self.store.get("test-run/evidence/TARGET_IDENTITY.json"), old)

    def test_fail_claim_cannot_be_relabelled_pass(self):
        self.request["scenario"] = "fail"
        handle = self.start()
        def probe(check, manifest, now):
            value, raw = w.synthetic_probe(check, manifest, now)
            value.update(status="PASS", reason_code="SYNTHETIC_PASS")
            return value, raw
        report = self.finish(handle, probe)
        self.assertEqual(report["checks"][1]["status"], "NOT_VERIFIED")
        self.assertEqual(report["precheck_status"], "HOLD")

    def test_confirmed_fail_preserved_when_another_contract_field_is_wrong(self):
        def probe(check, manifest, now):
            value, raw = w.synthetic_probe(check, manifest, now)
            value.update(status="FAIL", reason_code="OBSERVED_MISMATCH", run_id="another-run")
            return value, raw
        report = self.finish(self.start(), probe)
        self.assertTrue(all(item["status"] == "FAIL" for item in report["checks"]))
        self.assertEqual(report["checks"][0]["probe_reason_code"], "OBSERVED_MISMATCH")

    def test_raw_exception_and_unknown_fields_not_in_ledger(self):
        def probe(*args):
            raise RuntimeError("SECRET_DO_NOT_LOG")
        handle = self.start()
        report = self.finish(handle, probe)
        self.assertNotIn("SECRET_DO_NOT_LOG", json.dumps(report))
        self.assertEqual(report["precheck_status"], "HOLD")

    def test_invalid_observation_never_persists_raw_string(self):
        def probe(check, manifest, now):
            value, raw = w.synthetic_probe(check, manifest, now)
            value["observed_at_utc"] = "token=DO_NOT_STORE"
            return value, raw
        report = self.finish(self.start(), probe)
        self.assertEqual(report["precheck_status"], "HOLD")
        for path in Path(self.temp.name).rglob("*.json"):
            self.assertNotIn("DO_NOT_STORE", path.read_text(encoding="utf-8"))

    def test_invalid_requests_rejected(self):
        for field, value in (("run_id", "../escape"), ("scenario", []), ("max_age_seconds", True),
                             ("max_age_seconds", float("nan")), ("plan_ref", "token=secret"), ("target", {})):
            request = copy.deepcopy(self.request)
            request[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.start(request)


class WireContractTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads((ROOT / "runbooks/inputs/dr-precheck-wire.example.json").read_bytes())

    def test_exact_document_section_11_sample_is_accepted_as_unverified_claims(self):
        result = c.review(self.payload, now=NOW, max_age_seconds=3600)
        self.assertEqual(result["contract_issues"], [])
        self.assertTrue(all(r["status"] == "NOT_VERIFIED" for r in result["checks"]))
        self.assertEqual(result["execution_gate"], "HOLD")

    def test_arrays_objects_null_unknown_and_duplicate_checks_never_raise_or_pass(self):
        for field in ("check_id", "status", "evidence", "observed_at_utc"):
            for bad in ([], {}, None, 12):
                with self.subTest(field=field, bad=bad):
                    payload = copy.deepcopy(self.payload)
                    payload["checks"][0][field] = bad
                    self.assertEqual(c.review(payload, now=NOW, max_age_seconds=300)["review_status"], "HOLD")
        for bad in (None, {}, "bad", [self.payload["checks"][0]] * 3):
            payload = copy.deepcopy(self.payload)
            payload["checks"] = bad
            self.assertEqual(c.review(payload, now=NOW, max_age_seconds=300)["review_status"], "HOLD")

    def test_wrong_run_target_stale_future_and_non_utc_rejected(self):
        cases = [("run_id", "old-run"), ("target", {}), ("observed_at_utc", "2026-11-10T04:01:00Z"),
                 ("observed_at_utc", "2026-11-10T00:00:00Z"), ("observed_at_utc", "2026-11-10T13:00:00+09:00")]
        for key, value in cases:
            item = copy.deepcopy(self.payload["checks"][0])
            item.update(status="PASS", **{key: value})
            result = c.inspect_check(item, self.payload, NOW, 300)
            self.assertEqual(result["status"], "NOT_VERIFIED")

    def test_reason_code_redaction_and_fail_preservation(self):
        item = self.payload["checks"][0]
        item.update(status="FAIL", run_id="old-run", reason_code="https://secret.example/TOKEN")
        result = c.review(self.payload, now=NOW, max_age_seconds=300)
        self.assertEqual(result["checks"][0]["status"], "FAIL")
        self.assertNotIn("TOKEN", json.dumps(result))
        self.assertEqual(result["checks"][0]["reason_code"], "RUN_OR_TARGET_MISMATCH")


class FakeS3Error(Exception):
    def __init__(self, code):
        self.response = {"Error": {"Code": code}}


class FakeS3:
    def __init__(self):
        self.objects = {}
        self.calls = []
        self.error = None

    def get_object(self, **kwargs):
        self.calls.append(("get", kwargs))
        if self.error:
            raise FakeS3Error(self.error)
        key = kwargs["Key"]
        if key not in self.objects:
            raise FakeS3Error("NoSuchKey")
        return {"Body": io.BytesIO(self.objects[key])}

    def put_object(self, **kwargs):
        self.calls.append(("put", kwargs))
        if self.error:
            raise FakeS3Error(self.error)
        if kwargs["Key"] in self.objects:
            raise FakeS3Error("PreconditionFailed")
        self.objects[kwargs["Key"]] = kwargs["Body"]


class LambdaAndStorageTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeS3()
        self.store = S3Store(self.client, "synthetic-dr-evidence", "dr-precheck")
        self.request = driver.synthetic_request("lambda-test", "all-pass")

    def test_four_real_handlers_with_fresh_store_instances_and_s3_fake(self):
        def configured():
            return S3Store(self.client, "synthetic-dr-evidence", "dr-precheck")
        with patch.object(h, "configured_store", side_effect=configured):
            started = h.begin_handler({"request": self.request, "execution_id": "sf-execution"}, None)
            for check in c.CHECKS:
                h.check_handler({"run": started["run"], "check_id": check}, None)
            result = h.finalize_handler({"run": started["run"]}, None)
            held = h.hold_handler({"run": started["run"]}, None)
        self.assertEqual(result["report"]["precheck_status"], "READY_FOR_HUMAN_REVIEW")
        self.assertEqual(held["report"]["execution_gate"], "HOLD")
        for operation, arguments in self.client.calls:
            if operation == "put":
                self.assertEqual(arguments["IfNoneMatch"], "*")
        self.assertEqual(c.digest(self.client.objects[result["report_ref"].split("/", 3)[3]]), result["report_sha256"])

    def test_s3_no_overwrite_access_denied_conflict_and_size_bound(self):
        self.store.put_once("run/manifest.json", b"{}")
        self.store.put_once("run/manifest.json", b"{}")
        with self.assertRaises(ConflictError):
            self.store.put_once("run/manifest.json", b"changed")
        self.client.error = "AccessDenied"
        with self.assertRaises(RuntimeError):
            self.store.get("run/manifest.json")
        self.client.error = "ConditionalRequestConflict"
        with self.assertRaises(RuntimeError):
            self.store.put_once("run/manifest.json", b"{}")
        with self.assertRaises(ValueError):
            self.store.put_once("run/oversize.json", b"x" * (c.MAX_BYTES + 1))

    def test_only_explicit_missing_object_responses_are_absence(self):
        for code in ("NoSuchKey", "404"):
            with self.subTest(code=code):
                self.client.error = code
                self.assertIsNone(self.store.get("run/manifest.json"))
                self.assertEqual(self.client.calls[-1], ("get", {
                    "Bucket": "synthetic-dr-evidence",
                    "Key": "dr-precheck/run/manifest.json",
                }))
        for code in ("AccessDenied", "403"):
            with self.subTest(code=code):
                self.client.error = code
                with self.assertRaisesRegex(RuntimeError, "^ARTIFACT_READ_FAILED$"):
                    self.store.get("run/manifest.json")

    def test_begin_does_not_write_when_manifest_read_is_denied(self):
        self.client.error = "AccessDenied"
        with patch.object(h, "configured_store", return_value=self.store):
            with self.assertRaisesRegex(RuntimeError, "^DR_PRECHECK_TASK_FAILED$"):
                h.begin_handler({"request": self.request, "execution_id": "denied"}, None)
        self.assertTrue(self.client.calls)
        self.assertTrue(all(operation == "get" for operation, _ in self.client.calls))

    def test_missing_storage_or_provider_error_has_no_local_fallback_or_error_leak(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "^DR_PRECHECK_TASK_FAILED$"):
                h.begin_handler({"request": self.request, "execution_id": "x"}, None)
        with patch.object(h, "configured_store", side_effect=RuntimeError("SECRET_TOKEN")):
            with self.assertRaisesRegex(RuntimeError, "^DR_PRECHECK_TASK_FAILED$") as error:
                h.finalize_handler({}, None)
            self.assertTrue(error.exception.__suppress_context__)

    def test_zip_import_and_handler_execution_in_clean_process(self):
        folder = ROOT / ".local/package-test" / uuid.uuid4().hex
        self.addCleanup(lambda: shutil.rmtree(folder, ignore_errors=True))
        built = packager.build(folder / "lambda.zip")
        with zipfile.ZipFile(built["archive"]) as archive:
            self.assertEqual(sorted(archive.namelist()), sorted(["dr_precheck/" + x for x in packager.FILES]
                                                              + ["dr_preflight_contract/" + x for x in packager.PREDICATE_FILES]))
        script = "import sys; sys.path.insert(0,sys.argv[1]); from dr_precheck.handlers import begin_handler; from unittest.mock import patch; from pathlib import Path; from dr_precheck.storage import FileStore; import json; request=json.loads(sys.argv[2]); p=patch('dr_precheck.handlers.configured_store',return_value=FileStore(sys.argv[3])); p.start(); print(json.dumps(begin_handler({'request':request,'execution_id':'zip-test'},None)))"
        result = subprocess.run([sys.executable, "-I", "-c", script, built["archive"], json.dumps(self.request), str(folder / "records")], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["execution_gate"], "HOLD")


class WorkflowDefinitionTests(unittest.TestCase):
    def execute_asl(self, request, fail_state=None):
        definition = json.loads((ROOT / "runbooks/automation/dr-precheck.asl.json").read_bytes())
        workers = {"${BeginRunArn}": h.begin_handler, "${CheckAndRecordArn}": h.check_handler,
                   "${FinalizeRunArn}": h.finalize_handler, "${RecordHoldArn}": h.hold_handler}
        state_name, data = definition["StartAt"], copy.deepcopy(request)
        def path(value, expression):
            if expression == "$$.Execution.Id":
                return "test-state-machine-execution"
            if expression == "$":
                return value
            for part in expression[2:].split("."):
                value = value[part]
            return value
        for _ in range(20):
            state = definition["States"][state_name]
            if state["Type"] in ("Succeed", "Fail"):
                return state_name, data
            if state["Type"] == "Choice":
                matched = False
                for choice in state["Choices"]:
                    try:
                        matched = all((bool(path(data, rule["Variable"]) is not None) == rule["IsPresent"])
                                      if "IsPresent" in rule else path(data, rule["Variable"]) == rule["StringEquals"]
                                      for rule in choice["And"])
                    except (KeyError, TypeError):
                        matched = False
                    if matched:
                        state_name = choice["Next"]
                        break
                if not matched:
                    state_name = state["Default"]
                continue
            arguments = {key[:-2] if key.endswith(".$") else key: path(data, value) if key.endswith(".$") else value
                         for key, value in state.get("Parameters", {}).items()}
            try:
                if state_name == fail_state:
                    raise RuntimeError("synthetic task failure")
                result = workers[state["Resource"]](arguments, None)
                result_path = state.get("ResultPath", "$")
                if result_path == "$":
                    data = result
                elif result_path:
                    data[result_path[2:]] = result
                state_name = state["Next"]
            except Exception:
                state_name = state["Catch"][0]["Next"]
        raise AssertionError("workflow did not terminate")

    def test_actual_definition_parameters_work_with_handlers(self):
        for scenario, expected in (("all-pass", "HumanReviewRequired"), ("fail", "Held"), ("timeout", "Held")):
            with tempfile.TemporaryDirectory() as folder, patch.object(h, "configured_store", return_value=FileStore(folder)):
                state, data = self.execute_asl(driver.synthetic_request("asl-" + scenario, scenario))
                self.assertEqual(state, expected)
                self.assertEqual(data["summary"]["report"]["execution_gate"], "HOLD")

    def test_task_error_records_hold_and_begin_failure_has_no_foreign_run_write(self):
        for failed, expected in (("TargetIdentity", "Held"), ("BeginRun", "EvidenceRecordingFailed")):
            with tempfile.TemporaryDirectory() as folder, patch.object(h, "configured_store", return_value=FileStore(folder)):
                state, data = self.execute_asl(driver.synthetic_request("asl-run"), failed)
                self.assertEqual(state, expected)

    def test_no_mutation_or_unbounded_task_in_definition(self):
        definition = json.loads((ROOT / "runbooks/automation/dr-precheck.asl.json").read_bytes())
        states = definition["States"]
        for state in states.values():
            if state["Type"] == "Task":
                self.assertGreater(state["TimeoutSeconds"], 0)
                self.assertNotIn("Retry", state)
                self.assertRegex(state["Resource"], r"^\$\{[A-Za-z]+Arn\}$")
                self.assertIn(state["Catch"][0]["Next"], states)


if __name__ == "__main__":
    unittest.main()
