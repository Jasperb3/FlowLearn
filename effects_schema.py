"""
Effects schema system for serialising, deserialising, and describing pedalboard effect chains.
Provides metadata for UI rendering (parameter ranges/steps) and roundtrip conversion.
"""
import numpy as np
from pedalboard import (
    Pedalboard, Compressor, Gain, Reverb, Chorus, Mix, PitchShift,
    Distortion, Phaser, Delay, Limiter, HighpassFilter, LowpassFilter,
    PeakFilter, HighShelfFilter, LowShelfFilter, Bitcrush,
)
from pedalboard_native import PluginContainer

# Registry of all effect types with their parameter metadata
EFFECT_REGISTRY = {
    "HighpassFilter": {
        "class": HighpassFilter,
        "params": {
            "cutoff_frequency_hz": {"min": 20, "max": 2000, "step": 10, "default": 100}
        }
    },
    "LowpassFilter": {
        "class": LowpassFilter,
        "params": {
            "cutoff_frequency_hz": {"min": 200, "max": 20000, "step": 100, "default": 4000}
        }
    },
    "PeakFilter": {
        "class": PeakFilter,
        "params": {
            "cutoff_frequency_hz": {"min": 20, "max": 20000, "step": 10, "default": 1000},
            "gain_db": {"min": -20, "max": 20, "step": 0.5, "default": 0},
            "q": {"min": 0.1, "max": 10, "step": 0.1, "default": 1}
        }
    },
    "HighShelfFilter": {
        "class": HighShelfFilter,
        "params": {
            "cutoff_frequency_hz": {"min": 200, "max": 20000, "step": 100, "default": 8000},
            "gain_db": {"min": -20, "max": 20, "step": 0.5, "default": 0}
        }
    },
    "LowShelfFilter": {
        "class": LowShelfFilter,
        "params": {
            "cutoff_frequency_hz": {"min": 20, "max": 2000, "step": 10, "default": 200},
            "gain_db": {"min": -20, "max": 20, "step": 0.5, "default": 0}
        }
    },
    "Compressor": {
        "class": Compressor,
        "params": {
            "threshold_db": {"min": -60, "max": 0, "step": 1, "default": -16},
            "ratio": {"min": 1, "max": 20, "step": 0.5, "default": 2},
            "attack_ms": {"min": 0.1, "max": 100, "step": 0.1, "default": 5},
            "release_ms": {"min": 10, "max": 1000, "step": 10, "default": 80}
        }
    },
    "Limiter": {
        "class": Limiter,
        "params": {
            "threshold_db": {"min": -30, "max": 0, "step": 0.5, "default": -1},
            "release_ms": {"min": 10, "max": 500, "step": 10, "default": 50}
        }
    },
    "Reverb": {
        "class": Reverb,
        "params": {
            "room_size": {"min": 0, "max": 1, "step": 0.05, "default": 0.5},
            "damping": {"min": 0, "max": 1, "step": 0.05, "default": 0.5},
            "wet_level": {"min": 0, "max": 1, "step": 0.05, "default": 0.3},
            "dry_level": {"min": 0, "max": 1, "step": 0.05, "default": 0.7},
            "width": {"min": 0, "max": 1, "step": 0.05, "default": 1.0}
        }
    },
    "Chorus": {
        "class": Chorus,
        "params": {
            "rate_hz": {"min": 0.1, "max": 10, "step": 0.1, "default": 1},
            "depth": {"min": 0, "max": 1, "step": 0.05, "default": 0.25},
            "feedback": {"min": 0, "max": 1, "step": 0.05, "default": 0},
            "mix": {"min": 0, "max": 1, "step": 0.05, "default": 0.5}
        }
    },
    "Phaser": {
        "class": Phaser,
        "params": {
            "rate_hz": {"min": 0.01, "max": 5, "step": 0.01, "default": 1},
            "depth": {"min": 0, "max": 1, "step": 0.05, "default": 0.5},
            "feedback": {"min": 0, "max": 1, "step": 0.05, "default": 0},
            "mix": {"min": 0, "max": 1, "step": 0.05, "default": 0.5}
        }
    },
    "Delay": {
        "class": Delay,
        "params": {
            "delay_seconds": {"min": 0.01, "max": 2.0, "step": 0.01, "default": 0.5},
            "feedback": {"min": 0, "max": 1, "step": 0.05, "default": 0},
            "mix": {"min": 0, "max": 1, "step": 0.05, "default": 0.5}
        }
    },
    "PitchShift": {
        "class": PitchShift,
        "params": {
            "semitones": {"min": -24, "max": 24, "step": 0.5, "default": 0}
        }
    },
    "Distortion": {
        "class": Distortion,
        "params": {
            "drive_db": {"min": 0, "max": 30, "step": 0.5, "default": 0}
        }
    },
    "Bitcrush": {
        "class": Bitcrush,
        "params": {
            "bit_depth": {"min": 2, "max": 16, "step": 1, "default": 16}
        }
    },
    "Gain": {
        "class": Gain,
        "params": {
            "gain_db": {"min": -30, "max": 30, "step": 0.5, "default": 0}
        }
    },
}


