import subprocess, sys

def test_trainer_cheats_offline(tmp_path):
    out = tmp_path / "pf.ini"
    r = subprocess.run([sys.executable, "-m", "pftool.cli", "trainer-cheats",
                        "--base", "0x08804000", "--out", str(out),
                        "--names", "unlock_all,no_traffic"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    txt = out.read_text()
    assert "_S UCES00019" in txt and txt.count("0xFFFFFFFF") == 7
