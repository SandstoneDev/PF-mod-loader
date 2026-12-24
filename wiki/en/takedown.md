# On-foot takedown

**Language:** English · [Русский](../ru/takedown.md)

[Home](README.md) · [Target lock](targeting.md) · [Vehicle jump](vehicle-jump.md) · [Formats](formats.md) · [Resource loading](resource-loading.md)

Reviewed: public snapshot 2026-12-15. Basis: static analysis of the USA executable and observations in PPSSPP; the takedown itself was not tested on screen or on PSP. [S-TAKEDOWN47](sources.md#s-takedown47).

Compatibility: the first Pursuit Force, USA UCUS98640, ELF SHA256 `a21871faf40b3b47fa4c1d1c6c25fb1b6f10df2be9b6e18488d9facd9fb5890e`, addresses are VAs from 0.

Reference for the on-foot takedown: conditions, state machine, animation, camera and data.

## How a takedown starts

The player on foot presses attack next to an enemy. The fire decision `42534` calls `41840`; on success it starts a two-character scene. Static analysis.

| Condition in 41840 | Field |
|---|---|
| The attacker is player-controlled and on foot | `+400 == 0`, `+0x128 == -1`, `+520 != 3` |
| There is a target | `+0x1C8` (source record index) is not less than 0 |
| The target is spawned and hostile | runtime slot of the record `+48 ≥ 0`; `23C14`: `+400 == 1` and faction 3 in the AI table `*(0x216038) + 272·idx + 32` |
| The target is alive and marked | health `+0x120 > 0`, flag `0x40000` in `+0x144` |
| Distance | less than 1.5 m (square < 2.25) |

The flag `0x40000` is set by character category callbacks installed by mission code (`dword_215DE0`, example `33774`). So outside a mission with such code an on-foot enemy cannot be taken down. The target of the player on foot is chosen by `E992C`: the nearest live hostile character from the lock list, see [target lock](targeting.md).

## Scene start

Code `42FF4..432E8` (A attacker, V victim):

1. `A+0x21C` = runtime slot of V.
2. The meeting point (`330E0` or the position of V) is written to `A+0x90` and `V+0x90`; the direction of V is copied to both in `+0xA0`.
3. Variant v: if A stands in front of V, `v = trunc(rand·2)` (0 or 1), otherwise 2. Written to both in `+0x218`. A is moved back along the direction by a distance from the table `0x1DFD58`.
4. Messages `+0x214`: A gets TAKEDOWN (16), V gets TAKENDOWN (17).

## State machine

Names `39E24`, messages `39F6C`, callbacks `0x1DF3C8` (init, update, exit), transitions `0x1DF5F0` (77 triples).

| State | init | update | exit | Exit on NEXT |
|---|---|---|---|---|
| 3 TAKEDOWN | 3A108 | 3A624 | 3A3A8 | ON_FOOT |
| 4 TAKENDOWN | 3A9A0 | 3AA90 | 3AB10 | ARRESTED |

The callback table stores 8-byte entries (function, zero). For state 3, init is at `0x1DF414` (`0x3A108`), update at `0x1DF41C` (`0x3A624`), exit at `0x1DF424` (`0x3A3A8`); for state 4 the neighboring words at `0x1DF42C`, `0x1DF434`, `0x1DF43C`. The clip choice in the update `0x3A624` is made by the calls `jal 0x1AE3C` at addresses `0x3A668` and `0x3A908`. Static reading of the USA ELF.

Init of both puts the character at the meeting point (`+0x40 ← +0x90`, `+0x50 ← +0xA0`), clears the flag `0x40000`, resets the timer `+0x194`. Init of the attacker builds the camera matrix and starts the takedown camera of variant v.

## Animation

- The group `*(0x215E38)` is `Male1_OnFoot`. Clip: `1AE3C(group, index)` = clip table + 32·index.
- The attacker plays `110 + 2v`, after the end `111 + 2v` (0 frames). The victim plays `116 + v`.
- Pose: `1A02F4(clip, 3, time)` writes each channel to the global buffer of layer 3; the character is not passed explicitly, the buffer is filled by the character currently being updated.
- Time grows by the frame step. The scene lasts exactly as long as the clip (`clip+0x10`): the attacker gets bit `0x4000000` in `+0x140`, then NEXT; the victim gets NEXT.

| Clip | Frames | Clip | Frames |
|---|---|---|---|
| 110 | 110 | 116 | 110 |
| 112 | 120 | 117 | 120 |
| 114 | 109 | 118 | 100 |

Attacker clip events (16 bytes: time, type, parameter, extra):

| Type | Action |
|---|---|
| 6 | takedown camera frame `parameter - 2`; parameter 1 returns the normal camera |
| 1 | hit sound from the table `0x216870..` |
| 4, parameter 3 | bit `8` in `+0x144` |

The tool's `pflib/anim.py` reads the channels and keys of `.anp` clips; it does not parse clip events. [S-TAKEDOWN47](sources.md#s-takedown47).

## Camera

Three slots `0x217A60` are filled by `1FAA4` from the files `Data\Cameras\Male1_TakeDownBackA.CAM`, `Male1_TakeDownFrontA.CAM`, `Male1_TakeDownFrontB.CAM`. The slot index equals v. `1F660(camera, frame)` picks the visible one of the four points of a frame.

The number of the active takedown camera is in `0x217A6C` (minus 1 means the normal camera). It is written by `0x1F8D0`, `0x1F9BC`, `0x3A108` (init), `0x3A3A8` (exit) and `0x3A624` (update); it is read by the camera driver `0x1FC50`. The native `0x1F9BC` sets `0x217A54`, `0x217A58`, `0x217A6C` to minus 1, and the driver skips the takedown camera. Static analysis of the USA ELF.

## End of the scene

The attacker exit `3A3A8` takes the victim's weapon (if it has ammo), counts the takedown in the statistics (`ED0F4(4, …)` outside the frontend), turns the attacker to the nearest marked enemy and turns off the takedown camera. The victim goes to ARRESTED.

## Where the data is

`Male1_OnFoot.anp` is in ALL.PAK and in 16 `Mission.stf` bundles of USA on-foot missions; the copy in the STF has priority ([resource loading](resource-loading.md)). MSP tag 87 (on-foot takedown points) is present in City06, Coastal05, Coastal06, Desert02, Desert05, Freeway02, Freeway03, Freeway06, Snow03, Snow05.

## Tested in PPSSPP

- A modified `Male1_OnFoot.anp` in `Mission.stf` of City01 and Freeway02 is loaded: in the live group, clips 110..118 have the new length. The takedown itself was not observed on screen.
- In free roam (Default mode) an on-foot enemy can be spawned with an MSP record, but the takedown does not start: there is no mission code that makes it hostile and sets `0x40000`.

## Open questions

- The exact purpose of `330E0`, `22658` and the offsets `0x1DFD58`.
- The victim exit `3AB10` and the ARRESTED state are not analyzed.
- The takedown was not tested on PSP.
