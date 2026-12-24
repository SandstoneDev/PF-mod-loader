# Editorial rules

**Language:** English · [Русский](../ru/CONTRIBUTING.md)

[Home](README.md) · [Templates](templates.md) · [Sources](sources.md)

Reviewed: public snapshot 2026-12-15.

## Article type

- A guide helps to do one task: what is needed in advance, steps, expected result, limits, rollback.
- A reference describes a layout or an API: types, offsets, invariants, format variants, reading and writing, the round-trip criterion.
- A research article contains a hypothesis, sources, the degree of confidence, counterarguments and the next test.

Do not mix these levels. Do not present an example from research as an accepted install procedure.

## Checkable claims

For a technical fact, give the source id from the [catalog](sources.md), the game version and the test environment: static analysis, a synthetic test, PPSSPP or PSP. An address has meaning only together with the version of the executable (USA UCUS98640 1.00, see [compatibility](compatibility.md)). State Unknown explicitly. Do not write "not in the game" if all that is known is "not found in this search".

## Language

Plain technical text, exact file and API names. No long dashes and no marketing claims.

The wiki is kept in two languages: `wiki/en/` and `wiki/ru/`, the same pages with the same file names. A change to one version needs the same change to the other: the same headings in the same order, the same tables, links and source ids. Facts, numbers, addresses, file names, commands, log lines and ini keys are the same in both versions. Verification notes are translated exactly, never stronger. Terms follow the glossary `docs/wiki/glossary-en.json`.

## What to accept

Own explanations, format facts, small own synthetic examples and links to primary sources.

Do not accept: game images, executables and modules, extracted or converted resources, saves, memory dumps, decompiler output and line-by-line retellings of functions, large tables of instructions or bytes, materials of closed SDKs, keys, links to places that distribute games or firmware. Describe behavior, formats, addresses and formulas in your own words.

## Check before a pull request

```
python docs/wiki/audit.py --tree wiki/ru --metadata-only
python docs/wiki/audit.py --tree wiki/en --metadata-only
```

The check covers links, anchors, reachability of pages from the home page, the "Checked" line, the source link and the source catalog. The report is written to `work/wiki/` (a local folder, not part of the repository).
