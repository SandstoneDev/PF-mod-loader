# Building & troubleshooting

## Build
🛠 **Build** turns your edited working copy into a new playable image. It:
1. Re-packs any mounted level archives (`.stf`) that you edited.
2. Re-packs `ALL.PAK` (with all your replaced files).
3. Rebuilds the `.iso` (or compresses to `.cso` if you chose that output).

Pick the output path/format and Build. Your original disc image is untouched.

## Run it
Open the **new output image** in PPSSPP. Drive to where your change is and check it.

## The Build dialog checks your edits first
When you open Build, a coverage panel classifies every edited file and **warns about any
that won't take effect in-game** (e.g. a menu texture that's served from a combined
atlas), pointing you to the real file to edit instead. Green = all your edits are loaded
by the game. Heed it before building.

## "I edited something but the game looks unchanged"
First: re-open the file and read its **reachability chip** — if it says **⚠ shadowed** or
**❓ may not load**, you edited a file the game doesn't read; click "open real target ›"
and edit that instead (see **Replacing textures**). If the chip is ✅, check these in
order — the first is by far the most common:
1. **Wrong image loaded.** Make sure PPSSPP is running the *new* file you just built — not
   the original, and not a copy in PPSSPP's recent list. Remove the old one from the list
   if unsure. PPSSPP can also cache a previously-loaded disc — fully reload.
2. **Edit didn't reach the image.** Re-open your built image in the suite and look at the
   file you changed — if it shows your edit, the build is fine and it's an emulator issue
   (step 1). If not, re-do the edit and Build again.
3. **The asset isn't the one you think.** Many cars share a textures bundle; a character
   may use a different texture than expected. Confirm in the relevant hub which file feeds
   the thing you see in-game.

## Restore
- **Restore all** reverts every edit to the pristine backup — a clean slate without
  re-extracting.
- Per-file restore is available where shown; in-place edits are always reversible.

## Performance notes
- The first Build extracts/repacks the full disc and can take a minute on a ~1 GB image.
- CSO output is smaller but slower to build (extra compression pass).
