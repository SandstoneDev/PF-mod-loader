"""Audio conversion helpers. .at3 (ATRAC3/ATRAC3plus) -> WAV via ffmpeg."""
import shutil
import subprocess


def find_ffmpeg(explicit=None):
    """Locate the ffmpeg executable: explicit path, else PATH."""
    if explicit:
        return explicit
    found = shutil.which("ffmpeg")
    if not found:
        raise RuntimeError("ffmpeg not found on PATH; pass ffmpeg=<path>")
    return found


def _build_cmd(ffmpeg, src, dst):
    return [ffmpeg, "-y", "-i", src, dst]


def at3_to_wav(src: str, dst: str, ffmpeg=None) -> str:
    """Decode an .at3 file to a PCM .wav. Returns the output path. Raises on failure."""
    exe = find_ffmpeg(ffmpeg)
    proc = subprocess.run(_build_cmd(exe, src, dst), capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {proc.stderr[-400:]}")
    return dst
