from pedalboard import (
    Pedalboard, Compressor, Gain, Reverb, Chorus, Mix, PitchShift,
    Distortion, Phaser, Delay, Limiter, HighpassFilter, LowpassFilter,
    PeakFilter, HighShelfFilter, LowShelfFilter, Bitcrush, LadderFilter
)
from pedalboard.io import AudioFile
from pathlib import Path
from typing import Dict, Literal
import re
import numpy as np

VoiceChain = Literal[
    "broadcast", "cinematic", "ai_assistant", "vintage_radio", 
    "spatial", "wise_mentor", "energetic", "robot", "parallel",
    "psychedelic", "trippy_delay", "cosmic_drift", "mind_melt", 
    "dimension_shift", "alien_voice", "dream_state", "kaleidoscope"
]

def get_broadcast_chain() -> Pedalboard:
    """Professional radio/podcast sound with clarity and consistency."""
    return Pedalboard([
        # High-pass to remove rumble
        HighpassFilter(cutoff_frequency_hz=80),
        # Surgical EQ for voice clarity
        PeakFilter(cutoff_frequency_hz=300, gain_db=2, q=0.7),    # Warmth
        PeakFilter(cutoff_frequency_hz=2500, gain_db=-2, q=2),    # Reduce harshness
        PeakFilter(cutoff_frequency_hz=6000, gain_db=3, q=0.8),   # Presence
        # Gentle compression for consistency
        Compressor(threshold_db=-18, ratio=3, attack_ms=3, release_ms=100),
        # De-essing equivalent (reduce sibilance)
        PeakFilter(cutoff_frequency_hz=8000, gain_db=-1.5, q=1.5),
        # Final limiter for safety
        Limiter(threshold_db=-1, release_ms=50),
        Gain(gain_db=2)
    ])

def get_cinematic_chain() -> Pedalboard:
    """Movie/dramatic effect with epic presence."""
    return Pedalboard([
        # Warm low-end boost
        LowShelfFilter(cutoff_frequency_hz=200, gain_db=1.5),
        # Slight compression for body
        Compressor(threshold_db=-20, ratio=2.5, attack_ms=10, release_ms=200),
        # Large room reverb for epic feel
        Reverb(room_size=0.8, damping=0.3, wet_level=0.25, dry_level=0.75),
        # Subtle chorus for richness
        Chorus(rate_hz=0.3, depth=0.15, feedback=0.1, mix=0.2),
        Gain(gain_db=1)
    ])

def get_ai_assistant_chain() -> Pedalboard:
    """Clean, modern, friendly AI voice."""
    return Pedalboard([
        # Clean up low end
        HighpassFilter(cutoff_frequency_hz=100),
        # Boost intelligibility frequencies
        PeakFilter(cutoff_frequency_hz=1000, gain_db=1, q=0.5),
        PeakFilter(cutoff_frequency_hz=4000, gain_db=2, q=0.8),
        # Gentle compression for consistency
        Compressor(threshold_db=-16, ratio=2, attack_ms=5, release_ms=80),
        # Small room reverb for natural feel
        Reverb(room_size=0.2, damping=0.5, wet_level=0.15, dry_level=0.85),
        # High-frequency sparkle
        HighShelfFilter(cutoff_frequency_hz=8000, gain_db=1),
        Limiter(threshold_db=-0.5, release_ms=30)
    ])

def get_vintage_radio_chain() -> Pedalboard:
    """Nostalgic/retro radio effect."""
    return Pedalboard([
        # Narrow frequency range like old radios
        HighpassFilter(cutoff_frequency_hz=300),
        LowpassFilter(cutoff_frequency_hz=4000),
        # Add some harmonic distortion
        Distortion(drive_db=3),
        # Heavy compression like broadcast limiters
        Compressor(threshold_db=-12, ratio=8, attack_ms=1, release_ms=50),
        # Bit reduction for digital artifacts
        Bitcrush(bit_depth=12),
        # Small amount of chorus for "tube" warmth
        Chorus(rate_hz=0.8, depth=0.1, feedback=0.2, mix=0.15),
        Gain(gain_db=-2)
    ])

