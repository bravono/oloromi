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
from pydantic import BaseModel
import urllib.request
import urllib.error
from faster_whisper import WhisperModel
from openai import OpenAI
from rapidfuzz import fuzz

from app_launcher import launch_app

PACK_PATH = Path("packs/ha.json")
SAMPLE_RATE = 16000
PUSH_TO_TALK_KEY = "right ctrl"
HIGH_CONFIDENCE = 78
MID_CONFIDENCE = 55
SUPPORTED_LANGUAGES = {"ha", "yo", "ig", "en"}
active_language = "ha"  # "ha", "yo", "ig", "en", or "auto"
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODELS = [
    m for m in [
        os.getenv("OPENROUTER_MODEL"),
        "openrouter/free",
        "google/gemma-3-4b-it:free",
        "mistralai/mistral-7b-instruct:free",
    ] if m
]
cloud_client = (
    OpenAI(base_url="https://api.groq.com/openai/v1", api_key=GROQ_API_KEY, timeout=2.5)
    if GROQ_API_KEY
    else None
)
openrouter_client = (
    OpenAI(base_url="https://openrouter.ai/api/v1", api_key=OPENROUTER_API_KEY, timeout=4.0)
    if OPENROUTER_API_KEY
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

            kwargs = {
                "model": "whisper-large-v3-turbo",
                "file": buf,
                "prompt": initial_prompt,
            }
            if active_language != "auto":
                kwargs["language"] = active_language

            res = cloud_client.audio.transcriptions.create(**kwargs)
            text = (res.text or "").strip().lower()
            print(f"[DEBUG] Raw transcript: {repr(text)}")
            if text:
                return text, "cloud"
        except Exception as e:
            print(f"[Oloromi] Groq failed: {type(e).__name__}: {e}")
            if "429" in str(e) or "RateLimitError" in type(e).__name__:
                emit({
                    "type": "result",
                    "state": "error",
                    "message": "Groq ya cika iyakar yau. Ana amfani da Whisper na kwamfuta.",
                    "message_en": "Groq daily rate limit reached. Falling back to offline Whisper.",
                })

    try:
        lang_arg = None if active_language == "auto" else active_language
        segments, info = model.transcribe(
            audio,
            language=lang_arg,
            initial_prompt=initial_prompt,
            beam_size=3,
            vad_filter=True,
        )
        if active_language == "auto" and info.language not in SUPPORTED_LANGUAGES:
            segments, _ = model.transcribe(
                audio,
                language="en",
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


def sanitize_transcript(text: str) -> str:
    """Strip non-Latin/non-Nigerian characters (including IPA phonetic symbols) and collapse whitespace."""
    cleaned = re.sub(r"[^a-zA-Z0-9\u00C0-\u017F\u0180-\u024F\u1E00-\u1EFF\s'\-.,?!]", " ", text)
    # Remove IPA-like characters that slip through Latin Extended-B
    cleaned = re.sub(r"[\u019A\u0250-\u02AF]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def is_valid_transcript(text: str) -> bool:
    """Return True if text contains at least one standard letter or Nigerian character."""
    return bool(re.search(r"[a-zA-Z0-9\u00C0-\u017F\u1E00-\u1EFF]", text))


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


def play_reply(text: str, audio_path: str | None = None):
    """Play a pre-recorded WAV file if it exists; otherwise fall back to TTS."""
    if audio_path and Path(audio_path).is_file():
        def _play():
            try:
                data, sr = sf.read(audio_path, dtype="float32")
                sd.play(data, sr)
            except Exception as exc:
                print(f"[Audio] Could not play {audio_path}: {exc}")
                speak_text(text)
        threading.Thread(target=_play, daemon=True).start()
        return
    speak_text(text)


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


recent_activities: list[str] = []


def ai_guess_command(transcript: str) -> tuple[dict | None, int, str]:
    """Use OpenRouter free AI to guess the intended command using recent activity context."""
    if not openrouter_client or not transcript.strip():
        return None, 0, ""
    cmd_summary = [
        {"id": c["id"], "label": c.get("label_ha", ""), "phrases": c.get("phrases", [])[:3]}
        for c in commands
    ]
    activity_ctx = ", ".join(recent_activities[-5:]) if recent_activities else "none"
    for model_name in OPENROUTER_MODELS:
        try:
            res = openrouter_client.chat.completions.create(
                model=model_name,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You map noisy Hausa/English voice transcripts to one of the available commands, "
                            "considering the user's recent activities. "
                            "Respond ONLY with JSON: {\"command_id\": \"<id or null>\", \"confidence\": <0-100>}."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Recent activities: {activity_ctx}\n"
                            f"Transcript: {transcript!r}\n"
                            f"Commands: {json.dumps(cmd_summary, ensure_ascii=False)}"
                        ),
                    },
                ],
                temperature=0.0,
                max_tokens=60,
            )
            raw = (res.choices[0].message.content or "").strip()
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if not match:
                continue
            parsed = json.loads(match.group(0))
            cid = parsed.get("command_id")
            conf = int(parsed.get("confidence", 0))
            if cid:
                for c in commands:
                    if c["id"] == cid:
                        return c, max(0, min(100, conf)), "ai_guess"
            return None, 0, ""
        except Exception as exc:
            print(f"[AI] OpenRouter ({model_name}) failed: {exc}")
    return None, 0, ""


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
    elif kind == "zoom":
        pyautogui.keyDown("ctrl")
        pyautogui.scroll(action["amount"])
        pyautogui.keyUp("ctrl")
        return True
    elif kind == "launch_app":
        return launch_app(action["target"])
    elif kind == "open_url" and action["target"] == "lesson_home":
        webbrowser.open("https://www.braveworkstudio.com/user/dashboard?tab=courses")
        return True
    elif kind == "open_url" and action["target"] == "course_page":
        webbrowser.open("https://www.braveworkstudio.com/academy/courses")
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
            transcript = sanitize_transcript(transcript)
        except Exception:
            emit({"type": "state", "state": "idle"})
            continue
        if not transcript or not is_valid_transcript(transcript):
            play_reply(meta["default_retry_prompt"], "audio/ha/retry.wav")
            emit({
                "type": "result",
                "state": "retry",
                "transcript": transcript or "...",
                "score": 0,
                "message": meta["default_retry_prompt"],
                "message_en": "Sorry, I didn't catch that. Please say it again.",
            })
            continue

        transcript = normalize_text(transcript)
        if not transcript or not is_valid_transcript(transcript):
            play_reply(meta["default_retry_prompt"], "audio/ha/retry.wav")
            emit({
                "type": "result",
                "state": "retry",
                "transcript": transcript or "...",
                "score": 0,
                "message": meta["default_retry_prompt"],
                "message_en": "Sorry, I didn't catch that. Please say it again.",
            })
            continue

        if pending_confirm:
            decision = parse_confirmation(transcript)
            if decision == "yes":
                cmd = pending_confirm
                pending_confirm = None
                ok = execute_action(cmd["action"])
                play_reply(cmd["reply_ha"], cmd.get("reply_audio"))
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
                play_reply("An soke.", "audio/ha/undo.wav")
                emit({"type": "state", "state": "idle"})
                continue
        match_type = "fuzzy"
        cmd, score, phrase = match_command(transcript)
        if not cmd or score < MID_CONFIDENCE:
            ai_cmd, ai_score, ai_phrase = ai_guess_command(transcript)
            if ai_cmd and ai_score >= MID_CONFIDENCE:
                cmd, score, phrase = ai_cmd, ai_score, ai_phrase
                match_type = "ai"
        save_speech_sample(audio, SAMPLE_RATE, transcript, cmd["id"] if cmd else None, score, source)
        print(f"[DEBUG] Cmd={transcript!r} | Best={cmd['id'] if cmd else None} ({score}, {match_type})")
        if not cmd or score < MID_CONFIDENCE:
            play_reply(meta["default_retry_prompt"], "audio/ha/retry.wav")
            emit({
                "type": "result",
                "state": "retry",
                "transcript": transcript,
                "score": score,
                "message": meta["default_retry_prompt"],
                "message_en": "Sorry, I didn't catch that. Please say it again.",
            })
            continue

        if score < HIGH_CONFIDENCE or cmd.get("confirm_required"):
            pending_confirm = cmd
            prompt_msg = meta["default_confirmation_prompt"].format(label=cmd["label_ha"])
            play_reply(prompt_msg, "audio/ha/confirm_prefix.wav")
            emit({
                "type": "result",
                "state": "confirm",
                "transcript": transcript,
                "matched": cmd["label_ha"],
                "match_type": match_type,
                "phrase": phrase,
                "score": score,
                "message": prompt_msg,
            })
            continue

        if cmd["action"].get("type") == "open_my_courses":
            webbrowser.open("https://www.braveworkstudio.com/user/dashboard?tab=courses")
            ok = True
        else:
            ok = execute_action(cmd["action"])

        recent_activities.append(cmd["id"])
        if len(recent_activities) > 20:
            recent_activities.pop(0)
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
            if ok:
                play_reply(cmd["reply_ha"], cmd.get("reply_audio"))
            emit({
                "type": "result",
                "state": "executed" if ok else "error",
                "transcript": transcript,
                "matched": cmd["label_ha"],
                "match_type": match_type,
                "phrase": phrase,
                "score": score,
                "message": cmd["reply_ha"] if ok else f"Could not execute {cmd['label_ha']}.",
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


SPEECH_DATA_DIR = Path(os.getenv("SPEECH_DATA_DIR", "data/speech"))
AUTH_URLS = {
    "prod": "https://www.braveworkstudio.com/api",
    "dev": "https://dev.braveworkstudio.com/api",
}
auth_session: dict = {"authenticated": False, "env": "prod", "email": None, "token": None}


def save_speech_sample(
    audio: np.ndarray,
    sample_rate: int,
    transcript: str,
    matched_id: str | None,
    score: int,
    source: str,
):
    """Save recorded audio and transcript metadata for speech data collection."""
    try:
        SPEECH_DATA_DIR.mkdir(parents=True, exist_ok=True)
        ts = int(time.time() * 1000)
        wav_name = f"sample_{ts}.wav"
        wav_path = SPEECH_DATA_DIR / wav_name
        sf.write(str(wav_path), audio, sample_rate)
        entry = {
            "timestamp": ts,
            "file": wav_name,
            "transcript": transcript,
            "matched_id": matched_id,
            "score": score,
            "source": source,
        }
        with open(SPEECH_DATA_DIR / "metadata.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception as exc:
        print(f"[DataCollection] Failed to save sample: {exc}")


class LoginRequest(BaseModel):
    email: str
    password: str
    env: str = "prod"


@app.get("/api/auth/status")
async def get_auth_status():
    return {
        "authenticated": auth_session["authenticated"],
        "env": auth_session["env"],
        "email": auth_session["email"],
    }


@app.post("/api/auth/login")
async def auth_login(req: LoginRequest):
    base_url = AUTH_URLS.get(req.env, AUTH_URLS["prod"])
    payload = json.dumps({"email": req.email, "password": req.password}).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/auth/login",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            token = body.get("token") or body.get("access_token") or "session"
            auth_session.update({"authenticated": True, "env": req.env, "email": req.email, "token": token})
            return {"ok": True, "env": req.env, "email": req.email}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": f"HTTP {exc.code}: {exc.reason}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


class SignupRequest(BaseModel):
    name: str = ""
    email: str
    password: str
    env: str = "prod"


def fetch_enrolled_courses() -> int | None:
    """Return count of enrolled courses for the signed-in user, or None if unavailable."""
    if not auth_session["authenticated"] or not auth_session.get("token"):
        return None
    base_url = AUTH_URLS.get(auth_session["env"], AUTH_URLS["prod"])
    request = urllib.request.Request(
        f"{base_url}/user/courses",
        headers={"Authorization": f"Bearer {auth_session['token']}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, list):
                return len(data)
            if isinstance(data, dict):
                courses = data.get("courses") or data.get("data") or []
                return len(courses) if isinstance(courses, list) else None
    except Exception:
        return None
    return None


@app.post("/api/auth/signup")
async def auth_signup(req: SignupRequest):
    base_url = AUTH_URLS.get(req.env, AUTH_URLS["prod"])
    payload = json.dumps({"name": req.name, "email": req.email, "password": req.password}).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/auth/register",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            token = body.get("token") or body.get("access_token") or "session"
            auth_session.update({"authenticated": True, "env": req.env, "email": req.email, "token": token})
            return {"ok": True, "env": req.env, "email": req.email}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": f"HTTP {exc.code}: {exc.reason}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@app.post("/api/auth/logout")
async def auth_logout():
    auth_session.update({"authenticated": False, "email": None, "token": None})
    return {"ok": True}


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
            elif msg.get("action") == "set_language":
                global active_language
                req_lang = msg.get("language", "ha")
                if req_lang in SUPPORTED_LANGUAGES or req_lang == "auto":
                    active_language = req_lang
                    await broadcast({"type": "language", "language": active_language})
            elif msg.get("action") == "help":
                help_items = [
                    {
                        "id": c["id"],
                        "label": c.get("label_ha", c["id"]),
                        "phrases": c.get("phrases", [])[:2],
                    }
                    for c in commands
                ]
                await ws.send_json({
                    "type": "result",
                    "state": "help",
                    "message": "Ga abubuwan da za ka iya faɗa:",
                    "message_en": "Here is what you can say:",
                    "commands": help_items,
                })
    except WebSocketDisconnect:
        clients.discard(ws)