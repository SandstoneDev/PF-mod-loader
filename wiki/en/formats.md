# Format catalog

**Language:** English · [Русский](../ru/formats.md)

[Home](README.md) · [Engine map](engine-map.md) · [Sources](sources.md)

Reviewed: public snapshot 2026-12-15. Basis: format research (mostly the European version) and pf-mod-suite modules; this is not a separate end-to-end test of each editor. Sources: [S-FORMATS](sources.md#s-formats), [S-SUITE](sources.md#s-suite).

| Format | Role | What pf-mod-suite has | Knowledge limit |
|---|---|---|---|
| [PAK](pak.md) | Main named archive | Index, unpacking, repacking | Entry order from the original; not a general add and remove API |
| [STF](stf.md) | Compressed level or mission bundle | Mounting, extraction, repacking | Not every copy from PAK reaches the game |
| [INP](inp.md) | Tree of parameters and lists | Parsing, writing and editors | The meaning of a parameter requires a found consumer |
| [PSPPTX](pspptx.md) | Texture | Preview and PNG encoding | Check the specific pixel and palette format |
| PSPPTB | Texture set | Viewing and replacements through texture tooling | The link to the model and shared resources matters |
| PSPP3D | Meshes, sections, GE lists | Decoding, preview, vertex editing | Whether the layout can be changed depends on the container |
| PSPPVE | Vehicle model | Vehicle hub, work with parts | Not the same layout as a standalone PSPP3D |
| CHPSP, ANP | Character, skeleton and skinning, animation | Modules chpsp, rig, skin, anim; import into Blender | Import does not prove full reverse export |
| PSPCHUNK | Level geometry | Decoding, preview | A new level requires matching collision, PVS and mission data |
| PPH, POB, PHY | Collision, objects, character physics | PPH, POB and separate character tools | Not all fields are physically interpreted |
| [MSP](missions.md) | Placement and event tags | Mission hub, individual records | Not the whole mission language; tag 84 has a known name error |
| DAT | Tables, text, manifests | datstats, textdat, uitext and other readers | The DAT extension does not define a single structure |
| FNT | Bitmap font | Font tools | A replacement requires checking glyphs, atlas and UI; in USA the fonts are `.pspppfnt`, the format differs from EU `.fnt`, partly analyzed |
| PSPPPPRT | Particle effect | Header 0x60, particle descriptions of 0xA0 each, emitter nodes of 0x94 each, embedded textures (set `sec[0]`, 0x20-byte object: T8, CLUT 8888, swizzle); all 94 USA files analyzed | [Particles](particles.md) |
| Text DAT | String table | u32 2, u32 0x29, u32 N, offsets, strings | [Game UI](ui.md) |
| VAG, VIB/VDB, AT3, EVA, VBF | Samples, banks, music, sounds | Several audio modules and preview | Decoding is not the same as verified re-encoding of all variants |
| PMF | Video | File replacement as a separate task | There is no safe automatic video pipeline |
| CAM, ASP | Cameras and paths | Partial analysis | The meaning of individual fields needs checking |
| Savedata DATA.BIN | Save | Study of the structure and the system packing | There is no ready save editor |

## How to read the status

"Has a module" means that an implementation exists. "Round trip" needs a precise criterion: equality of bytes, of unpacked contents, of the tree or of the geometry. "In game" requires an image, a route and an environment. For a new mod, first choose a supported narrow variant, then check it separately.

A detailed byte layout is described for PAK, STF, INP, PSPPTX. The other rows of the table are a map, with no claim of full format analysis.

## Collision preview limits

The PPH reader is not a full collision codec and cannot write. For terrain type 14 it shows heuristic bounds; terrain type 15 (for example in City04) is not drawn yet. The box matrix is chosen heuristically from two candidates, class 2 is not a universal sign of activity. FullCharacter has its own skeleton layout; writing values after a rounding parse does not give a byte-exact round trip. These are results of a narrow offline analysis of selected files, not a finished world viewer or a snapshot of the colliders of a running game. [S-WORLDRE](sources.md#s-worldre).

## Settings files on the memory stick

The mod runtime keeps settings in text files on the memory stick. The tool writes them in the same formats (`pflib/memstick.py`). Text: printable ASCII, lines separated by LF or CRLF, the last byte is LF. [S-SUITETWEAKS](sources.md#s-suitetweaks), [S-MODSYS](sources.md#s-modsys).

| File | Contents |
|---|---|
| `PSP/SGPROBE/UCUS98640/fps.ini` | Exactly `SGP_FPS 1` and `fps=30`, `fps=60` or `fps=unlimited`; no file: 30 |
| `PSP/MODS/UCUS98640/settings.ini` | `PFMODSET 1`, then lines `<id>=0` or `<id>=1`: which packages are enabled; up to 16 packages, up to 1024 bytes |
| `PSP/MODS/UCUS98640/<id>/` | Package folder: `mod.ini`, `lang/`, `files/` ([mod system](mod-system.md)) |
| `PSP/MODS/UCUS98640/features/<id>.ini` | `PFFEATURESET 1`, `feature=<id>`, `schema=<n>`, then each `value.<key>=<integer>` of the schema exactly once; strict parsing, up to 2048 bytes |

The feature parameter file is separate from enabling the package: `settings.ini` decides whether the package is loaded, and `features/<id>.ini` keeps the values of its fields. Writing goes through `<name>.tmp`, the previous valid file becomes `<name>.bak`, then `.tmp` is renamed; the runtime itself does the same on SAVE. The identifier `<id>`: 1..39 characters `a-z 0-9 - _`.

## Vehicles, sound and INP

- `.psppve`: a ready image of the vehicle object, `Vehicle::Process` at `0xF8F44` only fixes up pointers. The `Vehicle_Main` object is in the file at `0xB0`; kind `main+4` (1 four wheels, 3 motorcycle, 4 helicopter, 5 boat); engine `+0x1B0`, gearbox `+0x1E0` (gear count `+0x24C`), wheels `+0x260 + 0xD0·n`, suspension `+0x5A0 + 0x90·n`, type 8 `+0x7E0` (final drive, steering angle), mass in the rigid body `*(main+0x0C)+0x160`. In PPSSPP the top speed from the fields matched the vehicle table `0x1E13B0` for 9 City02 vehicle types. An edit changes all copies of the model, including AI ones.
- VIB and VDB: the sound descriptor equals the sample number in `gameaudio.VIB` in group order (in PPSSPP the array `0x2166E0`, word k = k, 110 words). VDB is PS-ADPCM. `.eva`: layers of 200 bytes and a vehicle → bank table (11 banks).
- The INP variant with header `0x01` and a root (Weapons, Surfaces, CameraEditor, VehicleStats): the `pflib.script` codec writes it compactly, the game accepts this (tested in PPSSPP).

[S-ENGRES](sources.md#s-engres), [engine map](engine-map.md).

## Vehicle models: mesh groups, morphs, space

This is needed to show `.psppve` and `.pspp3d` correctly outside the game. Basis: game files and static analysis of the USA game executable; checked by rendering all 56 `.psppve` models in pf-mod-suite; the emulator and PSP were not used. [S-VEHVIEW](sources.md#s-vehview), [S-VEHVIEW2](sources.md#s-vehview2).

- Mesh group: pointer to the submesh array, `u16` count, `f32` scale `+0x08`, `f32` morph weight `+0x0C`, material `+0x10`. Vertex in the world: `(v · scale) · WORLD(node +0x40)`. Group drawing `0x1B12FC` through `Viewport::SetWorldMatrix 0x1B8820` multiplies the 3×3 matrices of the node by the group scale; 30 of 56 vehicle models have different group scales.
- Node (`Node::Draw 0x195F80`): flags `+0x8C` (type in bits 28..30, bit `0x10000`), `+0x91` bit 0, `+0x92` group count, `+0x93` current group, group table `+0x9C`. Several nodes can reference one display list, and then it is drawn for each node.
- Morph vertices: the morph count is in bits 18..20 of VTYPE, the vertex stride is multiplied by the morph count, each copy repeats the whole vertex format. Vehicles have 2 morphs: the intact and the crushed shape.
- Part table (damage). `A = *(file+4)`: model 0, model 1 (far LOD of a single node), part count `u32` at `A+0x10`; model 0 has at `+0x0C` an array of records `{s16 node (-1 none), u16 flags}`. All 56 models have it.
- The game accumulates part damage 0..1 from nearby hits (`0x1119B0`). A part with flag `0x4000` is the body with a morph: the game writes the morph weight of group 0 (`+0x0C`) as 1 − damage (`0x1114A4`), group drawing takes it as MW0 and 1 − MW0 as MW1. For the other parts `0x110B44` sets the current group of the node `+0x93`: the number is taken from a 2-bit field of the flags by thirds of damage, `(flags >> 2·int(damage·3)) & 3` (`0x119720`); on group 2 with flag `0x2000` the part detaches. `0x1158DC` sets the group of nodes by tag, without damage. In the files `+0x93` is always 0.
- A material without a texture (first word 0) sets an RGBA color at `+0x04`: tinted glass (alpha `0x51..0xE5`), almost transparent boat glass (alpha 2), small purple squares at the light positions. Based on file data; the look in the game was not compared with frames.
- Node transparency `+0x94` is set only while the game runs (0 in the files). Distance fade `+0x98`: distance 0 means 500 m, three nodes have 128 m. Node flag `0x4000` in `+0x8C` disables face culling.
- The helicopter rotor is a single disc with a blurred blade texture in one node group, the game code rotates it with the node matrix. There are no separate static blades and no "rest/flight" switch, neither in the data nor in the code found.
- `.psppve` header: the u32 at offset 0 points to the vehicle object; in it `+0x00` is the vehicle number (index into the game table), `+0x04` the physics kind (4 wheels, 2 wheels, helicopter, boat), `+0x08` the body shape. The vehicle class is not stored in the file. [S-VEHREGDATA](sources.md#s-vehregdata).
- Vertex positions can also be `float` (hulls of some vehicles), without normalization.
- Model space is left-handed: in a right-handed viewer the model is mirrored on X.

Not compared with the game: the color of materials without a texture, the look of the rotor disc (the texture has smooth alpha, the viewer cuts it at 0.5), the crushed shape. In the game each part has its own damage, the viewer sets the same damage on all parts.
