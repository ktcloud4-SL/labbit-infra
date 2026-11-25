"""Fixed, offline B-scope proposal. These controls are NOT implemented adapters.

Only synthetic booleans/enums are modeled. No credentials, endpoints, commands,
callbacks, SDK or deployment inputs are accepted here.
"""
from copy import deepcopy

SCHEMA = 'labbit.dr.recovery-simulation-plan.v2'
OUTCOMES = ('VERIFIED', 'FAIL', 'NOT_VERIFIED', 'UNKNOWN', 'TIMEOUT', 'COMMAND_ONLY')
RECHECK_OUTCOMES = ('VERIFIED', 'FAIL', 'NOT_VERIFIED', 'UNKNOWN', 'TIMEOUT')

INITIAL_WORLD = dict(
    writer='SEOUL', traffic='SEOUL', seoul_admission='OPEN', seoul_worker='ACTIVE',
    seoul_provider='ENABLED', osaka_admission='BLOCKED', osaka_worker='PAUSED',
    osaka_provider='BLOCKED', osaka_app='PREPARED', osaka_work='UNRECONCILED',
    osaka_service='UNVERIFIED', seoul_candidate='ABSENT', reverse_sync='UNVERIFIED',
    seoul_app='READY', seoul_work='UNRECONCILED', seoul_service='UNVERIFIED',
    osaka_replica='FOLLOWING_SEOUL', failover_complete=False, failback_complete=False,
)

