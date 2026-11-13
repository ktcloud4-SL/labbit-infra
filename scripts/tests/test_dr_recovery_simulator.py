"""Synthetic-only state-machine/SQLite/CLI tests. No cloud credentials or SDK."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import dr_recovery_simulator as sim

TIME='2026-11-13T04:00:00Z'


def plan(**changes):
    p=dict(schema='labbit.dr.recovery-simulation-plan.v1',mode='SIMULATION_ONLY',simulation_id='sim-recovery-test',trial_id='sim-trial-test',
           source_commit='a'*40,target=deepcopy(sim.TARGET),approval_ttl_seconds=120,run_ttl_seconds=3600,
           fixtures={step:'VERIFIED' for step in sim.STEPS},remaining_not_verified=list(sim.UNVERIFIED),execution_gate='HOLD',
           recovery_authorized=False,execute_aws=False,execute_slack=False)
    p.update(changes);return p


class Interrupted(BaseException):pass


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'run.sqlite';self.counter=0
        self.new(plan())
    def new(self,p):
        self.raw=sim.encode(p);sim.Simulation.create(self.path,self.raw,sim.digest(self.raw),at=TIME)
    def show(self,at=TIME):
        with sim.Simulation(self.path) as obj:return obj.show(at=at)
    def command(self,action,*,at=TIME,expected=None,cmd=None,**args):
        self.counter+=1
        with sim.Simulation(self.path) as obj:
            return obj.command(action,cmd or f'sim-command-{self.counter}',expected if expected is not None else obj.show(at=at)['revision'],at=at,**args)
    def approve(self,*,at=TIME,**changes):
        r=self.show(at);args=dict(challenge_sha256=r['challenge']['sha256'],decision='APPROVE',actor='SIM_OPERATOR_A',confirmation=sim.CONFIRMATION)
        args.update(changes);return self.command('approve',at=at,**args)
    def outcome(self,outcome,step='FENCING'):
        self.path=Path(self.tmp.name)/(outcome+'.sqlite');p=plan();p['fixtures'][step]=outcome;self.new(p)
    def assert_hold(self,r):
        self.assertEqual(r['execution_gate'],'HOLD');self.assertFalse(r['recovery_authorized']);self.assertFalse(r['cloud_verified'])
        self.assertEqual(r['remaining_not_verified'],sim.UNVERIFIED);self.assertEqual(r['real_operations'],0);self.assertEqual(r['slack_sends'],0)

    def test_create_requires_approval_and_cannot_advance(self):
        self.assertEqual(self.show()['simulation_state'],'AWAITING_APPROVAL')
        with patch.object(sim,'_simulate',side_effect=AssertionError('NO_ACTION')):
            with self.assertRaises(sim.Blocked):self.command('advance')
        self.assertEqual(self.show()['revision'],1);self.assert_hold(self.show())
    def test_all_five_stages_each_require_new_approval_and_remain_hold(self):
        observed=[]
        with patch('socket.create_connection',side_effect=AssertionError('NO_NETWORK')),patch('subprocess.Popen',side_effect=AssertionError('NO_PROCESS')):
            for step in sim.STEPS:
                self.assertEqual(self.show()['current_step'],step)
                self.approve();r=self.command('advance');self.assert_hold(r)
                observed.append(r['observations'][-1]['step'])
        self.assertEqual(observed,list(sim.STEPS));self.assertEqual(r['simulation_state'],'SIMULATION_COMPLETE')
        self.assertIn('FAILBACK_REPROTECTION',r['deferred']);self.assertIn('MUTATION_REOPEN',r['deferred'])
        for action in ('advance','approve','resume','cancel','stop'):
            with self.assertRaises(sim.Blocked):self.command(action)
    def test_approval_reject_is_terminal(self):
        r=self.approve(decision='REJECT');self.assertEqual(r['simulation_state'],'REJECTED')
        for action in ('advance','resume','stop','cancel'):
            with self.assertRaises(sim.Blocked):self.command(action)
        self.assert_hold(self.show())
    def test_wrong_challenge_actor_confirmation_refuse_without_event(self):
        for change in [dict(challenge_sha256='f'*64),dict(actor='REAL_ADMIN'),dict(confirmation='approved=true')]:
            with self.assertRaises(sim.Blocked):self.approve(**change)
            self.assertEqual(self.show()['revision'],1)
    def test_cross_run_or_changed_plan_challenge_is_not_reusable(self):
        old=self.show()['challenge']['sha256'];self.path=Path(self.tmp.name)/'second.sqlite';self.new(plan(simulation_id='sim-another'))
        with self.assertRaises(sim.Blocked):self.approve(challenge_sha256=old)
        self.assertEqual(self.show()['revision'],1)
    def test_stop_resume_invalidates_previous_approval_and_requests_fresh_one(self):
        old=self.show()['challenge']['sha256'];self.approve();self.command('advance')
        self.approve();stopped=self.command('stop');self.assertEqual(stopped['simulation_state'],'STOPPED')
        with self.assertRaises(sim.Blocked):self.command('advance')
        resumed=self.command('resume');self.assertEqual(resumed['current_step'],'DB_PROMOTION')
        self.assertNotEqual(old,resumed['challenge']['sha256'])
        with self.assertRaises(sim.Blocked):self.approve(challenge_sha256=old)
        self.approve();r=self.command('advance');self.assertEqual(len(r['observations']),2)
    def test_stop_while_awaiting_approval_does_not_execute_any_stage(self):
        self.command('stop');self.command('resume');self.assertEqual(self.show()['observations'],[])
    def test_approval_expiry_exact_boundary_and_resume_from_expired_view(self):
        self.approve();at='2026-11-13T04:02:00Z'
        self.assertEqual(self.show(at)['simulation_state'],'EXPIRED')
        resumed=self.command('resume',at=at)
        self.assertEqual(resumed['simulation_state'],'AWAITING_APPROVAL')
        self.assertEqual(resumed['generation'],2)
        self.approve(at=at);self.assertEqual(self.command('advance',at=at)['current_step'],'DB_PROMOTION')
    def test_expired_advance_records_expiry_without_simulated_action(self):
        self.approve()
        with patch.object(sim,'_simulate',side_effect=AssertionError('NO_ACTION')):r=self.command('advance',at='2026-11-13T04:02:00Z')
        self.assertEqual(r['simulation_state'],'EXPIRED');self.assertEqual(r['observations'],[])
        self.command('resume',at='2026-11-13T04:02:01Z')
    def test_total_run_expiry_cannot_be_extended_by_resume_or_approval(self):
        at='2026-11-13T05:00:00Z'
        self.assertEqual(self.show(at)['simulation_reason_code'],'SIM_RUN_EXPIRED')
        for action in ('resume','advance'):
            with self.assertRaises(sim.Blocked):self.command(action,at=at)
        self.assertEqual(self.command('cancel',at=at)['simulation_state'],'CANCELLED')
    def test_fail_not_verified_and_command_only_do_not_progress(self):
        for outcome in ('FAIL','NOT_VERIFIED','COMMAND_ONLY'):
            self.outcome(outcome);self.approve();r=self.command('advance')
            self.assertEqual(r['simulation_state'],'HOLD');self.assertEqual(r['current_step'],'FENCING');self.assert_hold(r)
            with self.assertRaises(sim.Blocked):self.command('resume')
            with self.assertRaises(sim.Blocked):self.command('advance')
    def test_unknown_outcome_is_preserved_and_only_cancelled_not_retried(self):
        self.outcome('UNKNOWN');self.approve()
        with patch.object(sim,'_simulate',wraps=sim._simulate) as action:
            rev=self.show()['revision'];r=self.command('advance',cmd='sim-unknown',expected=rev)
            again=self.command('advance',cmd='sim-unknown',expected=rev)
            self.assertEqual(action.call_count,1);self.assertTrue(again['local_replay_only'])
        self.assertEqual(r['simulation_reason_code'],'SIM_UNKNOWN_OUTCOME_REQUIRES_REVIEW')
        for action in ('advance','resume','stop'):
            with self.assertRaises(sim.Blocked):self.command(action)
        self.assertEqual(self.command('cancel')['simulation_state'],'CANCELLED')
    def test_unknown_and_known_fail_survive_run_expiry_in_report(self):
        for outcome in ('UNKNOWN','FAIL'):
            self.outcome(outcome);self.approve();r=self.command('advance')
            expired=self.show('2026-11-13T05:00:00Z')
            self.assertEqual(expired['simulation_reason_code'],r['simulation_reason_code'])
            self.assertEqual(expired['simulation_state'],'HOLD')
    def test_setup_failure_closes_connection(self):
        connection=Mock();connection.execute.side_effect=OSError('SYNTHETIC_SETUP_ERROR')
        with patch.object(sim.sqlite3,'connect',return_value=connection):
            with self.assertRaises(OSError):sim.Simulation(self.path)
        connection.close.assert_called_once()
    def test_completed_command_duplicate_has_no_second_action(self):
        self.approve();rev=self.show()['revision']
        with patch.object(sim,'_simulate',wraps=sim._simulate) as action:
            first=self.command('advance',cmd='sim-once',expected=rev)
            second=self.command('advance',cmd='sim-once',expected=rev)
        self.assertEqual(action.call_count,1);self.assertEqual(first['revision'],second['revision']);self.assertTrue(second['local_replay_only'])
    def test_command_id_reuse_with_other_action_and_stale_revision_are_rejected(self):
        self.command('stop',cmd='sim-used')
        with self.assertRaisesRegex(sim.Blocked,'COMMAND_ID_REUSE_CONFLICT'):self.command('resume',cmd='sim-used',expected=1)
        with self.assertRaisesRegex(sim.Blocked,'REVISION_CONFLICT'):self.command('resume',expected=1)
    def test_old_approval_replay_never_reactivates_stopped_run(self):
        challenge=self.show()['challenge']['sha256'];args=dict(challenge_sha256=challenge,decision='APPROVE',actor='SIM_OPERATOR_A',confirmation=sim.CONFIRMATION)
        self.command('approve',cmd='sim-old-approval',expected=1,**args);self.command('stop')
        r=self.command('approve',cmd='sim-old-approval',expected=1,**args)
        self.assertEqual(r['simulation_state'],'STOPPED');self.assertTrue(r['local_replay_only'])
    def test_cancel_is_terminal_and_does_not_rollback_completed_steps(self):
        self.approve();self.command('advance');r=self.command('cancel')
        self.assertEqual(len(r['observations']),1);self.assertEqual(r['simulation_state'],'CANCELLED')
        with self.assertRaises(sim.Blocked):self.command('resume')
    def test_stale_future_or_wrong_bound_result_never_advances(self):
        for name,value in [('observed_at_utc','2099-01-01T00:00:00Z'),('plan_sha256','f'*64),('target_sha256','f'*64),('step','TRAFFIC_SWITCH')]:
            self.path=Path(self.tmp.name)/(name+'.sqlite');self.new(plan());self.approve()
            original=sim._simulate
            def wrong(s,at):return dict(original(s,at),**{name:value})
            with patch.object(sim,'_simulate',side_effect=wrong):
                with self.assertRaises(sim.Blocked):self.command('advance')
            self.assertEqual(self.show()['simulation_state'],'HOLD');self.assertEqual(self.show()['observations'],[])
    def test_result_command_success_does_not_replace_condition_verification(self):
        self.outcome('COMMAND_ONLY');self.approve();r=self.command('advance')
        obs=r['observations'][0];self.assertEqual(obs['command_status'],'SIM_COMMAND_SUCCEEDED')
        self.assertEqual(obs['verification_status'],'SIM_NOT_VERIFIED');self.assertEqual(r['simulation_state'],'HOLD')
    def test_failure_before_intent_commit_has_no_action_and_can_explicitly_retry(self):
        self.approve();rev=self.show()['revision']
        def fail(point,kind):
            if point=='before_commit' and kind=='INTENT':raise OSError('SYNTHETIC_DISK_FULL')
        with sim.Simulation(self.path,fault=fail) as obj,patch.object(sim,'_simulate',side_effect=AssertionError('NO_ACTION')):
            with self.assertRaises(OSError):obj.command('advance','sim-write-fail',rev,at=TIME)
        self.assertEqual(self.show()['revision'],rev)
        self.assertEqual(self.command('advance')['current_step'],'DB_PROMOTION')
    def test_failure_saving_result_leaves_unknown_and_cannot_repeat_action(self):
        self.approve();rev=self.show()['revision']
        def fail(point,kind):
            if point=='before_commit' and kind=='RESULT':raise OSError('SYNTHETIC_DISK_FULL')
        with sim.Simulation(self.path,fault=fail) as obj:
            with self.assertRaises(OSError):obj.command('advance','sim-write-fail',rev,at=TIME)
        self.assertEqual(self.show()['simulation_reason_code'],'SIM_UNKNOWN_OUTCOME_REQUIRES_REVIEW')
        with patch.object(sim,'_simulate',side_effect=AssertionError('NO_ACTION')):
            with self.assertRaises(sim.Blocked):self.command('advance')
    def test_subprocess_exit_after_intent_or_action_preserves_unknown(self):
        for point in ('before_simulated_action','after_simulated_action'):
            self.path=Path(self.tmp.name)/(point+'.sqlite');self.new(plan());self.approve();rev=self.show()['revision']
            code="""import os,sys
