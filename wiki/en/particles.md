# Particles and a custom effect

**Language:** English · [Русский](../ru/particles.md)

[Home](README.md) · [Game UI](ui.md) · [Mod system](mod-system.md) · [Formats](formats.md)

Reviewed: public snapshot 2026-12-15. Addresses and fields were checked by static reading of the USA ELF; a custom effect working was observed in PPSSPP; not tested on PSP. Tags: [code] read in the game code, [emulator] observation in PPSSPP. [S-PARTICLES](sources.md#s-particles).

Compatibility: the first Pursuit Force, USA UCUS98640, ELF SHA256 `a21871faf40b3b47fa4c1d1c6c25fb1b6f10df2be9b6e18488d9facd9fb5890e`, addresses are VAs from 0 (the load base is added at runtime).

This page extends the section [Particles in Game UI](ui.md#particles) and describes the effect resource, instance launch and how a mod puts its own effect into a free slot.

## Subsystem

- Particles are run by Particle_Handler: init `0x199D54(92, 32, 184)` (from `0x58E50`), frame `0x19A100` (from `0xF5E18` in the game update `0xF5C38`, after the code that launches effects), drawing `0x19B528` (from `0xF60E4` and `0xF6140`). [code]
- An effect is a resource in the `.pspppprt` format in one of the 92 slots of the registry `*(0x217E04)`. The slot equals the effect ID. The mission effect list is read by `0x4B8FC` from the `Effects` section in `Resource.inp`: the `Effect_Name` key gives the name, the ID is the index of the name in a hardcoded table of 92 strings (`0x4BA4C`). [code]
- Pools: 92 resources, 32 instances of 208 bytes (`*(0x217CE0)`, count `*(0x21E004)`), 512 particles of 160 bytes (`*(0x1E2794)`), 184 render batches of 16 bytes (`*(0x1E278C)`, count `*(0x1E2788)`). There is a second instance pool (`*(0x217E08)`): the first argument of `0x19A9D0`, `0x19AAC0` and `0x19B43C` selects the pool (non-zero main, 0 second). [code]
- If the game has 102 or fewer free particles, the frame's emission is skipped. [S-UI-RE](sources.md#s-ui-re)

## Resource and its relocation

Registration `0x19A688(data, id)` (via `0x19A6C8`) checks `id < *(0x21E000)`, puts the buffer into the slot, relocates it in place (`0x1BA898`), assigns render batches (`0x1BA794`) and writes the ID to `data+0x58`. The game modifies the buffer in place, so the same buffer cannot be registered a second time: it is built again. [code]

Relocation adds the base to the non-zero header words `+0x40..+0x50` (`sec[0..4]`).

| Word | Contents |
|---|---|
| `sec[0]` | texture set `{count, table}` (`0x19F610`) |
| `sec[1]`, `sec[2]` | materials and geometry |
| `sec[3]` | `{table, count}` of particle definitions (`0x1BABD0`, per definition `0x1BAAC4`) |
| `sec[4]` | `{table, count}` of emission nodes (`0x1BAA28`, per node `0x1BA990`: `+0x80` points to a definition) |

In a definition, `+0x50` is the mesh plus base. The word `+0x54` is the texture: a value of the form `0xFFNNNNNN` is replaced by a pointer to image N of the shared atlas `shared.pspptb` (`*(*(0x1E27F8) + 4)[N]`), any other non-zero value gets the base. While the atlas is not loaded (`*(0x1E27F8) == 0`), the word stays a number and the batch gets an invalid pointer, so the mod checks the atlas before registration. [code]

A batch is looked up by the pair "texture `def+0x54` and blending byte `def+0x58`": a found one is reused, otherwise `0x19A4E4` creates a new one, and its number goes to `def+0x94`. Registering an effect again on an already used pair does not take a new batch. [code]

`0x19A628(id)` returns the number of the slot whose `resource+0x58 == id`, otherwise -1. The mission loader checks exactly this (`0x4B97C`). [code]

Unload `0x19A564(free)` walks all slots. With `free = 1` the slot is freed via `PF_Heap_Free` (`0x1AAE20`); for a pointer not from the game heap the block search (`0x1AB0DC`) finds nothing, and the slot stays occupied by the same pointer, the memory is not touched. With `free = 0` the slot is simply set to zero (`0x4BA20`). So a mod resource in static memory is not corrupted on mission unload, but after an unload with `free = 1` the slot stays occupied: the mod frees it itself. [code]

## Instance and emission

Launch `0x19B2C4(id, mtx, vel, manual, cb, cbArg, layer)` takes a free instance (`+0xBA == 0`), requires `0x19A628(id) != -1` and fills the instance via `0x18B880`: `inst+0xBD = manual`, callback `+0xB0`, its argument `+0xB4`, layer. Launch flags are always `0x11`. Returns the instance number or -1. [code]

- A manual instance (`manual = 1`) is skipped by the common emitter loop `0x19A78C`. Each emission step is called by the code that launched the instance: `0x19AAC0(1, idx, mtx, vel)` sets the carrier matrix and velocity, `0x19A9D0(1, idx)` makes one step, `0x19B43C(1, idx)` ends the instance. [code]
- Matrix and velocity. Bit `0x8` of the definition flags word (`def+0x60`) decides where the spawn comes from. With the bit, the spawn calculation (`0x18CB54`) uses an identity matrix and zero carrier velocity: the instance matrix and `vel` are ignored. Without the bit, it uses the instance matrix and the velocity `inst+0x40` (world m/s). Rotation of the node position and direction by this matrix is enabled by the instance flag `inst+0xBC` (bit `0x10` of the launch flags); `0x19B2C4` always sets it. With `inst+0xBC == 0` only row 3 of the matrix is added to the position. [code]
- Spawn velocity: the node direction (or a random one in the node cone `+0x74/+0x78`), multiplied by `def+0x10 * (1 - rnd * def+0x14)`, plus the carrier velocity multiplied by `def+0x34 + def+0x38 * (2 * rnd - 1)`. A jet can be aimed without matrix rotation by using the carrier velocity. [code]

## Particle

A 160-byte record (created by `0x1989E8`, updated by `0x199330`). [code]

| Offset | What |
|---|---|
| `+0` | position (m) |
| `+16` | velocity (m/s) |
| `+40`, `+44` | lifetime: total and remaining |
| `+112` | pointer to the definition |
| `+157` | alive |

Per-frame update: `vel.y -= def[0x64] * 9.81 * dt`, then damping `vel *= 1 - def[0x7C] * dt`, then `pos += vel * dt`, where `dt = *(float *)0x216024`. So `def+0x7C` is linear velocity damping. Particle physics runs only under a condition on `def+0x94` and `def+0x20`; this condition is not analyzed. [code]

Drawing: for definitions with orientation 1 (`def+0x5B == 1`) the quad is built along the velocity direction, and with `def[0x78] > 0` the second end is shifted by `vel * dt * def[0x78]` (`0x19C0C4`), that is, a tail `def[0x78]` frame steps long. The game's sparks have `def[0x78]` from 2 to 8. [code, game effect data]

## Embedded resource texture (`sec[0]`)

The set `{count, offset table}` is relocated by `0x19F610`, each texture object (0x20 bytes) by `0x1B6364` (`+0` pixels, `+4` CLUT, both plus base). The object fields are read by `0x1B5214` when it writes the texture state to the GE list: [code]

| Offset | Field |
|---|---|
| `+0` | pointer to pixels |
| `+4` | pointer to CLUT |
| `+12`, `+14` | width and height (width also goes to buffer width) |
| `+18` | pixel format (5 = T8, 8 bits); CLOAD of 32 blocks only with 5 |
| `+19` | CLUT format (3 = 8888) |
| `+20` | texture function (TFUNC) |
| `+22`, `+23` | wrap mode for U and V (GE TEXWRAP) |
| `+24` | texture map mode |
| `+26`, `+31` | levels (TEXLEVEL) |
| `+27` | flag, cleared after writing |
| `+28`, `+29` | min and mag filter (GE TEXFILTER) |

The swizzle mode in the TMODE word is constant (`0xC2000001`): pixels must be swizzled (blocks of 16 bytes by 8 rows). The purpose of fields `+22/+23` and `+28/+29` is determined from the GE command numbers (`0xC7` wrap, `0xC6` filter). The texture state is written only if `*(0x1E28D5) != 0` and `word(+0) != 0`; otherwise a single word without texture is sent. [code]

## Custom effect from mod code

The order tested in PPSSPP:

1. Build a `.pspppprt` image in memory with offsets as in the file: a 0x60 header (identity matrix, `sec[3]`, `sec[4]`), N definitions of 0xA0, the definition table and `{table, N}`, N nodes of 0x94, the node table, and `{table, N}` in the last 8 bytes. The words written by the game (header `+0x54..+0x5C`, `def+0x94`) are zero. For two definitions without a custom texture this is 744 bytes; with a custom 32x32 T8 texture (CLUT of 256 entries, swizzled pixels) 2872 bytes.
2. Take an ID slot that the game code launches only for its own boss and that is free: `registry[id] == 0` and `0x19A628(id) == -1`. For example, 81, 73, 80, 79, 78, 84 fit (weapon effects of rare bosses). Do not take IDs that the code launches without the mission list (53, 21, 51, 52, 18, 19, 7..11, 41, 88, 42..47, 54..72, 89, 90, 22..35, 77).
3. Check the shared atlas and the needed image, build the resource again, flush the data cache (`sceKernelDcacheWritebackRange`: GE reads the texture and CLUT from RAM), call `0x19A688(res, id)` and check `registry[id] == res` and `res+0x58 == id`.
4. Launch `h = 0x19B2C4(id, mtx, vel, 1, 0, 0, 1)`: a manual instance, layer 1 (world). `mtx` is identity with row 3 equal to the point, `vel` equals the direction multiplied by the speed.
5. On each push frame call `0x19AAC0(1, h, mtx, vel)` and `0x19A9D0(1, h)`, at the end `0x19B43C(1, h)`. Particles without bit `0x8` live on and fall by themselves. Until `0x19B43C` is called, the instance holds one of the 32 slots; with a full pool `0x19B2C4` returns -1, and the mod skips the push.
6. Free the slot (`registry[id] = 0`) when there is no active instance with this ID (`inst+186`) and no live particle whose `+112` points into our resource. Until then the resource must not be touched.

Pitfalls: registering the same buffer again without rebuilding doubles the pointers; `0x19B2C4` takes the definition from `registry[id]`, so the slot and the ID must match; a resource not from the game heap is not freed on mission unload and the slot is not cleared (see above); do not modify the shared atlas `shared.pspptb` (image 10 is a soft 64x64 blob, the `CharacterShot` blood also uses it).

[emulator] An effect of two billboard particles on an embedded texture with 1 g gravity: several pushes in a row, dozens of emission steps without failures, the slot was taken and returned. Orientation 1 particles on a custom texture were not drawn in PPSSPP, billboards are drawn; the cause was not found.

## Point on a skinned character

- `0x193EE0(model)`: `*(model+0)` is the root object, its matrix `+0` is set as WORLD (`0x1B8820`); `*(model+0x18)` is the skeleton (`+0` node count, `+4` array of 272-byte nodes); `*(model+0x1C)` is the skin. `0x1B3D04` takes for each bone of a group the node matrix `+64` and passes it to GE (BONE command `0x2A000000`). What exactly goes into the GE data is not visible from the VFPU code. [code]
- World to screen `0x1B869C(cam, pt, out)`: camera `*(0x216658)`, the point is multiplied by the matrix `cam+0x40`, divided by `-w`, screen size `cam+212/+216`; Y is flipped (H - y), X is mirrored when the mirror mode byte `*(0x1E2814)` is set. That `cam+0x40` is exactly the view-projection matrix is not visible from the code. [code]
- The node matrix `+64` is the skinning matrix in model space (pose times inverse bind), not the bone pose. In PPSSPP on the Agent model (22 nodes, node 0 identity) `root * (skin * p_bind)` gave a mesh point in the world, and its projection matched the particle spawn point (2.8 px on the first push). The matrices are shared by all actors of one model and are rewritten on every draw: they can be read in the effect code pass, this is last frame's data. [emulator]

## Not established

- Definition flags `0x10` and `0x20`, fields `def+0x80`, `+0x98`, `+0x9C`, node `+0x84` (100 in all files) and `+0x8C`.
- The particle physics condition (`def+0x94`, `def+0x20`).
- Whether the 184 batches are reset between missions (`0x1E2788`).
- The values of `*(0x216024)` and `*(0x216020)` were not read live.
- A custom effect on PSP.
