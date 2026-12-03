"""Foreground and title tile composition in original rotated screen coordinates."""
from PIL import Image
import cabinet_data as D
from combat import native_xy

def chars(s):
    return tuple(ord(c)-48 if '0'<=c<='9' else ord(c)-55 if 'A'<=c<='Z' else 0x2c if c=='!' else 36 for c in s)

def xy(pos,background=False):
    d=(pos-0x100)&65535
    i=(((d+0x300)>>2)&0x7c0)|((d+4)&63)
    return ((i&63)*8-(24 if background else 32),(i>>6)*8-(16 if background else 18))

class CabinetVideo:
    def __init__(self,video): self.v=video
    def render(self,c,player=True,hud=True):
        v=self.v; state=c.state
        if state in ('play','demo'):
            img=v.render(c.game,player,False).transpose(Image.Transpose.ROTATE_90)
        elif state in ('restart','entry','player_over','final_over'):
            # The original clears objects and fills the background with forest.
            img=Image.new('RGB',(288,224))
            l=c.game.terrain.latch
            for x in range(-8,296,8):
                for y in range(0,224,8):
                    i=((y//8+2)&31)*64+(((x+l+20)//8)&63)
                    img.paste(v.tile(0,0x88+i%28),(x-((l+20)&7),y))
        else:
            img=Image.new('RGB',(288,224))
        def text(pos,seq,attr=0x24):
            color=((attr&3)<<4)|((attr&0x3c)>>2)
            if isinstance(seq,str): seq=chars(seq)
            for code in seq:
                tile=v.char(code,color); img.paste(tile,xy(pos),tile); pos-=0x100
        def score(pos,n): text(pos,f'{n:7d}' if n else '     00')
        def copyright():
            text(0x161f,D.strCOPYRIGHT); text(0x1021,D.strNAMCO,0x1a)
        def yellow_logo():
            for i,pos in enumerate((0x160a,0x150b,0x150c,0x160d,0x170e,0x170f),1):
                text(pos,getattr(D,f'xevious_logo_yellow_pt{i}'),0x1b)
        def flashing_logo():
            attrs=((0x0d,)*18,(0x0d,)*19,(0x11,)*2+(0x15,)*15+(0x11,),
                (0x13,)*2+(0x17,)*16+(0x13,), (0x13,)*2+(0x17,)*16+(0x0f,0x13),
                (0x13,)+(0x19,)*17+(0x18,), (0x18,)*2+(0x19,)+(0x18,)*14)
            for i,(pos,aa) in enumerate(zip((0x1509,0x160a,0x150b,0x160c,0x170d,0x170e,0x170f),attrs),1):
                for code,a in zip(getattr(D,f'xevious_logo_flashing_pt{i}'),aa):
                    img.paste(v.tile(a,code),xy(pos,True)); pos-=0x100
            img.paste(v.tile(0x18,0xf9),xy(0x1510,True))
            color=0x1a if state=='title' and c.age<232 else (0x1a,0x17,0x18,7,0x3a,0x1b,0x1f,0x15)[(-c.age//2)&7]
            for i,pos in enumerate((0x150b,0x130c,0x140d,0x150e),8):
                text(pos,getattr(D,f'xevious_logo_flashing_pt{i}'),color)
        if not hud: return img.transpose(Image.Transpose.ROTATE_270)
        if state in ('title','credit','table'): flashing_logo()
        elif state=='demo': yellow_logo()
        if state in ('title','demo','credit'): copyright()
        if state=='title' and 64<=c.age<232:
            a=c.age-64
            if a<16: code=0x30+(a//2); x=0xd60; y=0x1660
            elif a<152: code=0x38+((a-16)&7); x=0xd60; y=0x1660-(a-16)*32
            else: code=0x30+((15-(a-152))//2); x=0xd60; y=0x1660-136*32
            sp=v.object_sprite(code+256,0x0f,0x80); img.paste(sp,native_xy(x,y),sp)
        text(0x1200,'HIGH SCORE',0x1f); score(0x1101,c.high)
        # MAIN $1427 displays the retained real-player scores; attract gameplay
        # has its own temporary engine and must not replace the HUD values.
        display_scores=tuple(p.score for p in c.players) if c.players else c.last_scores
        for i,n in enumerate(display_scores):
            score((0x1b01,0x0801)[i],n)
            # SUB $07CD: the active UP label flashes only during a real game.
            if not c.players or i!=c.current or c.frame&16:
                text((0x1800,0x0500)[i],f'{i+1}UP')
        if state in ('title','demo') and c.frame&16: text(0x121c,'INSERT COIN')
        elif state=='credit':
            text(0x1517,'PUSH START BUTTON'); text(0x1519,' ONE PLAYER ONLY  ' if c.credits==1 else 'ONE OR TWO PLAYERS'); text(0x0923,f'CREDIT {c.credits:02d}')
        elif state=='play':
            p=c.players[c.current]; text(0x1b23,[0x25]*min(p.ships,5),0x2a)
            if c.age<=160:
                text(0x1217,'PLAYER ONE' if c.current==0 else 'PLAYER TWO'); text(0x1019,'READY!'); text(0x151b,f'{p.ships} SOLVALOU LEFT')
        elif state in ('player_over','final_over'):
            text(0x1118,'GAME OVER')
            if state=='player_over': text(0x121a,'PLAYER ONE' if c.current==0 else 'PLAYER TWO')
        if state in ('entry','table'):
            text(0x1615,D.strBest_Five_WARRIORS)
            for i,(n,name) in enumerate(c.scores):
                row=0x18+2*i; attr=0x1b if state=='entry' and i==c.entry_index else 0x24
                text(0x1900+row,getattr(D,('str1st','str2nd','str3rd','str4th','str5th')[i]),attr)
                text(0x1400+row,f'{n:7d}',attr); name=list(name)
                if state=='entry' and i==c.entry_index and c.entry_pos<10: name[c.entry_pos]=c.entry_char+(44 if c.entry_lower else 0)
                text(0x0b00+row,name,attr)
            if state=='entry': text(0x1509,'CONGRATULATIONS!',0x1a); text(0x160c,'ENTER YOUR INITIAL',0x1a)
        return img.transpose(Image.Transpose.ROTATE_270)
