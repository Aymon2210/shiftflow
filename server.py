"""Local single-manager prototype. No login or external notification integration."""
from datetime import datetime,timedelta
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import argparse, json, os, tempfile, threading, uuid
from pathlib import Path
from workplace import *
from operations import Metrics,verify_state
import time as clocktime
from compliance import check as compliance_check, enforce, stamp

class Store:
    def __init__(self,path):
        self.path=Path(path); self.lock=threading.RLock()
        self.state=json.loads(self.path.read_text() if self.path.exists() else (ROOT/'examples/operations.json').read_text())
        self.state.setdefault('published',{});self.state.setdefault('draft',None);self.state.setdefault('audit',[])
        defaults=json.loads((ROOT/'examples/operations.json').read_text())
        self.state.setdefault('compliance_profiles',defaults['compliance_profiles'])
        for r in ROLES:
            self.state['policy']['station'].setdefault(r,defaults['policy']['station'][r])
            for w in self.state['crew']:w['skills'].setdefault(r,'untrained')
        for s in self.state['submissions']:s.setdefault('id',uuid.uuid4().hex)
        self.state.setdefault('hourly_checks',{})

    @staticmethod
    def new_shift(p,worker):
        start=stamp(p['start']);end=stamp(p['end'])
        if not start<end<=start+timedelta(hours=16):raise ValueError('invalid shift duration')
        if any(t.second or t.microsecond for t in (start,end)):raise ValueError('minute precision required')
        breaks=[]
        if p.get('break_start') or p.get('break_end'):
            bs,be=stamp(p['break_start']),stamp(p['break_end'])
            if not start<bs<be<end:raise ValueError('break outside shift')
            breaks=[{'start':bs.isoformat(),'end':be.isoformat()}]
        return {'worker':worker,'start':start.isoformat(),'end':end.isoformat(),'breaks':breaks}
    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',dir=self.path.parent,delete=False) as f:
            json.dump(self.state,f,indent=2);name=f.name
        os.replace(name,self.path)
    def action(self,action,p):
        with self.lock:
            d=self.state
            # Transactional copy; failed operation does not change current state.
            import copy
            d=copy.deepcopy(d)
            if action=='submit':
                worker=p['worker']
                if worker not in validate_crew(d['crew']):raise ValueError('unknown crew')
                shift=self.new_shift(p,worker)
                shift['compliance']=enforce(d,shift,allow_overtime=True)
                d['submissions'].append({**shift,'id':uuid.uuid4().hex,'status':'pending'})
            elif action=='review':
                s=next(s for s in d['submissions'] if s['id']==p['id'])
                if s['status']!='pending' or p['status'] not in ('approved','rejected'):raise ValueError('only pending submissions can be reviewed')
                if p['status']=='approved':s['compliance']=enforce(d,s,s['id'],p.get('authorize_overtime') is True)
                s['status']=p['status']
            elif action=='revise':
                s=next(s for s in d['submissions'] if s['id']==p['id'])
                if s['status'] not in ('pending','revision_proposed'):raise ValueError('only pending or proposed shifts can be revised')
                shift=self.new_shift(p,s['worker'])
                shift['compliance']=enforce(d,shift,s['id'],p.get('authorize_overtime') is True)
                s.setdefault('original',{k:s[k] for k in ('start','end','breaks')})
                s.setdefault('revision_history',[]).append({k:s[k] for k in ('start','end','breaks','status')})
                s.update(shift,status='revision_proposed',overtime_authorized=p.get('authorize_overtime') is True)
            elif action=='revision_decision':
                s=next(s for s in d['submissions'] if s['id']==p['id'])
                if s['status']!='revision_proposed' or p['decision'] not in ('accept','decline'):raise ValueError('no pending revision')
                if p['decision']=='accept':
                    s['compliance']=enforce(d,s,s['id'],s.get('overtime_authorized',False))
                    s['status']='approved'
                else:
                    s.setdefault('revision_history',[]).append({k:s[k] for k in ('start','end','breaks','status')})
                    s['status']='rejected'
            elif action=='profile':
                worker=p['worker']
                if worker not in validate_crew(d['crew']):raise ValueError('unknown crew')
                profile=p['profile']
                if profile.get('permit') not in ('unrestricted','student_permission','unknown'):raise ValueError('invalid permit category')
                from datetime import date
                if profile.get('birth_date'):date.fromisoformat(profile['birth_date'])
                for v in profile.get('vacations',[]):
                    if date.fromisoformat(v['start'])>date.fromisoformat(v['end']):raise ValueError('invalid vacation')
                for day,n in profile.get('external_minutes',{}).items():
                    date.fromisoformat(day)
                    if type(n) is not int or not 0<=n<=1440:raise ValueError('invalid external work minutes')
                d['compliance_profiles'][worker]=profile
                # Flag previously approved shifts that need review; no silent approval.
                for s in d['submissions']:
                    if s['worker']==worker and s['status']=='approved':
                        c=compliance_check(d,s,s['id']);s['compliance']=c
                        if c['blockers']:s['status']='pending'
            elif action=='actual':
                s=next(s for s in d['submissions'] if s['id']==p['id'])
                if s['status']!='approved':raise ValueError('actual time requires an approved shift')
                actual=self.new_shift(p,s['worker'])
                if stamp(actual['end'])>datetime.now().astimezone():raise ValueError('actual end must be in the past')
                # Actual work must be recorded even if noncompliant; never delete time.
                actual['compliance']=compliance_check(d,actual,s['id'])
                s['actual']=actual
                s['actual']['variance_minutes']=actual['compliance']['paid_minutes']-compliance_check(d,s,s['id'])['paid_minutes']
            elif action=='preview':
                return compliance_check(d,self.new_shift(p,p['worker']),p.get('id'))
            elif action=='qualify':
                w=next(w for w in d['crew'] if w['id']==p['worker'])
                r=p['role'];level=p['level']
                if r not in ROLES or level not in LEVELS:raise ValueError('invalid qualification')
                if not p.get('evidence','').strip():raise ValueError('record observation or assessment evidence')
                w['skills'][r]=level
            elif action=='record':
                slot=minutes(p['slot']).isoformat()
                if minutes(slot).minute not in (0,30) or minutes(slot).second:raise ValueError('use half-hour boundaries')
                row={'slot':slot,**{k:number(p['volumes'][k],k) for k in FIELDS}}
                d['history']=[r for r in d['history'] if minutes(r['slot'])!=minutes(slot)]+[row]
                if p.get('metrics'):
                    m=p['metrics']
                    for k in ('tts','delivery','tts_target','delivery_target'):number(m[k],k)
                    bottlenecks(m)
                    d.setdefault('measurements',{})[slot]=m
            elif action=='plan':
                slot=minutes(p['slot']).isoformat()
                if minutes(slot).minute not in (0,30) or minutes(slot).second:raise ValueError('use a half-hour boundary')
                duration=p.get('duration',30)
                if duration not in (30,60):raise ValueError('invalid duration')
                if duration==60 and minutes(slot).minute!=0:raise ValueError('hourly plan requires top of hour')
                if duration==60 and p.get('attendance_confirmed') is not True:raise ValueError('confirm attendance before hourly planning')
                slot=stamp(slot).isoformat()
                previous_slot=(minutes(slot)-timedelta(minutes=30)).isoformat()
                previous=d['published'].get(previous_slot) or d['published'].get(slot)
                d['draft']=scenario(d,slot,p.get('absent',[]),p.get('previous_actual'),p.get('manual'),p.get('overrides'),previous=previous['assignments'] if previous else None,combine=p.get('combine',True),duration=duration,locks=p.get('locks'))
                if duration==60:d['hourly_checks'][slot]={'absent':p.get('absent',[]),'confirmed_at':datetime.now().astimezone().isoformat()}
            elif action=='publish':
                draft=d['draft'];index=p['index']
                if not draft or type(index) is not int or not 0<=index<len(draft['options']):raise ValueError('generate a current plan first')
                selected=draft['options'][index]
                if selected['shortages'] and not p.get('acknowledge_shortage'):raise ValueError('acknowledge remaining gaps before publishing')
                start=stamp(draft['slot']);end=start+timedelta(minutes=draft.get('duration',30))
                for k,old in list(d['published'].items()):
                    oldstart=stamp(k);oldend=oldstart+timedelta(minutes=old.get('duration',30))
                    if oldstart<end and oldend>start:del d['published'][k]
                d['published'][draft['slot']]={**selected,'duration':draft.get('duration',30),'check_status':'awaiting_manager_check','revision_id':uuid.uuid4().hex,'absent':draft['absent'],'slot':draft['slot'],'published_at':datetime.now().astimezone().isoformat(),'forecast':draft['forecast']}
            elif action=='floor_check':
                plan=d['published'][p['slot']]
                if plan.get('stale') or plan.get('revision_id')!=p.get('revision_id'):raise ValueError('plan changed; refresh')
                if p.get('confirmed') is not True:raise ValueError('confirm physical positioning')
                plan['check_status']='manager_checked'
                plan['checked_at']=datetime.now().astimezone().isoformat()
            else:raise ValueError('unknown action')
            if action in ('submit','review','revise','revision_decision','profile','qualify','record','actual'):
                d['draft']=None
                # Published plans are historical snapshots; warn and withhold stale reminders until regeneration.
                if action in ('review','revision_decision','profile','qualify'):
                    for plan in d['published'].values():plan['stale']=True
            d['audit'].append({'action':action,'at':datetime.now().astimezone().isoformat(),'details':p})
            old=self.state;self.state=d
            try:self.save()
            except Exception:self.state=old;raise
            return d
