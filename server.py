import asyncio
import io
import json
import os
import queue
import re
import subprocess
import threading
import time
import traceback
import webbrowser
from pathlib import Path
from typing import Set

import keyboard
import numpy as np
import pyautogui
import sounddevice as sd
import soundfile as sf
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from faster_whisper import WhisperModel
from openai import OpenAI
from rapidfuzz import fuzz

from app_launcher import launch_app

PACK_PATH = Path("packs/ha.json")
SAMPLE_RATE = 16000
PUSH_TO_TALK_KEY = "right ctrl"
HIGH_CONFIDENCE = 78
MID_CONFIDENCE = 55
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
cloud_client = (
    OpenAI(base_url="https://api.groq.com/openai/v1", api_key=GROQ_API_KEY, timeout=2.5)
    if GROQ_API_KEY
    else None
)

with open(PACK_PATH, "r", encoding="utf-8") as f:
    pack = json.load(f)

commands = pack["commands"]
meta = pack["pack_meta"]
all_phrases = [p for cmd in commands for p in cmd["phrases"]]
initial_prompt = ", ".join(all_phrases[:30])

print(f"[Oloromi] Loading Whisper model for {meta['language']}...")
model = WhisperModel("small", device="cpu", compute_type="int8")
print(f"[Oloromi] Ready. Hold [{PUSH_TO_TALK_KEY}] and speak.")

app = FastAPI()
clients: Set[WebSocket] = set()
loop: asyncio.AbstractEventLoop | None = None
pending_confirm: dict | None = None
recording_queue: queue.Queue[np.ndarray] = queue.Queue()
recording_lock = threading.Lock()
is_recording = False
recording_chunks: list[np.ndarray] = []
recording_stream: sd.InputStream | None = None
keyboard_hook = None


async def broadcast(payload: dict):
    dead = []
    for ws in list(clients):
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        clients.discard(ws)


def emit(payload: dict):
    if loop and loop.is_running():
        asyncio.run_coroutine_threadsafe(broadcast(payload), loop)


def transcribe_audio(audio, sample_rate: int, initial_prompt: str) -> tuple[str, str]:
    """
    Returns (transcript, source) where source is 'cloud' or 'offline'.
    Tries Groq whisper-large-v3-turbo first; falls back to local Whisper on any error.
    """
    print(f"[DEBUG] Starting transcription on {len(audio)} samples...")
    if cloud_client:
        try:
            buf = io.BytesIO()
            sf.write(buf, audio, sample_rate, format="WAV")
            buf.name = "cmd.wav"
            buf.seek(0)

            res = cloud_client.audio.transcriptions.create(
                model="whisper-large-v3-turbo",
                file=buf,
                language="ha",
                prompt=initial_prompt,
            )
            text = (res.text or "").strip().lower()
            print(f"[DEBUG] Raw transcript: {repr(text)}")
            if text:
                return text, "cloud"
        except Exception as e:
            print(f"[Oloromi] Groq failed: {type(e).__name__}: {e}")

    try:
        segments, _ = model.transcribe(
            audio,
            language="ha",
            initial_prompt=initial_prompt,
            beam_size=3,
            vad_filter=True,
        )
        text = " ".join(seg.text for seg in segments).strip().lower()
        print(f"[DEBUG] Raw transcript: {repr(text)}")
        return text, "offline"
    except Exception as e:
        print(f"[Oloromi] Local failed: {type(e).__name__}: {e}")
        print(f"[DEBUG] Transcription error: {type(e).__name__}: {e}")
        traceback.print_exc()
        raise


def normalize_text(text: str) -> str:
    clean_text = re.sub(r"[^\w\s]", "", text).strip().lower()
    return re.sub(r"\s+", " ", clean_text)


def speak_text(text: str):
    """Speak text aloud asynchronously using Windows SpeechSynthesizer."""
    if not text:
        return
    safe_text = text.replace("'", "''")
    ps_cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Speak('{safe_text}')"
    )
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as exc:
        print(f"[TTS] Could not speak: {exc}")


AFFIRMATIVE_WORDS = {"eh", "e", "ee", "to", "tabbas", "yes", "yeah", "ok", "okay", "confirm"}
NEGATIVE_WORDS = {"a'a", "aa", "a", "babu", "bari", "dakata", "no", "nope", "cancel", "stop"}


def parse_confirmation(transcript: str) -> str | None:
    """Return 'yes', 'no', or None for a spoken confirmation reply."""
    tokens = normalize_text(transcript).split()
    if not tokens:
        return None
    if any(t in AFFIRMATIVE_WORDS for t in tokens):
        return "yes"
    if any(t in NEGATIVE_WORDS for t in tokens):
        return "no"
    return None