# A fixed ordered contract, not an operator-supplied graph. Requirements are
# re-observed at each approved advance, including the first advance after resume.
SPECS = (
    ('PRECHECK', dict(writer='SEOUL', osaka_admission='BLOCKED', osaka_worker='PAUSED', osaka_provider='BLOCKED'),
     {}, ('IDENTITY_PLAN_EVIDENCE_CHECKED', 'STANDBY_CLAIM_DISPATCH_AND_ADMISSION_BLOCKED')),
    ('FENCING', dict(writer='SEOUL'),
     dict(writer='NONE', seoul_admission='BLOCKED', seoul_worker='PAUSED', seoul_provider='BLOCKED', seoul_work='HELD'),
     ('API_WORKER_JOB_CONNECTOR_FENCED', 'OLD_SESSIONS_AND_RESTART_BLOCKED', 'ACCEPTED_UNKNOWN_HELD')),
    ('DB_PROMOTION', dict(writer='NONE', seoul_admission='BLOCKED', seoul_worker='PAUSED', seoul_provider='BLOCKED', seoul_work='HELD'),
     dict(writer='OSAKA', osaka_replica='PROMOTED'),
     ('LINEAGE_AND_APPROVED_LOSS_POLICY_CHECKED', 'PROMOTION_AND_SINGLE_WRITER_CHECKED')),
    ('APPLICATION_RECOVERY', dict(writer='OSAKA', osaka_admission='BLOCKED', osaka_worker='PAUSED', seoul_provider='BLOCKED'),
     dict(osaka_app='READY'), ('PINNED_APP_SETTINGS_AND_IDENTITY_CHECKED', 'APP_READY_WITH_MUTATIONS_BLOCKED')),
    ('WORK_RECONCILIATION', dict(writer='OSAKA', osaka_app='READY', osaka_worker='PAUSED', osaka_admission='BLOCKED', seoul_work='HELD'),
     dict(osaka_work='SETTLED'), ('DB_CONNECTOR_PROVIDER_WORK_MATCHED', 'ACCEPTED_UNKNOWN_SETTLED_NO_DUPLICATES')),
    ('WORKER_ACTIVATION', dict(writer='OSAKA', osaka_work='SETTLED', seoul_worker='PAUSED', seoul_provider='BLOCKED', osaka_admission='BLOCKED'),
     dict(osaka_worker='ACTIVE', osaka_provider='ENABLED'), ('CLAIM_DISPATCH_EPOCH_CHECKED', 'NEW_ADMISSION_STILL_BLOCKED')),
    ('FUNCTIONAL_VERIFICATION', dict(writer='OSAKA', osaka_app='READY', osaka_worker='ACTIVE', osaka_work='SETTLED', osaka_admission='BLOCKED'),
     dict(osaka_service='VERIFIED'), ('CONTROLLED_SYNTHETIC_WORK_COMPLETED', 'API_AUTH_TERMINAL_LIVE_CONNECTOR_CHECKED')),
    ('TRAFFIC_SWITCH', dict(writer='OSAKA', osaka_service='VERIFIED', osaka_admission='BLOCKED', seoul_admission='BLOCKED'),
     dict(traffic='OSAKA'), ('HEALTH_AND_ROUTING_RECHECKED', 'DNS_AND_CLIENT_RECONNECT_CHECKED')),
    ('MUTATION_REOPEN', dict(writer='OSAKA', traffic='OSAKA', osaka_service='VERIFIED', osaka_work='SETTLED', osaka_worker='ACTIVE', seoul_provider='BLOCKED'),
     dict(osaka_admission='OPEN'), ('SAME_EPOCH_AND_SINGLE_WRITER_RECHECKED', 'NEW_OPERATION_ADMISSION_ENABLED')),
    ('OSAKA_SERVICE_VERIFICATION', dict(writer='OSAKA', traffic='OSAKA', osaka_admission='OPEN', osaka_worker='ACTIVE'),
     dict(failover_complete=True), ('PROVISION_RESET_CLEANUP_COMPLETED', 'CLIENT_ACK_AND_DATA_CHECKED')),
    ('FAILBACK_PRECHECK', dict(writer='OSAKA', failover_complete=True, seoul_admission='BLOCKED', seoul_worker='PAUSED'),
     dict(seoul_candidate='REBUILT'), ('SEPARATE_FAILBACK_APPROVAL_CHECKED', 'SEOUL_REBUILD_PINNED_AND_FENCED')),
    ('REVERSE_REPLICATION', dict(writer='OSAKA', seoul_candidate='REBUILT', seoul_admission='BLOCKED', seoul_worker='PAUSED'),
     dict(reverse_sync='CAUGHT_UP'), ('OSAKA_TO_SEOUL_LINEAGE_CHECKED', 'REVERSE_REPLICATION_CATCHUP_CHECKED')),
    ('FAILBACK_FENCING', dict(writer='OSAKA', reverse_sync='CAUGHT_UP'),
     dict(writer='NONE', osaka_admission='BLOCKED', osaka_worker='PAUSED', osaka_provider='BLOCKED', osaka_work='HELD'),
     ('OSAKA_ALL_WRITERS_AND_RESTART_FENCED', 'OSAKA_ACCEPTED_UNKNOWN_HELD')),
    ('FAILBACK_RECONCILIATION', dict(writer='NONE', osaka_work='HELD', osaka_worker='PAUSED', osaka_provider='BLOCKED', seoul_worker='PAUSED'),
     dict(osaka_work='SETTLED', seoul_work='SETTLED', reverse_sync='FINAL_VERIFIED'),
     ('OSAKA_WORK_AND_PROVIDER_SETTLED', 'FINAL_ACK_LINEAGE_AND_DELTA_CHECKED')),
    ('SEOUL_DB_ACTIVATION', dict(writer='NONE', reverse_sync='FINAL_VERIFIED', osaka_work='SETTLED', osaka_provider='BLOCKED'),
     dict(writer='SEOUL'), ('SEOUL_WRITABLE_AND_SINGLE_WRITER_CHECKED',)),
    ('SEOUL_APPLICATION_RECOVERY', dict(writer='SEOUL', osaka_provider='BLOCKED', seoul_admission='BLOCKED', seoul_worker='PAUSED'),
     dict(seoul_app='READY'), ('SEOUL_PINNED_APP_SETTINGS_READY', 'SEOUL_MUTATIONS_STILL_BLOCKED')),
    ('SEOUL_WORKER_ACTIVATION', dict(writer='SEOUL', seoul_app='READY', seoul_work='SETTLED', osaka_worker='PAUSED', osaka_provider='BLOCKED', seoul_admission='BLOCKED'),
     dict(seoul_worker='ACTIVE', seoul_provider='ENABLED'), ('SEOUL_CLAIM_DISPATCH_EPOCH_CHECKED', 'SEOUL_NEW_ADMISSION_STILL_BLOCKED')),
    ('SEOUL_FUNCTIONAL_VERIFICATION', dict(writer='SEOUL', seoul_worker='ACTIVE', seoul_admission='BLOCKED', osaka_provider='BLOCKED'),
     dict(seoul_service='VERIFIED'), ('SEOUL_CONTROLLED_WORK_COMPLETED', 'SEOUL_API_TERMINAL_LIVE_CONNECTOR_CHECKED')),
    ('FAILBACK_TRAFFIC_SWITCH', dict(writer='SEOUL', seoul_service='VERIFIED', osaka_admission='BLOCKED'),
     dict(traffic='SEOUL'), ('SEOUL_HEALTH_ROUTING_AND_CLIENT_RECONNECT_CHECKED',)),
    ('SEOUL_MUTATION_REOPEN', dict(writer='SEOUL', traffic='SEOUL', seoul_service='VERIFIED', seoul_worker='ACTIVE', osaka_provider='BLOCKED'),
     dict(seoul_admission='OPEN'), ('SEOUL_SINGLE_WRITER_RECHECKED', 'SEOUL_NEW_OPERATION_ADMISSION_ENABLED')),
    ('REPROTECTION', dict(writer='SEOUL', traffic='SEOUL', osaka_admission='BLOCKED', osaka_worker='PAUSED', osaka_provider='BLOCKED'),
     dict(osaka_replica='FOLLOWING_SEOUL', osaka_app='PREPARED'),
     ('OSAKA_REPLICA_LINEAGE_AND_LAG_CHECKED', 'STANDBY_APP_READY_WORKER_PAUSED')),
    ('FINAL_VERIFICATION', dict(writer='SEOUL', traffic='SEOUL', seoul_admission='OPEN', seoul_worker='ACTIVE', osaka_replica='FOLLOWING_SEOUL', osaka_admission='BLOCKED', osaka_worker='PAUSED', osaka_provider='BLOCKED'),
     dict(failback_complete=True), ('SEOUL_WORK_COMPLETION_CHECKED', 'OSAKA_REPROTECTION_CHECKED', 'FINAL_EVIDENCE_LINKED')),
)
STEPS = tuple(spec[0] for spec in SPECS)
BY_STEP = {name: (required, effects, conditions) for name, required, effects, conditions in SPECS}


def requirements_met(step, world):
    required = BY_STEP[step][0]
    return invariant(world) and all(type(world.get(k)) is type(v) and world.get(k) == v for k, v in required.items())


def invariant(world):
    """No modeled admission/dispatch/provider activity may target a non-writer."""
    if set(world) != set(INITIAL_WORLD) or world.get('writer') not in ('SEOUL', 'OSAKA', 'NONE'):
        return False
    for region in ('seoul', 'osaka'):
        if world[region+'_admission'] not in ('OPEN', 'BLOCKED') or world[region+'_worker'] not in ('ACTIVE', 'PAUSED') or world[region+'_provider'] not in ('ENABLED', 'BLOCKED'):
            return False
        if world['writer'] != region.upper() and any((world[region+'_admission']=='OPEN', world[region+'_worker']=='ACTIVE', world[region+'_provider']=='ENABLED')):
            return False
    return True


def after_verified(step, world):
    updated = deepcopy(world)
    updated.update(BY_STEP[step][1])
    return updated
