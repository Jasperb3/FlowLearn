"""
FastAPI server for Kokoro TTS Chatbot web UI.
Provides REST API for configuration and WebSocket for streaming chat.
"""
import json
import base64
import io
import asyncio
import queue
import threading
from pathlib import Path
from datetime import datetime

import numpy as np
import soundfile as sf
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

# Import pipeline functions from existing code
from ollama_discussion import (
    enhance_user_query, get_initial_response, generate_probing_questions,
    stream_final_answer, remove_thinking, remove_hashes_and_stars,
    _pipeline, config,
    save_history, load_history, HISTORY_DIR,
)
from llm_providers import get_provider
from voice_effects import apply_effects_to_array, analyze_content_for_chain, _CHAIN_FACTORIES
from voice_config import (
    get_voice_config, config_manager, list_available_chains,
)

app = FastAPI(title="Kokoro TTS Chatbot")

STATIC_DIR = Path(__file__).parent / "static"
STATIC_DIR.mkdir(exist_ok=True)


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/config")
async def get_config():
    cfg = get_voice_config()
    return {
        "voice": cfg.voice,
        "accent": cfg.accent,
        "ollama_model": cfg.ollama_model,
        "default_chain": cfg.default_chain,
        "use_smart_selection": cfg.use_smart_selection,
        "enhancement_model": cfg.enhancement_model,
        "probing_model": cfg.probing_model,
        "synthesis_model": cfg.synthesis_model,
        "save_audio": cfg.save_audio,
        "enable_effects": cfg.enable_effects,
        "enable_compression": cfg.enable_compression,
        "provider": cfg.provider,
        "enhancement_provider": cfg.enhancement_provider,
        "probing_provider": cfg.probing_provider,
        "synthesis_provider": cfg.synthesis_provider,
        "custom_chain": cfg.custom_chain,
    }


@app.put("/api/config")
async def update_config(updates: dict):
    from voice_config import update_voice_config
    try:
        cfg = update_voice_config(**updates)
        return {"status": "ok", "config": {
            "voice": cfg.voice,
            "accent": cfg.accent,
            "ollama_model": cfg.ollama_model,
            "default_chain": cfg.default_chain,
            "use_smart_selection": cfg.use_smart_selection,
            "enhancement_model": cfg.enhancement_model,
            "probing_model": cfg.probing_model,
            "synthesis_model": cfg.synthesis_model,
            "save_audio": cfg.save_audio,
            "enable_effects": cfg.enable_effects,
            "enable_compression": cfg.enable_compression,
            "provider": cfg.provider,
            "enhancement_provider": cfg.enhancement_provider,
            "probing_provider": cfg.probing_provider,
            "synthesis_provider": cfg.synthesis_provider,
            "custom_chain": cfg.custom_chain,
        }}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/api/providers")
async def get_providers():
    from llm_providers import list_available_providers
    return await asyncio.to_thread(list_available_providers)


@app.get("/api/models")
async def list_models():
    try:
        from ollama import list as ollama_list
        models_response = ollama_list()
        names = [m.model for m in models_response.models]
        return {"models": sorted(names)}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/voices")
async def list_voices():
    voices = [
        "af_alloy", "af_aoede", "af_bella", "af_heart", "af_jessica",
        "af_kore", "af_nicole", "af_nova", "af_river", "af_sarah", "af_sky",
        "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam",
        "am_michael", "am_onyx", "am_puck", "am_santa",
        "bf_alice", "bf_emma", "bf_isabella", "bf_lily",
        "bm_daniel", "bm_fable", "bm_george", "bm_lewis",
    ]
    return {"voices": voices}


@app.get("/api/chains")
async def list_chains():
    return {"chains": list_available_chains()}


@app.get("/api/effects/schema")
async def get_effects_schema():
    """All effect types with parameter ranges for UI rendering."""
    from effects_schema import get_effect_schema
    return get_effect_schema()


@app.get("/api/effects/chain/{name}")
async def get_effects_chain(name: str):
    """Serialised preset chain as list of effect descriptors."""
    from effects_schema import serialize_chain
    try:
        return {"chain": await asyncio.to_thread(serialize_chain, name)}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.put("/api/effects/custom")
