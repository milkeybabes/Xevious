# Xevious
## The architecture of a continuous battlefield

**A technical study of Namco's 1982 arcade game and its native Python translation**  
December 2026

<p align="center"><img src="docs/images/genesis-gameplay.png" alt="Andor Genesis rendered by the Python gameplay engine" width="336"></p>

> A small amount of state, carefully chosen integer arithmetic and reusable graphics can produce a surprisingly rich game. Xevious is an excellent demonstration of that principle.

### Abstract

Xevious creates the illusion of a long, continuously changing battlefield without storing a separate full landscape for every area. It combines a shared, compact terrain map with row-indexed event scripts, adaptive enemy selection, independent object handlers and sprite hardware. Two weapons give the player simultaneous objectives on different logical planes. This paper examines those systems and their translation to a modern, native Python engine, including the unusual fractional scrolling discrepancy discovered during comparison with MAME. Its diagrams use the original decoded graphics and trajectories sampled from the final Python implementation; they are educational illustrations, not a claim that every path or frame matches the arcade machine.

**Contents:** [Hardware](#1--hardware-and-the-translation-model) · [Terrain](#2--one-landscape-sixteen-areas) · [Scrolling](#3--fixed-point-scrolling-and-video-latches) · [Scripts and AI](#4--event-scripts-and-adaptive-difficulty) · [Enemy atlas](#5--the-airborne-behaviour-atlas) · [Ground units](#6--ground-objects-and-path-scripts) · [Weapons](#7--two-weapons-two-collision-systems) · [Mothership](#8--andor-genesis-a-sprite-mosaic) · [Cabinet](#9--the-arcade-experience) · [Verification](#10--verification-and-preservation) · [References](#references)

---

## 1 — Hardware and the translation model

A programmer on a home computer of the era would have had to move or regenerate screen memory, plot sprites and avoid visible tearing. The arcade architecture assigns graphics tasks to dedicated hardware and distributes software responsibilities across three Z80s. The Python translation instead models the observable state and reproduces the operations that update it.

| Quantity | Representation |
|---|---|
| Game display | 224 × 288 pixels, portrait |
| Unrotated drawing surface | 288 × 224 pixels |
| Logic frequency | 6,144,000 / (384 × 264) = 60.606… Hz |
| Background RAM | 64 × 32 tiles, 2,048 entries |
| Graphics | 8 × 8 characters/tiles; 16 × 16 basic sprite cells |
| Object architecture | 64 original logical slots |
| Player shots | 3 slots, `$24–$26` |
| Enemy bullets | 19 slots, `$27–$39` |
| Ordinary flying enemies | 6 slots, `$3A–$3F` |

```mermaid
flowchart LR
    M[Main Z80: gameplay] --> S[Shared object state]
    U[Sub Z80: scripts and scrolling] --> S
    S --> V[Tilemap and sprite shadow RAM]
    V --> D[Portrait display]
    M --> A[Sound CPU / custom sound hardware]
```

The original software employs small coroutine-like object handlers, saving their continuation address when yielding until the next tick. Python expresses these as ordinary functions and explicit state variables: `phase`, `timer`, `mode`, `anim` and fixed-point coordinates. No CPU instructions are executed at runtime.

The Python files mirror these responsibilities: `core.py` contains terrain, timing and RNG; `combat.py` contains weapons and ground objects; `air.py` handles the flying enemies; `boss.py` assembles the mothership; `cabinet.py` manages credits and player records; `video.py` composes the image. This decomposition is a porting choice, not an assertion that the arcade executes the same sequential schedule. Original CPU interleaving remains a limit of this reconstruction.

## 2 — One landscape, sixteen areas

<p align="center"><img src="docs/images/terrain.png" alt="The complete decoded Xevious terrain landscape" width="410"></p>

*Figure 1. Full 1,024 × 2,048 pixel landscape, decoded from the original terrain and graphics data. The map is shown in portrait orientation.*

Three terrain ROMs total just **16 KiB**. The graphics themselves are stored separately. A compact metatile index selects a reusable block of four 8 × 8 tiles, with bits controlling mirroring. Decoding the map yields 128 × 256 individual tile positions, each containing a tile number and attribute byte: 65,536 bytes of expanded metadata, compared with 16,384 bytes in the compact terrain ROMs.

The decoder in `extract_assets.py` illustrates the economy of the arrangement:

1. Form an address from the even column and half the row.
2. Combine a packed nibble from XVI-9 with a byte from XVI-10 to form the metatile descriptor.
3. Use the low nine bits and the two coordinate parity bits to address a quadrant in XVI-11.
4. Apply the descriptor's mirror bits to the quadrant and attribute flags.
5. Return the final tile code and attributes. The renderer applies the palette lookup and tile flips.

The expanded map represents 2,097,152 pixels without storing a bitmap of that size. Reuse operates both at the metatile level and at the level of the smaller graphics cells.

### 2.1 — Area selection

The SUB CPU's area-offset table at `$07BD` contains only 16 bytes. Each area selects a 256-pixel fetched strip, of which 224 pixels are visible. The ROM column index is masked to seven bits, allowing a strip to wrap across the horizontal address boundary. The map PNG reverses the column axis to match portrait rendering.

<table><tr><td width="50%"><img src="docs/images/terrain-hardware.png" alt="256-pixel fetched area strips"></td><td width="50%"><img src="docs/images/terrain-visible.png" alt="224-pixel visible area strips"></td></tr><tr><td><b>Figure 2.</b> Hardware fetch width: 256 px.</td><td><b>Figure 3.</b> Visible playfield: 224 px.</td></tr></table>

The [transparent hardware overlay](docs/images/overlay-hardware.png) and [visible overlay](docs/images/overlay-visible.png) match the base map dimensions exactly and can be placed on separate Photoshop layers. [Area coordinates (CSV)](docs/area-coordinates.csv) lists the half-open pixel ranges, including the wraparound strips.

| Area | Offset | Area | Offset |
|---:|---:|---:|---:|
| 1 | `$24` | 9 | `$2A` |
| 2 | `$00` | 10 | `$5C` |
| 3 | `$54` | 11 | `$0E` |
| 4 | `$0E` | 12 | `$04` |
| 5 | `$40` | 13 | `$38` |
| 6 | `$1A` | 14 | `$54` |
| 7 | `$64` | 15 | `$1A` |
| 8 | `$04` | 16 | `$00` |

There are eleven distinct selections. Areas 2/16, 3/14, 4/11, 6/15 and 8/12 share their terrain selection, but not their event scripts. A player who recognises the forest or river can therefore still encounter a different set of enemies. This is variation through data rather than through additional graphics memory.

The area controller (SUB `$078B`) waits for the high byte of the scroll counter to reach `$0E` after leaving that value, switches the map offset and installs the next object script. Existing background video RAM is not cleared. Area 16 returns to Area 7. At uninterrupted normal speed a 16-bit counter cycle occupies 4,096 ticks, approximately 67.6 seconds; actual play depends on deaths, pauses and other game states.

```mermaid
flowchart LR
    A[Areas 1–6] --> B[Area 7] --> C[Areas 8–15] --> D[Area 16] --> B
```

## 3 — Fixed-point scrolling and video latches

The SUB routine at `$02A6` uses a 16-bit counter. With a normal signed delta of −8, it subtracts 16 each tick. The display register is derived by shifting the biased counter five bits to the right; its nine-bit result selects the scroll position within a 512-pixel circular background buffer.

```python
counter = (counter + 2 * delta) & 0xffff
scroll_register = ((counter + 0x80) >> 5) & 0x1ff
```

One pixel every two ticks gives approximately **30.3 pixels per second**. Every time the counter's upper byte changes, another row of 32 tile entries is fetched. This is a row every 16 ticks at normal speed. The renderer crops the circular tilemap and rotates the composed image; it does not move every terrain pixel in software at each update. Only dirty tile entries need to be re-rendered into the background buffer.

The original hardware-oriented routines prepare sprite shadow RAM and later transfer it to display RAM. SUB `$0218` similarly transfers the prepared scroll register. The Python engine models this with `sprite_shadow`, `sprite_latch`, `terrain.shadow` and `terrain.latch`. It presents the latched state rather than directly rendering newly calculated object positions. This retains the important separation of simulation and presentation without simulating each CPU's bus cycles.

### 3.1 — A one-pixel programming quirk

During testing we noticed adjacent ground installations moving in alternate phases. Independent fractional coordinates and sequential object creation meant they could be half a pixel out of step. The behaviour was also observed in the MAME recording, so the default Python mode preserves it. CRT softness and persistence may have made it less noticeable on original equipment; that is a plausible explanation, not proof of why Namco left it in the game.

An early optional correction synchronised neighbouring installations but accidentally placed them in the opposite phase to the terrain. The recorded frames 916–918 made the problem clear. The corrected `--fix` mode adjusts **only the visual sprite position** using the next scroll register's fractional phase. It complements the phase to 31, not zero, and accounts for later spawns on the same row.

![Background and stationary-object phase comparison](docs/images/scroll-phase.png)

*Figure 4. The upper plot reconstructs the observed wrong-phase behaviour of the early optional fix; the lower plot shows the corrected relation. Frames beyond 918 are an illustrative continuation of the half-pixel cadence.*

The correction leaves actual collision coordinates, RNG calls and scores untouched. This is an important distinction in preservation: an improvement can be useful without being mistaken for original behaviour.

## 4 — Event scripts and adaptive difficulty

SUB `$068F` processes a row-triggered object record; `$06AA` dispatches its type to the appropriate handler. A record can create an installation, change a firing mask or modify the airborne enemy mix rather than create anything visible. The original tables occupy compact byte streams with variable-length payloads. The Python engine pre-parses them into 748 records, preserving original source addresses for diagnostics.

| Handler | Example action |
|---|---|
| 1 | Create ground object in a specified slot and coordinate |
| 2 | Select flying enemy count and type-table offset |
| 3 | Increase AI level and select a new flying mix |
| 5 | Reset flying enemy requests |
| 6 / 7 | Add or reset Bacura population |
| 8–13 | Set firing masks or stopping row |
| 15 | Initialise a Domogram and its vector script |
| 20 / 21 | Start / stop an Andor Genesis encounter |
| 23 | Adjust AI based on score and ship number |

A single event is dispatched per matching logic tick. The current flying-enemy selection is not a pre-rendered formation: it consists of a count and an offset into a type table. When one of the six airborne slots becomes free, the engine can populate it with a requested type. Active objects retain their own state machine. Changing the mix therefore need not instantly remove existing enemies.

Difficulty also changes in response to gameplay. Destroying a Zolbak reduces the AI value by two; the normal-difficulty script can increment AI by two; the score adjustment and death penalty modify the state further. A firing mask shapes random timer intervals. The generic timer routine (MAIN `$3271`) checks every eighth tick and uses `(random & mask) + 1` to reload an expired timer. Not every object uses this generic timer, and a mask is a bit filter rather than a general uniformly distributed range.

### 4.1 — Deterministic random numbers

The generator (MAIN `$0F4B`) combines a byte-sized linear congruential sequence with a feedback shift register. The lower byte uses `5 × low + 1` modulo 256. The upper byte shifts left with XNOR feedback on bits 7 and 2. Their sum, modulo 256, is returned.

```python
lo = (5 * (seed & 255) + 1) & 255
hi = (seed >> 8) & 255
hi = ((hi << 1) | int((hi & 0x84) in (0, 0x84))) & 255
seed = (hi << 8) | lo
value = (hi + lo) & 255
```

From seed `$0000`, the first eight output bytes are `$02, $09, $26, $AA, $29, $7A, $BC, $5B`. Equal seeds alone are not enough for parity: the same calls must occur in the same order. One extra call for an enemy, an attract input or a shot timer changes all later random decisions.

## 5 — The airborne behaviour atlas

Unlike Galaga's entrance choreography, much of Xevious's variety comes from the selection and interaction of relatively small behaviours. It is useful to distinguish the **motion primitive** from the **condition that changes it**: an approach vector, a timed shot, a proximity check, an acceleration or a teleport transition.

The engine's angle lookup uses the ratio of the smaller to the larger absolute displacement component, then reflects the result into the correct quadrant. One of 32 velocity entries is selected using the rounded eight-bit angle. Updates apply twice the signed velocity to 16-bit coordinates. This produces direction changes without calculating trigonometric functions in the gameplay loop.

### 5.1 — Actual sprite paths, early and turning enemies

![Air path atlas one](docs/images/air-paths-1.png)

*Figure 5. Actual Python-generated trajectories from isolated object handlers. The outlined rectangle is 224 × 288 pixels; the triangle is a fixed Solvalou. Open circle = start, cross = last sampled point, dots = 24 logic ticks, orange arrows = projectile launch directions. Each panel identifies the seed. Paths include off-screen entry/exit and are examples, not universal formations.*

| Enemy / code | Behaviour |
|---|---|
| Giddo Spario `$08` | Small destructible approaching object; direct initial velocity. |
| Toroid `$0A/$0B` | Approach and turn when near the player's horizontal coordinate; `$0B` fires on entering the turn. |
| Zoshi `$0C–$0E` | Random or aimed redirection and timed shots; `$0E` enters from the bottom. |
| Torkan `$0F` | Approaches, shoots on timer expiry, animates and selects an escape vector. |
| Kapi `$10` | Timer-triggered turn with changing velocity. |
| Terrazi `$11` | Proximity-triggered change of motion, with timer-controlled fire. |

### 5.2 — Teleporters, burst attacks and spinning enemies

![Air path atlas two](docs/images/air-paths-2.png)

*Figure 6. Additional Python-generated traces, same coordinate system as Figure 5. Amber path segments indicate a non-active teleport or self-explosion phase. Orange arrows show firing directions rather than full bullet paths. Seed and fixed player position deliberately isolate each behaviour.*

| Enemy / code | Behaviour |
|---|---|
| Zakato `$12–$15` | Teleport animation, followed by slow or aimed movement and a timed/proximity shot with self-explosion. |
| Brag Zakato `$16/$17` | Teleport, approach and a five-direction burst at a timer or proximity trigger. |
| Garu Zakato `$18` | Timed radial burst, generating Brag Spario fragments (`$09`), which have a separate chasing update. |
| Jara `$55/$56` | Turning/spinning attack; `$55` fires when the proximity condition is satisfied. |

These are 18 independently spawned variants from the final code. Brag Spario is produced by the Garu Zakato handler rather than the regular spawn method. The following supplementary trace plots its child states.

![Brag Spario fragment trajectories](docs/images/brag-spario.png)

*Supplement to Figure 6. Parent and four fragments sampled from the Python engine using seed `$F6EE`, with a fixed player and sufficient free slots. Dots mark 12 ticks. The separate fragment motion is not a universal attack formation.*

 Sheonite is present in the source but not implemented in the Python translation, so there is no invented trajectory for it here. The atlases isolate one enemy at a time, use a fixed player position and selected seeds, cap each sample at 600 ticks, and use representative masks; they are not a reproduction of a full multi-enemy encounter. The underlying source routines include MAIN `$2000–$2897`, `$340D` and the handler table. Some implementation details are not yet MAME-verified.

## 6 — Ground objects and path scripts

![Ground sprite guide](docs/images/ground-guide.png)

*Figure 7. Representative ground objects and hazards, rendered from decoded sprite cells.*

Many ground objects simply share the terrain's velocity. Others open and fire, change speed in response to the reticle or bomb target, or execute their own movement data. The Domogram demonstrates a reusable path language: its event payload supplies pairs of duration and vector-table index. The handler consumes one pair at a time and retains the last vector when the script finishes. No absolute point-by-point trajectory needs storing.

![Ground path traces](docs/images/ground-paths.png)

*Figure 8. Isolated Python ground-object and hazard traces. Dots every 48 ticks reveal differences in speed; the Grobda's crosshair trigger is deliberately applied at tick 80. Domogram uses an actual scheduled vector script. These traces are screen-relative, so the terrain is scrolling even when an installation is stationary in world space.*

Static scenery does not require a unique movement path. Combining common motion with differing firing rules, vulnerability and point values creates a family of targets at low program cost. Multi-part installations add another level of interaction: destruction can modify the value or behaviour of a neighbouring part. Hidden Sol towers and bonus flags also reward ground exploration rather than only airborne survival.

## 7 — Two weapons, two collision systems

The Zapper is limited to three active shot slots. Holding fire requests a shot every 20 ticks, provided a slot is free. The ordinary shot advances by 192 fixed-point units per tick, or six pixels. Slot availability and timing impose a natural cadence rather than a modern arbitrary rate limiter.

The Blaster is different: the reticle is 96 pixels ahead of Solvalou, but the bomb moves towards a target that continues scrolling. The original arithmetic updates the bomb's signed velocity and the target position independently (MAIN `$185B–$1928`). For an uninterrupted standard scroll:

```python
bomb.dx -= 2
bomb.x += 2 * bomb.dx
target.x -= 2 * scroll_delta
```

![Bomb interception plot](docs/images/bomb-trajectory.png)

*Figure 9. Displacement calculated from the actual Python engine arithmetic, from bomb creation. The two curves cross on tick 35; the input-to-creation delay is separate. The resulting impact is evaluated against the ground targets, not the airborne collision plane.*

### 7.1 — Bacura: a barrier, not a target

The rotating Bacura squares are indestructible. The original MAIN code tests their special collision bounds at `$19CB`, after the ordinary flying-enemy collision pass. On contact it marks the Zapper shot as reflected; `$180D` and subsequent animation code handle the reversed flight and sprite changes. The firing slot remains occupied for the eight reflection animation ticks, with reverse speed 1.5 pixels/tick and sprite codes `$18–$1B`.

```mermaid
flowchart LR
    A[Zapper shot] --> B{Bacura hit?}
    B -->|No| C[Continue ordinary flight]
    B -->|Yes| D[Reverse shot and play impact sound]
    D --> E[Eight reflection animation ticks]
    E --> F[Release shot slot; zero points]
```

The correction came directly from a player observation: the earlier version allowed shots to pass straight through. It illustrates the value of matching special collision semantics rather than merely copying the appearance of the sprites.

## 8 — Andor Genesis: a sprite mosaic

The largest visual object is actually a collection of smaller sprites. The original SUB events (`$064A`, `$0685`) request its arrival and departure; MAIN's handlers control the components.

![Exploded mothership construction](docs/images/genesis-assembly.png)

*Figure 10. Actual sprite cells assembled at the offsets in `boss.py`. Left: nine 32 × 32 hull pieces in slots 1–9. Centre: four gun ports and central core in slots 10–14. Right: combined 96 × 96 mosaic. Slot 15 is the shared position controller.*

The nine large pieces require four 16 × 16 cells each; the five small targets each require one, for 41 cell placements. Instead of letting all components independently integrate their movement, the controller adds constant offsets to one shared position each tick. The components cannot drift apart through differing fractional phases. Ports remain individual collision and firing objects, so the player can destroy them separately (1,000 points each) or destroy the central core (4,000 points). Destroying the core also destroys remaining ports, without awarding all their base points automatically in the Python implementation. The controller moves through entrance, hold, retreat or destroyed states; the Bragza escape animation follows a destroyed core.

| Area | Arrival row(s) | Departure row(s) |
|---:|---|---|
| 4 | `$73` | `$20` |
| 9 | `$83` | `$20` |
| 14 | `$E3`, `$67` | `$BB`, `$33` |

The original reverse-engineering notes also identify an uninitialised point value on the invisible controller. The Python engine models the stale slot-15 points when the core is destroyed; precise scoring across all original encounter histories remains unverified.

## 9 — The arcade experience

![Cabinet presentation screens](docs/images/cabinet-screens.png)

*Figure 11. Screens rendered by the Python cabinet engine.*

The final implementation separates cabinet presentation and player records from direct gameplay. The title and demo cycle, credits, one- and two-player selection, ready message, death delay, score entry and table are represented as explicit states.

```mermaid
flowchart TD
    A[Title / demo / table] -->|Coin| B[Credit screen]
    B -->|Start| C[Player turn]
    C -->|Death| D[Restart delay]
    D -->|Ships remain| C
    D -->|Qualifying final score| E[Name entry]
    D -->|No qualifying score| F[Player over or game over]
    E --> F
    F -->|Other player has ships| C
    F -->|All turns complete| A
```

On death the checkpoint rule (MAIN `$0593`) checks the counter against the end-of-area threshold. If the player is sufficiently far through the area (about the final fifth of the counter cycle in the current condition), restart advances to the next area. Scores, remaining ships, AI and checkpoints are independently retained for alternating players. After the final game-over screen, the most recent real scores remain on the attract display until the next game starts. The demo simulation has its own score state.

Music sequencing was a surprisingly important detail during player testing. `main_theme.wav` plays once, and only after the mixer reports completion does `solvalou.wav` loop. Death stops the music. First-place name entry uses `highest_score.wav`; other qualifying ranks use `high_score.wav`. Both repeat until entry ends. The Python mixer does not emulate the original sound CPU or its waveform synthesis; it plays locally prepared recordings from the reference project.

Name entry accepts tied scores ahead of an existing equal score, supports ten characters and retains the unusual Alt-plus-Ctrl lowercase convention. The original mechanism adds `$2C` to the tile index when the bomb button is held. This is a good example of making a limited input interface serve more than one purpose.

## 10 — Verification and preservation

The project followed incremental translation, automated checks and human comparison against MAME. Scroll registers, map rows, object scheduling addresses, scores, RNG states and framebuffer CRCs were included in traces. Visual recordings use uncompressed BGR24 AVI at 2000/33 Hz, allowing frame-by-frame inspection without the earlier incompatible FFV1 encoding.

The documented development results include 58 automated regression tests for the final implementation, a 69,632-frame direct-mode regression comparison before and after the cabinet controller was added, and a long continuous run through all 16 areas and into Area 7 again. A real player test reached Area 12 at frame 48,445. These are evidence of specific regression coverage, not proof of complete arcade parity. The final source package was cleaned without changing gameplay code.

The distinction between preservation and modernisation is important. We preserve the original fractional phase by default; `--fix` is an explicitly optional visual correction. We also distinguish locally extracted runtime assets from public redistribution rights. The source-only release requires a one-time asset preparation step. The native runtime does not need program ROMs or a CPU emulator.

### Known limits

- Sheonite and the hidden Namco copyright Easter egg remain untranslated; the original boot self-test is not implemented.
- Original CPU interleaving, precise demo and cabinet timings, collision edge cases and complete audio parity remain unverified. The Python sound playback is sample-based.
- Enemy diagrams are deterministic samples of this implementation, not authoritative measurements of every arcade trajectory.
- The paper and atlas use the actual local decoded graphics as requested; these illustrations, like the original assets and reference code, must only be published with appropriate rights.

### Closing observation

The appeal of Xevious is not an elaborate formation editor or a huge store of bespoke levels. It is the integration of inexpensive primitives: map reuse, compact scripts, byte-sized timers, fixed-point movement, slot allocation and a handful of adaptive decisions. A well-designed system can produce more variety than its individual routines suggest. For programmers learning game development today, that lesson is as relevant as it was in 1982.

---

## References

**Primary sources inspected for this paper:** the supplied original Namco parent-set ROM data, the supplied `xevious-main_2.zip` repository snapshot, and the final Python source with prepared assets. Original address references are Z80 addresses, not Python line numbers.

- Mark McDougall (tcdev), Jean-François Fabre (jotd) and contributors, [Xevious 68000 repository](https://github.com/jotd666/xevious): [main CPU Z80 disassembly](https://github.com/jotd666/xevious/blob/main/src/maincpu_z80.asm), [sub CPU Z80 disassembly](https://github.com/jotd666/xevious/blob/main/src/subcpu_z80.asm), [main CPU 68000 translation](https://github.com/jotd666/xevious/blob/main/src/xevious_main.68k), [sub CPU 68000 translation](https://github.com/jotd666/xevious/blob/main/src/xevious_sub.68k).
- MAME project, [Xevious driver](https://github.com/mamedev/mame/blob/master/src/mame/namco/xevious.cpp), hardware reference and comparative gameplay.
- Python source files `core.py`, `air.py`, `combat.py`, `boss.py`, `video.py`, `cabinet.py`, `audio.py` and source-edition `extract_assets.py` — executable basis for the diagrams and implementation descriptions.

Original Xevious engineering, artwork, audio and trademarks are acknowledged as the work and property of their respective creators and rights holders. This unofficial educational study does not assert redistribution rights. Rights-holder concerns will be reviewed promptly and disputed material removed or amended as appropriate.