def get_spatial_chain() -> Pedalboard:
    """3D/surround effect with immersive space."""
    return Pedalboard([
        # Create width with slight delays
        Mix([
            Gain(gain_db=0),  # Center
            Pedalboard([Delay(delay_seconds=0.01, feedback=0.1, mix=0.3), Gain(gain_db=-3)]),  # Left
            Pedalboard([Delay(delay_seconds=0.015, feedback=0.1, mix=0.3), Gain(gain_db=-3)])  # Right
        ]),
        # Large reverb for space
        Reverb(room_size=0.9, damping=0.2, wet_level=0.4, dry_level=0.6, width=1.0),
        # Subtle phaser for movement
        Phaser(rate_hz=0.2, depth=0.3, feedback=0.2, mix=0.25),
        Compressor(threshold_db=-18, ratio=3, attack_ms=10, release_ms=150)
    ])

def get_wise_mentor_chain() -> Pedalboard:
    """Deeper, warmer tone for thoughtful responses."""
    return Pedalboard([
        # Deeper, warmer tone
        PitchShift(semitones=-2),
        LowShelfFilter(cutoff_frequency_hz=400, gain_db=3),
        # Slow, thoughtful reverb
        Reverb(room_size=0.6, damping=0.4, wet_level=0.3, dry_level=0.7),
        Compressor(threshold_db=-15, ratio=2, attack_ms=20, release_ms=300)
    ])

def get_energetic_chain() -> Pedalboard:
    """Brighter, more present for enthusiastic responses."""
    return Pedalboard([
        # Brighter, more present
        PitchShift(semitones=1),
        HighShelfFilter(cutoff_frequency_hz=3000, gain_db=2),
        # Fast, snappy compression
        Compressor(threshold_db=-18, ratio=4, attack_ms=2, release_ms=40),
        # Light chorus for excitement
        Chorus(rate_hz=1.2, depth=0.2, feedback=0.1, mix=0.25)
    ])

def get_robot_chain() -> Pedalboard:
    """Original robot effect from robot_effect.py (simplified single-channel version)."""
    return Pedalboard([
        Mix([
            Gain(gain_db=3),  # Passthrough
            Pedalboard([
                PitchShift(semitones=12),
                Compressor(threshold_db=-20, ratio=12.0, attack_ms=5, release_ms=100),
                Gain(gain_db=1)
            ]),
            Phaser(rate_hz=0.5, depth=0.25, feedback=0.8, mix=0.35)
        ]),
        Compressor(threshold_db=-20, ratio=12.0, attack_ms=5, release_ms=50),
        Reverb(room_size=0.1, damping=0.25, wet_level=0.5, dry_level=0.5, width=0.1),
        Gain(gain_db=1.5)
    ])

def get_parallel_chain() -> Pedalboard:
    """Original parallel effect from effects.py (simplified)."""
    return Pedalboard([
        Mix([
            Gain(gain_db=0.5),  # Passthrough
            Pedalboard([
                PitchShift(semitones=12),
                Gain(gain_db=-3)
            ])
        ]),
        Compressor(threshold_db=-20, ratio=3.0, attack_ms=5, release_ms=50),
        Reverb(room_size=0.1, damping=0.25, wet_level=0.5, dry_level=0.5, width=0.1)
    ])

def get_psychedelic_chain() -> Pedalboard:
    """Wild psychedelic effects with heavy modulation and distortion."""
    return Pedalboard([
        # Start with some pitch shifting madness
        Mix([
            Gain(gain_db=-6),  # Original signal (quieter)
            Pedalboard([PitchShift(semitones=7), Gain(gain_db=-9)]),    # Perfect fifth up
            Pedalboard([PitchShift(semitones=-5), Gain(gain_db=-9)]),   # Fourth down
            Pedalboard([PitchShift(semitones=12), Gain(gain_db=-12)])   # Octave up (quieter)
        ]),
        # Heavy phaser for swirling effects
        Phaser(rate_hz=0.8, depth=0.9, feedback=0.7, mix=0.6),
        # Bit crushing for digital artifacts
        Bitcrush(bit_depth=8),
        # Chorus with extreme settings
        Chorus(rate_hz=2.5, depth=0.8, feedback=0.6, mix=0.5),
        # Distortion for grit
        Distortion(drive_db=8),
        # Massive reverb
        Reverb(room_size=0.95, damping=0.1, wet_level=0.6, dry_level=0.4),
        Gain(gain_db=-3)
    ])

