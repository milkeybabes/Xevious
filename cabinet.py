"""Cabinet flow: MAIN $049B-$068B, $0C48-$0DC4, $1143-$127F.
Gameplay engine stays unchanged in direct diagnostic mode. The cabinet
controller owns persistent player records, credit accounting and foreground screens.
"""
from dataclasses import dataclass
from pathlib import Path
import json
from core import Game
from cabinet_data import ROM_high_score_tbl_normal

TITLE_TICKS=64+16+136+16+512
READY_TICKS=160
RESTART_TICKS=64
OVER_TICKS=128
TABLE_TICKS=512
NAME_TICKS=128*32

def next_area(area): return 7 if area==16 else area+1

def checkpoint(area,counter):
    # MAIN $0593: unsigned subtraction, compare with 54 ($36).
    return next_area(area) if (((counter>>8)-14)&255)<54 else area

@dataclass
class PlayerRecord:
    area:int=1
    score:int=0
    ships:int=3  # includes next ship, decremented on entry
    ai:int=0
    ship_number:int=1
    bonus:int=20000


def default_scores():
    t=ROM_high_score_tbl_normal
    return [(int(bytes(t[i:i+3]).hex())*10,list(t[i+3:i+13])) for i in range(0,80,16)]

class Cabinet:
    def __init__(self,assets,*,area=1,fix=False,air=True,invincible=False,lives=3,score_file=None):
        self.assets=assets; self.start_area=area; self.fix=fix; self.air=air; self.invincible=invincible; self.lives=lives
        self.score_file=Path(score_file) if score_file else None
        self.scores=default_scores()
        if self.score_file:
            try:
                raw=json.loads(self.score_file.read_text())
                if len(raw)==5 and all(isinstance(n,int) and n>=0 and len(name)==10 and all(isinstance(x,int) and 0<=x<512 for x in name) for n,name in raw):
                    self.scores=sorted([(n,list(name)) for n,name in raw],key=lambda entry: entry[0],reverse=True)
            except (OSError,ValueError,TypeError): pass
        self.high=max(s[0] for s in self.scores)
        self.reset()
    def reset(self):
        self.credits=0; self.frame=0; self.players=[]; self.current=0; self.events=[]; self.demo_dir=8; self.previous_fire=False
        self.last_scores=(0,)  # Score display survives attract mode, not cabinet reset.
        self.entry_index=-1; self.entry_pos=0; self.entry_char=36; self.entry_lower=False
        self.game=Game(self.assets,self.start_area,fix=self.fix,air=self.air,invincible=self.invincible)
        self.game.cabinet_managed=True
        self._state('title'); self.attract_index=0
    def _state(self,state):
        self.state=state; self.age=0
    def coin(self):
        self.credits=min(99,self.credits+1)
        if self.state in ('title','demo','table'):
            self._state('credit'); self.events.append('silence')
        self.events.append('coin')
    def start(self,count):
        if self.state!='credit' or count not in (1,2) or self.credits<count: return False
        self.credits-=count
        self.last_scores=(0,)*count
        self.players=[PlayerRecord(area=self.start_area,ships=self.lives) for _ in range(count)]
        self.current=0; self._begin_turn(); return True
    def _new_game(self,area,demo=False):
        seed=self.game.rng.seed
        self.game=Game(self.assets,area,fix=self.fix,air=self.air,invincible=self.invincible and not demo)
        self.game.cabinet_managed=True; self.game.rng.seed=seed
    def _begin_turn(self):
        p=self.players[self.current]; p.ships-=1
        self._new_game(p.area)
        c=self.game.combat; c.score=p.score; c.lives=p.ships; c.ai=p.ai; c.ship_number=p.ship_number
        self._state('play'); self.events.append('music_start')
    def _demo(self):
        self._new_game(1,True); self.demo_dir=8; self._state('demo'); self.events.append('silence')
    def _finish_turn(self):
        c=self.game.combat; p=self.players[self.current]
        p.area=checkpoint(self.game.terrain.area,self.game.terrain.counter)
        p.score=c.score; p.ships=c.lives; p.ship_number=c.ship_number+1
        # $0C34: DSWB difficulty reduction, normal difficulty index 0.
        p.ai=max(0,c.ai-0x10)
        self.events.append('silence'); self._state('restart')
    def _switch_or_end(self):
        other=1-self.current
        if other<len(self.players) and self.players[other].ships>0:
            self.current=other; self._begin_turn()
        elif self.players[self.current].ships>0: self._begin_turn()
        else: self._state('final_over')
    def _after_restart(self):
        if self.players[self.current].ships>0: self._switch_or_end(); return
        score=self.players[self.current].score
        rank=next((i for i,(n,_) in enumerate(self.scores) if score>=n),None)
        if rank is not None:
            self.scores.insert(rank,(score,[36]*10)); self.scores.pop()
            self.entry_index=rank; self.entry_pos=0; self.entry_char=36; self.entry_lower=False; self.previous_fire=True
            self._state('entry'); self.events.append('highest_score' if rank==0 else 'high_score')
        elif len(self.players)==2: self._state('player_over')
        else: self._state('final_over')
    def test_highscore(self,kind):
        """Diagnostic: enter via the real ranking path, using an isolated table."""
        if kind not in ('normal','top'): raise ValueError(kind)
        self.score_file=None; self.scores=default_scores(); self.high=self.scores[0][0]
        self.reset(); self.coin(); self.start(1)
        score=27500 if kind=='normal' else 45000
        p=self.players[0]; p.score=score; p.ships=0
        self.game.combat.score=score; self.game.combat.lives=0
        self.high=max(self.high,score); self.events=[]
        self._after_restart()
    def _finish_name(self):
        if self.score_file:
            try:
                temp=self.score_file.with_suffix('.tmp'); temp.write_text(json.dumps(self.scores)); temp.replace(self.score_file)
            except OSError as e: print('High score save failed:',e)
        self.events.append('silence'); self._state('player_over' if len(self.players)==2 else 'final_over')
    def _name_step(self,direction,fire,bomb):
        name=self.scores[self.entry_index][1]
        self.entry_lower=bomb
        if fire and not self.previous_fire:
            name[self.entry_pos]=self.entry_char+(44 if bomb else 0)
            self.entry_pos+=1; self.entry_char=36
            if self.entry_pos==10: self._finish_name()
        elif self.age%8==0 and direction in (2,6):
            self.entry_char=10+(self.entry_char-10+(1 if direction==2 else -1))%27
            name[self.entry_pos]=self.entry_char
        if self.state=='entry' and self.age>=NAME_TICKS: self._finish_name()
        self.previous_fire=fire
    def _bonus(self):
        p=self.players[self.current]; c=self.game.combat
        # Standard bonus schedule: 20K, 60K and each subsequent 60K.
        if c.score>=p.bonus:
            c.lives+=1; interval=70000 if self.lives==5 else 60000
            p.bonus=interval if p.bonus==20000 else p.bonus+interval
            self.events.append('extra_solvalou')
        p.score=c.score; p.ships=c.lives; self.high=max(self.high,c.score)
    def step(self,direction=8,fire=False,bomb=False):
        # Events from coin/start are consumed by caller before step.
        self.events=[]; self.frame+=1; self.age+=1
        if self.state=='title':
            if self.age>=TITLE_TICKS: self._demo()
        elif self.state=='table':
            if self.age>=TABLE_TICKS: self._demo()
        elif self.state=='demo':
            g=self.game
            if not g.combat.death:
                if self.age%16==0:
                    while True:
                        n=g.rng.next()&15
                        if n<9: self.demo_dir=n; break
                # MAIN $1622/$179B/$185B: random direction, shot, bomb.
                fire=(g.rng.next()&15)==0
                bomb=g.rng.next()==0 if g.combat.bomb is None and not g.combat.bomb_pending else False
            else: fire=bomb=False
            g.step(self.demo_dir,fire,bomb); g.combat.score=0
            if g.combat.turn_ended:
                self.attract_index+=1
                self._state('table' if self.attract_index%2 else 'title')
        elif self.state=='play':
            self.game.step(direction,fire,bomb); self.events.extend(self.game.combat.events); self._bonus()
            if self.game.combat.turn_ended: self._finish_turn()
        elif self.state=='restart' and self.age>=RESTART_TICKS: self._after_restart()
        elif self.state=='entry': self._name_step(direction,fire,bomb)
        elif self.state=='player_over' and self.age>=OVER_TICKS: self._switch_or_end()
        elif self.state=='final_over' and self.age>=OVER_TICKS:
            self.last_scores=tuple(p.score for p in self.players)
            self.current=0; self.players=[]; self.attract_index=0
            self._state('credit' if self.credits else 'title')
    def trace(self):
        return (self.frame,*self.game.trace()[1:],self.state,self.current+1,self.credits,self.game.frame)
