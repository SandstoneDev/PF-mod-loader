# Getting started

**Language:** English · [Русский](../ru/getting-started.md)

[Home](README.md) · [Quick start](quick-start.md) · [Tools](tools.md) · [Compatibility](compatibility.md)

Reviewed: public snapshot 2026-12-15. Basis: pf-mod-suite documentation and code. Sources: [S-SUITE](sources.md#s-suite), [S-PROJECT](sources.md#s-project).

Compatibility: Pursuit Force USA UCUS98640 1.00; support for each editor is stated in its article.

## Choose how to make the change

There are two paths, and neither changes the game executable.

| Task | Route | Limit |
|---|---|---|
| Ready-made game settings (jump and lock-on limits, graphics, vehicle exit, quick start) | Mod patch → Install mods: mod runtime as a plugin and checkboxes for the bundled mods ([quick start](quick-start.md)) | PPSSPP or a PSP that runs homebrew |
| Your own asset replacement without building an image | Editor → Mod package → PFMOD 1 package in `PSP/MODS/UCUS98640/` ([data mod](data-mod.md)) | Needs the mod runtime; supported asset kinds only |
| A picture, parameters in a file, existing placement | Editor: open your image, edit, Build into a new image file | The built image is for personal use only |
| Change game logic | Research the game code and the specific function ([engine](engine.md), [mod system](mod-system.md)) | INP does not replace the whole mission code |

Build creates a new image from the source image and the project edits. It is not a patcher: the game executable does not change, the source image stays as it was. The built image contains game data and must not be distributed.

For your first mod, pick one noticeable texture and write down its name and size. This scenario is easier to narrow down than a change to several systems at once.

## Preparation

- Your own game image, ISO or CSO; keep the original separately.
- Free space for the project. In lazy mode only opened files are extracted; full extraction takes about 1 GiB.
- pf-mod-suite and Python 3.10 or newer.
- A separate project folder. Running `pftool open` again on an occupied folder recreates the working directories; to continue, open the existing folder in the UI.
- A test environment and the recorded [game identity](compatibility.md#what-to-record-before-testing).

## Starting the editor

In the tool folder (the unpacked PF-mod-loader archive or a clone of the repository):

```
pip install .
python -m uvicorn web.server:app --port 1337
```

Open `http://localhost:1337` in a browser. Select the image and a new project folder, press Open image. Opening reads only the image index: the tree appears at once, and a file is extracted when the editor opens it. The tree must show the contents of ALL.PAK; an empty tree does not count as a successful archive open. Export data extracts everything ([details](tools.md#opening-an-image-without-full-extraction)).

## Expected result

The editor shows the project and the asset. Next step: [texture replacement](texture-mod.md) or [data mod](data-mod.md). After Save the edit is in the project folder; after Build it must end up in a separate image file, after a Mod package export in the package folder. Starting the game and checking the effect in it are separate actions.

## Limitations

The preview does not prove that the changed asset works in the game. Some older format descriptions were made on the European version; the USA version needs its own test. The tool does not transfer addresses between game versions.