async def save_custom_chain(data: dict):
    """Save custom chain descriptors to config."""
    from voice_config import update_voice_config
    try:
        update_voice_config(custom_chain=data.get("chain", []))
        return {"status": "ok"}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.post("/api/effects/preview")
async def preview_effects(data: dict):
    """Run short TTS sample through effects chain, return base64 audio."""
    from effects_schema import build_chain_and_apply
    from ollama_discussion import _pipeline, config
    try:
        cfg = get_voice_config()
        descriptors = data.get("chain", [])
        # Generate short sample
        sample_text = "This is a preview of the voice effects."
        audio_chunks = []
        for gs, ps, audio in _pipeline(sample_text, voice=cfg.voice, speed=1, split_pattern=r"\n+"):
            if hasattr(audio, 'numpy'):
                audio = audio.numpy()
            audio = np.asarray(audio, dtype=np.float32)
            audio_chunks.append(audio)
        if not audio_chunks:
            return JSONResponse(status_code=500, content={"error": "TTS produced no audio"})
        combined = np.concatenate(audio_chunks)
        processed = await asyncio.to_thread(build_chain_and_apply, descriptors, combined, 24000)
        return {"audio": audio_to_base64_wav(processed)}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/api/history")
async def list_history_sessions():
    history_dir = Path(__file__).parent / "history"
    if not history_dir.exists():
        return {"sessions": []}
    files = sorted(history_dir.glob("*.json"), reverse=True)
    sessions = []
    for f in files[:20]:
        try:
            with open(f) as fh:
                data = json.load(fh)
            sessions.append({
                "timestamp": f.stem,
                "message_count": len(data),
                "preview": data[0]["content"][:80] if data else "",
            })
        except Exception:
            continue
    return {"sessions": sessions}


@app.get("/api/history/{session_id}")
async def get_history_session(session_id: str):
    try:
        messages = load_history(session_id)
        return {"messages": messages}
    except FileNotFoundError as e:
        return JSONResponse(status_code=404, content={"error": str(e)})


def audio_to_base64_wav(audio_array: np.ndarray, samplerate: int = 24000) -> str:
    buf = io.BytesIO()
    sf.write(buf, audio_array, samplerate, format="WAV")
    return base64.b64encode(buf.getvalue()).decode("ascii")


