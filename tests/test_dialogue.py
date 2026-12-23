import os
import pytest
from pflib import dialogue, textdat

from tests import gamedata

TEXT = "Data/Text"
SPEECH = "Data/Sounds/Speech"


def _need(rel):
    return str(gamedata.need(rel))


def test_list_and_load_mission():
    text = _need(TEXT)
    ms = dialogue.list_missions(text)
    assert ms and 1 in ms
    m = dialogue.load_mission(text, 1)
    assert m["count"] > 0 and m["rows"]
    # the 5 language columns are parallel by index
    assert set(m["langs"]) <= {"EN", "FR", "GE", "IT", "SP"}
    r0 = m["rows"][0]
    assert "index" in r0 and "text" in r0 and "is_dialogue" in r0
    # at least one flagged dialogue line exists
    assert any(r["is_dialogue"] for r in m["rows"])


def test_build_lang_roundtrip():
    text = _need(TEXT)
    m = dialogue.load_mission(text, 1, ["EN"])
    strings = [r["text"].get("EN", "") for r in m["rows"]]
    name, out = dialogue.build_lang(text, 1, "EN", strings)
    assert name.lower().startswith("m1_") and out
    # rebuilt table decodes back to the same strings
    assert textdat.read(out)["strings"] == strings


def test_speech_samples_and_decode():
    speech = _need(SPEECH)
    s = dialogue.speech_samples(speech, 1, "EN")
    if not s:
        pytest.skip("no m1 speech bank")
    assert "speaker" in s[0] and "sample_index" in s[0]
    wav = dialogue.decode_sample(speech, 1, "EN", 0)
    assert wav[:4] == b"RIFF"
