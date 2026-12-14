import json,random,secrets,time,threading,os,re
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from pathlib import Path
os.chdir(Path(__file__).parent)
B=json.load(open('bank.json')); rooms={}; lock=threading.Lock()
FIELDS={'Definition':'d','Significance':'s','Connection':'c'}
def words(s): return set(re.findall(r'[a-z0-9]+',s.lower()))-set('the a an and or of to in for by is was were that with as on it this from be are'.split())
def feedback(q,v):
 if q['correct'] is not None: return {'note':'Correct!' if v.strip().lower()==q['correct'].lower() else 'Compare with the correct answer.','improved':q['correct']}
 fields=[q['field']] if q.get('field') else ['d','s','c']; ref=q['reference']; missing=[]
 for f in fields:
  w=words(ref[f]); overlap=len(w&words(v))/max(1,len(w));
  if overlap<.45: missing.append({'d':'Identification','s':'Significance','c':'Connection'}[f])
 return {'note':('Review these potentially missing components: '+', '.join(missing) if missing else 'Several reference keywords are present; check accuracy and completeness.')+' Keyword-based guidance, not a grade.','improved':'\n\n'.join(ref[f] for f in fields)+(('\n\nAdditional context: '+ref.get('detail','')) if ref.get('detail') else '')}
def closed(r): return bool(r['q']) and (r['revealed'] or (r['deadline'] is not None and time.time()>=r['deadline']) or len(r['answers'])>=len(r['players']))
def archive(r):
 if r['q'] and not any(h['round']==r['round'] for h in r['history']):
  q=r['q']; r['history'].append({'round':r['round'],'q':q,'answers':[{'name':v['name'],'text':r['answers'].get(k,{}).get('text',''),**feedback(q,r['answers'].get(k,{}).get('text',''))} for k,v in r['players'].items()]})
class Handler(SimpleHTTPRequestHandler):
 def do_POST(self):
  try:
   a=json.loads(self.rfile.read(int(self.headers['Content-Length']))); op=self.path[5:]
   with lock: out=self.action(op,a)
   self.reply(out)
  except Exception as e: self.reply({'error':str(e)},400)
 def reply(self,x,status=200):
  b=json.dumps(x).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(b)
 def action(self,op,a):
  if op=='create':
   code=secrets.token_hex(3).upper(); rooms[code]={'players':{},'host':None,'q':None,'answers':{},'round':0,'team':0,'mode':'competitive','history':[],'finished':False,'used':[]}; a['code']=code; op='join'
  r=rooms[a['code'].upper()]
  if op=='join':
   if len(r['players'])>=6: raise ValueError('Room full')
   if r['q']: raise ValueError('Game already started; create a new room to join.')
   p=secrets.token_urlsafe(18); r['players'][p]={'name':str(a['name'])[:30],'score':0}; r['host']=r['host'] or p; return {'code':a['code'].upper(),'token':p}
  p=a['token']; assert p in r['players'],'Invalid player'
  if op in ('next','reveal','finish'): assert p==r['host'],'Host only'
  if op=='next':
   assert not r['finished'],'Game finished; create a new room'; assert not r['q'] or closed(r),'Reveal current round first'; archive(r)
   kind=a['kind']; pool=[x for x in B if x['t'] not in r['used']] or B; item=random.choice(pool); opts=[]; correct=None; field=FIELDS.get(kind); prompt=item['t']; extra=''
   if kind=='Date recall':
    dated=[(x,re.search(r'\b(?:1[4-9]\d\d|20\d\d)\b',x['t'])) for x in B]; item,m=random.choice([(x,m) for x,m in dated if m]); correct=m.group(); prompt=item['t'].replace(correct,'____')
   elif kind=='Live quiz':
    field=random.choice(list(FIELDS.values())); correct=item[field]; opts=[correct]+random.sample(list(set(x[field] for x in B if x[field]!=correct)),3); random.shuffle(opts); extra={'d':'Choose the definition','s':'Choose the significance','c':'Choose the connection'}[field]
   elif kind=='Missing words':
    field=random.choice(['d','s','c']); sentence=item[field]; candidates=list(re.finditer(r'\b[a-zA-Z]{5,}\b',sentence));
    if candidates:
     m=random.choice(candidates); correct=m.group(); extra=sentence[:m.start()]+'____'+sentence[m.end():]
    else: extra='Recall the complete explanation.'
   elif kind=='Timeline race':
    dated=[(x,int(m.group())) for x in B if (m:=re.search(r'\b(?:1[4-9]\d\d|20\d\d)\b',x['t']))]; chosen=random.sample(dated,4); chosen.sort(key=lambda z:z[1]); correct=' → '.join(str(i+1) for i in range(4)); shuffled=chosen[:]; random.shuffle(shuffled); correct=' '.join(str(shuffled.index(z)+1) for z in chosen); prompt='Order earliest to latest (numbers separated by spaces)'; extra='\n'.join(f'{i+1}. '+re.sub(r'\b(?:1[4-9]\d\d|20\d\d)\b','____',x['t']) for i,(x,y) in enumerate(shuffled)); item=chosen[0][0]
   elif kind=='Memory fade': extra='Read the reference, then hide it and recall it.'
   elif kind=='Answer builder': extra='Each player contributes a definition, significance or connection; combine them in review.'
   elif kind=='Answer swap': extra='Write a full ID; compare and improve each other’s answers in review.'
   r['used'].append(item['t']); sec=int(a['seconds']); r.update(q={'prompt':prompt,'kind':kind,'options':opts,'correct':correct,'field':field,'extra':extra,'preview':item['d']+'\n'+item['s']+'\n'+item['c'] if kind=='Memory fade' else '', 'reference':item},answers={},round=r['round']+1,mode=a['mode'],deadline=time.time()+sec if sec else None,revealed=False)
  if op=='answer':
   assert r['q'] and a['round']==r['round'] and not closed(r) and not r['finished'],'Round closed'; assert p not in r['answers'],'Already answered'; val=str(a['answer'])[:6000].strip(); assert val,'Enter an answer'; correct=r['q']['correct']; ok=correct is not None and val.lower()==correct.lower(); r['answers'][p]={'text':val,'ok':ok};
   if ok:
    if r['mode']=='cooperative': r['team']+=1
    else: r['players'][p]['score']+=1
  if op=='reveal': r['revealed']=True
  if op=='finish': r['revealed']=True; archive(r); r['finished']=True
  reveal=closed(r)
  if reveal: archive(r)
  q=dict(r['q']) if r['q'] else None
  if q and not reveal: q.pop('correct'); q.pop('reference')
  return {'host':p==r['host'],'players':list(r['players'].values()),'round':r['round'],'q':q,'remaining':None if not r.get('deadline') else max(0,int(r['deadline']-time.time()+.999)),'revealed':reveal,'submitted':p in r['answers'],'count':len(r['answers']),'team':r['team'],'mode':r['mode'],'finished':r['finished'],'history':r['history'] if r['finished'] else [],'answers':r['history'][-1]['answers'] if reveal and r['history'] else []}
if __name__=='__main__': ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8000'))),Handler).serve_forever()
