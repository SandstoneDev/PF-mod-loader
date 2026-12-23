# Missions & levels

## 🗺 Mission hub
Pick a city + mode (Mission / Race / TimeTrial). You get the **scene hierarchy** — every
object the mission places: vehicles (with role badges: player / cop / target), characters,
objects, pos-effects, triggers — plus the asset manifest (what the mission preloads).

**🌍 Render 3D scene** draws the whole mission in 3D: the city terrain plus the real
vehicle models at their spawn points, with gizmos for characters / effects / triggers.
Navigate with fly-cam (right-drag + WASD / E·Q / Shift) to tour the map.

Only *real* spawns are shown. A mission's `.MSP` reserves a large fixed pool; the unused
slots sit at the origin and are filtered out (so 15 real cars, not 215 phantoms).

## Editing spawns
Open the mission's `.MSP` (via the mission's `.stf` → mount → the `.msp` file). The spawn
editor lists every entity with editable X / Y / Z (+ heading for vehicles). Coordinates are
in the same world units as the terrain. **Save** writes the positions; on **Build** they're
repacked into the level archive and reach the game.

## Levels / terrain
Terrain is a `.pspchunk` file. Open it for a 3D view with streaming-tile gizmos and the
spawn markers overlaid. Collision (`.pph`) opens as a wireframe of the invisible walls +
track outline. Terrain geometry is viewable; editing terrain meshes/textures isn't
supported yet.

## Scripts
Mission logic + config lives in `.inp` script trees (e.g. `Missions.inp`, `Resource.INP`).
Open them in the script editor (a key→value tree) and edit values in place.
