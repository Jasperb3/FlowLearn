import os
import re
import json
import argparse
import subprocess
import soundfile as sf
from llm_providers import get_provider
from pathlib import Path
from kokoro import KPipeline
import queue
import threading
import tempfile
from datetime import datetime
from prompts import (
    enhancement_prompt_prefix,
    probing_questions_prompt_template,
    synthesis_prompt_template,
)
from voice_effects import apply_smart_voice_effects, apply_voice_effects, apply_effects_to_array
from voice_effects import analyze_content_for_chain
from voice_config import get_voice_config, print_config_info

TIMESTRING = datetime.now().strftime("%Y%m%d%H%M%S")
OUTPUT_DIR = Path(__file__).parent / f"outputs/{TIMESTRING}"
OUTPUT_DIR.mkdir(exist_ok=True, parents=True)
HISTORY_DIR = Path(__file__).parent / "history"

# Load configuration from voice_config system
config = get_voice_config()

# Initialise KPipeline once at startup to avoid reloading the model per call
_pipeline = KPipeline(lang_code=config.accent, repo_id="hexgrad/Kokoro-82M")


# Global list to store the history of user-facing conversation
# Each element is a dict: {"role": "user", "content": enhanced_query} or {"role": "assistant", "content": final_response}
messages = []


def print_color(text: str, color: str) -> None:
    """Prints text in a specified color to the console."""
    colors = {
        "red": "\033[91m",
        "green": "\033[92m",
        "yellow": "\033[93m",
        "blue": "\033[94m",
        "magenta": "\033[95m",
        "cyan": "\033[96m",
        "white": "\033[97m",
        "purple": "\033[35m",
        "orange": "\033[38;5;208m",
        "pink": "\033[38;5;200m",
        "bold": "\033[1m",
        "endc": "\033[0m",
    }
    print(f"{colors.get(color.lower(), colors['white'])}{text}{colors['endc']}")


def save_history(messages: list, session_ts: str, history_dir: Path = None) -> None:
    """
    Save conversation history to history/<session_ts>.json.

    Args:
        messages: List of message dicts.
        session_ts: Timestamp string used as filename (YYYYMMDD_HHMMSS).
        history_dir: Override directory (used in tests).
    """
    dir_path = history_dir or HISTORY_DIR
    dir_path.mkdir(exist_ok=True, parents=True)
    path = dir_path / f"{session_ts}.json"
    with open(path, "w") as f:
        json.dump(messages, f, indent=2)


def load_history(spec: str, history_dir: Path = None) -> list:
    """
    Load conversation history from history/.

    Args:
        spec: "last" for most recent, or a timestamp string.
        history_dir: Override directory (used in tests).

    Returns:
        List of message dicts.

    Raises:
        FileNotFoundError: If no history files exist or specified file not found.
    """
    dir_path = history_dir or HISTORY_DIR
    if spec == "last":
        files = sorted(dir_path.glob("*.json"))
        if not files:
            raise FileNotFoundError(f"No history files found in {dir_path}")
        path = files[-1]
    else:
        path = dir_path / f"{spec}.json"

    if not path.exists():
        raise FileNotFoundError(f"History file not found: {path}")

    with open(path) as f:
        return json.load(f)


def remove_thinking(text):
    """Removes everything between <think> and </think> tags, including the tags."""
    # Remove <think> and </think> tags
    clean_text = re.sub(r'<think>.*?</think>\n?', '', text, flags=re.DOTALL)
    
    # Return the cleaned text
    return clean_text


