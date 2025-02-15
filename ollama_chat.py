from ollama import chat
# from ollama import ChatResponse
from kokoro import KPipeline
import soundfile as sf
from playsound3 import playsound
import subprocess
from pathlib import Path
from datetime import datetime

TIMESTRING = datetime.now().strftime('%Y%m%d%H%M%S')
OUTPUT_DIR = Path(__file__).parent / f'output_{TIMESTRING}'
OUTPUT_DIR.mkdir(exist_ok=True)


def compress_audio(input_file: str, output_file: str, bitrate: str = "128k", codec: str = "libmp3lame") -> None:
    """Compresses and normalize an audio file using ffmpeg.

    Args:
        input_file: Path to the input audio file.
        output_file: Path to the output audio file.
        bitrate: Audio bitrate (default: "128k").
        codec: Audio codec (default: "libmp3lame").
    """
    command = [
        "ffmpeg",
        "-i", input_file,
        "-codec:a", codec,
        "-b:a", bitrate,
        "-ar", "48000",      # Higher sample rate for better quality
        "-ac", "2",          # Stereo channels
        "-af", "aresample=resampler=soxr:precision=33," + # Highest quality resampling
              "loudnorm=I=-16:TP=-1.5:LRA=11," +         # Volume normalization
              "highpass=f=20,lowpass=f=20000",           # Remove inaudible frequencies
        "-q:a", "0",         # Highest VBR quality setting
        "-compression_level", "0", # Maximum compression
        output_file
    ]
    try:
        subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        print("Error during compression:", e.stderr.decode())


messages = []  # Initialize the messages list outside the function


def generate_text(text: str, model: str = 'dolphin3:8b-llama3.1-q8_0') -> str:
    """Generates text using the Ollama chat API.

    Args:
        text: The input text to generate a response for.
        model: The name of the Ollama model to use (default: 'dolphin3:8b-llama3.1-q8_0').

    Returns:
        The generated text response.
    """
    global messages
    response = chat(
        model,
        messages=messages + [{'role': 'user', 'content': text}],
    )
    reply = response.message.content
    messages += [{'role': 'user', 'content': text}, {'role': 'assistant', 'content': reply}]
    return reply


def generate_tts(text: str, output_path: str = str(OUTPUT_DIR)) -> None:
    """Generates speech from text using the kokoro pipeline.

    Args:
        text: The input text to generate speech from.
        output_path: The directory to save the generated audio files (default: OUTPUT_DIR).
    """
    pipeline = KPipeline(lang_code='a')
    generator = pipeline(
        text, voice='af_bella', # <= change voice here
        speed=1, split_pattern=r'\n+'
    )
    for i, (gs, ps, audio) in enumerate(generator):
        print(i)  # i => index
        print('\033[93m' + gs + '\033[0m') # gs => graphemes/text
        print(ps) # ps => phonemes
        output_file = f'{output_path}\\{i}.wav'
        sf.write(output_file, audio, 24000) # save each audio file
        compress_audio(output_file, f'{output_path}\\{i}_compressed.mp3') # process each auio file
        playsound(f'{output_path}\\{i}_compressed.mp3') # play each audio file


def main() -> None:
    """Main function to run the chat and TTS process."""
    global messages
    rounds = 0
    while True:
        user_input = input("Enter your message: ")
        if user_input in ['exit', 'quit', 'q']:
            break
        reply = generate_text(user_input).replace("*", "").replace("#", "")

        output_subdir = OUTPUT_DIR / f'round_{rounds}'
        output_subdir.mkdir(exist_ok=True)
        generate_tts(reply, str(output_subdir))
        rounds += 1


if __name__ == '__main__':  
    main()