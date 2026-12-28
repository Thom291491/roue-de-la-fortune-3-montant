from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json, os, random, threading, unicodedata, re
ROOT = Path(__file__).resolve().parent
PUZZLES = json.loads((ROOT / 'enigmes.json').read_text(encoding='utf-8'))
WEDGES = [100, 200, 300, 500, 750, 1000, 'BANQUEROUTE', 'PASSE']
VOWELS = set('AEIOUY')
lock = threading.RLock()

def norm(text):
    text = unicodedata.normalize('NFD', str(text).upper())
    return re.sub(r'[^A-Z ]', '', ''.join(c for c in text if unicodedata.category(c) != 'Mn')).strip()

def fresh(players=None):
    players = players or ['Thomas', 'Méline', 'Séverine', 'Jérôme', 'Élodie', 'Jérôme Martel']
    return dict(players=players, round=0, turn=0, scores=[0]*len(players), banks=[0]*len(players),
                letters=[], pending=None, spin_index=None, spin_seq=0, phase='spin',
                message=players[0]+' commence !', sound='none', sound_seq=0, light='none', light_seq=0)
s = fresh()

def event(sound=None, light=None):
    if sound:
        s['sound'] = sound
        s['sound_seq'] += 1
    if light:
        s['light'] = light
        s['light_seq'] += 1

def next_turn():
    s['turn'] = (s['turn'] + 1) % len(s['players'])
    s['pending'] = None
    s['phase'] = 'spin'

def solve():
    s['phase'] = 'result'
    s['pending'] = None
    s['scores'] = [a+b for a,b in zip(s['scores'],s['banks'])]
    s['message'] = s['players'][s['turn']] + ' a résolu l’énigme !'
    event(sound='win')  # Aucun effet lumineux victoire

def view():
    puzzle = PUZZLES[s['round']]
    answer = norm(puzzle['phrase'])
    masked = ''.join(c if c == ' ' or c in s['letters'] or s['phase'] in ('result','done') else '□' for c in answer)
    return dict(round=s['round']+1, total=len(PUZZLES), category=puzzle['category'], masked=masked,
                players=s['players'], turn=s['turn'], scores=s['scores'], banks=s['banks'],
                letters=s['letters'], pending=s['pending'], spin_index=s['spin_index'],
                spin_seq=s['spin_seq'], phase=s['phase'], message=s['message'],
                sound=s['sound'], sound_seq=s['sound_seq'], light=s['light'], light_seq=s['light_seq'])

def apply(body):
    action = body.get('action')
    if action in ('reset','configure'):
        players = body.get('players') if action == 'configure' else s['players']
        if not isinstance(players,list) or not 2 <= len(players) <= 12 or any(not isinstance(x,str) or not x.strip() or len(x)>30 for x in players):
            raise ValueError('Indiquez entre 2 et 12 prénoms')
        s.clear(); s.update(fresh([x.strip() for x in players])); return
    if s['phase'] == 'done': raise ValueError('Partie terminée')
    if action == 'next':
        if s['phase'] != 'result': raise ValueError('Résolvez d’abord l’énigme')
        if s['round']+1 >= len(PUZZLES):
            s['phase']='done'; s['message']='Partie terminée !'; return
        s['round']+=1; s['letters']=[]; s['banks']=[0]*len(s['players'])
        s['pending']=None; s['spin_index']=None; s['phase']='spin'
        s['turn']=(s['turn']+1)%len(s['players']); s['message']='Nouvelle énigme !'; return
    if s['phase'] == 'result': raise ValueError('Énigme déjà résolue')
    if action == 'pass': next_turn(); s['message']='Tour suivant'; return
    if action == 'spin':
        if s['phase'] != 'spin': raise ValueError('Choisissez d’abord une lettre')
        idx=random.randrange(len(WEDGES)); w=WEDGES[idx]
        s['spin_index']=idx; s['spin_seq']+=1
        if w == 'BANQUEROUTE':
            s['banks'][s['turn']]=0; next_turn(); s['message']='Banqueroute ! Gains de manche perdus.'; event('bad','bankrupt')
        elif w == 'PASSE':
            next_turn(); s['message']='Passe ! Tour suivant.'; event('spin','spin')
        else:
            s['pending']=w; s['phase']='consonant'; s['message']=str(w)+' € par consonne. Choisissez une lettre.'; event('spin','spin')
        return
    if action == 'letter':
        letter=norm(body.get('letter',''))
        if len(letter)!=1 or letter in s['letters']: raise ValueError('Lettre invalide ou déjà jouée')
        is_vowel=letter in VOWELS
        if s['phase']=='spin' and is_vowel:
            if s['banks'][s['turn']]<250: raise ValueError('Il faut 250 € dans la manche')
            s['banks'][s['turn']]-=250
        elif s['phase']=='consonant' and not is_vowel: pass
        else: raise ValueError('Tournez la roue pour une consonne, ou achetez une voyelle')
        amount=s['pending'] if not is_vowel else 0
        s['letters'].append(letter)
        answer=norm(PUZZLES[s['round']]['phrase']); count=answer.count(letter)
        if count==0:
            next_turn(); s['message']='Pas de '+letter+'. Tour suivant.'; event('bad','bad')
        else:
            s['banks'][s['turn']]+=count*amount
            s['pending']=None; s['phase']='spin'
            s['message']=letter+' apparaît '+str(count)+' fois !'; event('good','good')
            if all(c==' ' or c in s['letters'] for c in answer): solve()
        return
    if action == 'solve':
        answer=norm(body.get('answer',''))
        if not answer: raise ValueError('Saisissez une proposition')
        if answer==norm(PUZZLES[s['round']]['phrase']): solve()
        else: next_turn(); s['message']='Mauvaise réponse. Tour suivant.'; event('bad','bad')
        return
    raise ValueError('Action inconnue')

class H(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send_data(self,obj,status=200,typ='application/json'):
        data=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type',typ+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        pages={'/':'public.html','/phone':'phone.html','/test_bluetooth':'test_bluetooth.html'}
        if self.path in pages:
            return self.send_data((ROOT/pages[self.path]).read_bytes(),typ='text/html')
        if self.path=='/api/state':
            with lock: return self.send_data(view())
        return self.send_data({'error':'Introuvable'},404)
    def do_POST(self):
        if self.path!='/api/action': return self.send_data({'error':'Introuvable'},404)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n<0 or n>4096: raise ValueError('Requête trop longue')
            body=json.loads(self.rfile.read(n))
            with lock:
                apply(body)
                return self.send_data(view())
        except (ValueError,TypeError,KeyError,json.JSONDecodeError) as exc:
            return self.send_data({'error':str(exc)},400)

if __name__=='__main__':
    ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8765'))),H).serve_forever()