def remove_hashes_and_stars(text: str) -> str:
    """Removes # and * from the text."""
    clean_text = text.replace("*", "").replace("#", "")

    return clean_text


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
        "ffmpeg", "-y", # -y to overwrite output files without asking
        "-i", input_file,
        "-codec:a", codec,
        "-b:a", bitrate,
        "-ar", "48000",
        "-ac", "2",
        "-af", (
            "aresample=resampler=soxr:precision=33:dither_method=triangular,"
            "firequalizer="
            "gain_entry='entry(0,-inf);entry(50,-20);entry(100,-6);entry(250,0);"
            "entry(800,1);entry(1200,2.5);entry(2500,4);entry(3500,3);entry(5000,1);"
            "entry(7000,0);entry(10000,-2);entry(12000,-4);entry(15000,-6);"
            "entry(20000,-inf)':"
            "accuracy=2:zero_phase=on:wfunc=tukey:delay=0,"
            "asplit=2[ds1][ds2];"
            "[ds1]highpass=f=6000,lowpass=f=9000,"
            "compand=attacks=0.1:decays=0.2:points=-60/-60|-30/-16|-20/-12|-10/-8|0/-6|20/-6,"
            "volume=-10dB[dsx];"
            "[ds2][dsx]amix=inputs=2:weights='1 0.5',"
            "compand=attacks=0.02:decays=0.2:"
            "points=-80/-80|-50/-50|-40/-30|-30/-20|-20/-10|0/-6|20/-6:gain=5,"
            "acompressor=level_in=8:threshold=0.125:ratio=2:attack=20:release=250:makeup=1:knee=2,"
            "stereotools=mlev=0.15:slev=0.9:sbal=0.05:mode=lr>lr:phase=0.15:base=0.8,"
            "alimiter=level_in=1.5:level_out=1:limit=0.8:attack=5:release=50:asc=1,"
            "loudnorm=I=-16:TP=-1.5:LRA=11:measured_I=-16:linear=true,"
            "speechnorm=e=1.4:p=0.95:r=0.98:l=True,"
            # "aecho=0.8:0.4:30|70|110|150:0.5|0.3|0.15|0.025"
        ),
        "-q:a", "0",
        "-compression_level", "0",
        output_file,
    ]
    try:
        subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        print_color(f"Error during compression for {input_file}: {e.stderr.decode()}", "red")
        return
    if not config.keep_intermediate_files and Path(input_file).exists():
        os.remove(input_file)


def enhance_user_query(user_query: str, model: str, provider_name: str = "ollama") -> str:
    """
    Enhances the user query using an LLM call.

    Args:
        user_query: The initial query from the user.
        model: The LLM model to use.
        provider_name: The LLM provider to use.

    Returns:
        The enhanced query string.
    """
    print_color("Step 1: Enhancing user query...", "cyan")
    prompt_content = enhancement_prompt_prefix + user_query
    try:
        provider = get_provider(provider_name)
        response = provider.chat(
            messages=[{"role": "user", "content": prompt_content}],
            model=model,
        )
        enhanced_query = response
        print_color("Enhanced Query:", "magenta")
        print_color(enhanced_query, "white")
        return enhanced_query
    except Exception as e:
        print_color(f"Error during prompt enhancement: {e}", "red")
        raise


def get_initial_response(enhanced_query: str, history: list, model: str, provider_name: str = "ollama") -> str:
    """
    Generates an initial response to the enhanced query, using conversation history.

    Args:
        enhanced_query: The LLM-enhanced user query.
        history: The conversation history (list of message dicts).
        model: The LLM model to use.
        provider_name: The LLM provider to use.

    Returns:
        The initial LLM response (Response 1).
    """
    print_color("Step 2: Generating initial response...", "cyan")
    messages_for_call = history + [{"role": "user", "content": enhanced_query}]
    try:
        provider = get_provider(provider_name)
        response = provider.chat(
            messages=messages_for_call,
            model=model,
        )
        initial_res = response
        print_color("Initial Response:", "blue")
        print_color(initial_res, "white")
        return initial_res
    except Exception as e:
        print_color(f"Error during initial response generation: {e}", "red")
        raise


def generate_probing_questions(initial_response: str, user_input: str, model: str, provider_name: str = "ollama") -> str:
    """
    Generates five probing questions for the initial response.

    Args:
        initial_response: The initial LLM response.
        model: The LLM model to use.
        provider_name: The LLM provider to use.

    Returns:
        A string containing three probing questions.
    """
    print_color("Step 3: Generating probing questions...", "cyan")
    prompt_content = probing_questions_prompt_template.format(user_query=user_input) + "\n\n" + initial_response
    messages_for_call = [{"role": "user", "content": prompt_content}]
    try:
        provider = get_provider(provider_name)
        response = provider.chat(
            messages=messages_for_call,
            model=model,
        )
        questions = response
        print_color("Probing Questions:", "yellow")
        print_color(questions, "white")
        return questions
    except Exception as e:
        print_color(f"Error during probing question generation: {e}", "red")
        raise