def match_command(transcript: str):
    best_cmd, best_score, best_phrase = None, 0, ""
    transcript_words = len(transcript.split())
    for cmd in commands:
        for phrase in cmd["phrases"]:
            score = fuzz.token_set_ratio(transcript, phrase.lower())
            phrase_words = len(phrase.split())
            if phrase_words == 1:
                if transcript_words > 1:
                    score = max(0, score - 15)
                elif score < 90:
                    continue
            if score > best_score:
                best_cmd, best_score, best_phrase = cmd, score, phrase
    return best_cmd, best_score, best_phrase


def read_active_page() -> bool:
    """Copy active page text to clipboard and speak it aloud."""
    try:
        pyautogui.hotkey("ctrl", "a")
        time.sleep(0.05)
        pyautogui.hotkey("ctrl", "c")
        time.sleep(0.1)
        text = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
            text=True,
            timeout=2,
        ).strip()
        if text:
            speak_text(text[:1500])
            return True
    except Exception as exc:
        print(f"[TTS] Could not read active page: {exc}")
    return False


def execute_action(action: dict) -> bool:
    kind = action["type"]
    if kind == "hotkey":
        pyautogui.hotkey(*action["keys"])
        return True
    elif kind == "scroll":
        pyautogui.scroll(action["amount"])
        return True
    elif kind == "launch_app":
        return launch_app(action["target"])
    elif kind == "open_url" and action["target"] == "lesson_home":
        webbrowser.open("https://www.braveworkstudio.com")
        return True
    elif kind == "tts_read_active_page":
        return read_active_page()
    elif kind == "cancel_listen":
        global pending_confirm
        pending_confirm = None
        print("[Action] Cancelled.")
        return True
    elif kind == "show_help":
        return True
    return False


def on_key_event(event):
    global is_recording, recording_chunks, recording_stream

    if event.name != PUSH_TO_TALK_KEY:
        return

    if event.event_type == "down":
        with recording_lock:
            if is_recording:
                return

            chunks: list[np.ndarray] = []

            def callback(indata, frames, time, status):
                chunks.append(indata.copy())
                rms = float(np.sqrt(np.mean(indata**2)))
                level = min(1.0, rms * 12)
                emit({"type": "level", "value": round(level, 3)})

            stream = None
            try:
                stream = sd.InputStream(
                    samplerate=SAMPLE_RATE,
                    channels=1,
                    dtype="float32",
                    callback=callback,
                )
                stream.start()
            except Exception as e:
                print(f"[Oloromi] Recording start failed: {type(e).__name__}: {e}")
                traceback.print_exc()
                if stream is not None:
                    try:
                        stream.close()
                    except Exception as close_error:
                        print(
                            f"[Oloromi] Recording cleanup failed: "
                            f"{type(close_error).__name__}: {close_error}"
                        )
                        traceback.print_exc()
                emit({"type": "state", "state": "idle"})
                return

            recording_chunks = chunks
            recording_stream = stream
            is_recording = True

        print("[DEBUG] Key pressed — recording...")
        emit({"type": "state", "state": "listening"})
    elif event.event_type == "up":
        with recording_lock:
            if not is_recording:
                return

            is_recording = False
            stream = recording_stream
            chunks = recording_chunks
            recording_stream = None
            recording_chunks = []

            if stream is not None:
                try:
                    stream.stop()
                except Exception as e:
                    print(f"[Oloromi] Recording stop failed: {type(e).__name__}: {e}")
                    traceback.print_exc()
                finally:
                    try:
                        stream.close()
                    except Exception as e:
                        print(f"[Oloromi] Recording close failed: {type(e).__name__}: {e}")
                        traceback.print_exc()

            audio = np.concatenate(chunks, axis=0).flatten() if chunks else np.array([], dtype="float32")
            print(f"[DEBUG] Key released — captured {len(audio)} samples")
            recording_queue.put(audio)