def get_effect_schema() -> dict:
    """Return all effect types with their parameter metadata (for UI rendering).

    Returns dict of {effect_name: {params: {param_name: {min, max, step, default}}}}
    """
    return {
        name: {"params": info["params"]}
        for name, info in EFFECT_REGISTRY.items()
    }


def _serialize_effect(effect) -> dict:
    """Serialize a single pedalboard effect to a JSON-friendly descriptor."""
    # Handle Mix (parallel chains) first
    if isinstance(effect, Mix):
        children = []
        for child in effect:
            if isinstance(child, PluginContainer) and not isinstance(child, Mix):
                # Pedalboard or Chain containing a sequence of effects
                children.append([_serialize_effect(e) for e in child])
            else:
                children.append(_serialize_effect(child))
        return {"type": "Mix", "children": children}

    for name, info in EFFECT_REGISTRY.items():
        if isinstance(effect, info["class"]):
            params = {}
            for param_name in info["params"]:
                params[param_name] = getattr(effect, param_name)
            return {"type": name, "params": params}

    raise ValueError(f"Unknown effect type: {type(effect)}")


def serialize_chain(chain_name: str) -> list:
    """Serialize a named preset chain to a list of effect descriptors.

    Args:
        chain_name: Name of a preset chain (e.g. "ai_assistant", "broadcast")

    Returns:
        List of effect descriptors, each a dict with 'type' and 'params' (or 'children' for Mix).
    """
    from voice_effects import get_chain
    chain = get_chain(chain_name)
    return [_serialize_effect(effect) for effect in chain]


def _build_effect(descriptor: dict):
    """Build a single effect from a descriptor dict."""
    if descriptor["type"] == "Mix":
        children = []
        for child in descriptor["children"]:
            if isinstance(child, list):
                children.append(Pedalboard([_build_effect(e) for e in child]))
            else:
                children.append(_build_effect(child))
        return Mix(children)

    info = EFFECT_REGISTRY.get(descriptor["type"])
    if not info:
        raise ValueError(f"Unknown effect type: {descriptor['type']}")

    return info["class"](**descriptor["params"])


def build_chain(descriptors: list) -> Pedalboard:
    """Build a Pedalboard from a list of effect descriptors.

    Args:
        descriptors: List of dicts, each with 'type' and 'params' (or 'children' for Mix).

    Returns:
        A Pedalboard instance.
    """
    return Pedalboard([_build_effect(d) for d in descriptors])


def build_chain_and_apply(descriptors: list, audio: np.ndarray, sr: int) -> np.ndarray:
    """Build a chain from descriptors and apply it to audio.

    Args:
        descriptors: Effect chain descriptors.
        audio: Float32 numpy audio array.
        sr: Sample rate.

    Returns:
        Processed float32 numpy array.
    """
    if hasattr(audio, 'numpy'):
        audio = audio.numpy()
    audio = np.asarray(audio, dtype=np.float32)
    chain = build_chain(descriptors)
    return chain(audio, sr)
