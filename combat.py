"""V02: native weapon and ground-object subset from main/sub Z80 routines.
No invented flying enemies. Untranslated schedule events are counted, not simulated.
Coordinates are original 16-bit fixed-point, native screen orientation.
"""
from dataclasses import dataclass

PULSE=(7,8,9,10,11,10,9,8)
EXP=((0x60,0),(0x61,0),(0x64,3),(0x68,3),(0x6c,3),(0x62,0),(0x63,0))
SOL=(0xa8,0xa9,0xaa,0xab,0xae,0xb2,0xb6)
LOG=(0x2c,0x2d,0x2e,0x2f,0x2e,0x2d,0x2c)

def shadow(x,y):
    return (((x>>5)+8)&255,(0xef-(y>>5))&255)

def hit(x,y,ox,oy):
    # $1A3D: unsigned carry tests on sprite shadow bytes.
    tx,ty=shadow(x,y); sx,sy=shadow(ox,oy)
    return ((ty-sy-10)&255)+20>255 and ((sx-tx-5)&255)+10>255

def bacura_hit(x,y,ox,oy):
    # MAIN $19CB: sprite Y is an 8-bit value; sprite X is 9 bits
    # and the collision routine uses bits 8:1, not the low byte alone.
    _,sy=shadow(x,y); _,by=shadow(ox,oy)
    sx=(((x>>5)+8)&511)>>1
    bx=(((ox>>5)+8)&511)>>1
    return ((sy-by-24)&255)+32>255 and ((bx-sx-8)&255)+16>255

def native_xy(x,y,attr=0):
    px=(x>>5) if x<0x4000 else 0
    py=(y>>5) if y<0x2000 else 0
    return px-32,224-((0xef-py)&255)-1-16*bool(attr&2)

@dataclass
class Object:
    slot:int; kind:int; x:int; y:int; code:int; color:int; points:int
    attr:int=0; phase:str='active'; age:int=0; timer:int=0; anim:int=-1
    mask:int=0; center:int=-1; dx:int=8; dy:int=0; visual_offset:int=0
    path:tuple=(); path_index:int=0; vector_left:int=1; mode:int=0; turn:int=0
    @property
    def active(self): return self.phase in ('active','hidden','risen')
    def sprite(self): return self.code+((self.attr&128)<<1),self.color,self.attr,native_xy((self.x+self.visual_offset)&65535,self.y,self.attr)

class Schedule:
    """Pre-parsed area events; retain original source addresses for traces."""
    def __init__(self,areas,area):
        self.data=areas[area-1]; self.records=self.data['records']; self.index=0
        self.ptr=self.data['start']; self.end=self.data['end']; self.done=False
    def poll(self,row):
        if self.done or self.index>=len(self.records):
            if row==0x0d: self.done=True
            return None
        p,r,k,h,args=self.records[self.index]
        if r!=row: return None
        self.index+=1
        self.ptr=self.records[self.index][0] if self.index<len(self.records) else self.data['terminal']
        return r,k,h,tuple(args)