def get_trippy_delay_chain() -> Pedalboard:
    """Multiple delay layers creating echoing dimensions."""
    return Pedalboard([
        # Multiple delay layers with different timings
        Mix([
            Gain(gain_db=-3),  # Original
            Pedalboard([
                Delay(delay_seconds=0.125, feedback=0.6, mix=0.4),  # Eighth note
                PitchShift(semitones=2),
                Gain(gain_db=-6)
            ]),
            Pedalboard([
                Delay(delay_seconds=0.25, feedback=0.5, mix=0.3),   # Quarter note
                PitchShift(semitones=-3),
                Gain(gain_db=-9)
            ]),
            Pedalboard([
                Delay(delay_seconds=0.5, feedback=0.4, mix=0.2),    # Half note
                Chorus(rate_hz=1.5, depth=0.4, feedback=0.3, mix=0.4),
                Gain(gain_db=-12)
            ])
        ]),
        # Phaser to make delays swirl
        Phaser(rate_hz=0.3, depth=0.6, feedback=0.4, mix=0.3),
        # Final reverb
        Reverb(room_size=0.7, damping=0.2, wet_level=0.4, dry_level=0.6),
        Compressor(threshold_db=-12, ratio=4, attack_ms=10, release_ms=100)
    ])

def get_cosmic_drift_chain() -> Pedalboard:
    """Slow, drifting cosmic effects with pitch modulation."""
    return Pedalboard([
        # Slow pitch drift
        Mix([
            Gain(gain_db=-1),  # Original
            Pedalboard([
                PitchShift(semitones=0.5),  # Slight pitch up
                Chorus(rate_hz=0.1, depth=0.3, feedback=0.2, mix=0.3),
                Gain(gain_db=-6)
            ]),
            Pedalboard([
                PitchShift(semitones=-0.3),  # Slight pitch down
                Delay(delay_seconds=0.8, feedback=0.3, mix=0.2),
                Gain(gain_db=-9)
            ])
        ]),
        # Very slow phaser
        Phaser(rate_hz=0.05, depth=0.8, feedback=0.5, mix=0.4),
        # Ethereal reverb
        Reverb(room_size=0.9, damping=0.3, wet_level=0.5, dry_level=0.5, width=1.0),
        # Gentle compression
        Compressor(threshold_db=-20, ratio=2, attack_ms=50, release_ms=500)
    ])

def get_mind_melt_chain() -> Pedalboard:
    """Extreme processing that melts reality."""
    return Pedalboard([
        # Extreme bit crushing
        Bitcrush(bit_depth=6),
        # Multiple pitch shifts in parallel
        Mix([
            Gain(gain_db=-9),  # Original (very quiet)
            Pedalboard([PitchShift(semitones=19), Gain(gain_db=-12)]),  # Major seventh up
            Pedalboard([PitchShift(semitones=-8), Gain(gain_db=-9)]),   # Minor sixth down
            Pedalboard([PitchShift(semitones=3), Gain(gain_db=-6)]),    # Minor third up
            Pedalboard([PitchShift(semitones=-12), Gain(gain_db=-15)])  # Octave down (very quiet)
        ]),
        # Extreme distortion
        Distortion(drive_db=15),
        # Fast, deep phaser
        Phaser(rate_hz=3.0, depth=1.0, feedback=0.9, mix=0.8),
        # Chaotic chorus
        Chorus(rate_hz=4.0, depth=0.9, feedback=0.8, mix=0.7),
        # Crushing compression
        Compressor(threshold_db=-30, ratio=10, attack_ms=1, release_ms=10),
        Gain(gain_db=-6)
    ])

