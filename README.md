# ShiftFlow

**[Launch the interactive browser demo](https://aymon2210.github.io/shiftflow/)** — no installation, registration or API key required.

Try a normal lunch, trainer absence, rush or quiet period. Confirm attendance, compare three allocation proposals, pin a qualified worker, acknowledge shortages and publish the selected plan to the area display. Explore shift requests, crew qualifications and service diagnostics in the other tabs.

The browser workbench uses a bounded, exact dynamic-programming implementation of the same allocation objectives and constraints as the Python MILP model. In local validation, 72 mode/scenario comparisons matched Python coverage and weighted shortages; the existing 39 Python tests also passed. The browser session is temporary and uses only fictional data. The standalone Python server remains the full local implementation.

A local workforce scheduling and station-allocation tool for quick-service restaurants. During a rush, a manager needs to account for crew skills, absences, breaks and expected demand without manually rebuilding every assignment.

ShiftFlow combines a shift-request workflow with an integer optimization model for hour-by-hour floor positioning. It uses fictional data and is independent of any employer.

## Quick start

Python 3.11 or later:

```sh
python -m venv .venv
# Activate the virtual environment, then:
python -m pip install -r requirements.txt
python server.py
```

Open http://127.0.0.1:8765. To reproduce the sample, choose January 8, 2027 at 12:00, confirm attendance and generate an allocation. A manager can change availability, pin an eligible worker, compare proposals and publish an approved assignment to the local area display.

## How it works

- **Shift requests:** submission, approval, revised timings, acceptance or decline, planned-versus-actual hours and configurable work-time checks.
- **Positioning:** half-hour or hourly allocations based on crew qualifications, attendance, breaks and station demand. Uncovered positions are explicitly identified rather than assigned to unqualified staff.
- **Demand:** prior-week volumes with historical median fallback; manual adjustment and station-level overrides.
- **Operations:** local persistence, checksum-verified backup and restore, readiness and liveness endpoints, aggregate metrics and structured request logs.

The original CLI uses SciPy/HiGHS mixed-integer optimization. It first minimizes uncovered worker-slots, then minimizes changes from an existing assignment while holding coverage constant. Availability, skills, double-booking and work-block limits are hard constraints. The application extends the allocation workflow with station priorities and manager review.

| Module | Purpose |
|---|---|
| `shiftflow.py` | Original allocation solver and CLI |
| `workplace.py` | Shift workflow, demand, floor allocation |
| `compliance.py` | Configurable scheduling checks |
| `server.py`, `web/` | Local HTTP API and operator interface |
| `operations.py`, `backtest.py` | Backup, recovery and forecast evaluation |

## Reproducible results

```sh
python -m unittest discover -s tests -v
python backtest.py examples/operations.json
python shiftflow.py examples/lunch.json --output baseline.json
python shiftflow.py examples/lunch.json --previous baseline.json --absent W01
```

| Fictional scenario | Required slots | Covered |
|---|---:|---:|
| Baseline | 24 | 24 |
| One absent worker | 24 | 24 |
| Five absent workers | 24 | 15 |

The recorded single-absence solution changes eight worker-slot assignments. One slot means one half-hour person-assignment, not one employee. The test suite has 39 passing local tests; recorded HTTP checks and solver outputs are in [evidence/](evidence/).

On 42 matched fictional half-hour records, guest-count mean absolute error was 6.36 for prior-week forecasting, 8.48 for historical median and 7.64 for an adaptive experiment. These results support the sample's baseline choice, not a claim of real-world performance.

## Deployment and limitations

Docker Compose configuration is included for local use: `docker compose up --build`. It binds to loopback and uses a non-root container with dropped capabilities. Docker startup was not verified locally. The service has no authentication and must not be exposed to the internet or LAN. No paid API, live POS, cloud account or actual worker records are needed.

This is not a payroll or legal compliance system. Work-time policies require independent validation before real use. Forecasting, browser audio and station displays are prototypes; physical devices and production integrations have not been tested. See the [operations guide](V4_GUIDE.md), [scheduling guide](V3_GUIDE.md) and [earlier workflow reference](V2_GUIDE.md).

Development assistance: AI was used to support implementation and documentation. The project concept is grounded in restaurant shift-management experience.
