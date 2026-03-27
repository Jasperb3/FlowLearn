from ollama import chat
import sys
import os
from kokoro import KPipeline
import soundfile as sf
from playsound3 import playsound
import subprocess
from pathlib import Path
from datetime import datetime
from prompts import enhancement_prompt

TIMESTRING = datetime.now().strftime("%Y%m%d%H%M%S")
OUTPUT_DIR = Path(__file__).parent / f"outputs/{TIMESTRING}"
OUTPUT_DIR.mkdir(exist_ok=True)

VOICE = "af_bella"  # Change the voice here
OLLAMA_MODEL = "mistral-small3.2"  # Change the Ollama model here

# Initialise KPipeline once at startup to avoid reloading the model per call
_pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")


def compress_audio(input_file: str, output_file: str, bitrate: str = "128k", codec: str = "libmp3lame") -> None:
    """
    Compresses and normalizes an audio file using ffmpeg.

    Args:
        input_file: Path to the input audio file.
        output_file: Path to the output audio file.
        bitrate: Audio bitrate (default: "128k").
        codec: Audio codec (default: "libmp3lame").
    """

    command = [
        "ffmpeg",
        "-i",
        input_file,
        "-codec:a",
        codec,
        "-b:a",
        bitrate,
        "-ar",
        "48000",
        "-ac",
        "2",
        "-af",
        (
            # Stage 1: High-quality resampling with dither
            "aresample=resampler=soxr:precision=33:dither_method=triangular,"
            # Stage 2: Surgical EQ for voice enhancement
            "firequalizer="
            "gain_entry='entry(0,-inf);entry(50,-20);entry(100,-6);entry(250,0);"
            "entry(800,1);entry(1200,2.5);entry(2500,4);entry(3500,3);entry(5000,1);"
            "entry(7000,0);entry(10000,-2);entry(12000,-4);entry(15000,-6);"
            "entry(20000,-inf)':"
            "accuracy=2:zero_phase=on:wfunc=tukey:delay=0,"
            # Stage 3: De-essing for sibilance control
            "asplit=2[ds1][ds2];"
            "[ds1]highpass=f=6000,lowpass=f=9000,"
            "compand=attacks=0.1:decays=0.2:points=-60/-60|-30/-16|-20/-12|-10/-8|0/-6|20/-6,"
            "volume=-10dB[dsx];"
            "[ds2][dsx]amix=inputs=2:weights='1 0.5',"
            # Stage 4: Multi-stage dynamics processing
            "compand=attacks=0.02:decays=0.2:"
            "points=-80/-80|-50/-50|-40/-30|-30/-20|-20/-10|0/-6|20/-6:gain=5,"
            # Stage 5: Compression
            "acompressor=level_in=8:threshold=0.125:ratio=2:attack=20:release=250:makeup=1:knee=2,"
            # Stage 6: Stereo tools
            "stereotools=mlev=0.15:slev=0.9:sbal=0.05:mode=lr>lr:phase=0.15:base=0.8,"
            # Stage 7: Precise limiting and normalization
            "alimiter=level_in=1.5:level_out=1:limit=0.8:attack=5:release=50:asc=1,"
            "loudnorm=I=-16:TP=-1.5:LRA=11:measured_I=-16:linear=true,"
            "speechnorm=e=1.4:p=0.95:r=0.98:l=True,"
            # # Stage 8: Final cleanup
            # "adeclick=w=64:o=64:a=20:t=1"
            # "silenceremove="
            # "start_periods=1:start_duration=0.1:start_threshold=-50dB:"
            # "stop_periods=-1:stop_duration=0.1:stop_threshold=-50dB"
        ),
        "-q:a",
        "0",
        "-compression_level",
        "0",
        output_file,
    ]

    try:
        subprocess.run(
            command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
    except subprocess.CalledProcessError as e:
        print("Error during compression:", e.stderr.decode())

    os.remove(input_file)  # Remove the original audio file after compression


messages = []  # Initialize the messages list outside the function


def generate_text(text: str, model: str = OLLAMA_MODEL) -> str:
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
        messages=messages + [{"role": "user", "content": text}],
    )
    reply = response.message.content
    messages += [
        {"role": "user", "content": text},
        {"role": "assistant", "content": reply},
    ]
    return reply


def generate_tts(text: str, output_path: str = str(OUTPUT_DIR)) -> None:
    """Generates speech from text using the kokoro pipeline.

    Args:
        text: The input text to generate speech from.
        output_path: The directory to save the generated audio files (default: OUTPUT_DIR).
    """
    generator = _pipeline(text, voice=VOICE, speed=1, split_pattern=r"\n+")
    for i, (gs, ps, audio) in enumerate(generator):
        try:
            print(i)  # i => index
            print("\033[93m" + gs + "\033[0m")  # gs => graphemes/text
            print(ps)  # ps => phonemes
            output_dir = Path(output_path)
            raw_audio_file = output_dir / f"{i}.wav"
            compressed_audio_file = output_dir / f"{i}_compressed.mp3"
            sf.write(str(raw_audio_file), audio, 24000)
            compress_audio(str(raw_audio_file), str(compressed_audio_file))
            playsound(str(compressed_audio_file))
        except Exception as e:
            print(f"Error during TTS: {e}")
            sys.exit(1)


def enhance_prompt(prompt: str) -> str:
    """Enhances the prompt for better response generation.

    Args:
        prompt: The input prompt to enhance.

    Returns:
        The enhanced prompt.
    """
    enhanced_prompt = chat(
        OLLAMA_MODEL,
        messages=[{"role": "user", "content": enhancement_prompt + prompt}],
        keep_alive=120,
    )
    return enhanced_prompt.message.content


def main() -> None:
    """Main function to run the chat and TTS process."""
    global messages
    rounds = 0
    while True:
        user_input = input("Enter your message: ")
        if user_input.lower() in ["exit", "quit", "q"]:
            print("Exiting the program...")
            break
        if user_input.lower() in ["clear", "c"]:
            messages = []
            print("Message history cleared...")
        else:
            enhanced_prompt = enhance_prompt(user_input)
            print("\033[95m" + "Enhanced Prompt:" + "\033[0m", enhanced_prompt)
            reply = generate_text(enhanced_prompt).replace("*", "").replace("#", "")

            output_subdir = OUTPUT_DIR / f"round_{rounds}"
            output_subdir.mkdir(exist_ok=True)
            generate_tts(reply, str(output_subdir))
            rounds += 1


if __name__ == "__main__":
    main()
