# Game structure

How Pursuit Force is laid out on the disc, so you know where things live.

## The disc
```
PSP_GAME/USRDIR/
├── EBOOT.BIN        the game program (MIPS code) — encrypted, NOT file-editable
├── ALL.PAK          the big archive: ~all assets (uncompressed, 2048-aligned)
├── MusicPSP.pak     streamed music
└── (loose files)
```
Open the disc and the suite auto-mounts `ALL.PAK` so its contents appear in the tree.

## Asset formats inside ALL.PAK
| Ext | What it is | Editor |
|---|---|---|
| `.pspptx` | Texture (swizzled, usually palette-indexed) | Texture tab, export/replace PNG |
| `.pspptb` | Texture **bundle** (shared vehicle textures) | bundle gallery, replace |
| `.psppve` | Vehicle model (scene-graph of meshes + per-part transforms + materials) | Vehicle hub / 3D |
| `.pspp3d` | Generic mesh (weapons, props, effects) | 3D |
| `.chpsp` | Character (skinned model + skeleton) | Character hub / 3D |
| `.pspchunk` | Level terrain (streamed tiles) | 3D |
| `.pph` | Collision hull (invisible walls + track) | 3D wireframe |
| `.pob` | Destructible prop (model + physics) | physics editor |
| `.pspppprt` | Particle effect | particle editor + sim |
| `.inp` | Script/config tree (missions, weapons, surfaces, cameras) | script editor |
| `.stf` | Level bundle (a nested archive: holds `.MSP` + per-mission assets) | mount → tree |
| `.MSP` | Mission placement (spawns, triggers) | spawn editor |
| `.dat` | Tables/manifests (stats, results, text, preload lists) | table/text editor |
| `.vag/.vib/.vdb/.at3/.eva/.vbf` | Audio (samples, banks, music, engine sets) | audio player |
| `.pmf` | Cutscene video (standard PSMF/MPEG) | — (replaceable as-is) |
| `.fnt` | Bitmap font | font viewer, replace with TTF |

## Rendering, briefly
Models are PSP **GE display lists**: each mesh has a vertex format word (VTYPE) and the
geometry is mostly triangle-strips. Vehicles are a scene graph — each part has a baked
world transform (so wheels sit at the corners, not the origin), and per-submesh blend
(opaque / cut-out / glass). Textures are stored swizzled (16×8 blocks) and mostly indexed.

## What's editable vs baked into the program
**Editable (in data files, this tool handles it):** textures, models' textures, the
cosmetic vehicle-stat bars, weapon parameters, per-surface friction (Surfaces.inp), spawn
positions, scripts/config (`.inp`), all text/dialogue (5 languages), particle params, fonts.

**Baked into EBOOT (the program) — not file-editable here:** real driving physics &
handling, AI behaviour, mission/game logic, score rules. Changing those needs an
executable patch (out of scope) — or a live PPSSPP trainer for runtime tweaks.

**Encrypted / special:** the save file (`DATA.BIN`) is sealed by the system and this tool
does not edit saves; cutscenes (`.pmf`) are standard video you can swap wholesale.
