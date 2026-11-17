"""Lambda entry points. No /tmp state, orchestration loop, event logging or recovery."""
from functools import wraps
import os

from .contract import MAX_BYTES, encoded
from .storage import configured_store
from . import workflow
from .target_identity import collect_target_identity


def safe_task(function):
    @wraps(function)
    def wrapped(event, context):
        try:
            if not isinstance(event, dict) or len(encoded(event)) > MAX_BYTES:
                raise ValueError("INVALID_EVENT")
            return function(event, context)
        except Exception:
            # Suppress raw provider errors, input values and exception chains.
            raise RuntimeError("DR_PRECHECK_TASK_FAILED") from None
    return wrapped


@safe_task
def begin_handler(event, context):
    return workflow.begin(event.get("request"), event.get("execution_id"), configured_store())


@safe_task
def check_handler(event, context):
    return workflow.check_and_record(event.get("run"), event.get("check_id"), configured_store())


@safe_task
def finalize_handler(event, context):
    return workflow.finalize(event.get("run"), configured_store())


@safe_task
def hold_handler(event, context):
    return workflow.hold(event.get("run"), configured_store())


@safe_task
def target_identity_handler(event, context):
    """Standalone observations only. Use check_handler for verdict/Evidence wiring."""
    return collect_target_identity(event)


@safe_task
def terminal_notification_handler(event, context):
    from .notifications import terminal_event
    return terminal_event(event, configured_store(), os.environ.get("DR_NOTIFY_MONITOR_MACHINE_ARN"))


@safe_task
def slack_notification_handler(event, context):
    from .slack_delivery import configured_delivery
    return configured_delivery(event, context)
