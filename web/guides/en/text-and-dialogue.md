# Text & dialogue

All menu, HUD, and dialogue text is stored in data files (not the executable), so it's
fully editable — the safest, highest-impact mod surface. Great for translations, reword,
or fixes.

## 💬 Dialogue hub
Shows the real spoken-dialogue lines per mission, in five languages (EN / FR / DE / IT /
ES). Pick a language to highlight that column and play the matching voice clip; the
waveform draws with a playhead while it plays.

- Edit a line's text and **Save** — it writes back into the language's table byte-safely.
- System text (memory-card prompts, "FIRE", etc.) is classified separately and edited via
  the raw `.dat` in the inspector, not the dialogue editor, so the dialogue list stays
  clean.
- The line↔voice link is fixed by the engine; the editor shows the speaker + clip as a
  reference, it can't re-time the voice.

## UI / menu / system strings
Open a `Text/*.dat` file in the inspector — it opens as a string table (id-indexed, all
five languages side by side). Edit any cell and Save. This covers menu labels, HUD strings,
and system messages.

## Tips
- Keep lines a sensible length — very long strings can overflow on-screen boxes.
- Translate id-for-id: the same row is the same string across all five languages, so a
  good workflow is to edit one language fully, then mirror to the others.
- Voice audio itself (the spoken clips) lives in audio banks — see **Audio**. Editing text
  doesn't change the spoken voice.
