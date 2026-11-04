import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("osaka_capacity", Path(__file__).resolve().parents[1] / "osaka_capacity.py")
capacity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capacity)


class CapacityTests(unittest.TestCase):
    def test_active_changes_only_backend_roles_and_does_not_mutate_standby(self):
        standby = capacity.load_workloads()
        active = capacity.load_workloads("active")
        self.assertEqual(standby["backend"]["env"][0]["value"], "api,realtime")
        self.assertEqual(active["backend"].pop("env")[0]["value"], "api,realtime,worker")
        standby["backend"].pop("env")
        self.assertEqual(active, standby)

    def test_init_peak_is_max_not_sum_with_app(self):
        def c(name, cpu, memory):
            return {"name": name, "resources": {"requests": {"cpu": cpu, "memory": memory}, "limits": {"memory": memory}}}
        result = capacity.pod_budget({"containers": [c("main", "100m", "64Mi")], "initContainers": [c("init", "500m", "256Mi")]})
        self.assertEqual(result, [500, 256, 256])

    def test_unbudgeted_main_container_is_not_zero_cost(self):
        with self.assertRaisesRegex(AssertionError, "Missing memory request"):
            capacity.pod_budget({"containers": [{"name": "argo", "resources": {}}]})

    def test_request_above_limit_is_rejected(self):
        with self.assertRaises(AssertionError):
            capacity.pod_budget({"containers": [{"name": "app", "resources": {"requests": {"cpu": "1", "memory": "256Mi"}, "limits": {"memory": "128Mi"}}}]})
