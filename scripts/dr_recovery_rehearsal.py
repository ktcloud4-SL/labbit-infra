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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--output',required=True); args = parser.parse_args(argv)
    result = rehearse(); path = Path(args.output)
    # Never overwrite existing Evidence, including a symlink destination.
    with path.open('xb') as output: output.write(sim.encode(result))
    print(sim.encode(dict(mode='SIMULATION_ONLY',cases=len(result['cases']),sha256=sim.digest(sim.encode(result)),execution_gate='HOLD',recovery_authorized=False)).decode(),end='')
    return 0


if __name__ == '__main__': raise SystemExit(main())
