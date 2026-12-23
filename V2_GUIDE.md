# ShiftFlow v2 — staffing and positioning decision support

Aymon Tousif · Original independent portfolio project inspired by quick-service restaurant operations, not affiliated with McDonald's.

## Run
Python 3.11+ recommended.
```sh
python -m pip install -r requirements.txt
python server.py
```
Open http://127.0.0.1:8765. The local server saves data to runtime/state.json. For a clean demo use `python server.py --state runtime/new-demo.json`. The v1 CLI remains available.

## Five-minute demonstration
1. Review the fictional crew qualifications and approved shifts. Submit a new non-overlapping half-hour-aligned shift; manager approves or rejects.
2. Generate positions at the default 2027-01-08 12:00 JST. Compare expertise, continuity, and reserve priorities. Alternatives are qualification pools, not feasible swaps until the solver is rerun.
3. Publish one alternative. Set demo clock to 11:45, check reminders. Opt-in voice uses the browser's audio output, not an employer headset integration.
4. Simulate A and B absent. Inspect explicit uncovered positions, compare options, and approve only with shortage acknowledgement. A zero-demand manual example allows policy-approved paired positions where capacity permits.
5. Record a completed period's sales, guests, burgers, fries and drinks (manual transcription). Optional observed TTS, delivery and queue timing support triage. Compare the low TTS / high delivery case: early clearing or different timestamp definitions can distort TTS; neither establishes cause. 
6. Record a crew qualification with assessment evidence. Existing publications become stale and reminders are withheld until republished. Audit trail persists.

## Engineering
- Historical median for comparable half-hour periods, preferably same weekday; bounded recent guest-volume adjustment. No future data leakage; ranges are observed min/max not confidence intervals. Synthetic history only. Manual overrides handle missing history or manager knowledge.
- Mixed-integer optimization: station-qualified workers, half-hour availability and breaks, explicit absences, no double placement except configured low-load pairs, lexicographic shortage/coverage/preference priorities.
- Role levels: untrained → verification training → verified → expert training → expert. Title independent from skill level. Training suggestions never count toward independent coverage; supervisor approval needed. Manager assessment transitions are intentionally not a claimed corporate certification workflow.
- Evidence-driven service triage; not a causal model. No automatic operational command.
- Local audit and atomic JSON state; browser uses a localhost API. This is not production authentication, payroll, full-week rostering, or a worker scheduling portal. Shift submission is availability plus manual approval, not legal break compliance.
- Reminder: current published first position, due between 15 minutes before start and start. App must be running. Browser speech is optional and requires OS audio selection. No direct device communication.
- No private POS, employee details, or company documents. All capacity, combination, queue and staffing rules are synthetic; replace only with authorized local policy after validation. No LLM or neural RAG is implemented; explainability derives from recorded data and constraints.

## Public source boundary
McDonald's Japan publishes crew training/career information, including station development through verification and expert levels and trainer curriculum. Public materials do not supply the full restaurant positioning manual or staffing formulas. 
- McDonald's Japan, recruitment training curriculum: https://www.mcdonalds.co.jp/recruit/smile/sp/pdf/vol425_10_sp_curriculum.pdf
- McDonald's Japan, recruitment site: https://www.mcdonalds.co.jp/recruit/
All station names and role-level examples are also informed by the user's own reported experience; this project does not claim official implementation.

## Proof
```sh
python -m unittest discover -s tests -v
```
See evidence/v2-tests.txt and evidence/http-smoke.txt. Test fixtures simulate the demo; they do not measure actual McDonald's service or business improvement.