AREAS={'kitchen':{'initiator','assembly','grill','fryer'},'service':{'drinks','presenter','table_service','counter'},'delivery':{'mcdelivery'},'cafe':{'mccafe_barista'},'all':set(ROLES)}
def monitor_payload(state,area,now):
    if area not in AREAS:raise ValueError('unknown monitor area')
    instant=stamp(now)
    plans=[p for k,p in state['published'].items() if stamp(k)<=instant<stamp(k)+timedelta(minutes=p.get('duration',30))]
    if not plans:return {'area':area,'status':'no_current_plan','assignments':[]}
    plan=max(plans,key=lambda p:stamp(p['slot']))
    if plan.get('stale'):return {'area':area,'status':'replan_required','assignments':[]}
    return {'area':area,'status':plan.get('check_status','awaiting_manager_check'),'slot':plan['slot'],'duration':plan.get('duration',30),'revision_id':plan.get('revision_id'),'assignments':[{'worker':a['worker'],'roles':[r for r in a['roles'] if r in AREAS[area]]} for a in plan['assignments'] if set(a['roles'])&AREAS[area]],'shortages':{r:n for r,n in plan['shortages'].items() if r in AREAS[area]}}
def hourly_status(state,now):
    t=stamp(now).replace(minute=0,second=0,microsecond=0)
    k=t.isoformat()
    current=monitor_payload(state,'all',now)
    return {'slot':k,'due':k not in state['hourly_checks'] or current['status'] in ('no_current_plan','replan_required'),'published':current['status'],'message':'Confirm attendance and generate positioning for this hour.'}

