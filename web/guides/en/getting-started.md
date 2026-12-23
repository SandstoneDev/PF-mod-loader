# Getting started

PF Mod Suite opens a Pursuit Force disc image, lets you edit its assets, and builds a new
playable image. Your original is never touched.

## The mod loop
1. **Open image** — pick the game `.iso` or `.cso` and an export folder. The suite
   extracts the disc into that folder as a **working** copy plus a **pristine** backup,
   and auto-mounts `ALL.PAK` so its files show in the tree.
2. **Edit** — click files in the tree or use a hub (🚗 Vehicles, 🔫 Weapons, 🧍 Characters,
   💬 Dialogue, 🗺 Missions, ⚙ Tweaks). Each edit is written into the working copy only.
3. **Build** — 🛠 Build repacks everything and writes a new `.iso`/`.cso`.
4. **Play** — run the new image in PPSSPP and check your change.

## Safety net
- **Restore all** reverts every edit back to the pristine backup.
- Nothing you do touches the original disc image — only the working copy and the output.
- Re-opening the same export folder re-attaches instantly (no re-extract).

## Tips
- The first decode of a 3D model is slow; switching back to an already-open tab is instant
  (it's cached) and keeps your camera angle.
- In any 3D view: **left-drag = orbit**, **right-drag = fly** (WASD move, E/Q up·down,
  Shift = faster) — handy for big level/mission scenes.
- A thin bar at the top of the window means the suite is busy processing a file.

Next: see **Replacing textures** for the most common mod.
