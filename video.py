"""Render decoded graphics and palettes at 288x224, rotate clockwise."""
from functools import lru_cache
from PIL import Image

class Video:
    def __init__(self,assets):
        self.palette=assets.palette['rgb']
        self.bgclut=assets.palette['background']; self.spclut=assets.palette['sprites']
        self.bg=assets.bg; self.fg=assets.fg; self.sprites=assets.sprites
        self.ring=Image.new('RGB',(512,256))
        self.last_terrain=None
    @lru_cache(maxsize=4096)
    def tile(self,attr,code):
        color=((attr&0x3c)>>2)|((code&0x80)>>3)|((attr&3)<<5)
        pixels=self.bg[code+((attr&1)<<8)]
        img=Image.frombytes('RGB',(8,8),bytes(v for p in pixels for v in self.palette[self.bgclut[color*4+p]&127]))
        if attr&0x40: img=img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if attr&0x80: img=img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        return img
    @lru_cache(maxsize=128)
    def sprite(self,code,color):
        def rgba(p):
            c=self.spclut[color*8+p]
            return (*self.palette[c&127],255) if c&128 else (0,0,0,0)
        return Image.frombytes('RGBA',(16,16),bytes(v for p in self.sprites[code] for v in rgba(p)))
    @lru_cache(maxsize=512)
    def char(self,code,color):
        c=self.palette[color&63]
        return Image.frombytes('RGBA',(8,8),bytes(v for p in self.fg[code] for v in ((*c,255) if p else (0,0,0,0))))
    @lru_cache(maxsize=512)
    def object_sprite(self,code,color,attr):
        w=1+bool(attr&1); h=1+bool(attr&2)
        if w==2: code &= ~1
        if h==2: code &= ~2
        img=Image.new('RGBA',(16*w,16*h))
        for y in range(h):
            for x in range(w):
                i=code+x+2*y
                if i<len(self.sprites): img.paste(self.sprite(i,color),(16*x,16*y))
        if attr&4: img=img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if attr&8: img=img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        return img
    def render(self,game,player=True,hud=True):
        t=game.terrain
        if self.last_terrain is not t:
            t.dirty.update(range(2048)); self.last_terrain=t
        for i in t.dirty:
            self.ring.paste(self.tile(t.attr[i],t.code[i]),((i&63)*8,(i>>6)*8))
        t.dirty.clear()
        # MAME unflipped tilemap offsets: dx=-20, dy=-16.
        x=(t.latch+20)&511; y=16
        img=Image.new('RGB',(288,224))
        n=min(288,512-x)
        img.paste(self.ring.crop((x,y,x+n,y+224)),(0,0))
        if n<288: img.paste(self.ring.crop((0,y,288-n,y+224)),(n,0))
        for code,color,attr,xy in game.sprite_latch[0]:
            spr=self.object_sprite(code,color,attr); img.paste(spr,xy,spr)
        if player:
            for code,color,attr,xy in game.sprite_latch[1]:
                spr=self.object_sprite(code,color,attr); img.paste(spr,xy,spr)
        if hud:
            # Source screen coordinates (main $0038, $144F), normal orientation.
            def text(pos, chars, attr=0x24):
                color=((attr&3)<<4)|((attr&0x3c)>>2)
                for c in chars:
                    d=(pos-0x100)&65535
                    idx=(((d+0x300)>>2)&0x7c0)|((d+4)&63)
                    tile=self.char(c,color)
                    img.paste(tile,((idx&63)*8-32,(idx>>6)*8-18),tile)
                    pos-=0x100
            def chars(s):
                return [ord(c)-48 if '0'<=c<='9' else ord(c)-55 if 'A'<=c<='Z' else 0x2c if c=='!' else 0x24 for c in s]
            text(0x1200,chars('HIGH SCORE'),0x1f)
            text(0x1101,chars('  40000'))
            text(0x1b01,chars(f'{game.combat.score:7d}'))
            text(0x1b23,[0x25]*min(game.combat.lives,5),0x2a)
            if game.combat.game_over:
                text(0x1019,chars('GAME OVER'))
            elif game.frame<160:
                text(0x1217,chars('PLAYER ONE'))
                text(0x1019,chars('READY!'))
                text(0x151b,chars('2 SOLVALOU LEFT'))
        return img.transpose(Image.Transpose.ROTATE_270)
