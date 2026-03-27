import sys
import json
import tempfile
from pathlib import Path
sys.path.insert(0, "/home/j/ai/speechbot/kokoro")

from voice_config import VoiceConfig, VoiceConfigManager


def test_new_fields_have_correct_defaults():
    config = VoiceConfig()
    assert config.enhancement_model is None
    assert config.probing_model is None
    assert config.synthesis_model is None
    assert config.save_audio is False


def test_new_fields_save_and_load_roundtrip():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "voice_config.json"
        manager = VoiceConfigManager(config_path)
        config = VoiceConfig(
            enhancement_model="qwen2.5:3b",
            probing_model="qwen2.5:3b",
            synthesis_model=None,
            save_audio=True,
        )
        manager.save_config(config)
        loaded = manager.load_config()
        assert loaded.enhancement_model == "qwen2.5:3b"
        assert loaded.probing_model == "qwen2.5:3b"
        assert loaded.synthesis_model is None
        assert loaded.save_audio is True


def test_missing_new_fields_in_json_use_defaults():
    """Old config files without new fields should still load."""
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "voice_config.json"
        config_path.write_text(json.dumps({"voice": "af_heart", "ollama_model": "mistral-small3.2"}))
        manager = VoiceConfigManager(config_path)
        config = manager.load_config()
        assert config.enhancement_model is None
        assert config.save_audio is False
