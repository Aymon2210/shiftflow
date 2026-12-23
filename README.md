**Version 4: [V4_GUIDE.md](V4_GUIDE.md).**

**Version 3: [V3_GUIDE.md](V3_GUIDE.md).**

**Version 2 is available: [V2_GUIDE.md](V2_GUIDE.md). The original CLI documentation below is retained.**

# ShiftFlow — coverage-first workforce allocation

A Python operations-research tool inspired by peak-time station coordination in a quick-service restaurant. It produces a feasible proposed staffing allocation rather than a dashboard. This is an AI-assisted learning scaffold; all demo workers, skills, demand and availability are fictional. No employer data or approval is implied.

## Run

Python 3.11+ recommended. From this directory, create a virtual environment, activate it and install the dependencies:

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python shiftflow.py examples/lunch.json --output baseline.json --csv baseline.csv
python shiftflow.py examples/lunch.json --previous baseline.json --absent W01 --output absence.json
python shiftflow.py examples/lunch.json --previous baseline.json --absent W01 --absent W03 --absent W05 --absent W06 --absent W08
```

Exit 0 means an optimal proposal was proved, including proposals with shortages. Inspect `unfilled_worker_slots` before considering adoption. Exit 2 means input, I/O or optimization failure. CSV and JSON outputs must not overwrite inputs. No connection to an employer, timecard or scheduling system.

## Model

Input slots are ordered, equal-duration blocks (30 minutes in the sample), not full shifts. Availability includes any breaks manually blocked by the operator. Each worker is described by an identifier, eligible stations, available blocks, maximum total blocks and maximum consecutive blocks. Every time/role combination has an explicit headcount demand.

The solver uses binary assignment variables x(worker,slot,role) and nonnegative integer shortage variables u(slot,role). Constraints prohibit double-booking a worker, assignment outside availability or skills, overstaffing a role, exceeding configured hours and exceeding maximum consecutive blocks. Coverage plus shortage equals requested demand. Missing staffing is reported rather than bypassing a constraint.

Two exact mixed-integer optimization passes (SciPy/HiGHS) first minimize total uncovered worker-slots, then preserve the achieved coverage while minimizing changes relative to an earlier assignment. Newly assigned slots, removed slots and role changes count as one change each. There is no fairness or workload balancing objective in this version; all shortage units have equal weight, and equally good solutions may differ. If optimality is not proved within the solver limit, the CLI reports an error rather than claiming success. An independent constraint check runs on successful results. Tests compare tiny solver problems against exhaustive enumeration.

## Observed local demo

| Scenario | Demand slots | Covered | Unfilled |
|---|---:|---:|---:|
| Baseline | 24 | 24 | 0 |
| W01 absent | 24 | 24 | 0 |
| Five workers absent | 24 | 15 | 9 |

See `evidence/` for actual solver output from the sample input. On the recorded single-absence run, 8 worker-slot assignments changed (4 involving non-absent workers). Specific equally optimal staffing assignments can differ on another solver version. A slot is a half-hour person-assignment, not a person or full shift. This does not establish cost savings or real-world productivity.

## Responsible use and next work

- This is a station allocation aid, not an employment decision system, labor-law compliance service or full employee scheduler.
- No automatic publishing, real identity, protected attributes, employee performance rating or payroll.
- Human review is essential. Limits and availability are inputs, not legally validated rules.
- No LLM is integrated. Integer optimization is the working core. A later AI parser could convert free-text constraints to structured fields, requiring human review and validation before solving. That feature should be measured against a labeled set, not presented as implemented.
- No Azure or external hosting has been tested.
- Suggested personal experiment: define a different fictional rush-hour demand, run a baseline, remove one eligible worker, explain the tradeoff and record the results. Implement a weighted role priority as a new feature; test where insufficient staff makes coverage tradeoffs necessary.

## Interview discussion

Explain why a greedy assignment can be suboptimal when a cross-trained worker is needed elsewhere; why hard constraints must never be violated; why shortage is explicit; and how minimizing changes after coverage protects continuity. Describe the exact contribution you personally made and the AI assistance used.
