#!/usr/bin/env python3
"""Offline-only human-approval recovery rehearsal. No SDK, HTTP or live adapter.

SIM_* results are fixture observations, never DR GO. Existing preflight is not
consumed or changed; every report retains HOLD, four NOT_VERIFIED and no authority.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
STEPS = ('FENCING', 'DB_PROMOTION', 'APPLICATION_RECOVERY', 'FUNCTIONAL_VERIFICATION', 'TRAFFIC_SWITCH')
UNVERIFIED = ['REQUIRED_SETTINGS', 'RUNTIME_PROVENANCE', 'SERVICE_FUNCTIONS', 'SINGLE_WRITER']
TARGET = dict(account_id='000000000000', source_region='ap-northeast-2', recovery_region='ap-northeast-3',
              source_db='synthetic-seoul-db', recovery_db='synthetic-osaka-db', cluster='synthetic-osaka-cluster',
              dns_name='synthetic.invalid')
CONDITIONS = {
    'FENCING': ['API_WRITES_FROZEN', 'CLAIM_DISPATCH_FROZEN', 'WORKER_JOB_WRITES_FROZEN',
                'OLD_DB_SESSIONS_FENCED', 'OLD_WRITER_RESTART_BLOCKED', 'ACCEPTED_UNKNOWN_WORK_HELD'],
    'DB_PROMOTION': ['FENCING_RECHECKED', 'LINEAGE_AND_LOSS_POLICY_CHECKED', 'NEW_DB_WRITABLE', 'SINGLE_WRITER_CHECKED'],
    'APPLICATION_RECOVERY': ['PINNED_REVISION_LOADED', 'APP_READY', 'MUTATIONS_REMAIN_FROZEN'],
    'FUNCTIONAL_VERIFICATION': ['API_AUTH_HEALTH_CHECKED', 'CONNECTOR_RECONNECT_CHECKED', 'MUTATIONS_REMAIN_FROZEN'],
    'TRAFFIC_SWITCH': ['HEALTH_RECHECKED', 'ROUTING_CHECKED', 'RECONCILIATION_PENDING_MUTATIONS_FROZEN'],
}
MAX_EVENTS, MAX_DB = 128, 2_000_000
CONFIRMATION = 'SIMULATION_ONLY_NOT_DR_GO'


class Blocked(ValueError): pass


def require(ok, code):
    if not ok: raise Blocked(code)


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode()


def digest(raw): return hashlib.sha256(raw).hexdigest()


def decode(raw):
    def pairs(items):
        d = {}
        for k, v in items:
            require(k not in d, 'DUPLICATE_JSON_KEY'); d[k] = v
        return d
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=lambda _: require(False, 'NONFINITE_JSON'))


def utc(value):
    require(isinstance(value, str) and value.endswith(('Z', '+00:00')), 'UTC_REQUIRED')
    t = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(t.tzinfo is not None and t.utcoffset() == timedelta(0), 'UTC_REQUIRED')
    return t


def stamp(t): return t.isoformat().replace('+00:00', 'Z')
def now(): return stamp(datetime.now(timezone.utc))
def identifier(v): return isinstance(v, str) and re.fullmatch(r'sim-[a-z0-9][a-z0-9_-]{0,58}', v) is not None


def validate_plan(raw, expected_sha):
    require(type(raw) is bytes and 0 < len(raw) <= 16384 and digest(raw) == expected_sha, 'PLAN_HASH_OR_SIZE')
    p = decode(raw)
    require(isinstance(p, dict) and set(p) == {'schema', 'mode', 'simulation_id', 'trial_id', 'source_commit', 'target',
        'approval_ttl_seconds', 'run_ttl_seconds', 'fixtures', 'remaining_not_verified', 'execution_gate',
        'recovery_authorized', 'execute_aws', 'execute_slack'}, 'PLAN_SCHEMA')
    require(p['schema'] == 'labbit.dr.recovery-simulation-plan.v1' and p['mode'] == 'SIMULATION_ONLY'
            and identifier(p['simulation_id']) and identifier(p['trial_id']), 'SIMULATION_ONLY_REQUIRED')
    require(p['target'] == TARGET and isinstance(p['source_commit'], str) and re.fullmatch(r'[a-f0-9]{40}', p['source_commit']), 'SYNTHETIC_TARGET_REQUIRED')
    require(p['remaining_not_verified'] == UNVERIFIED and p['execution_gate'] == 'HOLD'
            and all(p[k] is False for k in ('recovery_authorized', 'execute_aws', 'execute_slack')), 'REAL_GATE_MUST_REMAIN_HOLD')
    require(type(p['approval_ttl_seconds']) is int and 1 <= p['approval_ttl_seconds'] <= 300
            and type(p['run_ttl_seconds']) is int and p['approval_ttl_seconds'] <= p['run_ttl_seconds'] <= 3600, 'SIMULATION_TTL')
    require(isinstance(p['fixtures'], dict) and set(p['fixtures']) == set(STEPS)
            and all(v in ('VERIFIED', 'FAIL', 'NOT_VERIFIED', 'UNKNOWN', 'COMMAND_ONLY') for v in p['fixtures'].values()), 'FIXTURE_ALLOWLIST')
    return p


def _challenge(s, at, nonce):
    require(isinstance(nonce, str) and re.fullmatch(r'[a-f0-9]{32}', nonce), 'CHALLENGE_NONCE')
    d = dict(simulation_id=s['plan']['simulation_id'], plan_sha256=s['plan_sha256'], target_sha256=s['target_sha256'],
             generation=s['generation'], step=STEPS[s['step_index']], nonce=nonce, issued_at_utc=at,
             expires_at_utc=stamp(min(utc(at)+timedelta(seconds=s['plan']['approval_ttl_seconds']), utc(s['expires_at_utc']))))
    return dict(d, sha256=digest(encode(d)))


def _simulate(s, at):
    """Fixed synthetic observations. Never accepts an SDK/client/callable/command."""
    step = STEPS[s['step_index']]; outcome = s['plan']['fixtures'][step]
    if outcome == 'UNKNOWN': raise Blocked('SIMULATED_RESPONSE_LOSS')
    status = 'SIM_VERIFIED' if outcome == 'VERIFIED' else 'SIM_FAILED' if outcome == 'FAIL' else 'SIM_NOT_VERIFIED'
    return dict(step=step, plan_sha256=s['plan_sha256'], target_sha256=s['target_sha256'], observed_at_utc=at,
                command_status='SIM_COMMAND_FAILED' if outcome == 'FAIL' else 'SIM_COMMAND_SUCCEEDED',
                verification_status=status, conditions={k:status for k in CONDITIONS[step]})


def _validate_observation(s, observed, at):
    step = STEPS[s['step_index']]
    require(isinstance(observed, dict) and set(observed) == {'step','plan_sha256','target_sha256','observed_at_utc','command_status','verification_status','conditions'}, 'SIM_OBSERVATION_SCHEMA')
    require(observed['step'] == step and observed['plan_sha256'] == s['plan_sha256']
            and observed['target_sha256'] == s['target_sha256'] and observed['observed_at_utc'] == at, 'SIM_OBSERVATION_BINDING')
    require(observed['command_status'] in ('SIM_COMMAND_SUCCEEDED','SIM_COMMAND_FAILED')
            and observed['verification_status'] in ('SIM_VERIFIED','SIM_FAILED','SIM_NOT_VERIFIED')
            and isinstance(observed['conditions'], dict) and set(observed['conditions']) == set(CONDITIONS[step])
            and all(v == observed['verification_status'] for v in observed['conditions'].values()), 'SIM_OBSERVATION_CONDITIONS')


def _apply(s, kind, value, at):
    """Replay every transition, including completed records; hash alone is not truth."""
    if kind == 'START':
        require(s is None and set(value) == {'plan','plan_sha256','nonce'}, 'JOURNAL_START')
        raw = encode(value['plan']); p = validate_plan(raw, value['plan_sha256'])
        s = dict(plan=p, plan_sha256=value['plan_sha256'], target_sha256=digest(encode(p['target'])), step_index=0,
                 phase='AWAITING_APPROVAL', generation=1, started_at_utc=at, expires_at_utc=stamp(utc(at)+timedelta(seconds=p['run_ttl_seconds'])),
                 challenge=None, approval=None, observations=[], reason_code='SIM_APPROVAL_REQUIRED')
        s['challenge'] = _challenge(s, at, value['nonce'])
        return s
    require(s is not None, 'JOURNAL_MISSING_START'); s = deepcopy(s)
    if kind == 'APPROVAL':
        require(s['phase'] == 'AWAITING_APPROVAL' and set(value) == {'challenge_sha256','decision','actor','confirmation'}, 'APPROVAL_STATE')
        require(value['challenge_sha256'] == s['challenge']['sha256'] and utc(at) < utc(s['challenge']['expires_at_utc'])
                and value['actor'] in ('SIM_OPERATOR_A','SIM_OPERATOR_B') and value['confirmation'] == CONFIRMATION
                and value['decision'] in ('APPROVE','REJECT'), 'APPROVAL_BINDING_OR_EXPIRY')
        s['phase'] = 'APPROVED' if value['decision'] == 'APPROVE' else 'REJECTED'
        s['approval'] = dict(value, observed_at_utc=at); s['reason_code'] = 'SIM_APPROVED' if s['phase']=='APPROVED' else 'SIM_REJECTED'
    elif kind == 'INTENT':
        require(s['phase'] == 'APPROVED' and set(value) == {'step','challenge_sha256'} and value['step'] == STEPS[s['step_index']]
                and value['challenge_sha256'] == s['challenge']['sha256'] and utc(at) < utc(s['challenge']['expires_at_utc']), 'INTENT_REQUIRES_FRESH_APPROVAL')
        s['phase'], s['reason_code'] = 'INFLIGHT', 'SIM_UNKNOWN_OUTCOME_REQUIRES_REVIEW'
    elif kind == 'RESULT':
        require(s['phase'] == 'INFLIGHT' and set(value) == {'observation','next_nonce'}, 'RESULT_STATE')
        observed = value['observation']; _validate_observation(s, observed, at); s['observations'].append(observed)
        verified = observed['command_status'] == 'SIM_COMMAND_SUCCEEDED' and observed['verification_status'] == 'SIM_VERIFIED'
        if not verified:
            require(value['next_nonce'] is None, 'RESULT_NONCE'); s['phase'], s['reason_code'] = 'HOLD', 'SIM_STEP_FAILED_OR_UNVERIFIED'
        else:
            s['step_index'] += 1; s['approval'] = None
            if s['step_index'] == len(STEPS):
                require(value['next_nonce'] is None, 'RESULT_NONCE'); s['phase'], s['reason_code'], s['challenge'] = 'SIMULATION_COMPLETE', 'SIM_LIMITED_SEQUENCE_COMPLETE', None
            else:
                s['generation'] += 1; s['phase'], s['reason_code'] = 'AWAITING_APPROVAL', 'SIM_NEXT_STEP_APPROVAL_REQUIRED'
                s['challenge'] = _challenge(s, at, value['next_nonce'])
    elif kind == 'STOP':
        require(s['phase'] in ('AWAITING_APPROVAL','APPROVED') and value == {}, 'STOP_STATE')
        s['phase'], s['reason_code'], s['approval'], s['challenge'] = 'STOPPED', 'SIM_OPERATOR_STOPPED', None, None
    elif kind == 'EXPIRE':
        require(s['phase'] in ('AWAITING_APPROVAL','APPROVED') and value == {} and utc(at) >= utc(s['challenge']['expires_at_utc']), 'EXPIRE_STATE')
        s['phase'], s['reason_code'], s['approval'], s['challenge'] = 'EXPIRED', 'SIM_APPROVAL_EXPIRED', None, None
    elif kind == 'RESUME':
        expired = s['phase'] in ('AWAITING_APPROVAL','APPROVED') and utc(at) >= utc(s['challenge']['expires_at_utc'])
        require((s['phase'] in ('STOPPED','EXPIRED') or expired) and set(value) == {'nonce'}
                and utc(at) < utc(s['expires_at_utc']), 'RESUME_STATE')
        s['generation'] += 1; s['phase'], s['reason_code'] = 'AWAITING_APPROVAL', 'SIM_RESUME_NEEDS_NEW_APPROVAL'
        s['challenge'], s['approval'] = _challenge(s, at, value['nonce']), None
    elif kind == 'CANCEL':
        require(s['phase'] not in ('REJECTED','CANCELLED','SIMULATION_COMPLETE') and value == {}, 'CANCEL_STATE')
        s['phase'], s['reason_code'], s['approval'], s['challenge'] = 'CANCELLED', 'SIM_OPERATOR_CANCELLED', None, None
    else: raise Blocked('JOURNAL_UNKNOWN_EVENT')
    return s


def _report(s, revision, head, at, replay=False):
    phase, reason = s['phase'], s['reason_code']
    if phase == 'INFLIGHT': phase, reason = 'HOLD', 'SIM_UNKNOWN_OUTCOME_REQUIRES_REVIEW'
    elif phase in ('AWAITING_APPROVAL','APPROVED') and utc(at) >= utc(s['challenge']['expires_at_utc']): phase, reason = 'EXPIRED', 'SIM_APPROVAL_EXPIRED'
    if phase not in ('HOLD','CANCELLED','REJECTED','SIMULATION_COMPLETE') and utc(at) >= utc(s['expires_at_utc']): phase, reason = 'HOLD', 'SIM_RUN_EXPIRED'
    return dict(schema='labbit.dr.recovery-simulation-report.v1', mode='SIMULATION_ONLY', simulation_id=s['plan']['simulation_id'],
                trial_id=s['plan']['trial_id'], plan_sha256=s['plan_sha256'], target_sha256=s['target_sha256'], revision=revision,
                journal_head_sha256=head, simulation_state=phase, simulation_reason_code=reason, local_replay_only=replay,
                current_step=STEPS[s['step_index']] if s['step_index'] < len(STEPS) else None, generation=s['generation'],
                challenge=deepcopy(s['challenge']), observations=deepcopy(s['observations']),
                execution_gate='HOLD', recovery_authorized=False, cloud_verified=False, remaining_not_verified=list(UNVERIFIED),
                real_operations=0, slack_sends=0, deferred=['CONNECTOR_PROVIDER_RECONCILIATION','MUTATION_REOPEN','FAILBACK_REPROTECTION','OFFICIAL_RTO_RPO'])


class Simulation:
    """One synthetic RUN per SQLite file. No hostile-host or global DR lock claim."""
    def __init__(self, path, *, fault=lambda *_:None):
        self.path, self.fault, self.db = Path(path), fault, None
        require(self.path.is_file() and not self.path.is_symlink() and self.path.stat().st_size <= MAX_DB, 'JOURNAL_PATH_OR_SIZE')
        self.db = sqlite3.connect(self.path, timeout=0, isolation_level=None)
        try:
            self.db.execute('PRAGMA synchronous=FULL'); self.db.execute('PRAGMA journal_mode=DELETE')
            self.db.execute('PRAGMA temp_store=MEMORY'); self.db.execute('PRAGMA trusted_schema=OFF')
        except BaseException:
            self.close(); raise
    def close(self):
        if self.db: self.db.close(); self.db = None
    def __enter__(self): return self
    def __exit__(self, *_): self.close()

    @classmethod
    def create(cls, path, plan_raw, expected_sha, *, at=None):
        p = validate_plan(plan_raw, expected_sha)
        # Pin canonical bytes explicitly; external original bytes are not silently rehashed.
        require(plan_raw == encode(p), 'CANONICAL_PLAN_BYTES_REQUIRED'); at = at or now(); utc(at)
        path = Path(path); fd = os.open(path, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600); os.close(fd)
        with cls(path) as obj:
            obj.db.execute('CREATE TABLE events (seq INTEGER PRIMARY KEY, kind TEXT NOT NULL, at_utc TEXT NOT NULL, value BLOB NOT NULL, command BLOB, previous TEXT NOT NULL, sha256 TEXT NOT NULL)')
            obj.db.execute('BEGIN IMMEDIATE')
            try:
                s = obj._load(at)
                obj._append('START',dict(plan=p,plan_sha256=expected_sha,nonce=secrets.token_hex(16)),None,at,s)
                obj.db.commit()
            except BaseException: obj.db.rollback(); raise
        return path

    def _load(self, at):
        rows = self.db.execute('SELECT seq,kind,at_utc,value,command,previous,sha256 FROM events ORDER BY seq').fetchmany(MAX_EVENTS+1)
        require(len(rows) <= MAX_EVENTS and self.path.stat().st_size <= MAX_DB, 'JOURNAL_LIMIT')
        s, head, prior, commands = None, '0'*64, None, {}
        for index,(seq,kind,t,raw,command,previous,declared) in enumerate(rows,1):
            require(seq == index and previous == head and (prior is None or utc(t) >= utc(prior)) and utc(t) <= utc(at), 'JOURNAL_ORDER')
            value = decode(raw); cmd = decode(command) if command is not None else None
            require(raw == encode(value) and (cmd is None or command == encode(cmd)), 'JOURNAL_CANONICAL')
            payload = dict(seq=seq,kind=kind,at_utc=t,value=value,command=cmd,previous=previous)
            require(digest(encode(payload)) == declared, 'JOURNAL_HASH')
            if cmd is not None:
                require(set(cmd) == {'id','fingerprint'} and identifier(cmd['id']) and re.fullmatch(r'[a-f0-9]{64}',cmd['fingerprint'])
                        and cmd['id'] not in commands, 'JOURNAL_COMMAND')
                commands[cmd['id']] = cmd['fingerprint']
            s = _apply(s,kind,value,t); head, prior = declared,t
        return dict(state=s,revision=len(rows),head=head,commands=commands,at=at)

    def _append(self, kind, value, command, at, loaded):
        require(loaded['revision'] < MAX_EVENTS, 'JOURNAL_LIMIT')
        _apply(loaded['state'],kind,value,at)  # Validate before writing.
        payload = dict(seq=loaded['revision']+1,kind=kind,at_utc=at,value=value,command=command,previous=loaded['head'])
        h = digest(encode(payload)); self.fault('before_insert',kind)
        self.db.execute('INSERT INTO events VALUES (?,?,?,?,?,?,?)',(payload['seq'],kind,at,encode(value),encode(command) if command else None,loaded['head'],h))
        self.fault('before_commit',kind)

    def show(self, *, at=None):
        at = at or now(); loaded = self._load(at); require(loaded['state'] is not None, 'EMPTY_JOURNAL')
        return _report(loaded['state'],loaded['revision'],loaded['head'],at)

    def command(self, action, command_id, expected_revision, *, at=None, challenge_sha256=None,
                decision=None, actor=None, confirmation=None):
        at = at or now(); utc(at)
        require(action in ('approve','advance','stop','resume','cancel') and identifier(command_id)
                and type(expected_revision) is int and expected_revision > 0, 'COMMAND_SCHEMA')
        args = dict(challenge_sha256=challenge_sha256,decision=decision,actor=actor,confirmation=confirmation)
        if action != 'approve': require(all(v is None for v in args.values()), 'UNEXPECTED_APPROVAL_FIELDS')
        fingerprint = digest(encode(dict(action=action,expected_revision=expected_revision,**args)))
        self.db.execute('BEGIN IMMEDIATE')
        try:
            loaded = self._load(at); s = loaded['state']; require(s is not None, 'EMPTY_JOURNAL')
            old = loaded['commands'].get(command_id)
            if old is not None:
                require(old == fingerprint, 'COMMAND_ID_REUSE_CONFLICT'); self.db.rollback()
                return _report(s,loaded['revision'],loaded['head'],at,replay=True)
            require(loaded['revision'] == expected_revision, 'REVISION_CONFLICT')
            require(action == 'cancel' or utc(at) < utc(s['expires_at_utc']), 'SIM_RUN_EXPIRED')
            cmd = dict(id=command_id,fingerprint=fingerprint)
            if action in ('approve','advance') and s['phase'] in ('AWAITING_APPROVAL','APPROVED') and utc(at) >= utc(s['challenge']['expires_at_utc']):
                kind,value = 'EXPIRE',{}
            elif action == 'approve': kind,value = 'APPROVAL',args
            elif action == 'advance': kind,value = 'INTENT',dict(step=STEPS[s['step_index']] if s['step_index']<len(STEPS) else None,challenge_sha256=s['challenge']['sha256'] if s['challenge'] else None)
            elif action == 'resume': kind,value = 'RESUME',dict(nonce=secrets.token_hex(16))
            else: kind,value = action.upper(),{}
            self._append(kind,value,cmd,at,loaded); self.db.commit(); self.fault('after_commit',kind)
        except BaseException: self.db.rollback(); raise
        if kind == 'INTENT':
            # New transaction: a concurrent stop/cancel cannot be silently overwritten.
            self.db.execute('BEGIN IMMEDIATE')
            try:
                current = self._load(at); require(current['revision'] == expected_revision+1 and current['state']['phase']=='INFLIGHT', 'INTENT_OWNERSHIP_LOST')
                self.fault('before_simulated_action',kind)
                try: observed = _simulate(current['state'],at)
                except Exception:
                    self.db.rollback(); return self.show(at=at)
                self.fault('after_simulated_action',kind)
                _validate_observation(current['state'],observed,at)
                next_nonce = secrets.token_hex(16) if observed['verification_status']=='SIM_VERIFIED' and observed['command_status']=='SIM_COMMAND_SUCCEEDED' and current['state']['step_index']+1<len(STEPS) else None
                self._append('RESULT',dict(observation=observed,next_nonce=next_nonce),None,at,current)
                self.db.commit(); self.fault('after_commit','RESULT')
            except BaseException: self.db.rollback(); raise
        return self.show(at=at)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); sub = parser.add_subparsers(dest='action',required=True)
    create = sub.add_parser('create'); create.add_argument('--plan',required=True); create.add_argument('--plan-sha256',required=True)
    for name in ('show','approve','advance','stop','resume','cancel'):
        p = sub.add_parser(name); p.add_argument('--simulation-id',required=True)
        if name != 'show':
            p.add_argument('--command-id',required=True); p.add_argument('--expected-revision',type=int,required=True)
        if name == 'approve':
            p.add_argument('--challenge-sha256',required=True); p.add_argument('--decision',choices=['APPROVE','REJECT'],required=True)
            p.add_argument('--actor',choices=['SIM_OPERATOR_A','SIM_OPERATOR_B'],required=True); p.add_argument('--confirmation',required=True)
    a = parser.parse_args(argv)
    try:
        if a.action == 'create':
            raw = Path(a.plan).read_bytes(); plan = validate_plan(raw,a.plan_sha256); sim_id = plan['simulation_id']
        else: sim_id = a.simulation_id
        require(identifier(sim_id),'SIMULATION_ID')
        root = ROOT/'.local/dr-recovery-simulation'; root.mkdir(parents=True,exist_ok=True)
        path = root/(sim_id+'.sqlite')
        if a.action == 'create': Simulation.create(path,raw,a.plan_sha256)
        with Simulation(path) as sim:
            report = sim.show() if a.action in ('show','create') else sim.command(a.action,a.command_id,a.expected_revision,
                **({k:getattr(a,k) for k in ('challenge_sha256','decision','actor','confirmation')} if a.action=='approve' else {}))
        print(json.dumps(report,sort_keys=True)); return 0
    except Exception as error:
        code = str(error) if isinstance(error,Blocked) and re.fullmatch(r'[A-Z][A-Z0-9_]{0,79}',str(error)) else 'SIMULATION_INPUT_OR_STORAGE_ERROR'
        print(json.dumps(dict(mode='SIMULATION_ONLY',execution_gate='HOLD',recovery_authorized=False,remaining_not_verified=UNVERIFIED,reason_code=code))); return 2


if __name__ == '__main__': sys.exit(main())