def stream_final_answer(
    enhanced_query: str, initial_response: str, probing_questions: str, model: str, provider_name: str = "ollama"
):
    """
    Generator: streams the synthesized final answer paragraph by paragraph.
    Uses provider streaming API. Yields cleaned paragraphs as they arrive.

    Args:
        enhanced_query: The LLM-enhanced user query.
        initial_response: The initial LLM response.
        probing_questions: The LLM-generated probing questions.
        model: The LLM model to use.
        provider_name: The LLM provider to use.

    Yields:
        Cleaned paragraph strings as the LLM produces them.
    """
    print_color("Step 4: Streaming final answer...", "cyan")
    prompt_content = synthesis_prompt_template.format(
        enhanced_query=enhanced_query,
        initial_response=initial_response,
        probing_questions=probing_questions,
    )
    messages_for_call = [{"role": "user", "content": prompt_content}]

    buffer = ""
    try:
        provider = get_provider(provider_name)
        stream = provider.chat(messages=messages_for_call, model=model, stream=True)
        for content in stream:
            buffer += content

            while "\n\n" in buffer:
                para, buffer = buffer.split("\n\n", 1)
                para = remove_hashes_and_stars(remove_thinking(para.strip()))
                if para:
                    yield para

        if buffer.strip():
            para = remove_hashes_and_stars(remove_thinking(buffer.strip()))
            if para:
                yield para

    except Exception as e:
        print_color(f"Error during streaming synthesis: {e}", "red")
        raise


