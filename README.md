# Xevious — a native Python translation

**Namco, 1982 · Educational reconstruction, 2026**

<p align="center"><img src="docs/images/cabinet-screens.png" alt="Title, demo, credit and high-score screens rendered by the Python project" width="720"></p>

Xevious is a classic vertically scrolling shooter in which a single ship fights on two levels: the Zapper attacks airborne enemies, while the Blaster targets installations on the ground. This project translates the original Z80 gameplay algorithms into readable, native Python, using the original disassembly and the independent 68000 translation as references. It is not a Z80 emulator.

This game has a personal connection, too. Xevious was a reference for **WAR**, my own BBC Micro game. WAR used the Spectrum version as its basis, with software scrolling in a restricted playfield, raster-aware sprite plotting and a single 6502. Returning to the arcade algorithms decades later is a chance to understand how Namco achieved a similar kind of experience with dedicated hardware.

## Getting started

Requires Python 3.10+ (developed with Python 3.14), Pygame-CE and Pillow.

**Source edition:** prepare assets locally from your authorised original Namco parent-set ROM archive and the reference project's sound archive. Neither is distributed with the source. Place the archives alongside the Python files as `xevious.zip` and `xevious-main_2.zip`, then run:

```bat
setup_assets.bat
runme.bat
```

The setup checks ROM sizes and CRCs, decodes graphics, terrain and tables, and prepares the audio files. Once this has finished, neither archive is needed at runtime. The private standalone edition already contains the prepared assets, so simply run `runme.bat`.

On other platforms:

```sh
python -m pip install -r requirements.txt
python extract_assets.py xevious.zip xevious-main_2.zip
python game.py
```

The extraction step is only necessary if the assets have not already been prepared. The game starts in attract mode. Insert one coin for a one-player game or two coins for a two-player game.

## Controls

| Key | Action |
|---|---|
| 5 / 6 | Insert coin |
| 1 / 2 | Start one / two players |
| Arrow keys | Move Solvalou |
| Left Ctrl / Z | Zapper (air) |
| Left Alt / X | Blaster (ground) |
| F3 | Reset cabinet |
| F5 / P | Pause |
| F6 | Advance one frame while paused |
| F8 | Mute |
| F11 | Fullscreen |
| F12 | Screenshot |
| Esc | Exit |

**High-score entry:** Left/Right selects a character, Ctrl confirms. Hold Alt while confirming a letter to enter lowercase. The five records are stored locally in `highscores.json`.

## Optional settings

```bat
runme.bat --fix
runme.bat --lives 5
runme.bat --avi xevious.avi
```

- `--fix` removes the original one-pixel ground-object scrolling phase discrepancy, visually only. Without it, original behaviour is preserved.
- `--lives` accepts 1, 2, 3 or 5 starting ships (default 3).
- `--avi` records uncompressed BGR24 video at the native 224 × 288 resolution and 2000/33 Hz. Audio is not included. FFmpeg is required only for this optional recording feature, not for normal gameplay.
- `--help` lists all other options, including direct area selection, frame limits, CSV tracing and high-score diagnostics.

## Explore the engineering

The game is much more than a scrolling image. A shared landscape, 748 area events, integer movement vectors, a deterministic random generator, timed sprite states and adaptive enemy selection combine to create its variety.

<p align="center"><img src="docs/images/genesis-assembly.png" alt="The nine hull sprites and five ports that form Andor Genesis" width="820"></p>

**[Read the illustrated technical white paper](TECHNICAL.md)** — a deeper look at terrain encoding, enemy paths with real sprites, the mothership construction, fixed-point arithmetic, Bacura reflections and the process of validating the conversion.

The final implementation passed 58 automated regression tests before the packaging cleanup. This is a functional source-derived reconstruction, not a claim of complete arcade cycle or frame parity. The Sheonite pair, hidden copyright Easter egg and power-on self-test are not implemented. Some exact timing, sound hardware behaviour and collisions remain unverified.

## Credits & references

- **Namco** and the original Xevious development team, whose work is the subject of this educational project.
- **Mark McDougall (tcdev)** — reverse engineering, core and Neo Geo implementation; **Jean-François Fabre (jotd)** — Amiga implementation and assets. See the [Xevious 68000 project](https://github.com/jotd666/xevious) for its full credits, including Andrzej Dobrowolski (no9), DanyPPC and phx.
- **[MAME](https://github.com/mamedev/mame/blob/master/src/mame/namco/xevious.cpp)** — hardware reference and comparison.

This is an unofficial, unaffiliated educational project in AI-assisted assembly-to-Python translation. Original code, artwork, sound, music and trademarks belong to their respective rights holders. No redistribution rights are implied by translation, extraction, illustration or this README. The source-only game package excludes prepared runtime assets and original archives; documentation illustrations containing original graphics also require appropriate permission for public distribution. No blanket licence is asserted over material derived from the reference projects. Any rights-holder concerns will be promptly reviewed and disputed material removed or amended as appropriate.
