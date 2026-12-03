"""Early flying-object handlers translated from MAIN $2000-$2294, $340D.
Original table selection, fixed point and integer angle lookup; no guessed paths.
"""
from combat import Object, shadow

def s8(n): return ((n+128)&255)-128

def overlap(a,b,wy,wx):
    ax,ay=shadow(a.x,a.y); bx,by=shadow(b.x,b.y)
    return ((ay-by-wy)&255)+2*wy>255 and ((bx-ax-wx)&255)+2*wx>255

class Air:
    SUPPORTED={8,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,0x55,0x56}
    def __init__(self,combat,assets):
        self.c=combat; self.g=combat.game
        self.tables=assets.tables; self.objects={}; self.bullets={}; self.count=0; self.offset=0; self.untranslated=set(); self.spawned=0; self.requests={}
    def select(self,index):
        if not -32<=index<128: raise ValueError(f'Enemy selection index outside original table: {index}')
        self.count,self.offset=self.tables['enemy_selection'][index+32]
    def angle(self,x,y):
        x,y=s8(x),s8(y); a,b=abs(x),abs(y)
        ratio=(min(a,b)*256//max(a,b)) if a or b else 256
        d=self.tables['angle'][ratio>>3]
        if b>a: d=64-d
        if x<0: d=128-d
        if y<0: d=-d
        return d&255
    def vector(self,o,table,angle=None):
        p=self.g.player
        if angle is None: angle=self.angle((p.x>>8)-(o.x>>8),(p.y>>8)-(o.y>>8))
        i=((angle+4)&255)>>3
        o.dy,o.dx=map(s8,self.tables['velocities'][str(table)][i])
    def random_y(self,avoid=False):
        while True:
            n=self.g.rng.next()&31
            if n<25 and (not avoid or ((n+3-(self.g.player.y>>8)-8)&255)+16<=255): return (n+3)<<8
    def spawn(self,slot,k):
        if 18<=k<=23:
            x=((self.g.rng.next()&15)+5)<<8; y=self.random_y()+256
            o=Object(slot,k,x,y,0x0c,0x24,{18:100,19:200,20:150,21:300,22:600,23:1500}[k],attr=0x83,phase='teleport',timer=255,dx=16,dy=0)
            self.objects[slot]=o; self.spawned+=1; self.c.sound('teleport'); return
        if k in (0x55,0x56,24):
            y=self.random_y(k!=24)
            o=Object(slot,k,0,y,0x13 if k==24 else 0xa0,self.c.pulse(),1000 if k==24 else 150,attr=0x80 if k==24 else 0,dx=48 if k==24 else 0,dy=0,timer=0)
            if k==24: o.timer=(self.g.rng.next()&31)+32
            else: self.vector(o,0x3db3)
            self.objects[slot]=o; self.spawned+=1; return
        y=self.random_y(k in (10,11,14,17)); x=0x2800 if k==14 else 0
        code,pts={8:(0,10),10:(8,30),11:(8,30),12:(0x28,70),13:(0x28,100),14:(0x28,100),15:(0x10,50),16:(0x20,300),17:(1,700)}[k]
        o=Object(slot,k,x,y,code,self.c.pulse(),pts,attr=0x80 if k==8 else 0)
        self.vector(o,0x3d73 if k==8 else 0x3df3 if k==15 else 0x3e33)
        if k in (16,17):
            self.vector(o,0x3df3 if k==16 else 0x3db3)
            o.mask=self.c.masks.get(13 if k==16 else 12,0)
            r=self.g.rng.next(); o.timer=(r+63+48)&255 if k==16 else r&o.mask
        if k==15: o.timer=(self.g.rng.next()&63)+64
        if k in (12,13,14):
            r=self.g.rng.next(); o.mask=self.c.masks.get(11,0)&r; o.timer=(r+1)&255
        self.objects[slot]=o; self.spawned+=1
    def bullet(self,o,angle=None):
        for slot in range(0x27,0x3a):
            if slot not in self.bullets:
                b=Object(slot,6,o.x,o.y,0x1e,0x25,0,attr=0x80)
                self.vector(b,0x3df3 if angle is None else 0x3db3,angle); self.bullets[slot]=b; break
    @staticmethod
    def move(o):
        o.x=(o.x+2*o.dx)&65535; o.y=(o.y+2*o.dy)&65535
        return (((o.x>>8)+1)&255)<0x29 and o.y>>8<0x1f
    def step_later(self,o):
        # $23A8/$2487/$2567-$2684; byte timers and original animation tables.
        k=o.kind; p=self.g.player; c=self.c
        close=((p.y>>8)-(o.y>>8)+4)&255<8
        if o.phase=='teleport':
            o.timer=(o.timer+1)&255
            if o.timer==8: o.x=(o.x+256)&65535; o.y=(o.y-256)&65535
            if o.timer<20:
                i=o.timer>>2; o.code,o.attr=self.tables['teleport'][i]; o.attr+=4*(o.timer&3)
                o.x=(o.x-2*self.g.terrain.delta)&65535
                return True
            o.phase='active'; o.code=0x12 if k in (22,23) else 0x11; o.attr=0x80
            if k in (18,20,22): o.timer=(self.g.rng.next()&(255 if k==18 else 63))+1
            if k in (20,21,22,23): self.vector(o,0x3df3)
            return True
        if o.phase=='self_explode':
            o.timer=(o.timer+1)&255
            if o.timer>=20: return False
            if o.timer==16: o.x=(o.x-256)&65535; o.y=(o.y+256)&65535
            i=o.timer>>2; o.code,o.attr=self.tables['self_explosion'][i]; o.attr+=4*(o.timer&3)
            o.x=(o.x-2*self.g.terrain.delta)&65535
            return True
        if k>=18:
            if k in (18,20,22): o.timer=(o.timer-1)&255; shoot=not o.timer
            else: shoot=close
            if shoot:
                if k in (22,23):
                    a=self.angle((p.x>>8)-(o.x>>8),(p.y>>8)-(o.y>>8)); start=(a-32)&0xf8
                    for n in range(5): self.bullet(o,(start+16*n)&255)
                else: self.bullet(o)
                o.phase='self_explode'; o.timer=255; return True
            o.color=0x26+((self.g.frame>>3)&3)
        else:
            if o.mode==0:
                if k==16:
                    o.timer=(o.timer-1)&255; trigger=not o.timer
                else: trigger=close
                if trigger:
                    o.mode=1; o.turn=0
                    if k==16:
                        o.anim=1 if (p.y>>8)<(o.y>>8) else -1; o.timer=1; c.fire_timer(o)
                    else:
                        o.dy=2 if (p.y>>8)<(o.y>>8) else -2; o.anim=0; o.timer=255
                    return True
                if k==17: c.fire_timer(o)
            else:
                c.fire_timer(o); o.turn+=1
                if o.turn<56: o.code=(0x20 if k==16 else 1)+(o.turn>>3)
                o.dy+=o.anim; o.dx-=2
            o.color=c.pulse()
        return self.move(o)
    def step(self,incoming=(),barriers=()):
        if not self.g.air_enabled: return
        c=self.c; f=self.g.frame
        # MAIN $33B3 assigns types to six slots. Active handlers continue until removal.
        if not self.g.terrain.disabled and not c.game_over:
            for slot,k in list(self.requests.items()):
                if slot not in self.objects:
                    if k in self.SUPPORTED: self.spawn(slot,k)
                    else: self.untranslated.add(k)
                    del self.requests[slot]
            for i in range(min(6,self.count)):
                slot=0x3a+i; k=self.tables['flying_types'][self.offset+i]
                if slot not in self.objects:
                    if k in self.SUPPORTED: self.spawn(slot,k)
                    elif k: self.untranslated.add(k)
        for i,s in enumerate(c.shots):
            if s is None or s.phase=='reflected': continue
            for o in self.objects.values():
                if o.phase=='active' and overlap(s,o,16,8):
                    o.phase='air_explode'; o.age=0; c.score+=o.points; c.sound('flying_enemy_hit'); c.shots[i]=None
        c.reflect_bacura(incoming,barriers)
        for slot,o in list(self.objects.items()):
            k=o.kind
            if o.phase=='air_explode':
                if k==8:
                    if o.age>=8: del self.objects[slot]; continue
                    o.code=4+o.age//2
                else:
                    if o.age>=20: del self.objects[slot]; continue
                    if o.age==8: o.x=(o.x-256)&65535; o.y=(o.y+256)&65535
                    o.code,sz=((0x70,0),(0x71,0),(0x74,3),(0x78,3),(0x7c,3))[o.age//4]
                    o.color=7; o.attr=sz+4*(o.age&3)
                o.age+=1
            elif k in (0x55,0x56):
                p=self.g.player; d=((p.y>>8)-(o.y>>8)+6)&255
                if o.mode==0 and d<12:
                    o.mode=1 if d<6 else 2
                    if k==0x55: self.bullet(o)
                if o.mode:
                    o.timer=(o.timer+1)%12; i=o.timer>>1
                    o.code=0xa5-i if o.mode==1 else 0xa0+i
                    o.dy+=1 if o.mode==1 else -1
                o.color=c.pulse()
            elif k==24:
                o.timer=(o.timer-1)&255
                if not o.timer:
                    for n in range(16): self.bullet(o,n*16)
                    c.sound('garu_zakato'); del self.objects[slot]
                    for i,(dx,dy) in enumerate(((32,0),(0,32),(-32,0),(0,-32))):
                        ss=slot+1+i
                        if ss<64 and ss not in self.objects:
                            self.objects[ss]=Object(ss,9,o.x,o.y,0x15,0x26,500,attr=0x80,dx=dx,dy=dy)
                    continue
                o.color=0x26+((f>>3)&3)
            elif k==9:
                p=self.g.player
                o.dx+=2*((p.x>>8)>(o.x>>8))-2*((p.x>>8)<(o.x>>8)); o.dy+=2*((p.y>>8)>(o.y>>8))-2*((p.y>>8)<(o.y>>8)); o.attr=0x80+(f&12)
            elif 16<=k<=23:
                if not self.step_later(o): del self.objects[slot]
                continue
            elif k in (10,11):
                d=((self.g.player.y>>8)-(o.y>>8)-2)&255
                if o.anim<0 and d+4>255:
                    if k==11: self.bullet(o)
                    o.anim=0 if d<2 else 1; o.timer=0
                    # carry after adding 4: result is 0..3; subtract 2 selects side
                    o.anim=0 if ((d+4)&255)<2 else 1
                if o.anim>=0:
                    o.timer=(o.timer+1)&255; n=(o.timer>>1)&7
                    o.code=(8+n) if o.anim==0 else (15-n)
                    o.dy+=1 if o.anim==0 else -1
                o.color=c.pulse()
            elif k==15:
                o.color=c.pulse()
                if o.anim<0:
                    o.timer=(o.timer-1)&255
                    if not o.timer: self.bullet(o); o.anim=0
                if o.anim==0:
                    o.timer+=1; n=(o.timer>>2)&15
                    if n==7:
                        p=self.g.player; a=self.angle((p.x>>8)-(o.x>>8),(p.y>>8)-(o.y>>8)); self.vector(o,0x3db3,(a+128-4)&255); o.anim=1
                    else:
                        o.code=0x10+n; o.x=(o.x-2*self.g.terrain.delta)&65535
                        continue
            elif k in (12,13,14):
                if f&7==0:
                    o.timer=(o.timer-1)&255
                    if not o.timer:
                        o.timer=(self.g.rng.next()&o.mask)+1
                        self.vector(o,0x3e33,self.g.rng.next()-4 if k==12 else None); self.bullet(o)
                o.code=0x28+(f&3); o.color=c.pulse()
            elif k==8:
                o.code=(f>>1)&3; o.color=0x26+((f>>3)&3)
            if not self.move(o): del self.objects[slot]
        for slot,b in list(self.bullets.items()):
            b.color=0x25+((f>>1)&3)
            if not self.move(b): del self.bullets[slot]
        if not c.death and not c.game_over and not self.g.invincible:
            if any(o.phase in ('active','bacura') and overlap(self.g.player,o,8,4) for o in (*self.objects.values(),*self.bullets.values(),*(g for g in c.ground.values() if g.phase=='bacura'))): c.kill_player()
    def sprites(self):
        for o in (*self.bullets.values(),*self.objects.values()): yield o.sprite()