sys.path.insert(0,'scripts')
import dr_recovery_simulator as s
def fault(point,kind):
 if point==sys.argv[2]:os._exit(77)
with s.Simulation(sys.argv[1],fault=fault) as x:x.command('advance','sim-child',int(sys.argv[3]),at='2026-11-13T04:00:00Z')
"""
            child=subprocess.run([sys.executable,'-S','-c',code,str(self.path),point,str(rev)],cwd=ROOT,capture_output=True)
            self.assertEqual(child.returncode,77,child.stderr.decode(errors='replace'))
            self.assertEqual(self.show()['simulation_state'],'HOLD')
            with self.assertRaises(sim.Blocked):self.command('resume')
    def test_subprocess_exit_after_result_commit_resumes_at_next_step(self):
        self.approve();rev=self.show()['revision']
        code="""import os,sys
sys.path.insert(0,'scripts')
import dr_recovery_simulator as s
def fault(point,kind):
 if point=='after_commit' and kind=='RESULT':os._exit(77)
with s.Simulation(sys.argv[1],fault=fault) as x:x.command('advance','sim-child',int(sys.argv[2]),at='2026-11-13T04:00:00Z')
"""
        child=subprocess.run([sys.executable,'-S','-c',code,str(self.path),str(rev)],cwd=ROOT,capture_output=True)
        self.assertEqual(child.returncode,77,child.stderr.decode(errors='replace'));self.assertEqual(self.show()['current_step'],'DB_PROMOTION')
        self.assertEqual(len(self.show()['observations']),1)
    def test_concurrent_approvals_allow_one_revision_winner(self):
        barrier=Barrier(2);r=self.show()
        def approve(n):
            with sim.Simulation(self.path) as obj:
                barrier.wait(timeout=5)
                try:
                    obj.command('approve',f'sim-thread-{n}',r['revision'],at=TIME,challenge_sha256=r['challenge']['sha256'],decision='APPROVE',actor='SIM_OPERATOR_A',confirmation=sim.CONFIRMATION)
                    return 'ok'
                except (sim.Blocked,sqlite3.OperationalError):return 'blocked'
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(approve,[1,2]))
        self.assertEqual(sorted(results),['blocked','ok']);self.assertEqual(self.show()['revision'],2)
    def test_tampered_hash_or_missing_event_is_rejected(self):
        self.approve()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE events SET sha256=? WHERE seq=2",('f'*64,));db.commit()
        with self.assertRaises(sim.Blocked):self.show()
    def test_resealed_result_with_different_target_still_fails_semantic_replay(self):
        self.approve();self.command('advance')
        with closing(sqlite3.connect(self.path)) as db:
            seq,kind,t,raw,command,prev,h=db.execute('SELECT * FROM events WHERE kind=?',('RESULT',)).fetchone()
            value=sim.decode(raw);value['observation']['target_sha256']='f'*64
            h=sim.digest(sim.encode(dict(seq=seq,kind=kind,at_utc=t,value=value,command=None,previous=prev)))
            db.execute('UPDATE events SET value=?,sha256=? WHERE seq=?',(sim.encode(value),h,seq))
            db.commit()
        with self.assertRaises(sim.Blocked):self.show()
    def test_clock_reversal_cannot_approve_or_replay_future_record(self):
        with self.assertRaises(sim.Blocked):self.show('2026-11-13T03:59:59Z')
    def test_existing_journal_cannot_be_recreated_or_plan_changed(self):
        before=self.path.read_bytes()
        with self.assertRaises(FileExistsError):self.new(plan())
        self.assertEqual(before,self.path.read_bytes())


class InputAndCLITests(unittest.TestCase):
    def test_seven_synthetic_rehearsals_preserve_real_gate_and_expected_states(self):
        import dr_recovery_rehearsal as driver
        with patch('socket.create_connection',side_effect=AssertionError('NO_NETWORK')):result=driver.rehearse()
        self.assertEqual(len(result['cases']),7)
        for case in result['cases'].values():
            self.assertEqual(case['reports'][-1]['simulation_state'],case['expected_final_state'])
            for report in case['reports']:
                self.assertEqual(report['execution_gate'],'HOLD');self.assertFalse(report['recovery_authorized'])
                self.assertEqual(report['remaining_not_verified'],sim.UNVERIFIED)
    def test_rehearsal_cli_uses_no_site_packages_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'rehearsal.json'
            command=[sys.executable,'-S','scripts/dr_recovery_rehearsal.py','--output',str(target)]
            first=subprocess.run(command,cwd=ROOT,capture_output=True)
            self.assertEqual(first.returncode,0,first.stderr.decode(errors='replace'));before=target.read_bytes()
            second=subprocess.run(command,cwd=ROOT,capture_output=True)
            self.assertNotEqual(second.returncode,0);self.assertEqual(before,target.read_bytes())
    def test_real_targets_modes_execute_flags_and_dynamic_commands_are_rejected(self):
        variants=[dict(mode='READ_ONLY'),dict(execute_aws=True),dict(execute_slack=True),dict(recovery_authorized=True),dict(execution_gate='GO'),dict(command='aws rds promote-read-replica'),dict(target=dict(sim.TARGET,account_id='299311846289'))]
        for change in variants:
            raw=sim.encode(plan(**change))
            with self.assertRaises(sim.Blocked):sim.validate_plan(raw,sim.digest(raw))
    def test_json_duplicate_nan_bad_hash_ttl_and_size_are_rejected(self):
        for raw in [b'{"mode":1,"mode":2}',b'{"x":NaN}',b'x'*16385,sim.encode(plan(approval_ttl_seconds=True)),sim.encode(plan(approval_ttl_seconds=301))]:
            with self.assertRaises((ValueError,TypeError)):sim.validate_plan(raw,sim.digest(raw))
        with self.assertRaises(sim.Blocked):sim.validate_plan(sim.encode(plan()),'f'*64)
    def test_cli_create_show_and_approve_without_sdk_and_sanitized_error(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(sim,'ROOT',Path(tmp)),patch('socket.create_connection',side_effect=AssertionError('NO_NETWORK')):
            path=Path(tmp)/'plan.json';raw=sim.encode(plan());path.write_bytes(raw)
            out=io.StringIO()
            with patch('sys.stdout',out):self.assertEqual(sim.main(['create','--plan',str(path),'--plan-sha256',sim.digest(raw)]),0)
            report=json.loads(out.getvalue());self.assertEqual(report['simulation_state'],'AWAITING_APPROVAL')
            out=io.StringIO()
            with patch('sys.stdout',out):self.assertEqual(sim.main(['show','--simulation-id','../../outside']),2)
            self.assertNotIn('outside',out.getvalue());self.assertEqual(json.loads(out.getvalue())['execution_gate'],'HOLD')
    def test_committed_example_is_synthetic_canonical_and_valid(self):
        raw=(ROOT/'runbooks/inputs/dr-recovery-simulation.plan.json').read_bytes()
        p=sim.validate_plan(raw,sim.digest(raw));self.assertEqual(raw,sim.encode(p));self.assertEqual(p['mode'],'SIMULATION_ONLY')


if __name__=='__main__':unittest.main()
