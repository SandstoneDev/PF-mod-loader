# Glossary

**Language:** English · [Русский](../ru/glossary.md)

[Home](README.md) · [Mod system](mod-system.md) · [Engine map](engine-map.md)

Reviewed: public snapshot 2026-12-15. Term sources: [S-PROJECT](sources.md#s-project), [S-ADAPTER](sources.md#s-adapter), [S-MODSYS](sources.md#s-modsys).

## Addresses and files

| Term | Meaning in this wiki |
|---|---|
| Identity | A set of attributes of a specific input file or build, including the hash |
| ELF VA | Virtual address in the game executable; always state the base |
| Runtime VA | Address in the loaded process |
| File offset | Position of a byte in the file |
| Relocation | Conversion of references when the base or the layout changes |
| Interior pointer | A pointer into a larger area; usually it cannot be freed as a separate allocation |
| Historical ptr | An address from a past observation; the lifetime of the object at it is not guaranteed |

## Tool

| Term | Meaning in this wiki |
|---|---|
| Working | The editable copy of a pf-mod-suite project |
| Pristine | A snapshot of the original files for restore |
| Output | What the tool writes; chosen separately from the source |
| Mount | Attaching a container to the game loader or to the editor tree; these cases differ |
| Shadowed | Another copy or container has priority, and an edit of the chosen copy does not reach the consumer |
| Reachability | A static estimate of the path to a resource, not proof of a read in the game |
| Round-trip | A decode/encode check with an explicitly stated equality criterion |
| Binding | A confirmed link between a resource field and its consumer in the game, with the rules for changing it |

## Mod system

| Term | Meaning in this wiki |
|---|---|
| Package | The folder `PSP/MODS/UCUS98640/<id>/` with `mod.ini`; [Mod system](mod-system.md) |
| PFMOD 1 | A package that replaces game files at load time (`resource=`) |
| PFMOD 2, kind=builtin | A package that enables a feature already built into the runtime |
| Feature | Code in the runtime with an id, a settings schema and call phases; enabled by a package |
| Flip hook point | The moment between frames on the game thread where mods change game code words |
| `word_switch` | Common service for replacing game code words: places with neighbor words, writes only at the flip hook point, exact restore |
| Guard | A check of the expected state (words, data) before an action |
| Owner / safe-point | The thread and the moment in which an action is safe for the needed state |
| Generation | Generation of a loaded resource; a new load makes old references and commands invalid |
| Mod log | The runtime text log `PSP/SGPROBE/UCUS98640/modlog/current.txt`; [Troubleshooting](troubleshooting.md) |
| Safe mode | A launch with mods disabled for one session (`safe.txt` or L + R + SELECT) |

## Engine

| Term | Meaning in this wiki |
|---|---|
| Justice | The player's Justice meter, object `0x217CE8` in USA; [Game UI](ui.md) |
| EAM | Internal name of the Justice system (`EAM::IsMaxJustice` at `0x46288`); [Engine map](engine-map.md) |
| OSD | In-game HUD, atlas OSD_Main; [Game UI](ui.md) |
| MSP pool | Records of mission entities: tag15 vehicles `*0x215D98` (160 bytes), tag17 characters `*0x215DF0` (80 bytes), tag36 AI `*0x216038` (272 bytes); [Missions](missions.md) |
| Promotion | Binding of an MSP pool record to a live instance by distance; demotion frees the instance |
| Particle registry | 92 resource slots for `.pspppprt`, the slot equals the effect ID, pointer `*(0x217E04)`; [Particles](particles.md) |
| CPU active | An estimate of CPU activity from valid wall/idle increments |
| GE wait | The time the CPU waits for the graphics processor; not a GE load percentage |
