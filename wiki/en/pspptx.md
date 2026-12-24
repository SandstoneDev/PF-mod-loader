# PSPPTX format

**Language:** English · [Русский](../ru/pspptx.md)

[Home](README.md) · [Formats](formats.md) · [Texture replacement](texture-mod.md)

Reviewed: public snapshot 2026-12-15. Basis: the studied European version corpus, code and tests of the pf-mod-suite texture codec. Source: [S-TEXTURE](sources.md#s-texture).

Compatibility: Pursuit Force; support for all possible GE pixel formats is not claimed.

## Header, little endian

| Offset | Type | Field |
|---|---|---|
| +0x00 | u32 | Pixel data offset |
| +0x04 | u32 | Palette offset |
| +0x08 | u32 | Padding, service word |
| +0x0C | u16 | Width |
| +0x0E | u16 | Height |
| +0x10 | u16 | Buffer width in texels |
| +0x12 | u8 | Pixel format |
| +0x13 | u8 | Palette format |

Known pixel format values: 0 RGB565, 1 RGBA5551, 2 RGBA4444, 3 RGBA8888, 4 indexed4, 5 indexed8. The values 6, 7 and 8..10 correspond to wider indexes and DXT in the platform numbering; their presence in the numbering does not mean a ready encoder in pf-mod-suite.

## Pixel layout

Textures are often swizzled. The usual swizzle block is 16 **bytes** wide and 8 rows high. Do not confuse bytes with texels: the number of texels in a block depends on the pixel format. The buffer width can differ from the visible width. For small images the codec uses separate handling; do not apply the general swizzle without checking the sizes.

Indexed4 uses up to 16 palette entries, indexed8 up to 256. The color and alpha of the source also depend on the palette format. A separate encoder supports pixel formats 3, 4, 5. For indexed4/8 it quantizes RGB and writes alpha=255 for the whole palette. This path loses PNG transparency; for a first replacement choose an opaque texture with palette format 3. Other palette formats are not confirmed for this encoder. Replacing an embedded texture goes another way and needs a separate check.

A PFMOD 1 package accepts `.pspptx` with palette format 3 in three corpus layouts: indexed8 (palette 0x20, pixels 0x420), indexed4 (palette 0x20, pixels 0x60), RGBA8888 (pixels 0x20); size up to 512×512 ([data mod](data-mod.md#pfmod-1-package)).

## What to keep for the first replacement

Keep the original sizes and format, use the original PSPPTX as a template, make sure that the resource source is right. For a bundle or an embedded texture, do not replace the container with an arbitrary standalone PSPPTX.

Encoding is in `pflib.texture` (`encode_pspptx`) and in the `tex-encode` CLI. The exact support is defined by the code and the test of the chosen format.