def get_dimension_shift_chain() -> Pedalboard:
    """Sounds like traveling between dimensions."""
    return Pedalboard([
        # Pitch shifting with delays
        Mix([
            Pedalboard([
                Delay(delay_seconds=0.1, feedback=0.4, mix=0.3),
                PitchShift(semitones=5),
                Gain(gain_db=-6)
            ]),
            Pedalboard([
                Delay(delay_seconds=0.2, feedback=0.3, mix=0.2),
                PitchShift(semitones=-7),
                Gain(gain_db=-9)
            ]),
            Gain(gain_db=-3)  # Original
        ]),
        # Sweeping phaser
        Phaser(rate_hz=1.2, depth=0.8, feedback=0.6, mix=0.5),
        # Bit reduction for digital artifacts
        Bitcrush(bit_depth=10),
        # Spatial reverb
        Reverb(room_size=0.8, damping=0.2, wet_level=0.6, dry_level=0.4, width=0.9),
        # Final compression
        Compressor(threshold_db=-15, ratio=3, attack_ms=5, release_ms=150)
    ])

def get_alien_voice_chain() -> Pedalboard:
    """Extraterrestrial communication effects."""
    return Pedalboard([
        # Alien pitch modulation
        Mix([
            Gain(gain_db=-6),  # Original (quieter)
            Pedalboard([
                PitchShift(semitones=15),  # Very high pitch
                Bitcrush(bit_depth=8),
                Gain(gain_db=-9)
            ]),
            Pedalboard([
                PitchShift(semitones=-10),  # Deep alien voice
                Distortion(drive_db=6),
                Gain(gain_db=-6)
            ])
        ]),
        # Ring modulation effect (using chorus at extreme settings)
        Chorus(rate_hz=8.0, depth=1.0, feedback=0.9, mix=0.6),
        # Phaser for otherworldly sweep
        Phaser(rate_hz=2.0, depth=0.9, feedback=0.8, mix=0.7),
        # Reverb with unnatural settings
        Reverb(room_size=0.3, damping=0.9, wet_level=0.5, dry_level=0.5),
        Gain(gain_db=-2)
    ])

def get_dream_state_chain() -> Pedalboard:
    """Dreamy, floating, ethereal effects."""
    return Pedalboard([
        # Gentle pitch variations
        Mix([
            Gain(gain_db=0),  # Original
            Pedalboard([
                PitchShift(semitones=0.2),  # Subtle pitch up
                Delay(delay_seconds=0.3, feedback=0.2, mix=0.1),
                Gain(gain_db=-12)
            ]),
            Pedalboard([
                PitchShift(semitones=-0.1),  # Subtle pitch down
                Delay(delay_seconds=0.7, feedback=0.1, mix=0.05),
                Gain(gain_db=-15)
            ])
        ]),
        # Very slow, deep phaser
        Phaser(rate_hz=0.08, depth=0.6, feedback=0.3, mix=0.3),
        # Lush chorus
        Chorus(rate_hz=0.4, depth=0.4, feedback=0.2, mix=0.3),
        # Dreamy reverb
        Reverb(room_size=0.85, damping=0.4, wet_level=0.4, dry_level=0.6, width=0.8),
        # Gentle compression
        Compressor(threshold_db=-25, ratio=1.5, attack_ms=100, release_ms=1000)
    ])

def get_kaleidoscope_chain() -> Pedalboard:
    """Shifting, colorful, kaleidoscopic audio effects."""
    return Pedalboard([
        # Multiple pitch shifts creating harmonic complexity
        Mix([
            Gain(gain_db=-6),  # Original
            Pedalboard([PitchShift(semitones=4), Gain(gain_db=-9)]),    # Major third
            Pedalboard([PitchShift(semitones=7), Gain(gain_db=-12)]),   # Perfect fifth
            Pedalboard([PitchShift(semitones=10), Gain(gain_db=-15)]),  # Minor seventh
            Pedalboard([PitchShift(semitones=-5), Gain(gain_db=-9)]),   # Fourth down
            Pedalboard([PitchShift(semitones=-8), Gain(gain_db=-12)])   # Sixth down
        ]),
        # Shifting phaser
        Phaser(rate_hz=1.5, depth=0.7, feedback=0.5, mix=0.4),
        # Colorful chorus
        Chorus(rate_hz=2.0, depth=0.6, feedback=0.4, mix=0.4),
        # Bit crushing for texture
        Bitcrush(bit_depth=12),
        # Reflective reverb
        Reverb(room_size=0.6, damping=0.3, wet_level=0.3, dry_level=0.7),
        # Controlled compression
        Compressor(threshold_db=-18, ratio=3, attack_ms=10, release_ms=100),
        Gain(gain_db=-1)
    ])

