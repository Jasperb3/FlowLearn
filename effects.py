from pedalboard import Pedalboard, Compressor, Gain, Reverb, Chorus, Mix, load_plugin, PitchShift
from pedalboard.io import AudioFile
from pathlib import Path
from typing import Dict
from plugins import delay


def add_parallel_effects(input_file: Path) -> Path:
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
    passthrough = Gain(gain_db=0.5)

    reverb = Pedalboard([
        Reverb(room_size=0.1, damping=0.25, wet_level=0.5, dry_level=0.5, width=0.1),
        Gain(gain_db=-3),
        Chorus(rate_hz=0.5, depth=0.25, feedback=0.1, mix=0.45),
    ])

    # Set the parameters for the modulation effect

    # params = {'tape': 0.5, 'diffusion_amount': 0.5, 'diffusion_size': 0.5, 'duck': 0.5, 'duck_attack': 0.5, 'duck_release': 0.5, 'feedback': 0.5, 'modulation_amount': 0.5, 'modulation_rate': 0.5, 'time_ms': 0.5, 'dry': 0.5, 'wet': 0.5, 'distortion': 0.5, 'low_cut': 0.5, 'high_cut': 0.5, 'spread': 0.75, 'echo_offset': 0.5, 'time_sync_normal': 0.5, 'time_sync_triplet': 0.5, 'time_sync_dotted': 0.5, 'mode': 'Up', 'distortion_function': 'Tube', 'diffusion_quality': 'High', 'feedback_filter': 'LowPass', 'post_distortion': True, 'ms': 0.5, 'nrm': 0.5, 'trip': 0.5, 'dot': 0.5, 'pipo': 0.5, 'mono': 0.5, 'a': 0.5, 'b': 0.5, 'bypass_all': False, 'bypass': False}

    # Load the plugin
    

    delayed = Pedalboard([
        PitchShift(semitones=12),
        delay,
        Gain(gain_db=-3),
    ])


    board = Pedalboard([
    # Put a compressor at the front of the chain:
    # Run all of these pedalboards simultaneously with the Mix plugin:
    Mix([
        passthrough,
        delayed
    ]),
    Compressor(threshold_db=-20, ratio=3.0, attack_ms=5, release_ms=50),
    # # Add a reverb on the final mix:
    Reverb(room_size=0.1, damping=0.25, wet_level=0.5, dry_level=0.5, width=0.1)
    ])

    # Open an audio file for reading, just like a regular file:
    with AudioFile(input_file_path) as f:
    
        # Open an audio file to write to:
        with AudioFile(output_file, 'w', f.samplerate, f.num_channels) as o:
        
            # Read one second of audio at a time, until the file is empty:
            while f.tell() < f.frames:
                chunk = f.read(f.samplerate)
                
                # Run the audio through our pedalboard:
                effected = board(chunk, f.samplerate, reset=False)
                
                # Write the output to our output file:
                o.write(effected)

    return Path(output_file)

if __name__ == "__main__":
    # Example usage
    input_file = Path("C:\\Users\\BJJ\\Documents\\python\\kokoro\\outputs\\20250510102126\\round_0\\0_compressed.mp3")  # Replace with your input file path
    output_file = add_parallel_effects(input_file)
    print(f"Output file saved at: {output_file}")