import json
import os
import subprocess
import webbrowser

from app_launcher import launch_app
from pathlib import Path

import keyboard
import numpy as np
import pyautogui
import sounddevice as sd
from faster_whisper import WhisperModel
from rapidfuzz import fuzz

PACK_PATH = Path("packs/ha.json")
SAMPLE_RATE = 16000
PUSH_TO_TALK_KEY = "right ctrl"  # Hold to speak, release to run
HIGH_CONFIDENCE = 78             # Execute immediately
MID_CONFIDENCE = 55              # Ask for confirmation

# 1. Load Language Pack
with open(PACK_PATH, "r", encoding="utf-8") as f:
    pack = json.load(f)

commands = pack["commands"]
meta = pack["pack_meta"]

# Build a hint prompt from all phrases to bias Whisper toward our 20 commands
all_phrases = [p for cmd in commands for p in cmd["phrases"]]
initial_prompt = ", ".join(all_phrases[:30])

# 2. Load Whisper locally (use "small" or "medium" for better Hausa accuracy)
print(f"[Oloro] Loading speech model for {meta['language']}...")
model = WhisperModel("small", device="cpu", compute_type="int8")
print(f"[Oloro] Ready. Hold [{PUSH_TO_TALK_KEY}] and speak a command.")


def record_while_held(hotkey: str) -> np.ndarray:
    """Record 16kHz mono audio while the push-to-talk key is held down."""
    chunks = []

    def callback(indata, frames, time, status):
        chunks.append(indata.copy())

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=callback):
        print("\nListening...", end="", flush=True)
        while keyboard.is_pressed(hotkey):
            sd.sleep(50)
    print(" processing...")

    if not chunks:
        return np.array([], dtype="float32")
    return np.concatenate(chunks, axis=0).flatten()


def transcribe(audio: np.ndarray) -> str:
    """Transcribe audio buffer with Whisper biased toward the command pack."""
    if len(audio) < SAMPLE_RATE * 0.4:  # Ignore accidental quick taps
        return ""
    segments, _ = model.transcribe(
        audio,
        language="ha",
        initial_prompt=initial_prompt,
        beam_size=3,
        vad_filter=True,
    )
    return " ".join(seg.text for seg in segments).strip().lower()


def match_command(transcript: str):
    """Fuzzy match transcript against all phrases in the active language pack."""
    best_cmd = None
    best_score = 0
    best_phrase = ""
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
                best_score = score
                best_cmd = cmd
                best_phrase = phrase

    return best_cmd, best_score, best_phrase


def execute_action(action: dict):
    """Execute the matched OS/app action."""
    kind = action["type"]
    if kind == "hotkey":
        pyautogui.hotkey(*action["keys"])
    elif kind == "scroll":
        pyautogui.scroll(action["amount"])
    elif kind == "launch_app":
        launch_app(action["target"])
    elif kind == "open_url":
        if action["target"] == "lesson_home":
            webbrowser.open("https://www.braveworkstudio.com/user/dashboard?tab=courses")
        elif action["target"] == "course_page":
            webbrowser.open("https://www.braveworkstudio.com/academy/courses")
    elif kind == "tts_read_active_page":
        print("[Action] Read page aloud triggered (wire TTS here in Sprint 3).")
    elif kind == "cancel_listen":
        print("[Action] Cancelled.")


def run_loop():
    while True:
        keyboard.wait(PUSH_TO_TALK_KEY)
        audio = record_while_held(PUSH_TO_TALK_KEY)
        transcript = transcribe(audio)

        if not transcript:
            continue

        cmd, score, phrase = match_command(transcript)
        print(f"Heard: '{transcript}'  →  Best match: '{phrase}' ({score}%)")

        if not cmd or score < MID_CONFIDENCE:
            print(f"[Oloro] {meta['default_retry_prompt']}")
            continue

        if score < HIGH_CONFIDENCE or cmd.get("confirm_required"):
            prompt = meta["default_confirmation_prompt"].format(label=cmd["label_ha"])
            print(f"[Oloro] {prompt} (y/n in terminal)")
            ans = input("> ").strip().lower()
            if ans not in ("y", "eh", "to", "yes"):
                print("[Oloro] n Soro.")
                continue

        execute_action(cmd["action"])
        print(f"[Oloro] {cmd['reply_ha']}")


if __name__ == "__main__":
    run_loop()