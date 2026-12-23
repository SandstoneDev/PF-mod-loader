import sys, struct
from pathlib import Path
import pytest
from pflib import audio
from tests import gamedata

def test_build_cmd_uses_ffmpeg_and_overwrites():
    cmd = audio._build_cmd("ff.exe", "in.at3", "out.wav")
    assert cmd[0] == "ff.exe"
    assert "-i" in cmd and "in.at3" in cmd and "out.wav" in cmd
    assert "-y" in cmd                       # overwrite without prompting

def test_at3_to_wav_invokes_runner(monkeypatch, tmp_path):
    calls = {}
    def fake_run(cmd, **kw):
        calls["cmd"] = cmd
        Path(cmd[-1]).write_bytes(b"RIFF....WAVE")     # pretend ffmpeg wrote a wav
        class R: returncode = 0; stderr = ""
        return R()
    monkeypatch.setattr(audio.subprocess, "run", fake_run)
    out = audio.at3_to_wav(str(tmp_path / "x.at3"), str(tmp_path / "x.wav"), ffmpeg="ff.exe")
    assert Path(out).exists() and calls["cmd"][0] == "ff.exe"

def test_at3_to_wav_raises_on_ffmpeg_failure(monkeypatch, tmp_path):
    def fake_run(cmd, **kw):
        class R: returncode = 1; stderr = "boom"
        return R()
    monkeypatch.setattr(audio.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError):
        audio.at3_to_wav(str(tmp_path / "x.at3"), str(tmp_path / "x.wav"), ffmpeg="ff.exe")

def _ffmpeg():
    """$PF_FFMPEG (as the web editor uses it), else ffmpeg on PATH."""
    import os, shutil
    env = os.environ.get("PF_FFMPEG")
    return env if env and os.path.isfile(env) else shutil.which("ffmpeg")

@gamedata.requires("Music/M2_Briefing_EN.at3")
@pytest.mark.skipif(not _ffmpeg(), reason="set PF_FFMPEG or put ffmpeg on PATH")
def test_real_at3_to_wav(tmp_path):
    at3 = gamedata.need("Music/M2_Briefing_EN.at3")
    out = audio.at3_to_wav(str(at3), str(tmp_path / "real.wav"), ffmpeg=_ffmpeg())
    data = Path(out).read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"
