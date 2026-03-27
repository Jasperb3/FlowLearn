import numpy as np
import sys
sys.path.insert(0, "/home/j/ai/speechbot/kokoro")

from voice_effects import apply_effects_to_array


def test_apply_effects_to_array_returns_array():
    audio = np.zeros(24000, dtype=np.float32)  # 1 second silence
    result = apply_effects_to_array(audio, 24000, "ai_assistant")
    assert isinstance(result, np.ndarray)
    assert result.dtype == np.float32
    assert len(result) > 0


def test_apply_effects_to_array_all_chains():
    audio = np.random.randn(24000).astype(np.float32) * 0.1
    chains = ["broadcast", "ai_assistant", "cinematic", "vintage_radio", "wise_mentor", "energetic"]
    for chain in chains:
        result = apply_effects_to_array(audio, 24000, chain)
        assert isinstance(result, np.ndarray), f"Chain {chain} did not return ndarray"
        assert len(result) > 0, f"Chain {chain} returned empty array"