class Combat:
    def __init__(self,game,assets):
        self.game=game; self.areas=assets.areas; self.schedule=Schedule(self.areas,game.terrain.area)
        self.area_armed=False; self.area_log=[(0,game.terrain.area)]; self.bacura_count=0; self.bacura_pending=0; self.bacura_timer=0; self.unknown_events=set()
        self.ground={}; self.shots=[None]*3; self.shot_timer=1; self.bomb=None
        self.bomb_pending=0; self.score=0; self.lives=2; self.events=[]; self.spawn_log=[]; self.unsupported=0
        self.masks={}; self.stop_row=0x1f; self.ai=0; self.hits=0; self.fired=0; self.bombs=0
        self.cross_color=0x20; self.bomb_idle=0
        from air import Air
        self.air=Air(self,assets); self.slot15_points=0
        from boss import Genesis
        self.genesis=Genesis(self); self.death=0; self.game_over=False; self.ship_number=1; self.turn_ended=False
    def sound(self,name): self.events.append(name)
    def pulse(self): return PULSE[(self.game.frame>>3)&7]
    def add(self,slot,kind,y,code,color,points,**kw):
        if slot==15: self.slot15_points=points
        self.ground[slot]=o=Object(slot,kind,kw.pop('x',0),y,code,color,points,**kw)
        if self.game.fix and kind not in (1,0x2e,*range(0x35,0x41)) and self.game.terrain.delta==-8:
            # The first spawn tick of a descending terrain row is $xxF0.
            # Snap subsequent spawns to that row, then match the phase of
            # the *next* scroll shadow (the same frame as this sprite shadow).
            # For a fixed object, floor((x+offset)/32) + floor((counter+128)/32)
            # must stay constant. Complement the fractional phase to 31,
            # not 0: the old offset locked sprites to each other but made
            # them move on the opposite half-pixel tick from the background.
            t=self.game.terrain
            row_offset=(0xf0-(t.counter&255))&255
            next_counter=(t.counter+2*t.delta)&65535
            phase=31-((o.x+row_offset+next_counter+0x80)&31)
            o.visual_offset=row_offset+phase
        return o
    def timer(self,mask): return ((self.game.rng.next()&mask)+1)&255
    def spawn(self,row,k,h,args):
        self.spawn_log.append((self.game.frame,row,k,h,*args))
        if h in (8,9,11,12,13,16,17,22): self.masks[h]=args[0]; return
        if h==20: self.genesis.start(); return
        if h==21: self.genesis.stop(); return
        if h==10: self.stop_row=args[0]; return
        if h==2: self.air.select(((args[0]+128)&255)-128); return
        if h==3:
            self.ai=(self.ai+2)&255 # normal difficulty increment
            if self.ai>=128: self.ai-=64
            self.air.select(self.ai); return
        if h==5: self.air.count=self.air.offset=0; return
        if h==6: self.bacura_pending=args[0]; return
        if h==7: self.bacura_count=0; return
        if h==15:
            slot,y=args[0]//2,args[1]*32; m=self.masks.get(17,0)
            self.add(slot,k,y,0x3c,self.pulse(),800,mask=m,timer=self.timer(m),path=tuple(zip(args[3::2],args[4::2])))
            return
        if h==23:
            # Original treats the packed BCD thousands as a binary dividend.
            self.ai=(self.ai+min(16,int(str(self.score//1000),16)//self.ship_number))&255; return
        if h==0 and k in (0x0f,0x10,0x11,0x18):
            self.air.requests[args[0]//2]=k; return
        if h!=1:
            self.unsupported+=1; self.unknown_events.add(k)
            return
        slot,y=args[0]//2,args[1]*32
        if k==0x1e: self.add(slot,k,y,0x17,7,100)
        elif k==0x1f: self.add(slot,k,y,0x1f,self.pulse(),200)
        elif k==0x1d: self.add(slot,k,y,0,self.pulse(),2000,phase='hidden')
        elif k in (0x26,0x27,0x1b):
            m=self.masks.get(8 if k==0x1b else 9,0) if k!=0x27 else 0
            self.add(slot,k,y,0x27 if k==0x1b else 0x2c,self.pulse(),1000 if k==0x1b else 300,mask=m,timer=self.timer(m))
        elif k==0x2c: self.add(slot,k,y,0x4c,self.pulse(),200)
        elif k in (0x35,0x36,0x38,0x39,0x3a,0x3b,0x3c,0x3d,0x3e,0x3f,0x40):
            points,dx={0x35:(400,14),0x36:(600,8),0x38:(1000,14),0x39:(1500,8),0x3a:(2000,14),0x3b:(2500,14),0x3c:(10000,8),0x3d:(200,8),0x3e:(400,14),0x3f:(600,8),0x40:(2500,14)}[k]
            self.add(slot,k,y,0x4c,self.pulse(),points,dx=dx)
        elif k in (0x20,0x21):
            self.add(slot,k,y,0x48 if k==0x20 else 0x44,self.pulse(),0,attr=3,phase='outer')
            m=self.masks.get(8,0)
            self.add(slot+1,k,y-0x100,0x17 if k==0x20 else 0x27,7 if k==0x20 else self.pulse(),300 if k==0x20 else 2000,x=0x100,center=slot,mask=m,timer=self.timer(m) if k==0x21 else 0)
        elif k==0x2d:
            m=self.masks.get(16,0)
            for i,(x,dy) in enumerate(((0,0),(0x180,0x180),(0x180,-0x180),(0x300,0),(0x180,0))):
                self.add(slot+i,k,y+dy,0x2c if i<4 else 0x3a,self.pulse(),300 if i<4 else 2000,x=x,center=slot+4 if i<4 else -1,mask=m,timer=self.timer(m) if i<4 else 0)
        else: self.unsupported+=1; self.unknown_events.add(k)
    def schedule_step(self):
        event=self.schedule.poll(self.game.terrain.counter>>8)
        if event:
            row,k,h,args=event
            if k==0x54 and h==0:
                # $3398: reject out-of-range and positions too close to Solvalou.
                while True:
                    n=self.game.rng.next()&31
                    if n<25 and ((n+3-(self.game.player.y>>8)-8)&255)+16<=255: break
                self.add(args[0]//2,k,(n+3)<<8,0,0x0e,1000,phase='hidden')
                self.spawn_log.append((self.game.frame,row,k,h,*args))
            else: self.spawn(row,k,h,args)
    def area_step(self):
        # SUB $078B: wait until row != $0E, then wait until row == $0E.
        # The existing VRAM and all live objects survive the transition.
        t=self.game.terrain; row=t.counter>>8
        if not self.area_armed:
            if row!=0x0e: self.area_armed=True
        elif row==0x0e:
            t.area=7 if t.area==16 else t.area+1
            self.schedule=Schedule(self.areas,t.area)
            self.area_log.append((self.game.frame+1,t.area)); self.area_armed=False
    def bacura_step(self):
        # MAIN $33D0/$33E5: add one active Bacura slot every 60 ticks.
        if not self.game.air_enabled or self.game.terrain.disabled: return
        if self.bacura_pending:
            if not self.bacura_timer: self.bacura_timer=60
            else:
                self.bacura_timer-=1
                if not self.bacura_timer:
                    self.bacura_count+=1; self.bacura_pending-=1
        for slot in range(16,min(32,16+self.bacura_count)):
            if slot not in self.ground:
                self.add(slot,1,self.air.random_y()+256,0x20,0x2b,0,attr=0x82,dx=16,phase='bacura')
    def fire_timer(self,o):
        # MAIN $3271
        if self.game.frame&7==0:
            o.timer=(o.timer-1)&255
            if not o.timer:
                if self.game.air_enabled: self.air.bullet(o)
                o.timer=self.timer(o.mask)
    def domogram_step(self,o):
        # MAIN $2ED6: retain last vector after exhausting the script.
        if o.path_index<len(o.path):
            o.vector_left=(o.vector_left-1)&255
            if not o.vector_left:
                o.vector_left,i=o.path[o.path_index]; o.path_index+=1
                from air import s8
                o.dy,o.dx=map(s8,self.air.tables['domogram'][i])
        if o.anim<0 and o.x>>8<=self.stop_row and self.game.frame&7==0:
            o.timer=(o.timer-1)&255
            if not o.timer: o.anim=24
        if o.anim>0:
            o.anim-=1
            if o.anim==12:
                if self.game.air_enabled: self.air.bullet(o)
                o.timer=self.timer(o.mask)
            o.code=(0x3c,0x3d,0x3e,0x3f,0x3e,0x3d)[o.anim>>2]
            if not o.anim: o.anim=-1
        o.x=(o.x+2*o.dx)&65535; o.y=(o.y+2*o.dy)&65535
    def grobda_step(self,o):
        # MAIN $2B96-$2EBC, 48-frame reactions to crosshairs/bomb target.
        k=o.kind; p=self.game.player
        target=self.bomb[1] if self.bomb else None
        def near(x,y):
            return all(((a>>8)-(b>>8)+2)&255<4 for a,b in ((x,o.x),(y,o.y)))
        if o.mode==0:
            if k in (0x36,0x38,0x3a,0x3f): triggered=near(p.target_x,p.y)
            elif k in (0x39,0x3b,0x3c,0x40): triggered=target is not None and near(target.x,target.y)
            else: triggered=False
            if triggered:
                o.dx={0x36:14,0x38:8,0x39:2,0x3a:22,0x3b:2,0x3c:22,0x3f:14,0x40:2}[k]
                o.mode=2 if k in (0x36,0x3f) else 1; o.timer=48
        elif o.mode==1:
            o.timer-=1
            if not o.timer:
                o.dx=8 if k in (0x39,0x3c) else 14; o.mode=0 if k==0x3c else 2
        f=self.game.frame
        if o.dx!=8: o.code=0x4c+((f if o.dx==22 else -(f>>1) if o.dx==2 else f>>1)&3)
        o.x=(o.x+2*o.dx)&65535
    def ground_step(self):
        self.genesis.step()
        for slot,o in list(self.ground.items()):
            if o.kind in (*range(0x41,0x4b),*range(0x4f,0x53)): continue
            o.age+=1
            if o.phase=='explode':
                i=o.age//8
                if i>=7: o.phase='wreck'; o.code=0xa6; o.color=0x0d; o.attr=0
                elif o.age%8==0:
                    if i==2: o.x-=0x100; o.y+=0x100
                    if i==5: o.x+=0x100; o.y-=0x100
                    o.code,o.attr=EXP[i]
            elif o.phase=='remove_explode':
                i=o.age//4
                if i>=7: del self.ground[slot]; continue
                if o.age%4==0:
                    if i==2: o.x-=0x100; o.y+=0x100
                    if i==5: o.x+=0x100; o.y-=0x100
                    o.code,o.attr=EXP[i]
            elif o.phase=='rise':
                i=o.age//16
                if i>=7: o.phase='risen'
                else: o.code=SOL[i]; o.attr=3 if i>=4 else 0
                o.color=self.pulse()
            elif o.phase=='wreck': o.code=0xa6+((self.game.frame>>2)&1)
            elif o.phase=='flag':
                p=self.game.player
                if hit(p.x,p.y,o.x,o.y):
                    self.lives+=1; self.sound('bonus_flag'); del self.ground[slot]; continue
            elif o.phase!='hidden':
                if o.kind!=0x1e and not (o.kind==0x20 and o.center>=0): o.color=self.pulse()
                # Original Logram animation and timer; enemy projectile creation deferred.
                if (o.kind in (0x26,0x27) or (o.kind==0x2d and o.center>=0)) and o.phase=='active' and o.x>>8<=self.stop_row:
                    if o.anim>=0:
                        o.anim+=1
                        if o.anim>=28: o.anim=-1; o.timer=self.timer(o.mask); o.code=0x2c
                        else:
                            o.code=LOG[o.anim>>2]
                            if o.anim==12 and self.game.air_enabled: self.air.bullet(o)
                    elif self.game.frame&7==0:
                        o.timer=(o.timer-1)&255
                        if not o.timer: o.anim=0
            if o.phase=='active' and (o.kind==0x1b or (o.kind==0x21 and o.center>=0)):
                if o.kind==0x21 or o.x>>8<=self.stop_row: self.fire_timer(o)
            if o.phase=='bacura':
                i=(o.x>>7)&7; o.color,o.code=self.air.tables['bacura'][i]
                o.x=(o.x+32)&65535
            elif o.kind==0x2e and o.phase=='active': self.domogram_step(o)
            elif o.kind in range(0x35,0x41) and o.phase=='active': self.grobda_step(o)
            else: o.x=(o.x-2*self.game.terrain.delta)&65535
            if ((o.x>>8)+1)&255>=0x29 or o.y>>8>=0x1f: del self.ground[slot]
    def reflect_bacura(self,shots,barriers):
        # $1928/$1997/$180D: ordinary air checks first, then Bacura.
        # Use pre-movement coordinates, corresponding to the last shadow
        # positions, and hold the shot at impact until the following tick.
        for i,o,x,y in shots:
            if any(bacura_hit(x,y,bx,by) for bx,by in barriers):
                o.x,o.y=x,y; o.phase='reflected'; o.dx=24
                o.color=0x23; o.timer=255
                self.shots[i]=o; self.sound('bacura_hit')
    def shooting(self,fire):
        # $1772/$17A2: three slots, one shot request per timer expiry.
        request=False; incoming=[]
        if not fire: self.shot_timer=1
        else:
            self.shot_timer-=1
            if self.shot_timer==0: self.shot_timer=20; request=True
        for i,o in enumerate(self.shots):
            if o is None:
                if request:
                    p=self.game.player; self.shots[i]=Object(0x24+i,0,p.x,p.y,0x16,0x23,0,attr=0x80); request=False; self.fired+=1; self.sound('shot')
            elif o.phase=='reflected':
                # $181D-$184B: eight ticks of reflection, then release slot.
                o.timer=(o.timer+1)&255
                if o.timer==8: self.shots[i]=None; continue
                o.code=0x18+((o.timer>>1)&3)
                o.attr=0x80+((o.timer&1)<<3)
                o.x=(o.x+2*o.dx)&65535
            else:
                incoming.append((i,o,o.x,o.y))
                o.x=(o.x-192)&65535
                o.code=0x16+((self.game.frame>>2)&1); o.color=0x23+((self.game.frame>>1)&1); o.attr=0x80+((self.game.frame&1)<<3)
                if o.x>=0x2800: self.shots[i]=None
        return incoming
    def impact(self,x,y):
        for slot,o in sorted(self.ground.items()):
            if not o.active or not hit(x,y,o.x,o.y): continue
            if self.genesis.active and (o.slot==14 and o.kind==0x4a or 10<=o.slot<=13 and 0x4f<=o.kind<=0x52):
                self.genesis.hit_port(o); continue
            self.hits+=1; self.score+=o.points; self.sound('ground_explosion')
            if o.kind==0x54: o.phase='flag'; o.code=0x1f; o.attr=0x80; o.color=0x0e
            elif o.kind==0x1d and o.phase=='hidden': o.phase='rise'; o.age=0; o.code=SOL[0]
            else:
                o.phase='remove_explode' if o.kind in (0x20,0x21,0x3d,0x3e,0x3f,0x40) else 'explode'; o.age=0; o.code=0x60; o.attr=0; o.color=0x0c
                if o.kind==0x2d:
                    if o.center>=0 and o.center in self.ground: self.ground[o.center].points=600
                    elif o.center<0:
                        for a in self.ground.values():
                            if a.center==slot and a.active: a.phase='explode'; a.age=0; a.code=0x60; a.color=0x0c
                if o.kind==0x1f: self.ai=max(0,self.ai-2)
    def bombing(self,pressed):
        if self.bomb:
            b,t=self.bomb; b.age+=1; b.dx-=2; b.x=(b.x+2*b.dx)&65535
            b.code=0x1c+min(2,b.age//8); b.color=0x25+((b.age>>2)&3)
            t.x=(t.x-2*self.game.terrain.delta)&65535
            if t.x>=b.x:
                self.impact(t.x,t.y); self.sound('bomb_stop'); self.bomb=None; self.bomb_idle=1
        elif self.bomb_idle: self.bomb_idle-=1
        elif self.bomb_pending:
            self.bomb_pending-=1
            if not self.bomb_pending:
                p=self.game.player
                self.bomb=(Object(0x21,0,p.x,p.y,0x1c,0x25,0,attr=0x80,dx=0),Object(0x20,0,p.target_x,p.y,0x14,0x22,0,attr=0x80))
                self.bombs+=1; self.sound('bomb')
        elif pressed: self.bomb_pending=2
    def step(self,fire,bomb):
        self.events=[]
        barriers=tuple((o.x,o.y) for o in self.ground.values() if o.phase=='bacura')
        incoming=[]
        self.ground_step()
        if self.death:
            self.death+=1
            if self.death>=89:
                self.death=0
                if getattr(self.game,"cabinet_managed",False):
                    self.turn_ended=True; self.game_over=True; self.game.terrain.disabled=True
                elif self.lives:
                    self.lives-=1; self.ship_number+=1; self.game.player.x=0x2500; self.game.player.y=0x0f00; self.air.bullets.clear(); self.air.objects.clear()
                else: self.game_over=True; self.game.terrain.disabled=True
        elif not self.game_over:
            incoming=self.shooting(fire); self.bombing(bomb)
        self.air.step(incoming,barriers)
        p=self.game.player
        self.cross_color=0x21 if self.bomb else 0x20
        if self.game.frame&4 and any(o.active and o.slot>=2 and hit(p.target_x,p.y,o.x,o.y) for o in self.ground.values()): self.cross_color+=9
        self.bacura_step()
        self.schedule_step()
        self.area_step()
    def kill_player(self):
        self.death=1; self.sound('solvalou_explosion'); self.shots=[None]*3; self.bomb=None; self.bomb_pending=0; self.sound('bomb_stop')
    def player_sprites(self):
        p=self.game.player
        if self.game_over: return
        if self.death:
            i=(self.death-1)//8
            if i>=7: return
            attr,code=((0,0xc0),(0,0xc1),(3,0xc4),(3,0xc8),(0,0xc2),(0,0xc3),(3,0xcc))[i]
            x,y=p.x,p.y
            if i in (2,3,6): x-=256; y+=256
            yield code,0x30+i,attr+(self.game.frame&12),native_xy(x,y,attr)
        else:
            yield 0x114,self.cross_color,0,p.sprite_xy(True)
            yield 0x50,1,0,p.sprite_xy(False)
    def sprites(self):
        yield from (o.sprite() for _,o in sorted(self.ground.items()) if o.code)
        if self.bomb:
            yield self.bomb[1].sprite(); yield self.bomb[0].sprite()
        yield from (o.sprite() for o in self.shots if o is not None)
        yield from self.air.sprites()
