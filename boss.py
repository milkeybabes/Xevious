"""Andor Genesis: SUB $064A/$0685; MAIN $3481-$3A45.
Native object-state translation; exact cross-CPU phase still to be compared.
"""
from combat import Object, EXP

# slot, type, code, X offset, Y offset (original fixed-point axes)
HULL = tuple((9-i,0x41+i,code,dx,dy)
             for i,(code,dx,dy) in enumerate(zip(
                 (0x58,0x80,0x84,0x88,0x8c,0x90,0x94,0x98,0x9c),
                 (-0x500,)*3+(-0x100,)*3+(0x300,)*3,
                 (0x500,0x100,-0x300)*3)))
PORTS = ((13,0x4f,0x5c,-0x200,0x200),(12,0x50,0x5d,-0x200,-0x200),
         (11,0x51,0x5e,0x200,0x200),(10,0x52,0x5f,0x200,-0x200),
         (14,0x4a,0x10,0,0))
PARTS=HULL+PORTS
COLORS=(2,3,4,5,6,5,4,3)

class Genesis:
    def __init__(self,c):
        self.c=c; self.active=False; self.phase='idle'; self.end=False; self.x=0; self.y=0x0e80
        self.age=0; self.count=0; self.log=[]; self.core_hit=False; self.extra_points=0
    def start(self):
        c=self.c
        self.extra_points=c.slot15_points
        for slot in range(1,16): c.ground.pop(slot,None)
        self.active=True; self.phase='enter'; self.end=False; self.x=0xf800; self.age=0; self.core_hit=False
        self.count+=1; self.log.append((c.game.frame,c.game.terrain.area,'start'))
        for slot,k,code,dx,dy in PARTS:
            hull=slot<=9
            c.ground[slot]=Object(slot,k,(self.x+dx)&65535,(self.y+dy)&65535,code,2,0 if hull else 4000 if slot==14 else 1000,
                                  attr=3 if hull else 0x80 if slot==14 else 0,phase='outer' if hull else 'active',timer=1,mask=c.masks.get(22,0))
        c.sound('andor_genesis')
    def stop(self): self.end=True
    def hit_port(self,o):
        if o.phase!='active': return
        c=self.c
        c.score+=o.points; c.hits+=1; c.sound('ground_explosion')
        o.phase='boss_explode'; o.age=0; o.code=0x60; o.attr=0; o.color=0xc
        if o.slot==14:
            # The original invisible controller can award stale slot-15 points too.
            c.score+=self.extra_points
            self.core_hit=True; self.phase='destroyed'; self.age=0
            c.sound('andor_genesis_stop'); self.log.append((c.game.frame,c.game.terrain.area,'destroyed'))
            for slot in range(10,14):
                p=c.ground.get(slot)
                if p and p.phase=='active':
                    p.phase='boss_explode'; p.age=0; p.code=0x60; p.attr=0; p.color=0xc
    def remove(self):
        for slot,k,*_ in PARTS:
            o=self.c.ground.get(slot)
            if o and o.kind==k and o.phase!='bragza': del self.c.ground[slot]
        self.active=False; self.phase='idle'; self.c.sound('andor_genesis_stop')
        self.log.append((self.c.game.frame,self.c.game.terrain.area,'remove'))
    def step(self):
        c=self.c; f=c.game.frame
        # Bragza survives the destruction of the hull, exits upward.
        core=c.ground.get(14)
        if core and core.kind==0x4a and core.phase=='bragza':
            core.x=(core.x-96)&65535; core.code=0xb8+((f>>1)&3); core.color=0x15+((f>>1)&7)
            if core.x>=0x4000: del c.ground[14]
        if not self.active: return
        if not self.core_hit: c.sound('andor_genesis')
        if self.phase=='enter':
            if self.x>>8==0x10: self.phase='hold'
            else: self.x=(self.x+32)&65535
        elif self.phase=='hold':
            if self.end: self.phase='leave'
        elif self.phase=='leave':
            if self.x>>8==0xf8: self.remove(); return
            self.x=(self.x-16)&65535
        elif self.phase=='destroyed':
            if self.x>>8==0x30: self.remove(); return
            self.x=(self.x-2*c.game.terrain.delta)&65535
            self.age+=1
        color=(0x1d if self.age<3 else 6) if self.core_hit else COLORS[(f>>3)&7]
        # Original slot order: hull first, then four ports, then core.
        for slot,k,code,dx,dy in sorted(PARTS):
            o=c.ground.get(slot)
            if not o or o.kind!=k or o.phase=='bragza': continue
            o.x=(self.x+dx)&65535; o.y=(self.y+dy)&65535
            if o.phase=='boss_explode':
                i=o.age//4; o.age+=1
                if i>=7:
                    if slot==14:
                        o.phase='bragza'; o.code=0xb8; o.attr=0; o.color=0x15
                    else: del c.ground[slot]
                    continue
                o.code,o.attr=EXP[i]
                if 2<=i<=4: o.x=(o.x-256)&65535; o.y=(o.y+256)&65535
            else:
                o.color=color
                if slot==14: o.attr=0x80+((f>>3)&12)
                if 10<=slot<=13: c.fire_timer(o)
