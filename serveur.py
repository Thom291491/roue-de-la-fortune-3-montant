from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import json,random,time,threading,os
R=Path(__file__).resolve().parent;Q=json.loads((R/'questions.json').read_text(encoding='utf-8'));L=threading.RLock()
def new(names=None):
 names=names or ['Thomas','Méline','Séverine','Jérôme'];return dict(names=names,scores=[0]*len(names),order=random.sample(range(len(Q)),len(Q)),asked=0,phase='question',buzzer=None,votes={},deadline=time.time()+30,sound='none',sound_seq=0,light='gold',light_seq=0)
s=new()
def event(sound=None,light=None):
 if sound:s['sound']=sound;s['sound_seq']+=1
 if light:s['light']=light;s['light_seq']+=1
def stage():return min(2,s['asked']//10)
def tick():
 if s['phase'] in ('question','buzzed') and time.time()>=s['deadline']:
  s['phase']='reveal';s['deadline']=None;event('bankrupt','bankrupt')
def state():
 tick();q=Q[s['order'][min(s['asked'],499)]];return dict(names=s['names'],scores=s['scores'],asked=s['asked'],stage=stage()+1,phase=s['phase'],question=q['question'],answer=q['answer'] if s['phase'] in ('reveal','resolved','done') else None,category=q['category'],buzzer=s['buzzer'],votes=[int(x) for x in s['votes']],remaining=max(0,int(s['deadline']-time.time()+.999)) if s['deadline'] else 0,sound=s['sound'],sound_seq=s['sound_seq'],light=s['light'],light_seq=s['light_seq'])
def act(b):
 tick();a=b.get('action')
 if a=='configure':
  names=b.get('names')
  if not isinstance(names,list) or not 2<=len(names)<=12 or any(not isinstance(n,str) or not n.strip() or len(n)>30 for n in names):raise ValueError('2 à 12 noms valides nécessaires')
  s.clear();s.update(new([n.strip() for n in names]));event(light='gold');return
 if a=='buzz':
  i=b.get('player')
  if type(i)!=int or not 0<=i<len(s['names']) or s['phase']!='question':raise ValueError('Buzzer indisponible pour cette question')
  s['buzzer']=i;s['phase']='buzzed';s['deadline']=time.time()+10;event(light='spin');return
 if a=='reveal':
  if s['phase']!='buzzed':raise ValueError('Aucun buzzer actif')
  s['phase']='reveal';s['deadline']=None;return
 if a=='vote':
  i=b.get('player');yes=b.get('yes')
  if s['phase']!='reveal' or s['buzzer'] is None or type(i)!=int or not 0<=i<len(s['names']) or i==s['buzzer'] or i in s['votes'] or type(yes)!=bool:raise ValueError('Vote indisponible ou déjà enregistré')
  s['votes'][i]=yes
  if len(s['votes'])==len(s['names'])-1:
   good=sum(s['votes'].values())>len(s['votes'])/2
   if good:s['scores'][s['buzzer']]+=stage()+1
   s['phase']='resolved';event('good' if good else 'bad','good' if good else 'bad')
  return
 if a=='next':
  if s['phase'] not in ('resolved','reveal') or (s['phase']=='reveal' and s['buzzer'] is not None):raise ValueError('Attendez les votes ou la fin du temps')
  s['asked']+=1
  if s['asked']>=30:s['phase']='done';event('win','gold');return
  s['phase']='question';s['buzzer']=None;s['votes']={};s['deadline']=time.time()+(20 if stage()==2 else 30);event('spin','gold');return
 raise ValueError('Action inconnue')
class H(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def send(self,data,status=200,typ='application/json'):
  if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
  self.send_response(status);self.send_header('Content-Type',typ+'; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self):
  p=self.path.split('?')[0]
  if p in ('/','/phone','/lights'):return self.send((R/({'/':'public.html','/phone':'phone.html','/lights':'lights.html'}[p])).read_bytes(),typ='text/html')
  if p=='/api/state':
   with L:return self.send(state())
  if p[1:] in ('spin.mp3','good.mp3','bad.mp3','bankrupt.mp3','win.mp3') and (R/p[1:]).is_file():return self.send((R/p[1:]).read_bytes(),typ='audio/mpeg')
  return self.send({'error':'Introuvable'},404)
 def do_POST(self):
  if self.path!='/api/action':return self.send({'error':'Introuvable'},404)
  try:
   n=int(self.headers.get('Content-Length','0'))
   if not 1<=n<=8192:raise ValueError('Requête invalide')
   b=json.loads(self.rfile.read(n))
   with L:act(b);return self.send(state())
  except (ValueError,TypeError,KeyError) as e:return self.send({'error':str(e)},400)
if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8765'))),H).serve_forever()
