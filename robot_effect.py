import numpy as np
from pedalboard import (
    Pedalboard, Compressor, Gain, Phaser, Reverb, Chorus, Mix, PitchShift
)
from pedalboard.io import AudioFile
from pathlib import Path


def add_robot_effect(input_file: Path) -> Path:
    """
    Applies a robot-style stereo effect to an audio file.
    Left channel: pitch shifted up +7 semitones with phaser.
    Right channel: pitch shifted down -12 semitones with chorus.

    Args:
        input_file: Path to the input audio file.

    Returns:
        Path to the output audio file.
    """
    input_file_path = str(input_file)
    output_file = str(input_file).rsplit(".", 1)[0] + "_robot.mp3"

    passthrough = Gain(gain_db=3)

    left_effects_board = Pedalboard([
        Mix([
            passthrough,
            Pedalboard([
                PitchShift(semitones=7),
                Compressor(threshold_db=-20, ratio=12.0, attack_ms=5, release_ms=100),
                Gain(gain_db=1),
            ]),
            Phaser(rate_hz=0.5, depth=0.25, feedback=0.8, mix=0.35),
        ]),
        Compressor(threshold_db=-20, ratio=12.0, attack_ms=5, release_ms=50),
    ])

    right_effects_board = Pedalboard([
        Mix([
            passthrough,
            Pedalboard([
                PitchShift(semitones=-12),
                Chorus(rate_hz=0.5, depth=0.25, feedback=0.1, mix=0.45),
                Gain(gain_db=-0.5),
                Compressor(threshold_db=-20, ratio=3.0, attack_ms=5, release_ms=250),
            ]),
        ]),
        Compressor(threshold_db=-20, ratio=12.0, attack_ms=5, release_ms=50),
    ])

    final_board = Pedalboard([
        Compressor(threshold_db=-20, ratio=3.0, attack_ms=5, release_ms=250),
        Gain(gain_db=3.0),
        Reverb(room_size=0.1, damping=0.25, wet_level=0.5, dry_level=0.5, width=0.1),
    ])

    with AudioFile(input_file_path) as f:
        with AudioFile(output_file, "w", f.samplerate, num_channels=2) as o:
            stereo = f.num_channels == 2
            while f.tell() < f.frames:
                chunk = f.read(f.samplerate)
                left_in = chunk[0] if stereo else chunk[0]
                right_in = chunk[1] if stereo else chunk[0]

                left_out = left_effects_board(left_in, f.samplerate, reset=False).reshape(-1, 1)
                right_out = right_effects_board(right_in, f.samplerate, reset=False).reshape(-1, 1)

                stereo_chunk = np.hstack([left_out, right_out])
                final_chunk = final_board(stereo_chunk, f.samplerate, reset=False)
                o.write(final_chunk)

    return Path(output_file)


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python robot_effect.py <input_file>")
        sys.exit(1)
    output = add_robot_effect(Path(sys.argv[1]))
    print(f"Output saved to: {output}")
