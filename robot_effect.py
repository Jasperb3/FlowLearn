from pedalboard import Pedalboard, Compressor, Gain, Phaser, Distortion, Reverb, Limiter, Chorus, Mix, load_plugin, PitchShift
from pedalboard.io import AudioFile
from pathlib import Path
from plugins import pitchshifter_up, pitchshifter_down
import numpy as np


def add_robot_effect(input_file: Path) -> Path:
    """
    This function creates a pedalboard with various audio effects.
    It applies these effects to an input audio file and saves the output to a new file.

    args:
    input_file (Path): The path to the input audio file.

    returns:
    output_file (Path): The path to the output audio file.
    """

    input_file_path = str(input_file)

    output_file = input_file_path.split(".")[0] + "_effected.mp3"

    # Create individual pedalboards for different effects

    # Set the gain to 0 dB for the passthrough effect
    passthrough = Pedalboard([
        Gain(gain_db=3),
        # Compressor(threshold_db=-20, ratio=2.0, attack_ms=5, release_ms=50)
    ])

    limited = Pedalboard([
        Limiter(threshold_db=-2, release_ms=50),
        Gain(gain_db=0.5),
    ])

    reverb = Pedalboard([
        Reverb(room_size=0.1, damping=0.25, wet_level=0.5, dry_level=0.5, width=0.1),
        # Gain(gain_db=-3),
    ])

    pitchshifted_up = Pedalboard([
        pitchshifter_up,
        Compressor(threshold_db=-20, ratio=12.0, attack_ms=5, release_ms=100),
        Gain(gain_db=1),
    ])

    pitchshifted_down = Pedalboard([
        pitchshifter_down,
        # Distortion(drive_db=1.5),
        Chorus(rate_hz=0.5, depth=0.25, feedback=0.1, mix=0.45),
        Gain(gain_db=-0.5),
        Compressor(threshold_db=-20, ratio=3.0, attack_ms=5, release_ms=250),
    ])

    modulated = Pedalboard([
        Chorus(rate_hz=0.5, depth=0.25, feedback=0.8, mix=0.45),
        Gain(gain_db=-3),
    ])


    left_effects_board = Pedalboard([
    # Put a compressor at the front of the chain:
    # Run all of these pedalboards simultaneously with the Mix plugin:
    Mix([
        passthrough,
        pitchshifted_up,
        Phaser(rate_hz=0.5, depth=0.25, feedback=0.8, mix=0.35),
        Gain(gain_db=1.5),
        # modulated
    ]),
    Compressor(threshold_db=-20, ratio=12.0, attack_ms=5, release_ms=50),
    # # Add a reverb on the final mix:
    # Reverb(room_size=0.1, damping=0.25, wet_level=0.5, dry_level=0.5, width=0.1)
    ])
    
    right_effects_board = Pedalboard([
    # Put a compressor at the front of the chain:
    # Run all of these pedalboards simultaneously with the Mix plugin:
    Mix([
        passthrough,
        pitchshifted_down,
    ]),
    Compressor(threshold_db=-20, ratio=12.0, attack_ms=5, release_ms=50),
    # # Add a reverb on the final mix:
    # Reverb(room_size=0.1, damping=0.25, wet_level=0.5, dry_level=0.5, width=0.1)
    ])

    final_effects_board = Pedalboard([
    # Put a compressor at the front of the chain:
    # Run all of these pedalboards simultaneously with the Mix plugin:
    Compressor(threshold_db=-20, ratio=3.0, attack_ms=5, release_ms=250),
    Mix([
        passthrough,
        # Limiter(threshold_db=0, release_ms=50),
    ]),
    # # Add a reverb on the final mix:
    Gain(gain_db=3.0),
    reverb
    # Reverb(room_size=0.1, damping=0.25, wet_level=0.5, dry_level=0.5, width=0.1)
    ])

    # Open an audio file for reading, just like a regular file:
    with AudioFile(input_file_path) as f:
    
        # Open an audio file to write to:
        with AudioFile(output_file, 'w', f.samplerate, num_channels=2) as o:
            stereo = f.num_channels == 2
            
            # print(f"Input file is {'stereo' if stereo else 'mono'}")
        
            # Read one second of audio at a time, until the file is empty:
            while f.tell() < f.frames:
                input_chunk = f.read(f.samplerate)

                left_input = right_input = []
                if stereo:
                    left_input, right_input = input_chunk
                else:
                    left_input = right_input = input_chunk[0]

                left_output = left_effects_board(left_input, f.samplerate, reset=False)
                right_output = right_effects_board(right_input, f.samplerate, reset=False)

                # Reshape the outputs into 2D arrays before concatenating
                left_output = left_output.reshape(-1, 1)
                right_output = right_output.reshape(-1, 1)

                output_chunk = []
                if stereo:
                    output_chunk = np.hstack([left_output, right_output])  # Use hstack instead of concatenate
                else:
                    output_chunk = np.stack((left_output, right_output), axis=1)

                final_output_chunk = final_effects_board(output_chunk, f.samplerate, reset=False)

                # Write the output to our output file:
                o.write(final_output_chunk)

    return Path(output_file)

if __name__ == "__main__":
    # Example usage
    input_file = Path("C:\\Users\\BJJ\\Documents\\python\\kokoro\\outputs\\20250510102126\\round_0\\0_compressed.mp3")  # Replace with your input file path
    output_file = add_robot_effect(input_file)
    print(f"Output file saved at: {output_file}")