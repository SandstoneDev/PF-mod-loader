# Contributing

Thank you for helping. Please read this before you open an issue or a pull request.

## What we cannot accept

- Game data in any form: disc images, executables or modules of the game, files extracted from the
  game, converted or re-encoded game assets, saves, memory dumps, screenshots of game files in a hex
  editor, long hex tables copied from the game.
- Output of a decompiler or disassembler, or code rewritten line by line from it. Describe what the
  game does (behaviour, formats, addresses, formulas) in your own words instead.
- Material from any console SDK (headers, libraries, documentation), firmware, keys, or anything
  under a confidentiality agreement.
- Links to places that offer games, firmware or keys.

## Bug reports

Attach the mod log only (see [wiki/en/quick-start.md](wiki/en/quick-start.md)). Do not attach saves, game
images or game files.

## Code

- Python 3.10+. Run `pytest` before a pull request; tests must use synthetic data. Tests that need
  real game data must skip unless `PF_GAME_DIR` (or `PFEJ_DATA`) is set.
- No personal paths, user names or e-mail addresses in code, tests or docs.
- New third-party code: say where it comes from and its licence, and add it to NOTICE.

## Documentation

The wiki is Markdown in `wiki/en/` and `wiki/ru/`, the same pages in both languages: a change to one
version needs the same change to the other. Run `python docs/wiki/audit.py --tree wiki/en --metadata-only`
and `python docs/wiki/audit.py --tree wiki/ru --metadata-only`
before a pull request; it checks links, anchors and the page format.

## Licence of contributions

By contributing you agree that your code is released under the MIT licence and your documentation
under CC BY 4.0, the licences of this repository.

This is a free, non-commercial project: we do not take donations and do not offer paid builds or
early access.