_CHAIN_FACTORIES: Dict[VoiceChain, callable] = {
    "broadcast": get_broadcast_chain,
    "cinematic": get_cinematic_chain,
    "ai_assistant": get_ai_assistant_chain,
    "vintage_radio": get_vintage_radio_chain,
    "spatial": get_spatial_chain,
    "wise_mentor": get_wise_mentor_chain,
    "energetic": get_energetic_chain,
    "robot": get_robot_chain,
    "parallel": get_parallel_chain,
    "psychedelic": get_psychedelic_chain,
    "trippy_delay": get_trippy_delay_chain,
    "cosmic_drift": get_cosmic_drift_chain,
    "mind_melt": get_mind_melt_chain,
    "dimension_shift": get_dimension_shift_chain,
    "alien_voice": get_alien_voice_chain,
    "dream_state": get_dream_state_chain,
    "kaleidoscope": get_kaleidoscope_chain,
}

_chain_cache: Dict[str, Pedalboard] = {}

def get_chain(chain_type: VoiceChain) -> Pedalboard:
    """Get a voice chain by name, creating it on first use."""
    if chain_type not in _chain_cache:
        _chain_cache[chain_type] = _CHAIN_FACTORIES[chain_type]()
    return _chain_cache[chain_type]

def analyze_content_for_chain(text: str) -> VoiceChain:
    """
    Analyze text content to suggest appropriate voice chain.
    Returns the most suitable voice chain based on content analysis.
    """
    text_lower = text.lower()
    
    # Technical/informational content
    if any(word in text_lower for word in ['algorithm', 'function', 'code', 'technical', 'implementation', 'data', 'analysis']):
        return "ai_assistant"
    
    # Dramatic/storytelling content
    if any(word in text_lower for word in ['story', 'imagine', 'once upon', 'dramatic', 'epic', 'adventure']):
        return "cinematic"
    
    # Philosophical/wise content  
    if any(word in text_lower for word in ['wisdom', 'philosophy', 'consider', 'reflect', 'profound', 'deep']):
        return "wise_mentor"
    
    # Excited/energetic content
    if any(word in text_lower for word in ['exciting', 'amazing', 'fantastic', 'wonderful', 'great', '!']):
        return "energetic"
    
    # Retro/nostalgic content
    if any(word in text_lower for word in ['vintage', 'old', 'classic', 'retro', 'nostalgia']):
        return "vintage_radio"
    
    # Spatial/immersive content
    if any(word in text_lower for word in ['environment', 'space', 'around', 'surround', 'atmosphere']):
        return "spatial"
    
    # Robot/AI themed content
    if any(word in text_lower for word in ['robot', 'artificial', 'machine', 'digital', 'cybernetic']):
        return "robot"
    
    # Psychedelic/trippy content
    if any(word in text_lower for word in ['psychedelic', 'trippy', 'wild', 'crazy', 'mind-bending', 'surreal', 'bizarre']):
        return "psychedelic"
    
    # Delay/echo themed content
    if any(word in text_lower for word in ['echo', 'delay', 'repeat', 'layered', 'dimension', 'portal']):
        return "trippy_delay"
    
    # Cosmic/space content
    if any(word in text_lower for word in ['cosmic', 'universe', 'galaxy', 'stellar', 'interstellar', 'drift', 'float']):
        return "cosmic_drift"
    
    # Extreme/intense content
    if any(word in text_lower for word in ['extreme', 'intense', 'melt', 'chaos', 'destruction', 'overwhelming']):
        return "mind_melt"
    
    # Dimensional/portal content
    if any(word in text_lower for word in ['dimension', 'portal', 'shift', 'transform', 'warp', 'teleport']):
        return "dimension_shift"
    
    # Alien/otherworldly content
    if any(word in text_lower for word in ['alien', 'extraterrestrial', 'ufo', 'otherworldly', 'strange', 'foreign']):
        return "alien_voice"
    
    # Dream/sleep content
    if any(word in text_lower for word in ['dream', 'sleep', 'ethereal', 'floating', 'peaceful', 'serene', 'calm']):
        return "dream_state"
    
    # Colorful/visual content
    if any(word in text_lower for word in ['colorful', 'kaleidoscope', 'rainbow', 'spectrum', 'shifting', 'changing']):
        return "kaleidoscope"
    
    # Default to broadcast for general content
    return "broadcast"

