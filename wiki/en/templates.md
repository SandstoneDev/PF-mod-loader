# Article templates

**Language:** English · [Русский](../ru/templates.md)

[Home](README.md) · [Rules](CONTRIBUTING.md)

Reviewed: public snapshot 2026-12-15. Basis: the wiki editorial standard. The format template relies on format references, for example [S-FORMATS](sources.md#s-formats).

The author fills in the fields below; an unfilled template is not published as a confirmed article.

## Guide

```text
# Task name
Navigation: home and parent section.
Compatibility: DISC_ID, revision or hash, or the exact corpus.
Checked: date, tool version; host, PPSSPP and PSP separately.
Sources: source ids and exact evidence.
What you need: inputs, tools, free space, PSP model if needed.
Steps: one task with exact commands and user placeholder paths.
Expected result: an observable criterion.
Limits: untested environments and possible causes of failure.
Rollback: what to restore and how to check it.
```

## Format reference

```text
# Format
Compatibility, corpus or hash; date; environment and level of evidence; sources.
Purpose and location.
Field table: offset, type and byte order, length, relative base, meaning and confidence.
Invariants and exceptions, bounds and alignments.
Read and write API, supported variants.
Round trip: bytes, contents, tree or geometry; a specific criterion.
Known unknowns and the next test.
```

## Hypothesis or result

```text
# One question
Input version, address space, date.
Claim and confidence.
Method and exact sources: file hash, function or strings, check report.
Observation; interpretation separately.
Alternatives and what refutes the conclusion.
Environment: static analysis, host, PPSSPP or PSP.
Limits and the next checkable step.
Public content: own text and facts; raw data stays with the author.
```
