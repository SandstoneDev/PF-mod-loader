# First texture replacement

**Language:** English · [Русский](../ru/texture-mod.md)

[Home](README.md) · [PSPPTX](pspptx.md) · [Getting started](getting-started.md)

Reviewed: public snapshot 2026-12-15. Basis: pf-mod-suite code and documentation; the user checks a specific mod in their own game. Sources: [S-TEXTURE](sources.md#s-texture), [S-PROJECT](sources.md#s-project), [S-REACH](sources.md#s-reach).

Compatibility: current pf-mod-suite; the original format samples were studied on the European version.

## Before the change

You need a working project, the original texture, your own PNG and a chosen test scene. For a first try, pick a standalone gallery texture that exists in your image. A shared bundle or combi atlas is harder: one change can affect several objects, or a separate copy ends up shadowed by the atlas.

## In the UI

1. Open the image in Texture preview, write down the full path and dimensions.
2. Check the reachability hint and the real target. If it is a copy inside an STF, work in that specific mounted STF.
3. Prepare a PNG with the same dimensions. For the first test pick an opaque texture: the indexed encoder writes alpha=255, PNG transparency is lost. For a noticeable test, add a simple colored mark.
4. Replace PNG and Save. Reopen the preview and check alpha and colors.
5. Build into a new image file (for yourself only), or export a PFMOD 1 package through Mod package if the asset kind is supported ([data mod](data-mod.md#pfmod-1-package)).
6. Open the built image in a **separate new project** and make sure the edit is there.
7. Cold-start the game and get to the chosen scene. Record the result together with the game version and environment.

Expected result: the changed picture is visible in the chosen scene, neighboring elements are not damaged. If it is not there, go through [troubleshooting](troubleshooting.md).

## In the CLI

The example assumes that `picture_30.pspptx` exists at this path in your project. Before running it, replace the name and path with checked ones.

```
pftool tex-encode my-art.png my-project/working/PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Frontend/Gallery/picture_30.pspptx newtex.pspptx
pftool replace my-project PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Frontend/Gallery/picture_30.pspptx newtex.pspptx
pftool build my-project my-mod.iso
```

The original is used as a format template. For a file inside an STF this path is wrong: choose the path inside the unpacked STF. Do not rename a PNG to PSPPTX instead of encoding it.

## Rollback

Restore file from pristine, then a new Build and a repeat of the scene. If the whole bundle and its unpacked copies were replaced separately, make sure that a later repack does not bring back the old edit. Extracted game textures and the built image stay on your own machine.
