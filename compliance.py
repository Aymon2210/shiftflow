"""Conservative prototype policy; not a legal determination or payroll system."""
from datetime import datetime, date, timedelta, time, timezone
from collections import defaultdict
JST=timezone(timedelta(hours=9))
ACTIVE={'pending','approved','revision_proposed'}
def stamp(v):
    d=datetime.fromisoformat(v)
    if d.tzinfo is None:raise ValueError('timezone required')
    return d.astimezone(JST)
def duration(a,b):return int((b-a).total_seconds()/60)
def segments(s):
    a,b=stamp(s['start']),stamp(s['end'])
    if b<=a:raise ValueError('end must follow start')
    breaks=sorted((stamp(x['start']),stamp(x['end'])) for x in s.get('breaks',[]))
    cursor=a;out=[]
    for x,y in breaks:
        if not cursor<=x<y<=b or x==a or y==b:raise ValueError('break must be inside shift and not overlap')
        if cursor<x:out.append((cursor,x))
        cursor=y
    if cursor<b:out.append((cursor,b))
    return out
def paid_days(s):
    days=defaultdict(int)
    for a,b in segments(s):
        while a<b:
            e=min(b,datetime.combine(a.date()+timedelta(days=1),time.min,JST))
            days[a.date()]+=duration(a,e);a=e
    return days
def vacation(profile,d):
    return any(date.fromisoformat(x['start'])<=d<=date.fromisoformat(x['end']) for x in profile.get('vacations',[]))
def profile_for(state,worker):
    return state.get('compliance_profiles',{}).get(worker,{})
def age_on(birth,d):
    b=date.fromisoformat(birth);return d.year-b.year-((d.month,d.day)<(b.month,b.day))
def check(state,shift,exclude=None):
    """Return structured hard blockers/warnings and net minutes. Includes declared other jobs.
    Rolling 7 days is a conservative policy; mixed term/vacation windows use 28h.
    """
    p=profile_for(state,shift['worker']);a,b=stamp(shift['start']),stamp(shift['end'])
    if any(t.second or t.microsecond for t in (a,b)):raise ValueError('minute precision required')
    work=segments(shift);paid=sum(duration(x,y) for x,y in work);rest=duration(a,b)-paid
    blockers=[];warnings=[]
    def block(x):blockers.append(x)
    if p.get('permit')=='student_permission' and not p.get('permission_confirmed'):block('Student work permission not confirmed.')
    if p.get('permit')=='unknown':block('Work authorization must be verified.')
    if paid>360 and rest<60:block('Store policy: more than 6 paid hours requires a 60-minute break.')
    if any(duration(x,y)>360 for x,y in work):block('Store policy: continuous work cannot exceed 6 hours without a break.')
    birth=p.get('birth_date')
    if birth:
        for x,y in work:
            day=x.date()
            while day<=y.date():
                age=age_on(birth,day)
                if age<18:
                    if age<16:block('Store policy: hiring under 16 not supported.')
                    start=datetime.combine(day,time.min,JST);end=start+timedelta(days=1)
                    if max(x,start)<min(y,start+timedelta(hours=5)) or max(x,start+timedelta(hours=22))<min(y,end):block('Minor: no work between 22:00 and 05:00.')
                day+=timedelta(days=1)
    others=[s for s in state['submissions'] if s['worker']==shift['worker'] and s.get('id')!=exclude and s['status'] in ACTIVE]
    for s in others:
        if stamp(s['start'])<b and stamp(s['end'])>a:block('Overlapping shift or outstanding revision.')
    totals=defaultdict(int)
    for s in others+[shift]:
        for d,n in paid_days(s.get("actual",s)).items():totals[d]+=n
    for day,n in p.get('external_minutes',{}).items():
        if type(n) is not int or n<0:raise ValueError('invalid declared external minutes')
        totals[date.fromisoformat(day)]+=n
    affected=paid_days(shift)
    student=p.get('permit')=='student_permission'
    if student and not p.get('external_hours_confirmed'):block('Confirm other-employer hours before scheduling.')
    for d in affected:
        minor=birth and age_on(birth,d)<18
        if totals[d]>480:
            if minor or student:block(f'{d}: daily 8-hour policy limit exceeded ({totals[d]} min).')
            else:warnings.append(f'{d}: overtime warning ({totals[d]} paid min); manager authorization required.')
        for offset in range(7):
            first=d-timedelta(days=offset);days=[first+timedelta(days=k) for k in range(7)]
            total=sum(totals[x] for x in days)
            cap=2400 if not student or all(vacation(p,x) for x in days) else 1680
            window=f'{first}–{days[-1]}'
            if total>cap:
                if minor or student:block(f'{window}: rolling 7-day policy limit {cap//60}h exceeded ({total} min).')
                else:warnings.append(f'{window}: weekly overtime warning ({total} paid min).')
            elif student and cap-total<=120:warnings.append(f'{window}: only {cap-total} min remaining under {cap//60}h policy.')
    return {'blockers':list(dict.fromkeys(blockers)),'warnings':list(dict.fromkeys(warnings)),'paid_minutes':paid,'break_minutes':rest}
def enforce(state,shift,exclude=None,allow_overtime=False):
    c=check(state,shift,exclude)
    if c['blockers']:raise ValueError(' '.join(c['blockers']))
    if not allow_overtime and any('overtime warning' in w for w in c['warnings']):raise ValueError('Overtime requires explicit manager authorization: '+' '.join(c['warnings']))
    return c