def serve(path,port,bind='127.0.0.1'):
    store=Store(path);metrics=Metrics();verify_state(store.state)
    class Handler(BaseHTTPRequestHandler):
        def handle_one_request(self):
            self.request_started=clocktime.monotonic();self.success_action=None
            return super().handle_one_request()
        def log_message(self,*args):pass # avoid query strings and employee IDs in service logs
        def reply(self,status,data,ctype='application/json'):
            elapsed=clocktime.monotonic()-self.request_started
            metrics.record(status,elapsed,self.success_action)
            print(json.dumps({'event':'http_response','method':self.command,'status':status,'duration_ms':round(elapsed*1000,2),'at':datetime.now().astimezone().isoformat()}),flush=True)
            body=json.dumps(data).encode() if ctype=='application/json' else data
            self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
        def allowed(self):
            return self.headers.get('Host') in (f'127.0.0.1:{port}',f'localhost:{port}')
        def do_GET(self):
            if not self.allowed():return self.reply(403,{'error':'local host only'})
            from urllib.parse import urlsplit,parse_qs
            u=urlsplit(self.path)
            if u.path=='/healthz':return self.reply(200,{'status':'alive'})
            if u.path=='/metrics':return self.reply(200,metrics.snapshot())
            if u.path=='/readyz':
                with store.lock:
                    try:
                        verify_state(store.state)
                        store.path.parent.mkdir(parents=True,exist_ok=True)
                        with tempfile.NamedTemporaryFile(dir=store.path.parent):pass
                    except (ValueError,OSError):return self.reply(503,{'status':'not_ready'})
                return self.reply(200,{'status':'ready'})
            with store.lock:
                if u.path=='/':return self.reply(200,(ROOT/'web/index.html').read_bytes(),'text/html; charset=utf-8')
                if u.path=='/monitor':return self.reply(200,(ROOT/'web/monitor.html').read_bytes(),'text/html; charset=utf-8')
                if u.path=='/api/monitor':
                    try:return self.reply(200,monitor_payload(store.state,parse_qs(u.query).get('area',['all'])[0],parse_qs(u.query).get('now',[datetime.now().astimezone().isoformat()])[0]))
                    except ValueError as e:return self.reply(400,{'error':str(e)})
                if u.path=='/api/hourly':
                    try:return self.reply(200,hourly_status(store.state,parse_qs(u.query).get('now',[datetime.now().astimezone().isoformat()])[0]))
                    except ValueError as e:return self.reply(400,{'error':str(e)})
                if u.path=='/api/state':return self.reply(200,store.state)
                if u.path=='/api/reminders':
                    try:
                        now=parse_qs(u.query).get('now',[datetime.now().astimezone().isoformat()])[0]
                        return self.reply(200,reminders(store.state['submissions'],{k:v for k,v in store.state['published'].items() if not v.get('stale')},now))
                    except ValueError as e:return self.reply(400,{'error':str(e)})
            self.reply(404,{'error':'not found'})
        def do_POST(self):
            if not self.allowed() or self.headers.get('Origin') not in (None,f'http://127.0.0.1:{port}',f'http://localhost:{port}') or self.headers.get('Content-Type')!='application/json':return self.reply(403,{'error':'local JSON only'})
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=100000:raise ValueError('invalid request size')
                action=self.path.removeprefix('/api/');result=store.action(action,json.loads(self.rfile.read(length)));self.success_action=action;self.reply(200,result)
            except (ValueError,KeyError,StopIteration,TypeError,RuntimeError) as e:self.reply(400,{'error':str(e) or 'record not found'})
    print(f'ShiftFlow: http://127.0.0.1:{port}',flush=True)
    ThreadingHTTPServer((bind,port),Handler).serve_forever()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--state',default=str(ROOT/'runtime/state.json'));p.add_argument('--port',type=int,default=8765);p.add_argument('--bind',choices=['127.0.0.1','0.0.0.0'],default='127.0.0.1',help='0.0.0.0 only for isolated container with loopback port publishing');a=p.parse_args();serve(a.state,a.port,a.bind)
