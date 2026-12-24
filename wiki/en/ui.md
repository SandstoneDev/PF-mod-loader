# Game UI, HUD and Justice

**Language:** English · [Русский](../ru/ui.md)

[Home](README.md) · [Game internals](engine.md) · [Mod system](mod-system.md) · [Particles](particles.md) · [Target lock](targeting.md)

Reviewed: public snapshot 2026-12-15. Basis: static analysis of the USA executable, some items tested in PPSSPP (stated in the sections); these sections were not tested on PSP. [S-UI-RE](sources.md#s-ui-re), [S-SCREENFX](sources.md#s-screenfx), [S-JUSTICEDRAW](sources.md#s-justicedraw).

Compatibility: the first Pursuit Force, USA UCUS98640, ELF SHA256 `a21871faf40b3b47fa4c1d1c6c25fb1b6f10df2be9b6e18488d9facd9fb5890e`. Addresses are VAs from 0; at runtime the load base is added to them.

## Two menu systems

The frontend consists of 22 pages in the table `0x21CEF0`. A page is selected by a numeric id (`0x142190`); a transition is made by writing the new page to `0x21D0F8`. Each page has a vtable of 8-byte entries: build, activate, update, draw, destroy, deactivate, up, down, left, right, confirm, back, eligible. The data files contain no page descriptions: the layout is set by code and by nodes of the frontend 3D models.

The pause menu in a mission is a separate system: manager `0x5C080`, current menu `0x218298`, next menu `0x21829C`. The MODS page of the mod runtime is an extra frontend page, MOD SETTINGS is an extra pause menu.

The game clears the word `0x218298` only when the pause is left with the START button (`F62CC`), at level start (`F6630`) and in the tutorial (`F6CB0`); CONTINUE and "back" leave the pause page in it. So the "pause is active" flag must be taken from the game state `*0x1E0D48`: pause `0x21AD50`, end-of-mission menu `0x21AD60`. [S-GLPSP65](sources.md#s-glpsp65).

## HUD in a mission

The HUD is a container of 32 elements. An element has a type, a visibility flag and a vtable with a draw method. Types: player meters, minimap, weapon, crosshair and the arrow to an off-screen target, 3D vehicle icons, the Justice meter, messages, bomb speedometer.

The frame draws the HUD in two passes. Vehicle icons are drawn earlier, inside the 3D pass. The rest of the HUD is drawn by the call at `0xF6194`, only in a normal frame. The hook point `0xF6184` comes before the HUD, so anything drawn there ends up under the HUD.

How mods use these hook points:

- `0xF6184` (before the HUD): the mod runtime reserves words in the native GE list and inserts a jump to its own command packet. This is how game-limits draws the jump and lock zones (`show-jump-zone`, `show-target-zone`): under the HUD, no zones in pause. If the native list has no draw after the insertion point (this happens in free roam on maps loaded by a mod), the packet restores the VTYPE and VADDR words itself; otherwise the next native call would get a foreign vertex format.
- `0xF6194` (late HUD, `jal 0x565BC`): one word, so only one mod can hook it. The hook first calls the native HUD, then draws its own. Sprites are drawn via `0x1CC404`, `0x1ABD24`, `0x1A6EE4`, flat color fills via `0x1CC344` and `0x1A6DCC`.

### Frame order

Static analysis of the USA ELF. [S-SCREENFX](sources.md#s-screenfx).

The frame function `0xF5FBC` calls, in order:

1. 3D world, characters, shadows and the early HUD: `0xF60BC` `jal 0x56580` (3D vehicle icons).
2. `0xF60D8`: the command `0x17000000` (LTE, lighting off) is written to the GE list, then 2D.
3. `0xF60E4..0xF6104`: particles and world sprites (`0x19B528`, `0x486D8`, `0x48688`, `0xDF2D4`, `0x486F4`). If the second pass flag is set, the same is repeated for the second group with a change of camera planes (`0x1B85C0`) and `0x16AD74(4)`; after that an unconditional `jal 0x104324` at `0xF6150`.
4. `0xF6184`: `jal 0x136AB8`, the cutscene overlay; the mod runtime packet is also placed here.
5. `0xF6194`: `jal 0x565BC`, the late HUD pass. The call is under the condition "the second argument of the frame function is 0"; callers `0xF5E5C` and `0xF6C3C` pass 0, `0x5C9D8` and `0x5EDA0` pass 1. That 1 means pause is not proven statically.
6. `0xF61A8`: `jal 0x43A84`, 2D on top of the HUD; called only if the byte `*0x21AD40` is not zero.

How to draw "under all UI, but above the world and particles": in the handler of hook point `0xF6194`, draw before calling `0x565BC`. Then the native HUD, the Justice meter, menus and tutorial boxes are drawn on top.

## 2D drawing and text

- The screen is 480x272. Vertices are given directly in pixels, Z = 65535.
- `0xC019C` draws a sprite from an atlas. Arguments: region u0,v0,u1,v1, ABGR color, material, additive blending flag.
- The OSD_Main atlas regions are hardcoded as constants in the draw functions; there is no common table.
- A meter is filled by cropping the texture: `u1 = u0 + length * fraction`.
- Textured primitives halve the vertex RGB themselves to compensate for color doubling in TFUNC. So the caller passes the normal color.

Text is drawn by `0x18DC60`, string width is computed by `0x18D88C`, word wrap is done by `0x18D514`. `0x18D498` has slant and shadow, but its width parameter squeezes the string instead of wrapping it.

Fonts: 0 Common (menus), 1 Main_Small (windows), 2 Small, 3 Speech (speech), 4 DigitalNumbers. The code page is single-byte. Button glyphs in the Common font: 0xA5 Cross, 0xA4 Circle, 0x5E Triangle, 0xAC Square.

Strings are in `Text/*.dat`: a header of three u32 (2, 0x29, string count), an offset table, then the strings.

`0x1B869C` converts a world point to the screen. The input is an absolute world position. A point in front of the camera gives a positive z on output.

### Native untextured 2D path and GE state

All items are from static analysis of the USA ELF. [S-SCREENFX](sources.md#s-screenfx).

- `0x16AC04(prim, vtype, count, indices, verts)` is the game's equivalent of `sceGuDrawArray`. Via `0x16B55C` it writes VTYPE (command `0x12`) only when `vtype != 0`, BASE and VADDR only when `verts != 0`, PRIM always. Native calls pass non-zero `vtype` and `verts`, so a custom primitive type (strip, fan, triangles) does not break the next native call.
- vtype `0x80011C`: through mode, `s16` position, 8888 color; a vertex is 12 bytes (`+0` color, `+4`, `+6`, `+8` x, y, z of type `s16`). This is how `0x1A6DCC` draws flat sprites (prim 6, 2n vertices, step `0x18` per sprite); it adds the global `s16` offset from `0x216450` and `0x216452` to x and y.
- 2D vertex ring (`0x1CC344` and seven variants): size `n·24`, rounded up to 16; base `0x216428`, capacity `0x21642C` (256 KB, created once by `0x1A680C` from `0x43728`), used `0x216430`. There is no per-frame reset: when the tail is too short, the used counter is set to zero. Take a small share per frame.
- GE state mask: GU context `0x1ED57C`, mask at offset `+0x44` (`0x1ED5C0`). `0x16AB24(state)` enables, `0x16AB7C(state)` disables; state numbers as in pspgu: 0 alpha test, 1 depth test, 2 scissor, 3 stencil, 4 blend, 5 cull, 6 dither, 7 fog, 8 clip, 9 texture, 10 lighting. The wrappers write the GE command and the mask without comparing with the old value.
- Depth and blend functions: `0x1A824C` (depth function, copy at `0x216674`), `0x1A826C` (depth write, copy at `0x216670`), `0x1A8328` (blend, copy at `0x216672`, goes through the mask, bit 4). The first two write GE directly and do not touch the mask.
- Material `0x1ABD24` → `0x1ABA84` writes ALPHA, FIX, ABE, colors and TME directly (ABE as the constant word `0x21000001`, bypassing the mask and the copy at `0x216672`) and remembers the last material in `0x1E285C`. The same material is not written again; the mask wrappers do not know this cache. Code that changes the state itself resets the cache (writes 0) and rebinds the previous material afterwards. The destructor `0x1ABD64` clears the cache itself if the cached material is freed.
- Budget: the cost of a custom fill is its actual screen coverage. GE time on hardware was not measured.

### String tables and fonts

Strings: the table is selected by `0x45BD0`: `Data\Text\` + prefix (`X_`, `FEC_`, `FE_`, `CS_`, `G%d_`, `M%d_`) + language suffix from the table `0x1DFDE8` at index `0x216098` + `.dat`. USA has one suffix entry, `US`; tables `_EN`, `_U` and other languages are on the disc but are not loaded. The USA table version is 0x29, the European beta UCET00007 has 0x6784.

The `.pspppfnt` format (USA, checked by parsing all five fonts and the code `0x18D434`, `0x1932BC`, `0x1930F0`, `0x19313C`): all pointers are offsets from the start of the file; the game converts them to addresses after loading. [S-RU-LOCALE](sources.md#s-ru-locale).

| Offset | What |
|---|---|
| `+0` | texture set: u32 count (1), u32 → list of u32 → pspptx header |
| `+4` | font set: u32 count (1), u32 → 84-byte record |
| record `+0` | name, 32 bytes |
| record `+32..+48` | glyph count, two metric fields, line height, spacing between glyphs (int), kerning pair count |
| record `+52`, `+56`, `+60`, `+80` | map size (256), glyphs, kerning, code → glyph map (int16, -1 none) |
| glyph, 24 bytes | u0 v0 u1 v1 (float), u16 pair count, u16 first pair, u8 texture page |
| kerning pair, 4 bytes | next code, offset (int8), 2 bytes |

The on-screen glyph width comes from the UV and the texture size. Special codes when drawing: 9, 10, 13, space and `#`; 0xA5 (Cross) is drawn white. Common, Main_Small and Small store 4 bits per pixel, Speech 8 bits; pixels are swizzled 16x8.

A mod language pack can replace these files, see [mod system](mod-system.md).

## Game style

| Element | Rule |
|---|---|
| Bars | black `0xAA000000`, y 6..26 and 244..264 |
| Title | font 0, caps, top left, scale about 0.6, shadow |
| Button hint | one line in the top bar on the right (x 470, y 8), scale 0.45 |
| List rows | normal `0xFFCCCCCC`, selected `0xFF44DDFC` blinking to `0xFFBBF4FF`, unavailable `0xFF404040` |
| Window | fill `0xFF302C2C`, double frame `0xFFCCCCCC`, native function `0x5220C` |
| HUD meter | backing, white fill with tint, outline from OSD_Main; health color red, yellow, green (`0xBFF4C`) |
| Menu sound | `0x1A436C(id, 4096, 4096, 0, 0)`; in the frontend id 0..5, in pause the ids come from the mission table: `0x2166E0` cursor, `0x2166E4` back, `0x2166E8` confirm, `0x2166EC` value change. MOD SETTINGS in pause plays the same sounds |

## How to add your own UI

- **Custom HUD element.** Hook point `0xF6194` is one word; a second hook on the same word is impossible. If several mods want to draw, a shared late HUD service in the runtime is needed; the order inside it is the same: native drawing first, then your own. In a cutscene and in the special mode `byte_216644` the custom element must hide itself.
- **Custom menu item.** Use the same page scheme as MODS and MOD SETTINGS.
- **Calling native functions.** Only from a native draw or update, with the game's GP.

## Tutorial boxes (tutorial box)

Checked: static analysis and USA files; a custom window in the native frame tested in PPSSPP on a free roam test map, English and Russian text. Not tested on PSP. [S-UI-RE](sources.md#s-ui-re).

Tutorial boxes are hardcoded; they are not in `.inp`. Ids 0..21, 20 working; 16 and 21 have neither a trigger nor a draw branch.

| Address | Role |
|---|---|
| `0xBC654` | creates the tutorial box element (HUD type 19, 0x154 bytes from the heap) when the mission HUD `0x60020` is created, pointer in `0x21C4C8` |
| `0xD8AE0` | element constructor `(e, visible)`, vtable `0x1E79E8` |
| `0xBC6E0` | element deletion; called only by story mission exit `0x602FC` |
| `0xBC760` | reset per mission: "shown in this mission" flags, no open box (`0x21C4CC = -1`) |
| `0xBCB94` | once per frame from the mission HUD update `0x60328`, checks the conditions of native tutorial boxes |
| `0xBCAF0` | show `(id, button1, button2, arg)`: sets the profile bit, takes a window slot, writes the id to `0x21C4CC` |
| `0xF59F8`, `0xF5868` | game state change request and the state machine; the tutorial box is state `0x21C4A0` |
| `0xBC8E4` | closing by the action button or START |
| `0xD8C30` | element drawing; the only call to `0xD8D7C` (switch by id) is at `0xD8C5C` |
| `0xD8AC4`, `0xDB534` | add a window piece (up to 64); lay out the pieces into lines and draw the window |

In the tutorial box state the world is drawn but not updated; after closing, the game returns to the previous state. While a box is open, START closes it instead of opening the pause. "Already shown" is the bit `1 << id` in the profile mask `*(0x1E04A4) + 812`; a new profile clears it. Whether the mask is written to the memory card is not proven.

The text comes from the mission string table (`M%d_US.dat`); string numbers are hardcoded in `0xD8D7C`. A piece stores a string pointer and a color; there can also be an OSD picture and a button icon. Window: blue panel x 92..388, blinking "i" icon with a sound, Common font scale 0.5, text field 240 px, word wrap. `#` is an invisible wrap point; `\n` must not be used.

### Custom text in the native window

A mod can show its own text in the native frame under the free id 21:

1. Gate: the element exists and is visible, no box is open, at least one of the two window slots is free, the current state is normal (`0x21AD40`) and no change is requested, no cutscene and no results screen, HUD is on, the player is alive.
2. Between frames call `0xBCAF0(21, -1, -1, 0)`, then `0xF59F8(0x21C4A0)`.
3. Replace the word `0xD8C5C` with a call to the mod, checking the neighboring words: for id 21 the mod builds its pieces via `0xD8AC4` and `0xDB534`, other ids go to the native `0xD8D7C`.
4. START closes it, as for native ids 14, 19, 20. A page of two windows opens the second one on the frame after the first is closed; this is how the game chains id 6 → 18.
5. Store "shown" in your own profile bits above 21 (native bits 0..21).

Maps without a story mission (free roam, mod maps): `0x60020` is not called there and there is no element, and the state `0x21C4A0` must not be entered without an element (`0xBC830` and `0xBC734` take its vtable). A mod can build a 0x154-byte element in its static memory with the constructor `0xD8AE0(e, 1)` and a vtable copy in which the destructor `+12` (with `PF_Heap_Free`) is replaced by the empty function `0x1AB028`: then mission exit will not free the mod's memory. Before that the globals `0x21C4B0..0x21C52B` and the byte `0x1E0BA9` are saved; when the mod is off and the box is closed, they are restored byte for byte. If a story mission created its own element, the mod forgets its own. Native triggers `0xBCB94` are called only by the mission HUD, so in free roam nobody reads their empty data.

Not allowed: id 22 and above (corrupts `0x21C4C8`); native ids 0..20 for custom text (the native box will be lost); showing without a state request (window without pause); closing your window with START outside the tutorial box state (START is read from `0x217ECA` before the mod button filter and will open the pause).

Russian text in this window is written in capitals: the font has 17 Cyrillic letters at cp1251 codes, the rest are replaced by similar-looking Latin letters; Й, Ы, Щ, Ъ, Ё are missing.

In PPSSPP: the window opened, the game stopped, START closed it, the second window opened at once, after START the game continued without the pause menu, the profile bit is set, the page did not open again. Not tested: PSP, the native path in a story mission, writing the mask to the memory card, tutorial box string numbers in other missions' tables.

## Justice

There is one continuous meter, from 0 to 100. The value is in the object `0x217CE8`: `+0` current, `+4` maximum. There are no segments; the only meaningful threshold is a full meter.

Changes go through an event queue (`0x462EC`). The event type comes from a table of 10 types, filled by code, not by `.inp`.

- Plus: Brute Force, Capture, Eliminator, Fatality, Arrested.
- Minus: Justice Shot, Friendly fire, Lawbreaker, Civilian Casualty.
- A series of identical events gives the multiplier `1 + 0.7 * (count - 1)`.

A full meter allows:

- healing with Triangle, which burns the whole meter;
- slow motion when jumping onto a vehicle;
- player damage x1.4 and regeneration x2 while the meter is full.

What the meter does not have:

- nothing happens at zero;
- the mission rating does not read the value;
- it is not saved to the memory card, it carries over only through a checkpoint.

Fields `+0x10C..+0x118` of this object store frame time.

### Meter drawing `0xC7884`

Static analysis of the USA ELF. [S-JUSTICEDRAW](sources.md#s-justicedraw).

The sprite `0xC019C` takes a uv region, a color, a material, a z test flag, a screen rectangle and the additive and z write flags; the 4-vertex quad is built by `0xC02A4` (ring `0x1CC45C` and `0x1A6D00`), one ABGR color for all vertices, z is 65535 everywhere. With additive, blending is `0x1ABDB8(mat, 0, 2, 10, 0, 0xFFFFFF)` and the byte `mat+0x11 = 1`; after drawing, the default material `0x215DA0` is bound; otherwise `0x1ABDB8(mat, 0, 2, 3, 0, 0)`. Materials come from `0x216520[i]`: index 0 OSD_Main, 1 OSD_Smallicons, 4 JusticeGlow (the name-to-index mapping is inferred from the order of path strings, likely level).

What is drawn where (X, Y = `elem+8`, `elem+12`, that is `W-150`, `H-32`; g = glow `elem+0x2C`; f = shown fraction `elem+0x24`):

| What | Atlas, uv | Screen | Color, blending |
|---|---|---|---|
| Star, meter not full | SmallIcons `64,32-96,64` | `X+124, Y+2-4g`, 24x24 | `0xFFFFFFFF` |
| Frame, top (rises with glow) | OSD_Main `130,163-252,175` | `X-3..X+119, Y+4-14g..Y+16-14g` | `0xFFFFFFFF` |
| Frame, bottom | OSD_Main `130,175-252,187` | `X-3..X+119, Y+16..Y+28` | `0xFFFFFFFF` |
| Background, only when f < 1 | OSD_Main `134,189-247,206` | `X+2..X+115, Y+7..Y+24` | `0x808080`, alpha `(1-g)·255` |
| Blue fill, f < 1 | OSD_Main `141,209-(141+102f),216` | `X+7..X+7+102f, Y+11..Y+19` | `0xFFFFFF`, alpha `255-a` |
| "Gain" fill | OSD_Main `141,219-(141+102f),226` (white row) | same | `0xFFD986` (rise) or `0x3E41FF` (drop), alpha `a` |
| Full meter: glow | JusticeGlow `0,16k-(128f),16k+16`, k = `elem+0x20/0.35·8` | `X-5..X+7+114f, Y+16-28g..Y+30` | `0xFFFFFFFF`, additive |
| Full meter: halo | OSD_Main `161,34-197,58` | `X+112..X+160, Y-10-4g..Y+38-4g`, 48x48 | `0xEDB581`, alpha `elem+0x30/1.5·255` |
| Full meter: star | SmallIcons `96,32-128,64` and OSD_Main `197,32-215,50` | as for the star above | second sprite with decreasing alpha (alpha source not analyzed) |
| Sparks | OSD_Main `161,34-197,58`, 24x40 | see phases below | additive |
| Caption backing | OSD_Main `163,36-195,56`, caption width | around the caption, alpha = phase | outline, additive |

Here `a` is the caption alpha by queue phase (table below).

Caption: Common font `0x1DFDC4`, `0x18D4C8`, scale 0.7, width 161.6, centered; `px = X+56`, `py = Y-25-14g`; fill `0xC5FFFF`, outline `0xFF9F51` (for a minus event type `0x1C3BFF`, for type 6 `0x7ACEFF`); text width `0x18D88C(font, 0, text)·0.7·0.5`, at most 80.8. The text is taken by string id from the string table `0x1DFDFC`/`0x1DFE00`; with a combo of 2 or more the format is `"%s X%d"`.

The blue color of the bar lives in the OSD_Main texture (rows 209..216, lighter at the top); the white row 219..226 is flat. So a different bar color is made with the white row and a vertex color, not by tinting the blue one.

Event queue and phases. `0xC7884` reads the queue head of the manager `0x217CE8` (`+8` head index, which is also address `0x217CF0`; 16 slots of 16 bytes: `+12` flag, `+13` phase, `+14` type, `+15` combo, `+16` phase time, `+20` hold time). Phases are driven by `0x464E8` using the game dt `*(0x216024)`:

| Phase | Length | Caption | Backing | Sparks |
|---|---|---|---|---|
| 0 | 0.2 s | alpha 0 → 255 | 0 → 255 | two sparks converge from the caption edges to the center, color `0xFFD986` |
| 1 | 0.2 s; the value is added at the end | 255 | 255 → 0 | one spark flies from the caption center to the end of the fill, while rising and f < 1 |
| 2 | hold time of the type `+12` | 255 | 0 | |
| 3 | 0.2 s | 255 | 0 → 255 | |
| 4 | 0.2 s, then the slot is cleared | 255 → 0 | 255 → 0 | |

While the caption is visible, the fill flows from the blue texture to the white row with color `0xFFD986`: this is the gain flash. If the shown fraction differs from the real one (`+0x24` and `+0x28`), a spark burns at the end of the fill (`0xFF9F51` rise, `0xFF1C3BFF` drop). The drawing code does not play the gain sounds: `0xC75E4` plays them (three calls to `0x1A436C`: full, left full, glow faded). The shown fraction catches up with the real one at 10 points per second.

Type table `0x217E18` (filled by `0x4699C`, 10 entries of 16 bytes): `+0` string id, `+4` percent, `+8` combo flag, `+9` multiplier flag, `+10` minus sign, `+12` hold seconds. Hold by entry: type 0 1.5 s, types 1..3 3.0 s each, types 4 and 5 2.0 s each, types 6..9 (with minus sign) 1.0 s each. Accrual in phase 1: `percent·max·0.01`, multiplied by 2 for two special-case flags, by `(combo-1)·0.7+1` with the combo flag or by `slot+0x18` with the multiplier flag; minus subtracts, plus adds, the result is clamped to `0..max`. Which event name (Arrested, Fatality, Capture, Brute Force) is at which number is not established statically: the string table is in the data, not in the executable.

A custom meter in the same style: `0xC7884` reads the global queue, so it does not work for a custom value. A mod can draw the same sprites itself (`0x1CC404` and `0x1A6EE4`, blending as in `0xC02A4`) and the caption via `0x18D4C8`, without hooks.

### Justice and mods

Healing in a vehicle with vehicle-exit. In a vehicle the mod takes Triangle for exiting, but with a full meter it gives the button back to the game, and the native heal `0xE9404` repairs the hero and the vehicle. Details: [target lock](targeting.md#triangle-in-a-vehicle-exit-or-justice-heal). Tested in PPSSPP (the meter was filled for the test by a debugger write); not tested on PSP. [S-VXJUSTICE](sources.md#s-vxjustice).

## Particles

Particles and other effects are split into two subsystems.

- Particle_Handler handles `.pspppprt` files.
- Effects_Handler handles coronas, tire tracks, bullet holes, muzzle flashes, weather and full-screen effects.

How it works:

- **IDs and lists.** There are 92 effect IDs in total. Each mission loads its own list from the `Effects` section in Resource.inp. An effect that is not in the list does not start: the launch silently returns -1.
- **Limits.** 32 running effects, 512 particles, 184 "texture + blending" pairs. When few particles are left, the frame's emission is skipped.
- **Drawing.** Each particle is drawn with a separate draw. Z is not written.
- **API.** Launch `0x19B2C4`, particle emission `0x19AA48`, move `0x19AAC0`, stop `0x19B43C`, change of three colors `0x19AC80`.
- **Custom effect.** A mod can load its own `.pspppprt` into a free registry slot: order, pitfalls and resource layout are in the article [Particles and a custom effect](particles.md).
- **ID.** The `Effect_Name` key in `Resource.inp` gives the effect name; the ID is the index of the name in a hardcoded table of 92 strings (`0x4BA4C`).
- **Muzzle flashes.** These are GunFlash models, not particles.
- **Surfaces.inp** contains only surface physics. Which effect to use on which surface is set by tables in the code.

## Not established

- names of most frontend pages;
- sound slots;
- pixel format of `.pspppprt` embedded textures (texture object fields are described in the article [Particles](particles.md#embedded-resource-texture-sec0));
- reset of "texture + blending" pairs between missions;
- who clears the Justice jump flag;
- the event name at each number of the table `0x217E18`;
- whether a non-zero second argument of the frame function means pause.
