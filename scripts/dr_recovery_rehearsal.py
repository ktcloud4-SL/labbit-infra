#!/usr/bin/env python3
"""Synthetic demonstration driver: generates mock approvals, never real DR GO."""
import argparse
from copy import deepcopy
from pathlib import Path
import tempfile

import dr_recovery_simulator as sim

FIXED_TIME = '2026-11-13T04:00:00Z'


def rehearse():
    raw = (sim.ROOT/'runbooks/inputs/dr-recovery-simulation.plan.json').read_bytes()
    base = sim.validate_plan(raw,sim.digest(raw)); cases = {}
    for name in ('normal','stop-resume','reject','expiry-resume','unknown','command-only','cancel'):
        p = deepcopy(base); p['simulation_id'] = 'sim-rehearsal-'+name
        if name in ('unknown','command-only'): p['fixtures']['FENCING'] = name.upper().replace('-','_')
        data = sim.encode(p); reports = []; counter = 0; at = FIXED_TIME
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'synthetic.sqlite'; sim.Simulation.create(path,data,sim.digest(data),at=at)
            with sim.Simulation(path) as obj:
                reports.append(obj.show(at=at))
                def command(action, **kwargs):
                    nonlocal counter
                    counter += 1
                    r = obj.command(action,f'sim-demo-{counter}',obj.show(at=at)['revision'],at=at,**kwargs)
                    reports.append(r); return r
                def approve(decision='APPROVE'):
                    return command('approve',challenge_sha256=obj.show(at=at)['challenge']['sha256'],decision=decision,
                                   actor='SIM_OPERATOR_A',confirmation=sim.CONFIRMATION)
                if name == 'reject': approve('REJECT')
                elif name == 'cancel': command('cancel')
                elif name in ('unknown','command-only'): approve(); command('advance')
                else:
                    for index in range(len(sim.STEPS)):
                        if name == 'stop-resume' and index == 1:
                            approve(); command('stop'); command('resume')
                        if name == 'expiry-resume' and index == 0:
                            approve(); at = '2026-11-13T04:02:00Z'; reports.append(obj.show(at=at)); command('resume')
                        approve(); command('advance')
            cases[name] = dict(synthetic_plan=p, plan_sha256=sim.digest(data), reports=reports,
                               expected_final_state={'reject':'REJECTED','cancel':'CANCELLED','unknown':'HOLD','command-only':'HOLD'}.get(name,'SIMULATION_COMPLETE'))
    return dict(schema='labbit.dr.recovery-rehearsal.v1',mode='SIMULATION_ONLY',
                approval_origin='GENERATED_SYNTHETIC_ACTOR_NOT_AUTHENTICATED_HUMAN',clock='FIXED_SYNTHETIC_NOT_ACTUAL_RTO',
                execution_gate='HOLD',recovery_authorized=False,remaining_not_verified=list(sim.UNVERIFIED),cases=cases)


def rehearse_full():
    """Compact evidence of the full proposal; every approval is synthetic."""
    raw = (sim.ROOT/'runbooks/inputs/dr-recovery-full-simulation.plan.json').read_bytes()
    base = sim.validate_plan(raw, sim.digest(raw)); cases = {}
    scenarios = {
        'full-roundtrip': (None, None),
        'stop-resume-before-failback': (None, None),
        'reject-failback': (None, None),
        'promotion-failure': ('DB_PROMOTION', 'FAIL'),
        'worker-command-only': ('WORKER_ACTIVATION', 'COMMAND_ONLY'),
        'traffic-timeout': ('TRAFFIC_SWITCH', 'TIMEOUT'),
        'failback-response-loss': ('SEOUL_DB_ACTIVATION', 'UNKNOWN'),
        'reprotection-not-verified': ('REPROTECTION', 'NOT_VERIFIED'),
        'resume-recheck-fails': (None, None),
    }
    for name, (bad_step, outcome) in scenarios.items():
        p = deepcopy(base); p['simulation_id'] = 'sim-full-'+name
        if bad_step: p['fixtures'][bad_step] = outcome
        if name == 'resume-recheck-fails': p['recheck_fixtures']['FAILBACK_PRECHECK'] = 'FAIL'
        data = sim.encode(p); counter = 0; events = []
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'synthetic.sqlite'
            sim.Simulation.create(path, data, sim.digest(data), at=FIXED_TIME)
            with sim.Simulation(path) as obj:
                def command(action, **kwargs):
                    nonlocal counter
                    counter += 1
                    r = obj.command(action, f'sim-full-demo-{counter}', obj.show(at=FIXED_TIME)['revision'], at=FIXED_TIME, **kwargs)
                    events.append(dict(action=action, revision=r['revision'], state=r['simulation_state'], step=r['current_step'], journal_head_sha256=r['journal_head_sha256']))
                    return r
                for step in sim.steps(p):
                    if step == 'FAILBACK_PRECHECK' and name in ('stop-resume-before-failback', 'resume-recheck-fails'):
                        command('stop'); command('resume')
                    r = obj.show(at=FIXED_TIME)
                    decision = 'REJECT' if step == 'FAILBACK_PRECHECK' and name == 'reject-failback' else 'APPROVE'
                    r = command('approve', challenge_sha256=r['challenge']['sha256'], decision=decision,
                                actor='SIM_OPERATOR_A', confirmation=sim.CONFIRMATION)
                    if decision == 'REJECT': break
                    r = command('advance')
                    if r['simulation_state'] == 'HOLD': break
                expected = 'REJECTED' if name == 'reject-failback' else 'SIMULATION_COMPLETE' if name in ('full-roundtrip','stop-resume-before-failback') else 'HOLD'
                sim.require(r['simulation_state'] == expected, 'FULL_REHEARSAL_EXPECTATION')
                cases[name] = dict(synthetic_plan=p, plan_sha256=sim.digest(data), commands=events,
                                   expected_final_state=expected, final_report=r)
    return dict(schema='labbit.dr.recovery-full-rehearsal.v2', mode='SIMULATION_ONLY',
                approval_origin='GENERATED_SYNTHETIC_ACTOR_NOT_AUTHENTICATED_HUMAN', clock='FIXED_SYNTHETIC_NOT_ACTUAL_RTO',
                execution_gate='HOLD', recovery_authorized=False, remaining_not_verified=list(sim.UNVERIFIED), cases=cases)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--output',required=True)
    parser.add_argument('--scope', choices=('legacy','full'), default='legacy'); args = parser.parse_args(argv)
    result = rehearse_full() if args.scope == 'full' else rehearse(); path = Path(args.output)
    # Never overwrite existing Evidence, including a symlink destination.
    with path.open('xb') as output: output.write(sim.encode(result))
    print(sim.encode(dict(mode='SIMULATION_ONLY',cases=len(result['cases']),sha256=sim.digest(sim.encode(result)),execution_gate='HOLD',recovery_authorized=False)).decode(),end='')
    return 0


if __name__ == '__main__': raise SystemExit(main())
