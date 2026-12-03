"""Native Xevious V01: terrain/scroll/player primitives, not a Z80 emulator."""
from dataclasses import dataclass
import zlib

AREA_MAP_OFFSETS = (0x24,0,0x54,0x0e,0x40,0x1a,0x64,4,0x2a,0x5c,0x0e,4,0x38,0x54,0x1a,0)
FPS = 6_144_000 / (384*264)
@dataclass
class Random16:
    seed: int = 0
    def next(self):
        # Main $0F4B: byte LCG plus XNOR feedback on H bits 7 and 2.
        lo=(5*(self.seed&255)+1)&255
        hi=(self.seed>>8)&255
        hi=((hi<<1)|int((hi&0x84) in (0,0x84)))&255
        self.seed=(hi<<8)|lo
        return (hi+lo)&255

class TerrainMap:
    def __init__(self,assets): self.tiles=assets.terrain
    def read(self,row,col):
        i=((row&255)*128+(col&127))*2
        return self.tiles[i],self.tiles[i+1]

class Terrain:
    def __init__(self,assets,area=1):
        self.map=TerrainMap(assets); self.reset(area)
    def reset(self,area):
        if not 1<=area<=16: raise ValueError('area must be 1..16')
        self.area=area; self.counter=0x0d00; self.delta=-8
        self.shadow=self.latch=self.register(); self.disabled=False; self.inhibit=False
        self.attr=bytearray(2048)
        # Main $0747: 28 ascending bytes, then LDIR repeating pattern.
        self.code=bytearray(0x88+i%28 for i in range(2048))
        self.rows=0; self.last_map_row=-1; self.last_vram_col=-1
        self.dirty=set(range(2048))
    def register(self): return ((self.counter+0x80)>>5)&0x1ff
    def step(self):
        # SUB $0218 precedes $02A6 in the function table. Keep both values.
        self.latch=self.shadow
        if self.disabled: return
        old=self.counter>>8
        self.counter=(self.counter+2*self.delta)&65535
        new=self.counter>>8
        if new!=old and not self.inhibit:
            # Z80 CP followed by JP M, using sign of 8-bit subtraction.
            row=(new+(0 if (new-old)&0x80 else 0x40)+0xf2)&255
            col=(AREA_MAP_OFFSETS[self.area-1]-1)&255
            for i in range(32):
                # SUB $0038, unflipped cabinet: row-major 64 x 32 RAM.
                index=(((i+1)&31)<<6)|((row+3)&63)
                self.attr[index],self.code[index]=self.map.read(row,col+i)
                self.dirty.add(index)
            self.rows+=1; self.last_map_row=row; self.last_vram_col=(row+3)&63
        self.shadow=self.register()

# Main $1633 / $15C1. The original X axis is vertical in portrait.
DIR=(( -16,0),(-16,-16),(0,-24),(16,-16),(16,0),(16,16),(0,24),(-16,16),(0,0))
@dataclass
class Player:
    x:int=0x2500
    y:int=0x0f00
    def step(self,direction=8):
        dx,dy=DIR[direction]
        self.x=max(144*32,min(304*32,self.x+2*dx))
        self.y=max(16*32,min(224*32,self.y+2*dy))
    @property
    def target_x(self): return (self.x-0xc00)&65535
    def sprite_xy(self,target=False):
        # SUB $0389/$03A2 then MAME sprite coordinate offsets.
        sx=((self.target_x if target else self.x)>>5)+8-40
        sy=224-((0xef-(self.y>>5))&255)-1
        return sx,sy

class Game:
    def __init__(self,assets,area=1,fix=False,air=True,invincible=False):
        self.assets=assets; self.fix=fix; self.air_enabled=air; self.invincible=invincible; self.terrain=Terrain(assets,area); self.reset(area)
    def reset(self,area):
        self.terrain.reset(area); self.player=Player(); self.rng=Random16(); self.frame=0
        from combat import Combat
        self.combat=Combat(self,self.assets)
        self.sprite_shadow=self.snapshot(); self.sprite_latch=self.sprite_shadow
    def snapshot(self):
        return (tuple(self.combat.sprites()),tuple(self.combat.player_sprites()))
    def step(self,direction=8,fire=False,bomb=False):
        self.sprite_latch=self.sprite_shadow
        if not self.combat.death and not self.combat.game_over: self.player.step(direction)
        self.combat.step(fire,bomb); self.terrain.step(); self.sprite_shadow=self.snapshot(); self.frame+=1
    def trace(self):
        t=self.terrain; p=self.player
        return (self.frame,t.area,f'{t.counter:04X}',t.delta,t.shadow,t.latch,t.rows,t.last_map_row,t.last_vram_col,f'{p.x:04X}',f'{p.y:04X}',f'{self.rng.seed:04X}',f'{zlib.crc32(t.attr+t.code):08X}',self.combat.score,len(self.combat.ground),self.combat.fired,self.combat.bombs,self.combat.hits,self.combat.schedule.ptr,self.combat.unsupported,len(self.combat.air.objects),len(self.combat.air.bullets),self.combat.air.count,self.combat.ai,self.combat.death,int(self.combat.game_over),";".join(f"{k:02X}" for k in sorted(self.combat.air.untranslated)),self.combat.air.spawned,self.combat.bacura_count,";".join(f"{k:02X}" for k in sorted(self.combat.unknown_events)))
TRACE_HEADER='frame,area,scroll_counter,scroll_delta,scroll_shadow,scroll_latch,rows,map_row,vram_column,player_x,player_y,rng_seed,bg_crc32,score,ground_objects,shots_fired,bombs_dropped,bomb_hits,area_ptr,untranslated_events,air_objects,enemy_bullets,air_count,ai,death_timer,game_over,untranslated_air_types,air_spawned,bacura_count,untranslated_ground_events'.split(',')