def apply_voice_effects(input_file: Path, chain_type: VoiceChain = "ai_assistant") -> Path:
    """
    Apply specified voice effects chain to an audio file.
    
    Args:
        input_file: Path to input audio file
        chain_type: Type of voice chain to apply
        
    Returns:
        Path to the processed output file
    """
    input_file_path = str(input_file)
    output_file = input_file_path.split(".")[0] + f"_effected_{chain_type}.mp3"
    
    # Get the specified effects chain
    effects_chain = get_chain(chain_type)

    # Process the audio
    with AudioFile(input_file_path) as f:
        with AudioFile(output_file, 'w', f.samplerate, f.num_channels) as o:
            # Process in chunks to handle large files
            while f.tell() < f.frames:
                chunk = f.read(f.samplerate)
                effected = effects_chain(chunk, f.samplerate, reset=False)
                o.write(effected)
    
    return Path(output_file)

def apply_smart_voice_effects(input_file: Path, content_text: str = "") -> Path:
    """
    Apply voice effects with automatic chain selection based on content analysis.
    
    Args:
        input_file: Path to input audio file
        content_text: Text content to analyze for appropriate chain selection
        
    Returns:
        Path to the processed output file
    """
    # Analyze content to determine best chain
    if content_text:
        chain_type = analyze_content_for_chain(content_text)
    else:
        chain_type = "ai_assistant"  # Default fallback
    
    return apply_voice_effects(input_file, chain_type)

def apply_effects_to_array(audio: np.ndarray, samplerate: int, chain_type: VoiceChain = "ai_assistant") -> np.ndarray:
    """
    Apply pedalboard effects chain to a numpy audio array in-memory.

    Args:
        audio: 1D float32 numpy array of audio samples.
        samplerate: Sample rate of the audio (Kokoro outputs 24000 Hz).
        chain_type: Voice chain to apply.

    Returns:
        Processed float32 numpy array.
    """
    if hasattr(audio, 'numpy'):
        audio = audio.numpy()
    audio = np.asarray(audio, dtype=np.float32)
    effects_chain = get_chain(chain_type)
    return effects_chain(audio, samplerate)


if __name__ == "__main__":
    # Example usage
    test_file = Path("test_audio.mp3")
    
    # Test different chains
    for chain_name in _CHAIN_FACTORIES.keys():
        print(f"Testing {chain_name} chain...")
        # output = apply_voice_effects(test_file, chain_name)
        # print(f"Output: {output}")
    
    # Test smart selection
    test_texts = [
        "Let me explain this technical algorithm step by step.",
        "Once upon a time, in a galaxy far, far away...",
        "Consider the profound implications of this philosophical question.",
        "This is absolutely fantastic and exciting news!",
        "Back in the vintage days of classic radio broadcasting...",
        "I am a digital artificial intelligence system.",
        "Welcome to this immersive spatial audio environment."
    ]
    
    for text in test_texts:
        suggested_chain = analyze_content_for_chain(text)
        print(f"Text: '{text[:50]}...' -> Suggested chain: {suggested_chain}")