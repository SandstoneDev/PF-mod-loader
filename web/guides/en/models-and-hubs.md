# Vehicles, weapons, characters

These hubs give a focused view of one entity type: a 3D preview, its textures, and the
parameters you can edit.

## 🚗 Vehicles
Pick a vehicle → 3D model + texture gallery + config.
- **3D**: orbit (left-drag) / fly (right-drag). Submeshes are textured; glass and cut-out
  parts render with the correct blend.
- **Textures**: export / replace embedded textures (see **Replacing textures**).
- **Stats** (VehicleStats.dat): the four bars — Acceleration, Handling, Durability, Top
  Speed — are the **cosmetic vehicle-select bars only**. They do **not** change how the
  car drives. Real driving physics is compiled into the game (EBOOT) and isn't file-
  editable. The one data lever that affects handling is **Surfaces.inp** (per-surface grip,
  global to all cars) — edit it from the Tweaks hub.
- **Driver animation** opens the matching character's animation in the Character hub.

## 🔫 Weapons
Pick a weapon → 3D model + parameters (damage, magazine, fire-rate, fire-mode, velocity,
muzzle flash, …) read from `weapons.inp`. Edit and Save (in-place, Restore reverts).
The 🔥 fire preview loads the weapon's GunFlash effect.

## 🧍 Characters
Pick a character → skinned 3D model + skeleton + animation playback (clips play in the
browser) + texture gallery. Body/head textures can be exported/replaced. Characters have
no stat block — only model, textures, animations, and where they spawn.

## Orientation
If a model loads on its side/upside-down in the viewer, that's its native attach-space
orientation, not a bug. Use the manual rotate buttons (⟲X/⟲Y/⟲Z) to pose it; your choice
is remembered per item. It does not change the file.

## What's editable vs baked-in
- **Editable**: textures, the cosmetic stat bars, weapon parameters, Surfaces friction,
  spawn positions, scripts/config (`.inp`).
- **Baked into EBOOT (not file-editable)**: real driving physics, AI behaviour, core game
  logic. Changing those needs an executable patch, which this tool doesn't do.
