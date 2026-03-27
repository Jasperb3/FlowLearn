import sys
import json
import tempfile
import types
from pathlib import Path
from unittest.mock import MagicMock

# Stub out heavy deps before importing ollama_discussion
for mod in ("kokoro", "sounddevice", "soundfile", "ollama"):
    sys.modules.setdefault(mod, MagicMock())

# Stub kokoro.KPipeline so module-level _pipeline = KPipeline(...) doesn't crash
kokoro_mock = sys.modules["kokoro"]
kokoro_mock.KPipeline = MagicMock(return_value=MagicMock())

sys.path.insert(0, "/home/j/ai/speechbot/kokoro")

from ollama_discussion import save_history, load_history


def test_save_and_load_roundtrip(tmp_path):
    messages = [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi there"},
    ]
    save_history(messages, "20260101_120000", history_dir=tmp_path)
    loaded = load_history("20260101_120000", history_dir=tmp_path)
    assert loaded == messages


def test_load_last_returns_most_recent(tmp_path):
    msgs1 = [{"role": "user", "content": "first"}]
    msgs2 = [{"role": "user", "content": "second"}]
    save_history(msgs1, "20260101_100000", history_dir=tmp_path)
    save_history(msgs2, "20260101_110000", history_dir=tmp_path)
    loaded = load_history("last", history_dir=tmp_path)
    assert loaded == msgs2


def test_load_nonexistent_raises(tmp_path):
    try:
        load_history("99991231_235959", history_dir=tmp_path)
        assert False, "Should have raised FileNotFoundError"
    except FileNotFoundError:
        pass
