# ShiftFlow v3 — compliance and hourly floor management
This iteration is a localhost prototype, not production employment/compliance software or McDonald's official system.

## Run
Install requirements then `python server.py`. Open http://127.0.0.1:8765. A clean demo uses `--state runtime/v3-demo.json`.
The sample date is January 8, 2027, 12:00 JST. For hourly positioning, select 60 minutes, confirm attendance, then generate. The system uses the peak of two historical half-hour forecasts; if history unavailable enter manual volume. Hour-long mode requires whole-hour availability (breaks and start/end conflicts excluded); use 30-minute mode when staffing changes mid-hour. Pin a qualified crew member and recalculate; an impossible pin is rejected. Published times cannot overlap (republishing a half-hour replaces an overlapping hourly snapshot, so the other half must be replanned). Select the area monitor link, enter demo clock 2027-01-08 12:00, and view only the current area's approved positions. Monitor polls every three seconds; optional voice speaks on revision updates. Manager confirms physical floor check. If browser loses connection, display clears instead of showing stale assignments.
 
## Scheduling policy
- Work authorization profile, not citizenship. Student permission verification and other-employer declaration required; 28-hour rolling seven-day cap during term; 8h/day and 40h rolling seven-day cap in school-confirmed long vacation. A mixed term/vacation window conservatively retains 28h. The daily cap is also applied during term as store policy.
- Other-employer minutes are self-declared by day; not independently verified. Store-specific calendar must be entered. Ordinary adult overtime above 8h/day or 40h rolling is flagged for explicit manager authorization, not a determination that overtime is lawful. Minor policy blocks night work 22:00–05:00, over 8h/day, over 40h rolling, and hiring under 16 (conservative prototype, exceptions not modeled).
- Statutory break minimum generally 45 minutes for over 6 through 8 paid hours and 60 minutes for over 8. User's stricter store policy requires 60 minutes if over 6 paid hours, and no continuous work segment over 6h. Minute precision supported for shift requests, not positioning slots.
- Pending and revised proposals reserve the requested time so capacity cannot be double-booked. Manager can propose revised timings; worker explicitly accepts or declines in same local demo operator interface. Original timings remain recorded. Approval recalculates compliance. Actual work is recorded even if noncompliant and later actual minutes count in projections; planned-vs-actual variance shown.
- No legal guarantee: payroll, rest-day rules, special permits, collective agreements, all possible employment statuses and exceptions, and actual timekeeping are not implemented. Manager must verify permissions and actual legal work conditions. Production requires authenticated roles, server security, confidential records, approved legal policies and integration.
- McDelivery and McCafé Barista separate skills; disabled in default demand model, can be activated with station overrides. Qualifications remain evidence-based, not automatic by title. No live delivery tracking or actual POS.
- Area monitors work on same machine/localhost. No LAN/cloud service, employee push notifications or real speaker/headset testing. Audio uses opt-in browser speech. Hourly prompts require app open; manager check is recorded but not biometric verification. 
- All examples synthetic.

## Official references
- Immigration Services Agency: https://www.moj.go.jp/isa/immigration/faq/kanri_qa.html (Q65, Q66).
- MHLW: https://www.mhlw.go.jp/bunya/roudoukijun/faq_kijyunhou_13.html (break minima).
- Labor Standards Act: https://www.mhlw.go.jp/web/t_doc?dataId=73022000&dataType=0 (Articles 32, 34, 60, 61).

## Tests
`python -m unittest discover -s tests -v` (36 tests). Evidence in evidence/v3-tests.txt. Browser scripts syntax checked, HTTP endpoints smoke-tested; physical monitor, audio, and visual browser behavior not verified.
