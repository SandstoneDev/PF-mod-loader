# Game structure

**Language:** English · [Русский](../ru/engine.md)

[Home](README.md) · [Engine map](engine-map.md) · [Resources](resource-loading.md) · [Missions](missions.md)

Reviewed: public snapshot 2026-12-15 (static analysis; the subsystem layout is derived from EU UCES00019, the loader and the frame are analyzed separately on USA UCUS98640). Sources: [S-ENGINE](sources.md#s-engine), [S-IDENTITY](sources.md#s-identity), [S-ENGRES](sources.md#s-engres).

Pursuit Force uses its own resource structures and native PSP code. Handler names and prototype symbols help build the engine map, but do not prove full recovery of every subsystem. USA addresses and details: [engine map](engine-map.md).

## Main parts

| Part | What it connects |
|---|---|
| Frontend | Menu pages, callbacks, text, atlases; [Game UI](ui.md) |
| World and mission | Mission registry, resource manifests, MSP, native MissionCode; [missions](missions.md) |
| Entities | Vehicles, characters, weapons, objects, their models and state |
| Simulation | Physics, collision, AI, surfaces |
| Presentation | GE display lists, materials, textures, animation, effects: [particles](particles.md) |
| Services | Allocators, file paths, audio, input, savedata, PMF |

On the disc the game executable is at `PSP_GAME/SYSDIR/EBOOT.BIN`. Resources are under `PSP_GAME/USRDIR/`, including `ALL.PAK` and `MusicPSP.pak`. PAK contains nested STF files and standalone resources. The entry count depends on the specific image and region, so the EU value is not a norm for every version. [S-PAK](sources.md#s-pak). Formats: [PAK](pak.md), [STF](stf.md), [INP](inp.md).

## Where to change behavior

INP keeps parameter trees and lists. MSP keeps placements and some event data. Compiled logic reads them; parameters do not guarantee independent control of any system. For example, the initial traffic flag can later be overwritten by mission code. A cosmetic vehicle bar in the frontend also does not prove a physical effect of the parameter.

For a new feature you need to link the file, the loader, the field in memory and the consumer. If only the file structure is established, describe it as a file structure. Confirm the semantics and the effect separately.

## Threads and frame

The game is single-threaded, except PMF and sound playback. Watching the main frame therefore does not cover audio, I/O and video. PMF movies have their own loop, so the mod interface may be unavailable during a movie. The pause that the mod system sets stops the main game thread at a frame boundary; it does not mean a full freeze of the whole PSP. Order of the frame steps: [engine map](engine-map.md#architecture). [S-ENGRES](sources.md#s-engres).
