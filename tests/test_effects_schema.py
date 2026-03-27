"""Tests for effects_schema module."""
import sys
import os
import numpy as np
import pytest

# Ensure project root is on the path so voice_effects can be imported
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from effects_schema import (
    EFFECT_REGISTRY,
    get_effect_schema,
    serialize_chain,
    build_chain,
    build_chain_and_apply,
)
from pedalboard import Pedalboard


EXPECTED_EFFECTS = [
    "HighpassFilter", "LowpassFilter", "PeakFilter", "HighShelfFilter",
    "LowShelfFilter", "Compressor", "Limiter", "Reverb", "Chorus",
    "Phaser", "Delay", "PitchShift", "Distortion", "Bitcrush", "Gain",
]


def test_get_effect_schema():
    """All expected effect types are in schema with correct param structure."""
    schema = get_effect_schema()
    for name in EXPECTED_EFFECTS:
        assert name in schema, f"Missing effect: {name}"
        assert "params" in schema[name]
        for param_name, meta in schema[name]["params"].items():
            assert "min" in meta
            assert "max" in meta
            assert "step" in meta
            assert "default" in meta
            assert meta["min"] <= meta["default"] <= meta["max"]


def test_serialize_chain_produces_descriptors():
    """Serialize ai_assistant chain and verify structure."""
    descriptors = serialize_chain("ai_assistant")
    assert isinstance(descriptors, list)
    assert len(descriptors) > 0
    for d in descriptors:
        assert isinstance(d, dict)
        assert "type" in d
        if d["type"] != "Mix":
            assert "params" in d
            assert isinstance(d["params"], dict)


def test_build_chain_from_descriptors():
    """Build a chain from descriptors and verify it returns a Pedalboard."""
    descriptors = [
        {"type": "HighpassFilter", "params": {"cutoff_frequency_hz": 100}},
        {"type": "Gain", "params": {"gain_db": 2}},
    ]
    chain = build_chain(descriptors)
    assert isinstance(chain, Pedalboard)
    assert len(chain) == 2


def test_roundtrip_serialize_build():
    """Serialize a chain, rebuild it, apply to audio, verify output."""
    descriptors = serialize_chain("ai_assistant")
    chain = build_chain(descriptors)
    assert isinstance(chain, Pedalboard)

    # Generate 1 second of 440Hz sine wave at 24kHz
    sr = 24000
    t = np.linspace(0, 1, sr, dtype=np.float32)
    audio = 0.5 * np.sin(2 * np.pi * 440 * t).astype(np.float32)

    output = chain(audio, sr)
    assert output.dtype == np.float32
    assert len(output) == len(audio)


def test_serialize_chain_with_mix():
    """Serialize a chain using Mix (spatial) and verify children key."""
    descriptors = serialize_chain("spatial")
    mix_descriptors = [d for d in descriptors if d["type"] == "Mix"]
    assert len(mix_descriptors) > 0, "spatial chain should contain a Mix effect"
    for mix_d in mix_descriptors:
        assert "children" in mix_d
        assert isinstance(mix_d["children"], list)
        assert len(mix_d["children"]) > 0


def test_roundtrip_with_mix_chain():
    """Roundtrip a chain containing Mix effects."""
    descriptors = serialize_chain("robot")
    chain = build_chain(descriptors)
    assert isinstance(chain, Pedalboard)

    sr = 24000
    t = np.linspace(0, 1, sr, dtype=np.float32)
    audio = 0.5 * np.sin(2 * np.pi * 440 * t).astype(np.float32)

    output = chain(audio, sr)
    assert output.dtype == np.float32
    assert len(output) == len(audio)


def test_build_chain_and_apply():
    """Test the convenience function build_chain_and_apply."""
    descriptors = [
        {"type": "Gain", "params": {"gain_db": -6}},
        {"type": "Compressor", "params": {
            "threshold_db": -20, "ratio": 3, "attack_ms": 5, "release_ms": 50
        }},
    ]
    sr = 24000
    audio = 0.5 * np.sin(
        2 * np.pi * 440 * np.linspace(0, 1, sr, dtype=np.float32)
    ).astype(np.float32)

    output = build_chain_and_apply(descriptors, audio, sr)
    assert isinstance(output, np.ndarray)
    assert output.dtype == np.float32
    assert len(output) == len(audio)
