import os
import re
import subprocess
import soundfile as sf
from ollama import chat
from pathlib import Path
from kokoro import KPipeline
from playsound3 import playsound
from datetime import datetime
from prompts import (
    enhancement_prompt_prefix,
    probing_questions_prompt_template,
    synthesis_prompt_template,
)
from voice_effects import apply_smart_voice_effects, apply_voice_effects
from voice_config import get_voice_config, print_config_info

TIMESTRING = datetime.now().strftime("%Y%m%d%H%M%S")
OUTPUT_DIR = Path(__file__).parent / f"outputs/{TIMESTRING}"
OUTPUT_DIR.mkdir(exist_ok=True, parents=True)

# Load configuration from voice_config system
config = get_voice_config()
VOICE = config.voice
OLLAMA_MODEL = config.ollama_model
ACCENT = config.accent

# Initialise KPipeline once at startup to avoid reloading the model per call
_pipeline = KPipeline(lang_code=ACCENT, repo_id="hexgrad/Kokoro-82M")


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
        # Decide if we want to raise e or just log and continue
    finally:
        if Path(input_file).exists(): # Check if input file exists before trying to remove
             os.remove(input_file)


def enhance_user_query(user_query: str, model: str = OLLAMA_MODEL) -> str:
    """
    Enhances the user query using an LLM call.

    Args:
        user_query: The initial query from the user.
        model: The Ollama model to use.

    Returns:
        The enhanced query string.
    """
    print_color("Step 1: Enhancing user query...", "cyan")
    prompt_content = enhancement_prompt_prefix + user_query
    try:
        response = chat(
            model=model,
            messages=[{"role": "user", "content": prompt_content}],
            keep_alive=120,
        )
        enhanced_query = response.message.content
        print_color("Enhanced Query:", "magenta")
        print_color(enhanced_query, "white")
        return enhanced_query
    except Exception as e:
        print_color(f"Error during prompt enhancement: {e}", "red")
        raise


def get_initial_response(enhanced_query: str, history: list, model: str = OLLAMA_MODEL) -> str:
    """
    Generates an initial response to the enhanced query, using conversation history.

    Args:
        enhanced_query: The LLM-enhanced user query.
        history: The conversation history (list of message dicts).
        model: The Ollama model to use.

    Returns:
        The initial LLM response (Response 1).
    """
    print_color("Step 2: Generating initial response...", "cyan")
    messages_for_call = history + [{"role": "user", "content": enhanced_query}]
    try:
        response = chat(
            model=model,
            messages=messages_for_call,
            keep_alive=120,
        )
        initial_res = response.message.content
        print_color("Initial Response:", "blue")
        print_color(initial_res, "white")
        return initial_res
    except Exception as e:
        print_color(f"Error during initial response generation: {e}", "red")
        raise


def generate_probing_questions(initial_response: str, user_input: str, model: str = OLLAMA_MODEL) -> str:
    """
    Generates five probing questions for the initial response.

    Args:
        initial_response: The initial LLM response.
        model: The Ollama model to use.

    Returns:
        A string containing three probing questions.
    """
    print_color("Step 3: Generating probing questions...", "cyan")
    prompt_content = probing_questions_prompt_template.format(user_query=user_input) + "\n\n" + initial_response
    messages_for_call = [{"role": "user", "content": prompt_content}]
    try:
        response = chat(
            model=model,
            messages=messages_for_call,
            keep_alive=120,
        )
        questions = response.message.content
        print_color("Probing Questions:", "yellow")
        print_color(questions, "white")
        return questions
    except Exception as e:
        print_color(f"Error during probing question generation: {e}", "red")
        raise


def synthesize_final_answer(
    enhanced_query: str, initial_response: str, probing_questions: str, model: str = OLLAMA_MODEL
) -> str:
    """
    Synthesizes a refined, final answer based on the query, initial response, and probing questions.

    Args:
        enhanced_query: The LLM-enhanced user query.
        initial_response: The initial LLM response.
        probing_questions: The LLM-generated probing questions.
        model: The Ollama model to use.

    Returns:
        The final synthesized and refined answer.
    """
    print_color("Step 4: Synthesizing final answer...", "cyan")
    prompt_content = synthesis_prompt_template.format(
        enhanced_query=enhanced_query,
        initial_response=initial_response,
        probing_questions=probing_questions,
    )
    messages_for_call = [{"role": "user", "content": prompt_content}]
    try:
        response = chat(
            model=model,
            messages=messages_for_call,
            keep_alive=600,
        )
        refined_answer = response.message.content
        print_color("Final Answer:", "green")
        print_color(refined_answer, "white")
        return refined_answer
    except Exception as e:
        print_color(f"Error while synthesizing final answer: {e}", "red")
        raise


