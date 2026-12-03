"""Xevious V07c MAME-style controls. Run with --help for options."""
import argparse, csv, shutil, subprocess, time
from pathlib import Path
from core import Game, FPS, TRACE_HEADER
from assets import load_assets
from video import Video
ROOT=Path(__file__).resolve().parent

def read_controls(pg, k):
    x=int(k[pg.K_RIGHT])-int(k[pg.K_LEFT]); y=int(k[pg.K_DOWN])-int(k[pg.K_UP])
    direction={(0,-1):0,(1,-1):1,(1,0):2,(1,1):3,(0,1):4,(-1,1):5,(-1,0):6,(-1,-1):7,(0,0):8}[x,y]
    return direction, bool(k[pg.K_LCTRL] or k[pg.K_z]), bool(k[pg.K_LALT] or k[pg.K_x])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--assets',type=Path,default=ROOT/'assets',help='Prepared runtime asset directory')
    p.add_argument('--area',type=int,choices=range(1,17),help='Start area (direct diagnostic mode unless --arcade)')
    p.add_argument('--arcade',action='store_true',help='Force cabinet mode, even with --headless or --area')
    p.add_argument('--direct',action='store_true',help='Skip attract and coin/start for V06-style testing')
    p.add_argument('--lives',type=int,choices=(1,2,3,5),default=3)
    p.add_argument('--test-highscore',choices=('normal','top'),help='Open rank-specific name entry using a temporary score table (no saved scores changed)')
    p.add_argument('--score-file',type=Path,default=ROOT/'highscores.json')
    p.add_argument('--scale',type=int,choices=range(1,7),default=3)
    p.add_argument('--frames',type=int,default=0,help='Stop after N frames (0 = unlimited)')
    p.add_argument('--headless',action='store_true',help='Run without SDL; requires --frames')
    p.add_argument('--trace',type=Path,help='CSV trace path')
    p.add_argument('--screenshot',type=Path,help='Save final native 224x288 PNG')
    p.add_argument('--avi',type=Path,help='Record uncompressed 24-bit DIB AVI, one frame per logic tick (requires ffmpeg on PATH)')
    p.add_argument('--audio-source',type=Path,help='Override folder of WAV samples')
    p.add_argument('--mute',action='store_true')
    p.add_argument('--auto-fire',action='store_true',help='Hold Zapper for deterministic testing')
    p.add_argument('--auto-bomb',action='store_true',help='Hold Blaster for deterministic testing')
    p.add_argument('--no-hud',action='store_true')
    p.add_argument('--no-player',action='store_true')
    p.add_argument('--fix',action='store_true',help='Synchronize stationary ground sprites visually (non-original)')
    p.add_argument('--invincible',action='store_true',help='Disable player deaths for tracing')
    p.add_argument('--no-air',action='store_true',help='V02-style ground-only diagnostic')
    args=p.parse_args()
    if args.frames<0 or (args.headless and args.frames<=0): p.error('--headless requires --frames > 0')
    try: assets=load_assets(args.assets)
    except (OSError,ValueError,KeyError) as e: p.error(f'{e}. Prepare local assets with setup_assets.bat or use --assets.')
    area=args.area or 1
    if (args.arcade or args.test_highscore) and args.direct: p.error('--arcade and --direct are mutually exclusive')
    cabinet_mode=bool(args.test_highscore) or args.arcade or not (args.direct or args.headless or args.area is not None)
    game=Game(assets,area,fix=args.fix,air=not args.no_air,invincible=args.invincible); video=Video(assets)
    cabinet=None
    if cabinet_mode:
        from cabinet import Cabinet
        from cabinet_video import CabinetVideo
        cabinet=Cabinet(assets,area=area,fix=args.fix,air=not args.no_air,invincible=args.invincible,lives=args.lives,score_file=None if args.headless or args.test_highscore else args.score_file)
        if args.test_highscore: cabinet.test_highscore(args.test_highscore)
        game=cabinet.game; cv=CabinetVideo(video)
    def tick(): return cabinet.frame if cabinet else game.frame
    header=TRACE_HEADER+(['cabinet_state','player','credits','turn_frame'] if cabinet else [])
    def trace(): return cabinet.trace() if cabinet else game.trace()
    print("Ground sprite sync:", "terrain-locked (--fix)" if args.fix else "original arcade")
    def render(): return cv.render(cabinet,not args.no_player,not args.no_hud) if cabinet else video.render(game,not args.no_player,not args.no_hud)
    encoder=None
    if args.avi:
        ffmpeg=shutil.which('ffmpeg')
        if not ffmpeg: p.error('--avi requires ffmpeg on PATH')
        encoder=subprocess.Popen([ffmpeg,'-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','224x288','-r','2000/33','-i','-','-an','-c:v','rawvideo','-pix_fmt','bgr24','-f','avi',str(args.avi)],stdin=subprocess.PIPE)
    log=args.trace.open('w',newline='') if args.trace else None
    writer=csv.writer(log) if log else None
    if writer: writer.writerow(header); writer.writerow(trace())
    audio=None
    def play_events(events):
        if audio:
            for event in events: audio.event(event)
    def step(direction=8,fire=False,bomb=False):
        nonlocal game
        if cabinet:
            cabinet.step(direction,fire or args.auto_fire,bomb or args.auto_bomb)
            game=cabinet.game; play_events(cabinet.events)
        else:
            was_dead=bool(game.combat.death)
            game.step(direction,fire or args.auto_fire,bomb or args.auto_bomb)
            if was_dead and not game.combat.death and not game.combat.game_over:
                play_events(('music_start',))
            play_events(game.combat.events)
        if writer: writer.writerow(trace())
        if encoder: encoder.stdin.write(render().tobytes())
    try:
        if args.headless:
            for _ in range(args.frames): step()
        else:
            import pygame as pg
            pg.mixer.pre_init(48000,-16,2,512)
            pg.init()
            from audio import Audio
            source=args.audio_source or args.assets/'sounds'
            audio=Audio(pg,source,ROOT,args.mute); audio.reset(not cabinet_mode)
            if args.test_highscore: play_events(cabinet.events)
            screen=pg.display.set_mode((224*args.scale,288*args.scale),pg.RESIZABLE)
            clock=pg.time.Clock(); paused=False; running=True; fullscreen=False
            next_tick=time.perf_counter(); period=1/FPS
            def controls():
                return read_controls(pg, pg.key.get_pressed())
            while running:
                for e in pg.event.get():
                    if e.type==pg.QUIT: running=False
                    elif e.type==pg.KEYDOWN:
                        if e.key==pg.K_ESCAPE: running=False
                        elif e.key==pg.K_F3:
                            if cabinet: cabinet.reset(); game=cabinet.game
                            else: game.reset(game.terrain.area)
                            audio.reset(not cabinet_mode); audio.pause(paused); next_tick=time.perf_counter()
                        elif cabinet and not paused and e.key in (pg.K_5,pg.K_6,pg.K_1,pg.K_2):
                            cabinet.events=[]
                            if e.key in (pg.K_5,pg.K_6): cabinet.coin()
                            else: cabinet.start(1 if e.key==pg.K_1 else 2)
                            game=cabinet.game; play_events(cabinet.events)
                        elif e.key in (pg.K_F5,pg.K_p): paused=not paused; audio.pause(paused); next_tick=time.perf_counter()
                        elif e.key==pg.K_F6 and paused: step(*controls())
                        elif e.key==pg.K_F8: audio.toggle(); audio.pause(paused)
                        elif not cabinet and e.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                            game.reset((game.terrain.area-1+(1 if e.key==pg.K_PAGEUP else -1))%16+1)
                            audio.reset(); audio.pause(paused); next_tick=time.perf_counter()
                        elif e.key==pg.K_F11:
                            fullscreen=not fullscreen
                            screen=pg.display.set_mode((0,0),pg.FULLSCREEN) if fullscreen else pg.display.set_mode((224*args.scale,288*args.scale),pg.RESIZABLE)
                        elif e.key==pg.K_F12:
                            name=ROOT/f'xevious_A{game.terrain.area:02d}_F{tick():06d}.png'; render().save(name); print('Saved',name)
                now=time.perf_counter()
                if not paused:
                    # Fixed simulation cadence, independent of monitor refresh.
                    if now-next_tick>0.25: next_tick=now
                    while now>=next_tick and (not args.frames or tick()<args.frames):
                        step(*controls()); next_tick+=period
                else: next_tick=now+period
                audio.update()
                im=render(); surf=pg.image.frombytes(im.tobytes(),im.size,'RGB')
                w,h=screen.get_size(); factor=min(w/224,h/288)
                size=(max(1,int(224*factor)),max(1,int(288*factor)))
                screen.fill((0,0,0)); screen.blit(pg.transform.scale(surf,size),((w-size[0])//2,(h-size[1])//2))
                pg.display.flip(); pg.display.set_caption(f'Xevious V07c | Area {game.terrain.area} | Frame {tick()}' + (f' | {cabinet.state.upper()} | P{cabinet.current+1} | Credits {cabinet.credits}' if cabinet else '')+(' | FIX' if args.fix else '')+(' | PAUSED' if paused else ''))
                if args.frames and tick()>=args.frames: running=False
                clock.tick(120)
            pg.quit()
        if args.screenshot: render().save(args.screenshot)
        print('Final:', dict(zip(header,trace())))
    finally:
        if log: log.close()
        if encoder:
            encoder.stdin.close()
            if encoder.wait(): raise RuntimeError('ffmpeg recording failed')

if __name__=='__main__': main()
