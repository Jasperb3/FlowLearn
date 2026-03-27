import numpy as np
import sys
sys.path.insert(0, "/home/j/ai/speechbot/kokoro")

from voice_effects import apply_effects_to_array, get_chain, _CHAIN_FACTORIES, _chain_cache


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


def test_get_chain_lazy_init():
    """get_chain() should create chain on first call and cache it."""
    chain = get_chain("broadcast")
    assert chain is not None
    # Second call should return the cached instance
    chain2 = get_chain("broadcast")
    assert chain is chain2


def test_chain_factories_covers_all_chains():
    """Every chain name in _CHAIN_FACTORIES should be callable."""
    for name, factory in _CHAIN_FACTORIES.items():
        assert callable(factory), f"Factory for '{name}' is not callable"
