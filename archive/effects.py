from pedalboard import Pedalboard, Compressor, Gain, Reverb, Mix, PitchShift, Delay
from pedalboard.io import AudioFile
from pathlib import Path


def add_parallel_effects(input_file: Path) -> Path:
    """
    Applies parallel pitch-shift + delay effects to an audio file.

    Args:
        input_file: Path to the input audio file.

    Returns:
        Path to the output audio file.
    """
    input_file_path = str(input_file)
    output_file = str(input_file).rsplit(".", 1)[0] + "_effected.mp3"

    delayed = Pedalboard([
        PitchShift(semitones=12),
        Delay(delay_seconds=0.3, feedback=0.5, mix=0.75),
        Gain(gain_db=-3),
    ])

    board = Pedalboard([
        Mix([
            Gain(gain_db=0.5),  # passthrough
            delayed,
        ]),
        Compressor(threshold_db=-20, ratio=3.0, attack_ms=5, release_ms=50),
        Reverb(room_size=0.1, damping=0.25, wet_level=0.5, dry_level=0.5, width=0.1),
    ])

    with AudioFile(input_file_path) as f:
        with AudioFile(output_file, "w", f.samplerate, f.num_channels) as o:
            while f.tell() < f.frames:
                chunk = f.read(f.samplerate)
                effected = board(chunk, f.samplerate, reset=False)
                o.write(effected)

    return Path(output_file)


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python effects.py <input_file>")
        sys.exit(1)
    output = add_parallel_effects(Path(sys.argv[1]))
    print(f"Output saved to: {output}")