def playback_worker(playback_queue: queue.Queue) -> None:
    """
    Daemon thread: reads numpy audio arrays from queue, writes to temp WAV,
    plays via paplay (PulseAudio), then cleans up. Stops on None sentinel.
    """
    while True:
        audio = playback_queue.get()
        if audio is None:
            break
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = tmp.name
                sf.write(tmp_path, audio, 24000)
            subprocess.run(["paplay", tmp_path], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except FileNotFoundError:
            print_color("Error: 'paplay' not found. Install pulseaudio-utils: sudo apt install pulseaudio-utils", "red")
            break
        except subprocess.CalledProcessError as e:
            print_color(f"Playback error: {e.stderr.decode() if e.stderr else e}", "red")
        except Exception as e:
            print_color(f"Playback error: {e}", "red")
        finally:
            if tmp_path and Path(tmp_path).exists():
                os.remove(tmp_path)


def _save_audio_segment(audio: "np.ndarray", index: int) -> None:
    """Save a processed audio segment to the output directory when save_audio is enabled."""
    try:
        import numpy as np
        output_file = OUTPUT_DIR / f"segment_{index}.wav"
        sf.write(str(output_file), audio, 24000)
    except Exception as e:
        print_color(f"Warning: could not save audio segment {index}: {e}", "yellow")


def generate_tts_streaming(paragraph_generator, content_text: str = "") -> str:
    """
    Streams paragraphs through Kokoro TTS, applies in-memory pedalboard effects,
    and plays via paplay (PulseAudio). Returns the full accumulated text.

    Args:
        paragraph_generator: Iterator yielding paragraph strings.
        content_text: Original user query for smart voice chain selection.

    Returns:
        Full accumulated response text.
    """
    print_color("Step 5: Streaming TTS output...", "cyan")

    if config.enable_effects:
        chain_type = (
            analyze_content_for_chain(content_text)
            if (config.use_smart_selection and content_text)
            else config.default_chain
        )
    else:
        chain_type = None

    playback_queue = queue.Queue()
    thread = threading.Thread(target=playback_worker, args=(playback_queue,), daemon=True)
    thread.start()

    full_text = ""
    segment_index = 0

    try:
        for paragraph in paragraph_generator:
            full_text += paragraph + "\n\n"
            print_color(paragraph, "bold")

            for gs, ps, audio in _pipeline(paragraph, voice=config.voice, speed=1, split_pattern=r"\n+"):
                if chain_type is not None:
                    audio = apply_effects_to_array(audio, 24000, chain_type)
                playback_queue.put(audio)

                if config.save_audio:
                    _save_audio_segment(audio, segment_index)
                    segment_index += 1

    except Exception as e:
        print_color(f"Error during TTS streaming: {e}", "red")
    finally:
        playback_queue.put(None)
        thread.join()

    return full_text.strip()


def main() -> None:
    """Main function to run the chat and TTS process."""
    global messages, config, TIMESTRING, _pipeline, OUTPUT_DIR

    parser = argparse.ArgumentParser(description="Kokoro TTS Chatbot")
    parser.add_argument(
        "--resume",
        metavar="SESSION",
        help="Resume a previous session: 'last' or a timestamp (YYYYMMDD_HHMMSS)",
    )
    args = parser.parse_args()

    if args.resume:
        try:
            messages = load_history(args.resume)
            print_color(f"Resumed session '{args.resume}' ({len(messages)} messages loaded)", "green")
        except FileNotFoundError as e:
            print_color(f"Could not resume: {e}", "red")

    rounds = 0
    print_color(f"Starting Ollama Discussion with model: {config.ollama_model} and voice: {config.voice}", "green")
    print_color("Type 'exit', 'quit', or 'q' to end.", "yellow")
    print_color("Type 'clear' or 'c' to reset conversation history.", "yellow")
    print_color("Type 'config' to show current voice configuration.", "yellow")
    print_color("Type 'chains' to list available voice chains.", "yellow")
    print_color("Type 'reload' to reload voice_config.json without restarting.", "yellow")

    while True:
        try:
            user_input = input("\033[92mEnter your message: \033[0m") # Green input prompt
            if user_input.lower() in ["exit", "quit", "q"]:
                print_color("Exiting the program...", "yellow")
                break
            if user_input.lower() in ["clear", "c"]:
                messages = []
                TIMESTRING = datetime.now().strftime("%Y%m%d%H%M%S")
                OUTPUT_DIR = Path(__file__).parent / f"outputs/{TIMESTRING}"
                OUTPUT_DIR.mkdir(exist_ok=True, parents=True)
                print_color("Message history cleared. New session started.", "yellow")
                continue
            
            if user_input.lower() == "config":
                print_config_info()
                continue
                
            if user_input.lower() == "chains":
                from voice_config import list_available_chains
                print_color("\n=== Available Voice Chains ===", "cyan")
                for chain, description in list_available_chains().items():
                    marker = " (current)" if chain == config.default_chain else ""
                    print_color(f"  {chain}: {description}{marker}", "white")
                continue

            if user_input.lower() == "reload":
                from voice_config import config_manager
                old_accent = config.accent
                config_manager._config = None
                config = get_voice_config()
                if config.accent != old_accent:
                    _pipeline = KPipeline(lang_code=config.accent, repo_id="hexgrad/Kokoro-82M")
                    print_color(f"Accent changed to '{config.accent}' — TTS pipeline reinitialised.", "green")
                print_color(f"Config reloaded. Model: {config.ollama_model}, Voice: {config.voice}, Chain: {config.default_chain}", "green")
                continue

            if not user_input.strip():
                print_color("Please enter a message.", "red")
                continue

            enhancement_model = config.enhancement_model or config.ollama_model
            probing_model = config.probing_model or config.ollama_model
            synthesis_model = config.synthesis_model or config.ollama_model

            enhancement_provider = config.enhancement_provider or config.provider
            probing_provider = config.probing_provider or config.provider
            synthesis_provider = config.synthesis_provider or config.provider

            # --- Pipeline ---
            enhanced_query = remove_thinking(enhance_user_query(user_input, enhancement_model, enhancement_provider))
            initial_response = remove_thinking(get_initial_response(enhanced_query, messages, config.ollama_model, config.provider))
            probing_questions = remove_thinking(generate_probing_questions(initial_response, user_input, probing_model, probing_provider))

            paragraph_stream = stream_final_answer(enhanced_query, initial_response, probing_questions, synthesis_model, synthesis_provider)
            final_response = generate_tts_streaming(paragraph_stream, user_input)

            messages.append({"role": "user", "content": enhanced_query})
            messages.append({"role": "assistant", "content": final_response})

            save_history(messages, TIMESTRING)
            rounds += 1

        except KeyboardInterrupt:
            print_color("\nExiting due to KeyboardInterrupt...", "yellow")
            break
        except Exception as e:
            print_color(f"An unexpected error occurred in the main loop: {e}", "red")
            # Optionally, decide if to break or continue
            # break


if __name__ == "__main__":
    main()