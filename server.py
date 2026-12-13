import json,random,secrets,time,threading,os
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from pathlib import Path
os.chdir(Path(__file__).parent)
B=json.load(open('bank.json')); rooms={}; lock=threading.Lock()
class Handler(SimpleHTTPRequestHandler):
 def do_POST(self):
  try:
   a=json.loads(self.rfile.read(int(self.headers['Content-Length']))); op=self.path[5:]
   with lock: out=self.action(op,a)
   self.reply(out)
  except Exception as e: self.reply({'error':str(e)},400)
 def reply(self,x,status=200):
  b=json.dumps(x).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(b)
 def action(self,op,a):
  if op=='create':
   code=secrets.token_hex(3).upper(); rooms[code]={'players':{},'host':None,'q':None,'answers':{},'round':0,'team':0,'mode':'competitive'}; a['code']=code; op='join'
  r=rooms[a['code'].upper()]
  if op=='join':
   if len(r['players'])>=6: raise ValueError('Room full')
   p=secrets.token_urlsafe(18); r['players'][p]={'name':str(a['name'])[:30],'score':0}; r['host']=r['host'] or p; return {'code':a['code'].upper(),'token':p}
  p=a['token']; assert p in r['players'],'Invalid player'
  if op=='next':
   assert p==r['host'],'Host only'; kind=a['kind']; field={'Definition':'d','Significance':'s','Connection':'c'}.get(kind,'d'); item=random.choice(B); opts=[]; correct=None
   if kind=='Date recall':
    import re
    pool=[(x,re.search(r'\b(?:1[4-9]\d\d|20\d\d)\b',x['t'])) for x in B]; item,m=random.choice([(x,m) for x,m in pool if m]); correct=m.group(); prompt=item['t'].replace(correct,'____'); opts=[correct]+[str(int(correct)+i) for i in random.sample([-50,-20,-10,-5,5,10,20,50],3)]
   elif kind=='Full ID': prompt=item['t']
   else:
    prompt=item['t']; correct=item[field]; opts=[correct]+[x[field] for x in random.sample([x for x in B if x[field]!=correct],3)]
   random.shuffle(opts); r.update(q={'prompt':prompt,'kind':kind,'options':opts,'correct':correct,'reference':{k:item[k] for k in ('t','d','s','c')}},answers={},round=r['round']+1,mode=a['mode'],deadline=time.time()+int(a['seconds']),revealed=False)
  if op=='answer':
   assert r['q'] and a['round']==r['round'] and time.time()<r['deadline'] and not r['revealed'],'Round closed'; assert p not in r['answers'],'Already answered'; assert r['mode']!='cooperative' or r['q']['kind']=='Full ID' or not r['answers'],'Team already answered'; val=str(a['answer'])[:6000]; ok=val==r['q']['correct']; r['answers'][p]={'text':val,'ok':ok};
   if ok:
    if r['mode']=='cooperative': r['team']+=1
    else: r['players'][p]['score']+=1
  if op=='reveal':
   assert p==r['host'],'Host only'; r['revealed']=True
  reveal=bool(r['q']) and (r['revealed'] or time.time()>=r['deadline'] or len(r['answers'])==len(r['players']) or (r['mode']=='cooperative' and r['q']['kind']!='Full ID' and bool(r['answers'])))
  q=dict(r['q']) if r['q'] else None
  if q and not reveal: q.pop('correct'); q.pop('reference')
  return {'host':p==r['host'],'players':list(r['players'].values()),'round':r['round'],'q':q,'remaining':max(0,int(r.get('deadline',0)-time.time()+.999)),'revealed':reveal,'submitted':p in r['answers'],'count':len(r['answers']),'team':r['team'],'mode':r['mode'],'answers':[{'name':r['players'][k]['name'],**v} for k,v in r['answers'].items()] if reveal else []}
if __name__=='__main__':
 print('Open http://localhost:8000 — friends use your computer’s local IP address and port 8000.'); ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8000'))),Handler).serve_forever()
