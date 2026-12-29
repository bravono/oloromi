import json
import unittest
from pathlib import Path

from rapidfuzz import fuzz


PACK_PATH = Path(__file__).resolve().parent.parent / "packs" / "ha.json"


def match_command(commands, transcript: str):
    """Mirror the fuzzy matching logic used in server.py / oloromi.py."""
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


class TestHausaCommands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(PACK_PATH, "r", encoding="utf-8") as f:
            cls.pack = json.load(f)
        cls.commands = cls.pack["commands"]
        cls.by_id = {cmd["id"]: cmd for cmd in cls.commands}

    def test_required_twenty_commands_present(self):
        required_ids = [
            "app.open_blender",
            "app.open_lesson",
            "open_browser",
            "nav.close_window",
            "nav.prev_step",
            "media.play",
            "media.pause",
            "media.repeat",
            "nav.next_step",
            "media.volume_up",
            "media.volume_down",
            "view.scroll_down",
            "view.scroll_up",
            "view.zoom_in",
            "view.zoom_out",
            "assist.read_page",
            "file.save",
            "system.help",
            "system.cancel",
        ]
        for cmd_id in required_ids:
            self.assertIn(cmd_id, self.by_id, f"Missing required command: {cmd_id}")

    def test_volume_commands_match_hausa_and_english(self):
        cases = [
            ("kara sauti", "media.volume_up"),
            ("ƙara murya", "media.volume_up"),
            ("make it louder", "media.volume_up"),
            ("rage sauti", "media.volume_down"),
            ("rage murya", "media.volume_down"),
            ("make it quieter", "media.volume_down"),
        ]
        for phrase, expected_id in cases:
            cmd, score, _ = match_command(self.commands, phrase)
            self.assertIsNotNone(cmd, f"No match for {phrase!r}")
            self.assertEqual(cmd["id"], expected_id)
            self.assertGreaterEqual(score, 78)

    def test_close_window_requires_confirmation(self):
        self.assertTrue(self.by_id["nav.close_window"].get("confirm_required"))

    def test_parse_confirmation_hausa_and_english(self):
        from server import parse_confirmation

        for phrase in ("eh", "to", "tabbas", "yes", "ok"):
            self.assertEqual(parse_confirmation(phrase), "yes")
        for phrase in ("aa", "babu", "bari", "no", "cancel"):
            self.assertEqual(parse_confirmation(phrase), "no")
        self.assertIsNone(parse_confirmation("bude blender"))

    def test_read_active_page_speaks_clipboard_text(self):
        from unittest.mock import patch
        import server

        with (
            patch.object(server.pyautogui, "hotkey") as mock_hotkey,
            patch.object(server.subprocess, "check_output", return_value="Hello lesson page"),
            patch.object(server, "speak_text") as mock_speak,
        ):
            ok = server.execute_action({"type": "tts_read_active_page"})

        self.assertTrue(ok)
        self.assertEqual(mock_hotkey.call_count, 2)
        mock_speak.assert_called_once_with("Hello lesson page")


if __name__ == "__main__":
    unittest.main()