@app.websocket("/ws/chat")
async def websocket_chat(ws: WebSocket):
    await ws.accept()
    session_messages = []
    session_ts = datetime.now().strftime("%Y%m%d%H%M%S")

    try:
        while True:
            data = await ws.receive_json()

            if data.get("action") == "clear":
                session_messages = []
                session_ts = datetime.now().strftime("%Y%m%d%H%M%S")
                await ws.send_json({"type": "cleared"})
                continue

            if data.get("action") == "load":
                try:
                    session_messages = load_history(data["session_id"])
                    session_ts = data["session_id"]
                    await ws.send_json({
                        "type": "loaded",
                        "messages": session_messages,
                        "session_id": session_ts,
                    })
                except FileNotFoundError as e:
                    await ws.send_json({"type": "error", "message": str(e)})
                continue

            query = data.get("query", "").strip()
            if not query:
                continue

            mode = data.get("mode", "deep")  # "deep" (5-step pipeline) or "quick" (direct)
            cfg = get_voice_config()

            if mode == "quick":
                # Quick mode: stream LLM response directly, skip enhancement/probing
                await ws.send_json({"type": "status", "step": 1, "message": "Generating response..."})

                provider = get_provider(cfg.provider)
                llm_messages = session_messages + [{"role": "user", "content": query}]

                if cfg.enable_effects:
                    chain_type = (
                        analyze_content_for_chain(query)
                        if cfg.use_smart_selection
                        else cfg.default_chain
                    )
                else:
                    chain_type = None
                custom_chain = cfg.custom_chain if cfg.custom_chain else None

                result_queue = queue.Queue()

                def quick_worker():
                    try:
                        para_queue = queue.Queue(maxsize=2)

                        def llm_producer():
                            try:
                                stream = provider.chat(
                                    messages=llm_messages, model=cfg.ollama_model, stream=True
                                )
                                buffer = ""
                                for content in stream:
                                    buffer += content
                                    while "\n\n" in buffer:
                                        para, buffer = buffer.split("\n\n", 1)
                                        para = remove_hashes_and_stars(remove_thinking(para.strip()))
                                        if para:
                                            para_queue.put(para)
                                if buffer.strip():
                                    para = remove_hashes_and_stars(remove_thinking(buffer.strip()))
                                    if para:
                                        para_queue.put(para)
                            except Exception as e:
                                para_queue.put(("error", e))
                            finally:
                                para_queue.put(None)

                        def tts_consumer():
                            try:
                                while True:
                                    item = para_queue.get()
                                    if item is None:
                                        break
                                    if isinstance(item, tuple) and item[0] == "error":
                                        result_queue.put(item)
                                        break
                                    paragraph = item
                                    result_queue.put({"type": "paragraph", "text": paragraph})
                                    audio_chunks = []
                                    for gs, ps, audio in _pipeline(
                                        paragraph, voice=cfg.voice, speed=1, split_pattern=r"\n+"
                                    ):
                                        if hasattr(audio, 'numpy'):
                                            audio = audio.numpy()
                                        audio = np.asarray(audio, dtype=np.float32)
                                        if custom_chain is not None:
                                            from effects_schema import build_chain_and_apply
                                            audio = build_chain_and_apply(custom_chain, audio, 24000)
                                        elif chain_type is not None:
                                            audio = apply_effects_to_array(audio, 24000, chain_type)
                                        audio_chunks.append(audio)
                                    if audio_chunks:
                                        combined = np.concatenate(audio_chunks)
                                        result_queue.put({"type": "audio", "data": combined})
                            except Exception as e:
                                result_queue.put(("error", e))
                            finally:
                                result_queue.put(None)

                        llm_thread = threading.Thread(target=llm_producer, daemon=True)
                        tts_thread = threading.Thread(target=tts_consumer, daemon=True)
                        llm_thread.start()
                        tts_thread.start()
                        llm_thread.join()
                        tts_thread.join()
                    except Exception as e:
                        result_queue.put(("error", e))
                        result_queue.put(None)

                worker = threading.Thread(target=quick_worker, daemon=True)
                worker.start()

                full_text = ""
                while True:
                    item = await asyncio.to_thread(result_queue.get)
                    if item is None:
                        break
                    if isinstance(item, tuple) and item[0] == "error":
                        await ws.send_json({"type": "error", "message": str(item[1])})
                        break
                    if item["type"] == "paragraph":
                        full_text += item["text"] + "\n\n"
                        await ws.send_json({"type": "paragraph", "text": item["text"]})
                    elif item["type"] == "audio":
                        await ws.send_json({
                            "type": "audio",
                            "data": audio_to_base64_wav(item["data"]),
                        })

                worker.join(timeout=5)
                full_text = full_text.strip()
                session_messages.append({"role": "user", "content": query})
                session_messages.append({"role": "assistant", "content": full_text})
                save_history(session_messages, session_ts)
                await ws.send_json({"type": "done", "full_text": full_text})
                continue

            # Deep mode: full 5-step pipeline
            enhancement_model = cfg.enhancement_model or cfg.ollama_model
            probing_model = cfg.probing_model or cfg.ollama_model
            synthesis_model = cfg.synthesis_model or cfg.ollama_model

            enhancement_provider = cfg.enhancement_provider or cfg.provider
            probing_provider = cfg.probing_provider or cfg.provider
            synthesis_provider = cfg.synthesis_provider or cfg.provider

            # Step 1
            await ws.send_json({"type": "status", "step": 1, "message": "Enhancing query..."})
            enhanced_query = await asyncio.to_thread(
                lambda: remove_thinking(enhance_user_query(query, enhancement_model, enhancement_provider))
            )

            # Step 2
            await ws.send_json({"type": "status", "step": 2, "message": "Generating initial response..."})
            initial_response = await asyncio.to_thread(
                lambda: remove_thinking(get_initial_response(enhanced_query, session_messages, cfg.ollama_model, cfg.provider))
            )

            # Step 3
            await ws.send_json({"type": "status", "step": 3, "message": "Generating probing questions..."})
            probing_questions = await asyncio.to_thread(
                lambda: remove_thinking(generate_probing_questions(initial_response, query, probing_model, probing_provider))
            )

            # Step 4+5: Stream paragraphs with TTS in real-time
            await ws.send_json({"type": "status", "step": 4, "message": "Streaming final answer..."})

            if cfg.enable_effects:
                chain_type = (
                    analyze_content_for_chain(query)
                    if cfg.use_smart_selection
                    else cfg.default_chain
                )
            else:
                chain_type = None

            # Check for custom chain
            custom_chain = cfg.custom_chain if hasattr(cfg, 'custom_chain') and cfg.custom_chain else None

            # Thread-safe queue: worker pushes dicts, async loop consumes them.
            # Sentinel None means "done". ("error", exc) means failure.
            result_queue = queue.Queue()

            def streaming_worker():
                """
                Producer thread: streams LLM paragraphs and overlaps TTS.
                Uses an internal queue to overlap LLM streaming with TTS rendering:
                - LLM producer yields paragraphs into para_queue
                - TTS consumer reads paragraphs, renders audio, pushes to result_queue
                """
                try:
                    para_queue = queue.Queue(maxsize=2)

                    def llm_producer():
                        """Streams paragraphs from LLM into para_queue."""
                        try:
                            for paragraph in stream_final_answer(
                                enhanced_query, initial_response, probing_questions, synthesis_model, synthesis_provider
                            ):
                                para_queue.put(paragraph)
                        except Exception as e:
                            para_queue.put(("error", e))
                        finally:
                            para_queue.put(None)

                    def tts_consumer():
                        """Reads paragraphs, runs TTS + effects, pushes to result_queue."""
                        try:
                            while True:
                                item = para_queue.get()
                                if item is None:
                                    break
                                if isinstance(item, tuple) and item[0] == "error":
                                    result_queue.put(item)
                                    break

                                paragraph = item
                                # Send paragraph text immediately
                                result_queue.put({"type": "paragraph", "text": paragraph})

                                # Render TTS and send audio
                                audio_chunks = []
                                for gs, ps, audio in _pipeline(
                                    paragraph, voice=cfg.voice, speed=1, split_pattern=r"\n+"
                                ):
                                    if hasattr(audio, 'numpy'):
                                        audio = audio.numpy()
                                    audio = np.asarray(audio, dtype=np.float32)
                                    if custom_chain is not None:
                                        from effects_schema import build_chain_and_apply
                                        audio = build_chain_and_apply(custom_chain, audio, 24000)
                                    elif chain_type is not None:
                                        audio = apply_effects_to_array(audio, 24000, chain_type)
                                    audio_chunks.append(audio)

                                if audio_chunks:
                                    combined = np.concatenate(audio_chunks)
                                    result_queue.put({"type": "audio", "data": combined})

                        except Exception as e:
                            result_queue.put(("error", e))
                        finally:
                            result_queue.put(None)

                    # Start LLM producer and TTS consumer as parallel threads
                    llm_thread = threading.Thread(target=llm_producer, daemon=True)
                    tts_thread = threading.Thread(target=tts_consumer, daemon=True)
                    llm_thread.start()
                    tts_thread.start()
                    llm_thread.join()
                    tts_thread.join()

                except Exception as e:
                    result_queue.put(("error", e))
                    result_queue.put(None)

            # Start the streaming worker in a background thread
            worker = threading.Thread(target=streaming_worker, daemon=True)
            worker.start()

            # Async loop: consume results from queue and send to browser in real-time
            full_text = ""
            while True:
                # Poll the queue from async context without blocking the event loop
                item = await asyncio.to_thread(result_queue.get)

                if item is None:
                    break

                if isinstance(item, tuple) and item[0] == "error":
                    await ws.send_json({"type": "error", "message": str(item[1])})
                    break

                if item["type"] == "paragraph":
                    full_text += item["text"] + "\n\n"
                    await ws.send_json({"type": "paragraph", "text": item["text"]})

                elif item["type"] == "audio":
                    await ws.send_json({
                        "type": "audio",
                        "data": audio_to_base64_wav(item["data"]),
                    })

            worker.join(timeout=5)

            full_text = full_text.strip()
            session_messages.append({"role": "user", "content": enhanced_query})
            session_messages.append({"role": "assistant", "content": full_text})
            save_history(session_messages, session_ts)

            await ws.send_json({"type": "done", "full_text": full_text})

    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
