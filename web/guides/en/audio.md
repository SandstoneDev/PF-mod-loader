# Audio

The suite decodes the game's audio to WAV on the fly so you can preview it in the browser.

## Formats
- **`.vag`** — Sony PS-ADPCM, short one-shot samples. Decoded natively, plays in the editor.
- **`.vib` / `.vdb`** — voice/sound banks: many samples + an index. The player lists the
  samples; click one to hear it (used by the Dialogue hub's voice preview).
- **`.at3`** — ATRAC3/ATRAC3+, the streamed music/long clips. Decoded via ffmpeg (must be
  installed) to WAV for preview.
- **`.eva` / `.vbf`** — engine/vehicle sound sets (e.g. engine loops). Previewable.
- **`.pmf`** — full-motion video (cutscenes), standard PSMF/MPEG — see **Game structure**.

## What you can do today
- **Preview** any of the above in the editor.
- **Replace** raw audio files via the file inspector's upload, where the format matches.

## Notes & limits
- ATRAC3 preview needs ffmpeg on your machine; without it `.at3` won't decode.
- Re-encoding to ATRAC3 (to author new music) isn't built in — replacing `.at3` requires a
  correctly-formatted ATRAC3 file produced elsewhere.
- Bank internals (re-indexing a `.vib`/`.vdb` with new samples) are not yet editable;
  same-format same-size sample replacement is the safe path.
