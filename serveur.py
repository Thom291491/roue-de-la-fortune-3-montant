from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import json,os,random,threading,time,unicodedata,re
ROOT=Path(__file__).resolve().parent
PUZZLES=json.loads((ROOT/'enigmes.json').read_text(encoding='utf-8'))
PLAYERS=['Séverine','Jérôme','Thomas']
WEDGES=[100,200,300,500,750,1000,'BANQUEROUTE','PASSE']
VOWELS=set('AEIOUY')
lock=threading.RLock()
def norm(s):
 s=unicodedata.normalize('NFD',s.upper())
 return re.sub(r'[^A-Z ]','', ''.join(c for c in s if unicodedata.category(c)!='Mn')).strip()
def new_state():
 return {'puzzle':0,'turn':0,'total':[0,0,0],'bank':[0,0,0],'used':[],'spin':None,'spin_id':0,'angle':0,'phase':'spin','solved':False,'done':False,'message':'Séverine commence !'}
s=new_state()
def next_turn():
 s['turn']=(s['turn']+1)%3;s['spin']=None;s['phase']='spin'
def view():
 cat,answer=PUZZLES[s['puzzle']];a=norm(answer)
 masked=''.join(c if c==' ' or c in s['used'] or s['solved'] else '_' for c in a)
 return {'puzzle':s['puzzle']+1,'total_puzzles':len(PUZZLES),'category':cat,'masked':masked,'players':PLAYERS,'turn':s['turn'],'total':s['total'],'bank':s['bank'],'used':s['used'],'spin':s['spin'],'spin_id':s['spin_id'],'angle':s['angle'],'phase':s['phase'],'solved':s['solved'],'done':s['done'],'message':s['message'],'wedges':WEDGES}
def apply(a,body):
 if a=='reset':s.clear();s.update(new_state());return
 if s['done']:raise ValueError('Partie terminée')
 if a=='next':
  if not s['solved']:raise ValueError('Résoudre d’abord l’énigme')
  if s['puzzle']==len(PUZZLES)-1:s['done']=True;s['message']='Partie terminée !';return
  s['puzzle']+=1;s['used']=[];s['solved']=False;s['bank']=[0,0,0];s['spin']=None;s['phase']='spin';s['turn']=(s['turn']+1)%3;s['message']='Nouvelle énigme !';return
 if s['solved']:raise ValueError('Énigme déjà résolue')
 if a=='pass':next_turn();s['message']='Tour suivant';return
 if a=='spin':
  if s['phase']!='spin':raise ValueError('Choisissez d’abord une lettre')
  idx=random.randrange(len(WEDGES));result=WEDGES[idx];s['spin_id']+=1
  target=(360-(idx*45+22.5))%360
  delta=(target-s['angle']%360)%360
  s['angle']+=1440+delta;s['spin']=result
  if result=='BANQUEROUTE':s['bank'][s['turn']]=0;next_turn();s['message']='💥 Banqueroute ! Gains de la manche perdus.'
  elif result=='PASSE':next_turn();s['message']='⛔ Passe ! Tour suivant.'
  else:s['phase']='consonant';s['message']=f'{result} € par consonne. Choisissez une lettre.'
  return
 if a=='vowel':
  if s['phase']!='spin':raise ValueError('Terminez d’abord le tirage')
  if s['bank'][s['turn']]<250:raise ValueError('Il faut 250 € dans la manche')
  s['bank'][s['turn']]-=250;s['phase']='vowel';s['message']='Choisissez une voyelle';return
 if a=='letter':
  letter=norm(str(body.get('letter','')))
  if len(letter)!=1 or letter not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':raise ValueError('Lettre invalide')
  if letter in s['used']:raise ValueError('Lettre déjà jouée')
  if s['phase']=='consonant' and letter in VOWELS:raise ValueError('Choisissez une consonne')
  if s['phase']=='vowel' and letter not in VOWELS:raise ValueError('Choisissez une voyelle')
  if s['phase'] not in ('vowel','consonant'):raise ValueError('Tournez la roue ou achetez une voyelle')
  s['used'].append(letter);count=norm(PUZZLES[s['puzzle']][1]).count(letter)
  if count==0:next_turn();s['message']=f'Pas de {letter}. Tour suivant.'
  else:
   if s['phase']=='consonant':s['bank'][s['turn']]+=count*s['spin']
   s['phase']='spin';s['spin']=None;s['message']=f'{letter} apparaît {count} fois !'
   if all(c==' ' or c in s['used'] for c in norm(PUZZLES[s['puzzle']][1])):solve()
  return
 if a=='solve':
  answer=norm(str(body.get('answer','')))
  if not answer:raise ValueError('Saisissez une proposition')
  if answer==norm(PUZZLES[s['puzzle']][1]):solve()
  else:next_turn();s['message']='❌ Mauvaise réponse. Tour suivant.'
  return
 raise ValueError('Action inconnue')
def solve():
 s['solved']=True;s['phase']='solved';s['total']=[x+y for x,y in zip(s['total'],s['bank'])];s['message']=f'🎉 {PLAYERS[s["turn"]]} a résolu l’énigme !'
class H(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def send(self,body,status=200,typ='application/json'):
  data=body if isinstance(body,bytes) else json.dumps(body,ensure_ascii=False).encode('utf-8')
  self.send_response(status);self.send_header('Content-Type',typ+'; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.path == '/test_bluetooth':
   return self.send(
    (ROOT/'test_bluetooth.html').read_bytes(),
    typ='text/html'
   )
  if self.path in ('/', '/phone'):
   return self.send(
    (ROOT/('public.html' if self.path=='/' else 'phone.html')).read_bytes(),
    typ='text/html'
   )
  if self.path == '/api/state':
   with lock:
    return self.send(view())
  return self.send({'error':'Introuvable'},404)
 def do_POST(self):
  if self.path!='/api/action':return self.send({'error':'Introuvable'},404)
  try:
   n=int(self.headers.get('Content-Length','0'))
   if n<0 or n>2048:raise ValueError('Requête trop longue')
   body=json.loads(self.rfile.read(n))
   with lock:apply(body.get('action'),body);return self.send(view())
  except (ValueError,TypeError,KeyError,json.JSONDecodeError) as e:return self.send({'error':str(e)},400)
if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8765'))),H).serve_forever()