def voice_worker():
    global pending_confirm
    while True:
        audio = recording_queue.get()
        emit({"type": "state", "state": "processing"})
        if len(audio) < SAMPLE_RATE * 0.4:
            emit({"type": "state", "state": "idle"})
            continue

        try:
            transcript, source = transcribe_audio(audio, SAMPLE_RATE, initial_prompt)
        except Exception:
            emit({"type": "state", "state": "idle"})
            continue
        if not transcript:
            emit({"type": "state", "state": "idle"})
            continue

        transcript = normalize_text(transcript)
        if not transcript:
            emit({"type": "state", "state": "idle"})
            continue

        if pending_confirm:
            decision = parse_confirmation(transcript)
            if decision == "yes":
                cmd = pending_confirm
                pending_confirm = None
                ok = execute_action(cmd["action"])
                speak_text(cmd["reply_ha"])
                emit({
                    "type": "result",
                    "state": "executed" if ok else "error",
                    "transcript": transcript,
                    "matched": cmd["label_ha"],
                    "message": cmd["reply_ha"] if ok else f"Could not execute {cmd['label_ha']}.",
                })
                continue
            if decision == "no":
                pending_confirm = None
                speak_text("An soke.")
                emit({"type": "state", "state": "idle"})
                continue
        cmd, score, phrase = match_command(transcript)
        print(f"[DEBUG] Cmd={transcript!r} | Best={cmd['id'] if cmd else None} ({score})")
        if not cmd or score < MID_CONFIDENCE:
            emit({
                "type": "result",
                "state": "retry",
                "transcript": transcript,
                "score": score,
                "message": meta["default_retry_prompt"],
            })
            continue

        if score < HIGH_CONFIDENCE or cmd.get("confirm_required"):
            pending_confirm = cmd
            prompt_msg = meta["default_confirmation_prompt"].format(label=cmd["label_ha"])
            speak_text(prompt_msg)
            emit({
                "type": "result",
                "state": "confirm",
                "transcript": transcript,
                "matched": cmd["label_ha"],
                "phrase": phrase,
                "score": score,
                "message": prompt_msg,
            })
            continue

        ok = execute_action(cmd["action"])
        if cmd["action"].get("type") == "show_help":
            help_items = [
                {
                    "id": c["id"],
                    "label": c.get("label_ha", c["id"]),
                    "phrases": c.get("phrases", [])[:2],
                }
                for c in commands
            ]
            emit({
                "type": "result",
                "state": "help",
                "transcript": transcript,
                "matched": cmd["label_ha"],
                "phrase": phrase,
                "score": score,
                "message": cmd["reply_ha"],
                "message_en": "Here is what you can say:",
                "commands": help_items,
            })
        elif not ok and cmd["action"].get("type") == "launch_app":
            target = cmd["action"]["target"]
            app_names = {
                "blender": "Blender",
                "unity": "Unity",
                "unreal": "Unreal Engine",
                "chrome": "Google Chrome",
                "edge": "Microsoft Edge",
                "firefox": "Mozilla Firefox",
            }
            env_vars = {
                "blender": "BLENDER_PATH",
                "unity": "UNITY_PATH",
                "unreal": "UNREAL_PATH",
                "chrome": "CHROME_PATH",
                "edge": "EDGE_PATH",
                "firefox": "FIREFOX_PATH",
            }
            app_name = app_names.get(target, target)
            env_var = env_vars.get(target, f"{target.upper()}_PATH")
            emit({
                "type": "result",
                "state": "error",
                "transcript": transcript,
                "matched": cmd["label_ha"],
                "phrase": phrase,
                "score": score,
                "message": f"Ba a sami {app_name} a wannan kwamfutar ba.",
                "message_en": f"{app_name} was not found on this computer.",
                "instructions_ha": (
                    f"1. Tabbatar an girka {app_name} a kwamfutar.\n"
                    f"2. Ko kuma saita {env_var} zuwa hanyar fayil din .exe sannan a sake gwadawa."
                ),
                "instructions_en": (
                    f"1. Make sure {app_name} is installed on this computer.\n"
                    f"2. Or set {env_var} to the .exe file path and try again."
                ),
            })
        else:
            emit({
                "type": "result",
                "state": "executed",
                "transcript": transcript,
                "matched": cmd["label_ha"],
                "phrase": phrase,
                "score": score,
                "message": cmd["reply_ha"],
            })


@app.on_event("startup")
async def on_startup():
    global keyboard_hook, loop
    loop = asyncio.get_running_loop()
    t = threading.Thread(target=voice_worker, daemon=True)
    t.start()
    keyboard_hook = keyboard.hook(on_key_event)


@app.on_event("shutdown")
async def on_shutdown():
    global is_recording, keyboard_hook, recording_chunks, recording_stream
    if keyboard_hook is not None:
        keyboard.unhook(keyboard_hook)
        keyboard_hook = None

    with recording_lock:
        is_recording = False
        stream = recording_stream
        recording_stream = None
        recording_chunks = []

    if stream is not None:
        try:
            stream.stop()
        finally:
            stream.close()


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    global pending_confirm
    await ws.accept()
    clients.add(ws)
    await ws.send_json({"type": "state", "state": "idle", "language": meta["language"]})
    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            if msg.get("action") == "confirm" and pending_confirm:
                cmd = pending_confirm
                pending_confirm = None
                execute_action(cmd["action"])
                await broadcast({
                    "type": "result",
                    "state": "executed",
                    "matched": cmd["label_ha"],
                    "score": 100,
                    "message": cmd["reply_ha"],
                })
            elif msg.get("action") == "cancel":
                pending_confirm = None
                await broadcast({"type": "state", "state": "idle"})
    except WebSocketDisconnect:
        clients.discard(ws)