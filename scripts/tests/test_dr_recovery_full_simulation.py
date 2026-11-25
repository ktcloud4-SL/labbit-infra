"""Full failover/failback proposal, SQLite restart and failure matrix; offline."""
from copy import deepcopy
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
import dr_recovery_simulator as sim
import dr_recovery_model as model
from test_dr_recovery_simulator import plan as legacy_plan

TIME = '2026-11-13T04:00:00Z'
LATER = '2026-11-13T04:02:00Z'


def full_plan():
    return legacy_plan(schema=model.SCHEMA, fixtures={k:'VERIFIED' for k in model.STEPS},
                       recheck_fixtures={k:'VERIFIED' for k in model.STEPS})


class FullRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.number = 0; self.clock = TIME; self.counter = 0

    def create(self, p=None):
        self.number += 1; self.path = Path(self.tmp.name)/f'run-{self.number}.sqlite'
        raw = sim.encode(p or full_plan()); sim.Simulation.create(self.path, raw, sim.digest(raw), at=TIME)

    def show(self):
        with sim.Simulation(self.path) as obj: return obj.show(at=self.clock)

    def command(self, action, **kwargs):
        self.counter += 1
        with sim.Simulation(self.path) as obj:
            return obj.command(action, f'sim-full-{self.counter}', obj.show(at=self.clock)['revision'], at=self.clock, **kwargs)

    def approve(self, decision='APPROVE', challenge=None):
        return self.command('approve', challenge_sha256=challenge or self.show()['challenge']['sha256'],
                            decision=decision, actor='SIM_OPERATOR_B', confirmation=sim.CONFIRMATION)

    def advance_to(self, step):
        while self.show()['current_step'] != step:
            self.assertEqual(self.show()['simulation_state'], 'AWAITING_APPROVAL')
            self.approve(); self.command('advance')

    def assert_boundaries(self, report):
        self.assertEqual(report['execution_gate'], 'HOLD'); self.assertFalse(report['recovery_authorized'])
        self.assertFalse(report['cloud_verified']); self.assertEqual(report['remaining_not_verified'], sim.UNVERIFIED)
        self.assertEqual((report['real_operations'], report['slack_sends']), (0, 0))
        self.assertTrue(model.invariant(report['simulated_world']))

    def test_full_roundtrip_requires_22_distinct_approvals_and_fresh_checks(self):
        self.create(); challenges = []
        with patch('socket.socket', side_effect=AssertionError('NO_NETWORK')), patch('subprocess.Popen', side_effect=AssertionError('NO_PROCESS')):
            for index, step in enumerate(model.STEPS):
                before = self.show(); self.assertEqual(before['current_step'], step)
                challenges.append(before['challenge']['sha256'])
                with self.assertRaises(sim.Blocked): self.command('advance')
                self.approve(); result = self.command('advance'); self.assert_boundaries(result)
                self.assertEqual(result['observations'][-1]['step'], step)
                self.assertEqual(result['pre_action_rechecks'][-1]['generation'], before['generation'])
                self.assertEqual(result['pre_action_rechecks'][-1]['world_sha256'], sim.digest(sim.encode(before['simulated_world'])))
                self.assertEqual(len(result['observations']), index+1)
        self.assertEqual(len(set(challenges)), 22)
        self.assertEqual(result['simulation_state'], 'SIMULATION_COMPLETE')
        world = result['simulated_world']
        self.assertTrue(world['failover_complete']); self.assertTrue(world['failback_complete'])
        self.assertEqual((world['writer'], world['traffic'], world['osaka_replica']), ('SEOUL','SEOUL','FOLLOWING_SEOUL'))
        for action in ('advance','stop','resume','cancel'):
            with self.assertRaises(sim.Blocked): self.command(action)

    def test_every_stage_failure_unknown_timeout_and_command_only_stop_following_work(self):
        for step in model.STEPS:
            for outcome in ('FAIL','NOT_VERIFIED','COMMAND_ONLY','UNKNOWN','TIMEOUT'):
                with self.subTest(step=step, outcome=outcome):
                    p = full_plan(); p['fixtures'][step] = outcome
                    self.create(p); self.advance_to(step); before = self.show(); self.approve()
                    result = self.command('advance'); self.assert_boundaries(result)
                    self.assertEqual(result['simulation_state'], 'HOLD'); self.assertEqual(result['current_step'], step)
                    self.assertEqual(result['simulated_world'], before['simulated_world'])
                    self.assertEqual(len(result['observations']), len(before['observations'])+(outcome not in ('UNKNOWN','TIMEOUT')))
                    with patch.object(sim,'_simulate',side_effect=AssertionError('NO_RETRY')):
                        for action in ('advance','resume'):
                            with self.assertRaises(sim.Blocked): self.command(action)
                    # Cancellation is bookkeeping only, never rollback/promotion compensation.
                    cancelled = self.command('cancel'); self.assertEqual(cancelled['simulated_world'], before['simulated_world'])
                    self.assertEqual(cancelled['manual_reconciliation_required'], outcome in ('UNKNOWN','TIMEOUT'))
                    if outcome in ('UNKNOWN','TIMEOUT'):
                        self.assertEqual(cancelled['simulated_world_certainty'], 'UNKNOWN_AFTER_INTENT')
                        self.assertEqual(cancelled['unresolved_intent'], step)
                    self.assert_boundaries(cancelled)

    def test_every_stage_precheck_failure_has_no_intent_or_simulated_action(self):
        for step in model.STEPS:
            for outcome in ('FAIL','NOT_VERIFIED','UNKNOWN','TIMEOUT'):
                with self.subTest(step=step, outcome=outcome):
                    p = full_plan(); p['recheck_fixtures'][step] = outcome
                    self.create(p); self.advance_to(step); before = self.show(); self.approve()
                    with patch.object(sim, '_simulate', side_effect=AssertionError('NO_ACTION')):
                        result = self.command('advance')
                    self.assertEqual(result['simulation_state'], 'HOLD')
                    self.assertEqual(result['observations'], before['observations'])
                    self.assertEqual(result['simulated_world'], before['simulated_world'])
                    with closing(sqlite3.connect(self.path)) as db:
                        last = db.execute('SELECT kind FROM events ORDER BY seq DESC LIMIT 1').fetchone()[0]
                    self.assertEqual(last, 'RECHECK'); self.assert_boundaries(result)

    def test_resume_and_expiry_require_new_approval_and_current_generation_check(self):
        self.create(); self.advance_to('FAILBACK_PRECHECK'); old = self.show()['challenge']['sha256']
        self.approve(); self.command('stop'); self.command('resume')
        with self.assertRaises(sim.Blocked): self.approve(challenge=old)
        self.approve(); self.clock = LATER
        self.assertEqual(self.command('advance')['simulation_state'], 'EXPIRED')
        resumed = self.command('resume'); self.approve(); result = self.command('advance')
        self.assertEqual(result['pre_action_rechecks'][-1]['generation'], resumed['generation'])
        self.assertEqual(result['pre_action_rechecks'][-1]['observed_at_utc'], LATER)

    def test_resume_cannot_reuse_earlier_stage_pass_when_current_recheck_fails(self):
        p = full_plan(); p['recheck_fixtures']['FAILBACK_PRECHECK'] = 'FAIL'
        self.create(p); self.advance_to('FAILBACK_PRECHECK'); self.command('stop'); self.command('resume'); self.approve()
        with patch.object(sim, '_simulate', side_effect=AssertionError('NO_ACTION')): result = self.command('advance')
        self.assertEqual(result['simulation_state'], 'HOLD'); self.assertFalse(result['simulated_world']['failback_complete'])

    def test_model_rejects_stale_writer_or_unsettled_work_even_with_verified_fixture(self):
        cases = [('DB_PROMOTION', 'writer', 'SEOUL'), ('WORKER_ACTIVATION', 'osaka_work', 'UNRECONCILED'),
                 ('MUTATION_REOPEN', 'seoul_provider', 'ENABLED'), ('SEOUL_DB_ACTIVATION', 'reverse_sync', 'CAUGHT_UP'),
                 ('SEOUL_MUTATION_REOPEN', 'osaka_worker', 'ACTIVE'), ('FINAL_VERIFICATION', 'osaka_replica', 'PROMOTED')]
        for step, key, bad in cases:
            self.create(); self.advance_to(step)
            with sim.Simulation(self.path) as obj: state = obj._load(TIME)['state']
            state['world'][key] = bad
            self.assertEqual(sim._recheck(state, TIME)['verification_status'], 'SIM_FAILED')

    def test_failback_is_separate_approval_and_rejection_keeps_osaka_running(self):
        self.create(); self.advance_to('FAILBACK_PRECHECK'); before = self.show()
        result = self.approve('REJECT'); self.assertEqual(result['simulation_state'], 'REJECTED')
        self.assertEqual(result['simulated_world'], before['simulated_world'])
        self.assertEqual(result['simulated_world']['writer'], 'OSAKA'); self.assert_boundaries(result)

    def test_partial_failback_failure_does_not_automatically_unfence_or_switch_writer(self):
        p = full_plan(); p['fixtures']['SEOUL_DB_ACTIVATION'] = 'FAIL'
        self.create(p); self.advance_to('SEOUL_DB_ACTIVATION'); self.approve(); result = self.command('advance')
        self.assertEqual(result['simulated_world']['writer'], 'NONE')
        self.assertEqual(result['simulated_world']['traffic'], 'OSAKA')
        self.assertEqual(result['simulation_state'], 'HOLD'); self.assertFalse(result['simulated_world']['failback_complete'])

    def test_recheck_storage_failure_rolls_back_before_intent_and_never_runs_action(self):
        self.create(); self.approve(); revision = self.show()['revision']
        def fault(point, kind):
            if point == 'before_insert' and kind == 'INTENT': raise OSError('SYNTHETIC_DISK_FULL')
        with sim.Simulation(self.path, fault=fault) as obj, patch.object(sim, '_simulate', side_effect=AssertionError('NO_ACTION')):
            with self.assertRaises(OSError): obj.command('advance','sim-failed-intent',revision,at=TIME)
        self.assertEqual(self.show()['revision'], revision); self.assertEqual(self.show()['pre_action_rechecks'], [])

    def test_crash_during_failback_and_result_commit_loss_are_unknown_without_retry(self):
        for point in ('before_simulated_action','after_simulated_action','before_commit'):
            self.create(); self.advance_to('SEOUL_DB_ACTIVATION'); self.approve(); revision = self.show()['revision']
            code = """import os,sys
sys.path.insert(0,'scripts')
import dr_recovery_simulator as s
def fault(point,kind):
 if point==sys.argv[3] and (point!='before_commit' or kind=='RESULT'): os._exit(77)
with s.Simulation(sys.argv[1],fault=fault) as x:x.command('advance','sim-child',int(sys.argv[2]),at='2026-11-13T04:00:00Z')
"""
            child = subprocess.run([sys.executable,'-S','-c',code,str(self.path),str(revision),point],cwd=ROOT,capture_output=True)
            self.assertEqual(child.returncode,77,child.stderr.decode(errors='replace'))
            result = self.show(); self.assertEqual(result['simulation_state'], 'HOLD')
            self.assertEqual(result['simulated_world_certainty'], 'UNKNOWN_AFTER_INTENT')
            with self.assertRaises(sim.Blocked): self.command('resume')

    def test_same_command_replay_does_not_recheck_or_execute_again(self):
        self.create(); self.advance_to('WORKER_ACTIVATION'); self.approve(); revision = self.show()['revision']
        with sim.Simulation(self.path) as obj, patch.object(sim, '_simulate', wraps=sim._simulate) as action:
            first = obj.command('advance','sim-once',revision,at=TIME)
            repeated = obj.command('advance','sim-once',revision,at=TIME)
        self.assertEqual(action.call_count,1); self.assertEqual(first['revision'],repeated['revision'])
        self.assertTrue(repeated['local_replay_only'])

    def test_show_and_completed_journal_replay_never_call_simulated_action(self):
        self.create(); self.advance_to('FINAL_VERIFICATION'); self.approve(); self.command('advance')
        with patch.object(sim, '_simulate', side_effect=AssertionError('NO_ACTION_DURING_REPLAY')):
            self.assertEqual(self.show()['simulation_state'], 'SIMULATION_COMPLETE')

    def test_cancel_wins_between_intent_and_action_without_clearing_uncertainty(self):
        self.create(); self.advance_to('SEOUL_DB_ACTIVATION'); self.approve(); revision = self.show()['revision']
        def fault(point, kind):
            if point == 'after_commit' and kind == 'INTENT': self.command('cancel')
        with sim.Simulation(self.path, fault=fault) as obj, patch.object(sim, '_simulate', side_effect=AssertionError('NO_ACTION')):
            with self.assertRaisesRegex(sim.Blocked, 'INTENT_OWNERSHIP_LOST'):
                obj.command('advance','sim-raced',revision,at=TIME)
        result = self.show(); self.assertEqual(result['simulation_state'], 'CANCELLED')
        self.assertEqual(result['unresolved_intent'], 'SEOUL_DB_ACTIVATION')
        self.assertTrue(result['manual_reconciliation_required']); self.assert_boundaries(result)

    def reseal(self, mutate):
        """Change then rehash all records: test semantics independently of SHA."""
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute('SELECT * FROM events ORDER BY seq').fetchall()
            db.execute('DELETE FROM events'); previous = '0'*64; sequence = 0
            for _, kind, at, raw, cmd, _, _ in rows:
                value = sim.decode(raw)
                if not mutate(kind, value): continue
                sequence += 1
                payload = dict(seq=sequence,kind=kind,at_utc=at,value=value,command=sim.decode(cmd) if cmd else None,previous=previous)
                sha = sim.digest(sim.encode(payload))
                db.execute('INSERT INTO events VALUES (?,?,?,?,?,?,?)',(sequence,kind,at,sim.encode(value),cmd,previous,sha)); previous = sha
            db.commit()

    def test_resealed_recheck_cannot_change_target_or_skip_pre_action_verification(self):
        for corrupt in ('wrong-target','removed-check'):
            self.create(); self.approve(); self.command('advance')
            def mutate(kind, value):
                if kind == 'RECHECK':
                    if corrupt == 'removed-check': return False
                    value['target_sha256'] = 'f'*64
                return True
            self.reseal(mutate)
            with self.assertRaises(sim.Blocked): self.show()

    def test_resealed_result_cannot_reuse_wrong_approval_generation(self):
        self.create(); self.approve(); self.command('advance')
        def mutate(kind, value):
            if kind == 'RESULT': value['observation']['generation'] = 99
            return True
        self.reseal(mutate)
        with self.assertRaisesRegex(sim.Blocked, 'SIM_OBSERVATION_FIXTURE_OR_GENERATION'): self.show()

    def test_pre_action_recheck_failure_duplicate_is_read_only_and_preserves_reason(self):
        p = full_plan(); p['recheck_fixtures']['PRECHECK'] = 'TIMEOUT'
        self.create(p); self.approve(); revision = self.show()['revision']
        with sim.Simulation(self.path) as obj, patch.object(sim, '_simulate', side_effect=AssertionError('NO_ACTION')):
            first = obj.command('advance','sim-once-check',revision,at=TIME)
            repeated = obj.command('advance','sim-once-check',revision,at=TIME)
        self.assertEqual(first['revision'], repeated['revision']); self.assertTrue(repeated['local_replay_only'])
        self.assertEqual(len(repeated['pre_action_rechecks']),1)
        self.assertEqual(repeated['simulation_reason_code'], 'SIM_MODEL_RECHECK_FAILED_OR_UNVERIFIED')

    def test_v2_plan_requires_fixed_graph_and_explicit_offline_fixtures(self):
        changes = [dict(recheck_fixtures={}), dict(fixtures={}), dict(steps=['DB_PROMOTION']),
                   dict(recovery_authorized=True), dict(execute_aws=True), dict(execute_slack=True)]
        for change in changes:
            p = full_plan(); p.update(change); raw = sim.encode(p)
            with self.assertRaises(sim.Blocked): sim.validate_plan(raw, sim.digest(raw))

    def test_rehearsal_has_expected_final_states_and_no_live_authority(self):
        from dr_recovery_rehearsal import rehearse_full
        with patch('socket.socket', side_effect=AssertionError('NO_NETWORK')): result = rehearse_full()
        self.assertEqual(len(result['cases']),9)
        for case in result['cases'].values():
            self.assertEqual(case['final_report']['simulation_state'], case['expected_final_state'])
            self.assert_boundaries(case['final_report'])


if __name__ == '__main__': unittest.main()
