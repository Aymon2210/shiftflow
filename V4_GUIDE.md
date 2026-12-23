# ShiftFlow v4 — operations-ready local portfolio release
Independent, AI-assisted learning project with synthetic data. Not official McDonald's software.

## Start
Python 3.11+:
```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python server.py
```
Open http://127.0.0.1:8765. Follow V3_GUIDE.md for staffing, compliance, hourly positioning and station displays.
 
## Infrastructure demonstration
- `GET /healthz`: basic liveness.
- `GET /readyz`: state structure validation and writable persistence directory.
- `GET /metrics`: aggregate HTTP counters, mean response time, successful action counts, uptime. In-memory only; resets on restart.
- Service logs JSON records with status, method and latency, no request bodies or query strings. 
- Atomic state writes preserve existing state on a failed application save.
- Backup: `python operations.py backup runtime/state.json backups/demo.json` after initial state saved.
- Restore: `python operations.py restore backups/demo.json runtime/recovered.json`; then `python server.py --state runtime/recovered.json`. Checksum mismatch rejected; never overwrites existing state. Store backups securely and use a clean target. JSON checksums detect accidental corruption, not malicious replacement of both files.
- Dockerfile and Compose bind host port to loopback, use persistent volume, non-root container, dropped capabilities, readiness healthcheck. `docker compose up --build` on a Docker-equipped machine. Docker not available in build environment; image startup not verified. It remains single-instance and unauthenticated; do not expose on internet or LAN.
- CI runs Python tests, container build is staged in CI but not yet run on GitHub.

## Forecast benchmark
`python backtest.py examples/operations.json` evaluates matched prior-week and historical median forecasts only using earlier records. An adaptive experiment is also reported. Fictional evaluation has 42 matched half-hour samples per metric. Prior-week baseline guest MAE 6.36 vs historical median 8.48 and adaptive 7.64. We chose prior-week where present, median fallback if unavailable or explicit latest-volume adjustment supplied. No claim of real-world forecast performance. See evidence/forecast-backtest.json.

## Release scope
Source repository ready for educational review, not live production. Real deployment requires authentication, data minimization, encrypted transport, managed database, monitoring/alerting service, authorization, multi-instance concurrency controls, integration testing and validation of staffing/working-time policies. No direct POS, real worker details, employer branding, cloud resources or payment. 39 unit tests and local HTTP smoke tests pass; Docker and actual browser/headset tests remain unverified. 
