# Replacing textures

The most common mod. Pipeline: **export PNG → edit in any image editor → replace → Build**.
The suite converts your PNG back into the game's native format automatically.

## Standalone textures (`.pspptx`)
1. Click a `.pspptx` in the tree → the **Texture** tab shows it + its size/format.
2. **⬇ Export PNG**, edit it in Photoshop/GIMP/etc. **Keep the same width × height.**
3. **⤒ Replace** with your edited PNG. The suite re-encodes it into the original format
   (indexed/RGBA, swizzle, and the GE header) in place.
4. **Build** and run.

## Embedded textures (on a vehicle / character)
Open the 🚗 Vehicle or 🧍 Character hub → pick the entity → the texture gallery shows each
texture with **⬇ Export** and **⤒ Replace**. These are written back byte-exactly into the
model, mapped onto the texture's existing palette by nearest colour.

## Texture bundles (`.pspptb`)
Shared vehicle textures live in a bundle. Open it → grid of textures → **Replace** any
one. Size + format are preserved (auto-resized to the original).

## Embedded & menu textures (combined atlases)
Some textures aren't loose `.pspptx` files — they're **embedded inside a model** or a
**combined atlas**. The whole front-end menu is one atlas: `frontendcombi_textures.pspp3d`
holds ~293 textures, and the game draws them **by index**, so editing the loose
`Data/Frontend/.../GameSelect_Maingame.pspptx` does NOTHING.

How to edit these:
- Open a model (`.pspp3d` / `.psppve`) and click the **Texture** tab → you get a gallery
  of every embedded texture with its `#index · size`, a filter (type `256×128` or an
  index), and **Replace** on each tile.
- For vehicle / character textures, use the 🚗 / 🧍 hub gallery instead.
- For the front-end menu, open `Data/FrontEnd/frontendcombi_textures.pspp3d`, Texture tab,
  find your screen visually in the 293 gallery, Replace.

## Will my edit actually reach the game? (reachability)
When you open a file the editor shows a **reachability chip**:
- **✅ loaded by game** — edit it, it works.
- **⚠ NOT loaded — shadowed** — the game ignores this file (it's served from an atlas).
  Click **"open real target ›"** to jump to the file you should edit instead.
- **❓ may not load** — not referenced anywhere; editing may have no effect.

The **Build** dialog also lists any edited files that won't take effect, with the real
target to edit. Use these — they prevent the "edited but nothing changed" trap.

## Other reasons a texture might not show
- **Wrong size** — keep the exact original width × height (the suite resizes, but odd
  ratios distort).
- **Indexed palette** — indexed textures are re-quantized to ≤256 colours; very colourful
  art may band. That's inherent to the format, not a bug.
- **Old image loaded** — after Build, make sure PPSSPP runs the *new* output image, not a
  cached/old one. See **Building & troubleshooting**.

## What you can't do
- Change a texture's resolution or pixel format (in-place edits keep the original size).
- Add new textures (only replace existing ones).