def generate_tts(text: str, output_path_str: str, content_text: str = "") -> None:
    """
    Generates speech from text using the kokoro pipeline and plays it.

    Args:
        text: The input text to generate speech from.
        output_path_str: The directory string to save the generated audio files.
        content_text: Original content text for smart voice chain selection.
    """
    print_color("Step 5: Generating TTS output...", "cyan")
    try:
        generator = _pipeline(text, voice=VOICE, speed=1, split_pattern=r"\n+")
        output_dir = Path(output_path_str)

        for i, (gs, ps, audio) in enumerate(generator):
            # print_color(f"TTS Segment {i}:", "white")
            # print_color(f"  Text: {gs}", "yellow")
            print_color(f"Phonemes: {ps}", "yellow") # Usually too verbose
            print_color(f"{gs}", "bold") # Print the text to be spoken

            raw_audio_file = output_dir / f"{i}.wav"
            compressed_audio_file = output_dir / f"{i}_compressed.mp3"

            sf.write(raw_audio_file, audio, 24000)
            
            # Apply compression if enabled
            if config.enable_compression:
                compress_audio(str(raw_audio_file), str(compressed_audio_file))
                audio_for_effects = compressed_audio_file
            else:
                audio_for_effects = raw_audio_file
            
            # Apply voice effects if enabled
            if config.enable_effects:
                if config.use_smart_selection and content_text:
                    # Use smart selection based on content
                    effected_audio_file = apply_smart_voice_effects(audio_for_effects, content_text)
                else:
                    # Use default chain
                    effected_audio_file = apply_voice_effects(audio_for_effects, config.default_chain)
                final_audio_file = effected_audio_file
            else:
                final_audio_file = audio_for_effects
            
            # Clean up intermediate files if not keeping them
            if not config.keep_intermediate_files:
                if raw_audio_file.exists() and config.enable_compression:
                    raw_audio_file.unlink()  # Remove raw file if compressed
            
            if final_audio_file.exists():
                playsound(str(final_audio_file))
            else:
                print_color(f"Skipping playback for segment {i} as final audio file not found.", "red")

    except Exception as e:
        print_color(f"Error during TTS generation or playback: {e}", "red")
        # sys.exit(1) # Or handle more gracefully, e.g., by allowing the chat to continue


def main() -> None:
    """Main function to run the chat and TTS process."""
    global messages
    rounds = 0
    print_color(f"Starting Ollama Discussion with model: {OLLAMA_MODEL} and voice: {VOICE}", "green")
    print_color("Type 'exit', 'quit', or 'q' to end.", "yellow")
    print_color("Type 'clear' or 'c' to reset conversation history.", "yellow")
    print_color("Type 'config' to show current voice configuration.", "yellow")
    print_color("Type 'chains' to list available voice chains.", "yellow")

    while True:
        try:
            user_input = input("\033[92mEnter your message: \033[0m") # Green input prompt
            if user_input.lower() in ["exit", "quit", "q"]:
                print_color("Exiting the program...", "yellow")
                break
            if user_input.lower() in ["clear", "c"]:
                messages = []
                # rounds = 0 # Also reset rounds if history is cleared
                OUTPUT_DIR.mkdir(exist_ok=True, parents=True) # Re-ensure output dir exists
                print_color("Message history cleared. Output will continue in current session folder.", "yellow")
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

            if not user_input.strip():
                print_color("Please enter a message.", "red")
                continue

            current_output_dir = OUTPUT_DIR / f"round_{rounds}"
            current_output_dir.mkdir(exist_ok=True, parents=True)

            # --- Start of structured workflow ---
            # 1. Enhance User Query
            enhanced_query = enhance_user_query(user_input, OLLAMA_MODEL)
            cleaned_enhanced_query = remove_thinking(enhanced_query)

            # 2. Get Initial Response (using current conversation history)
            initial_response = get_initial_response(cleaned_enhanced_query, messages, OLLAMA_MODEL)
            cleaned_initial_response = remove_thinking(initial_response)

            # 3. Generate Probing Questions
            probing_questions = generate_probing_questions(cleaned_initial_response, user_input, OLLAMA_MODEL)
            cleaned_probing_questions = remove_thinking(probing_questions)

            # 4. Synthesize Refined Answer
            final_response = synthesize_final_answer(
                cleaned_enhanced_query, cleaned_initial_response, cleaned_probing_questions, OLLAMA_MODEL
            )
            # --- End of structured workflow ---

            # Clean the final response for TTS and history
            cleaned_final_response = remove_thinking(final_response)
            cleaned_final_response = remove_hashes_and_stars(cleaned_final_response)

            # Add the enhanced query (as user message) and final synthesized response (as assistant message) to history
            messages.append({"role": "user", "content": enhanced_query})
            messages.append({"role": "assistant", "content": cleaned_final_response})

            # 5. Generate TTS for the final synthesized answer
            generate_tts(cleaned_final_response, str(current_output_dir), user_input)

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