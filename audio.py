"""Play local WAV assets; keep the intro and gameplay music mutually exclusive."""

NAMES=('main_theme','shot','bomb','ground_explosion','bonus_flag','flying_enemy_hit','solvalou_explosion','teleport','garu_zakato','andor_genesis','bacura_hit','coin','extra_solvalou','solvalou','high_score','highest_score','sheonite')

class Audio:
    def __init__(self,pg,source,root,muted=False):
        self.pg=pg; self.samples={}; self.muted=muted
        self.bomb_channel=None; self.boss_channel=None
        self.music_channel=None; self.music_enabled=False
        self.music_phase='off'; self.paused=False
        try:
            if not pg.mixer.get_init(): pg.mixer.init(48000,-16,2,512)
            # Reserve a single music channel so effects cannot steal it.
            pg.mixer.set_reserved(1)
            self.music_channel=pg.mixer.Channel(0)
            for n in NAMES:
                f=(source or root/'assets'/'sounds')/(n+'.wav')
                if f.exists(): self.samples[n]=pg.mixer.Sound(str(f))
            if not self.samples: print('Audio: no samples found in assets/sounds.')
            else: print('Audio: loaded',', '.join(self.samples))
        except (OSError,ValueError,pg.error) as e: print('Audio unavailable:',e)

    def _play_music(self,name,loops):
        ch=self.music_channel
        if ch is None or name not in self.samples: return False
        ch.play(self.samples[name],loops=loops)
        ch.set_volume(0.0 if self.muted else 1.0)
        if self.paused: ch.pause()
        return True

    def stop_music(self):
        self.music_enabled=False; self.music_phase='off'
        if self.music_channel is not None: self.music_channel.stop()

    def reset(self,music=True):
        if self.pg.mixer.get_init(): self.pg.mixer.stop()
        self.bomb_channel=None; self.boss_channel=None
        self.stop_music()
        self.music_enabled=music
        if music:
            if self._play_music('main_theme',0): self.music_phase='intro'
            elif self._play_music('solvalou',-1): self.music_phase='loop'

    def update(self):
        # Poll from the UI loop, not from simulation ticks: WAV duration is
        # measured by the mixer. No wall-clock delay or blocking sleep.
        if not self.music_enabled or self.paused or self.music_phase!='intro': return
        if self.music_channel is not None and not self.music_channel.get_busy():
            self.music_phase='loop' if self._play_music('solvalou',-1) else 'off'

    def toggle(self):
        self.muted=not self.muted
        # Keep music advancing silently: F8 must not restart the intro.
        if self.music_channel is not None: self.music_channel.set_volume(0.0 if self.muted else 1.0)
        if self.muted and self.pg.mixer.get_init():
            for i in range(1,self.pg.mixer.get_num_channels()): self.pg.mixer.Channel(i).stop()
            self.bomb_channel=None; self.boss_channel=None
        print('Audio muted' if self.muted else 'Audio enabled')

    def pause(self,paused):
        self.paused=paused
        if self.pg.mixer.get_init(): (self.pg.mixer.pause if paused else self.pg.mixer.unpause)()

    def event(self,name):
        if name=='silence': self.reset(False)
        elif name=='music_start': self.reset(True)
        elif name in ('high_score','highest_score'):
            # MAIN $11EA/$1262: rank-specific music runs until entry ends.
            self.reset(False)
            self.music_enabled=True
            self.music_phase='score' if self._play_music(name,-1) else 'off'
        elif name in ('main_theme','solvalou'):
            # Music is owned by the sequence above, never by an SFX event.
            return
        elif name=='andor_genesis_stop':
            if self.boss_channel and self.boss_channel.get_sound()==self.samples.get('andor_genesis'): self.boss_channel.stop()
            self.boss_channel=None
        elif name=='andor_genesis' and not self.muted and name in self.samples:
            if not self.boss_channel or not self.boss_channel.get_busy(): self.boss_channel=self.samples[name].play(loops=-1)
        elif name=='bomb_stop':
            if self.bomb_channel and self.bomb_channel.get_sound()==self.samples.get('bomb'): self.bomb_channel.stop()
            self.bomb_channel=None
        else:
            if name=='solvalou_explosion': self.stop_music()
            if not self.muted and name in self.samples:
                ch=self.samples[name].play()
                if name=='bomb': self.bomb_channel=ch
