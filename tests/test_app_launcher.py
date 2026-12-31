"""Unit tests for dynamic application discovery and launching."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app_launcher


class TestAppLauncher(unittest.TestCase):
    def test_unknown_target_returns_none_and_false(self):
        self.assertIsNone(app_launcher.find_app_executable("unknown_app"))
        with mock.patch("app_launcher.subprocess.Popen") as popen_mock:
            self.assertFalse(app_launcher.launch_app("unknown_app"))
            popen_mock.assert_not_called()

    def test_env_var_override_takes_precedence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_exe = Path(tmpdir) / "Unity.exe"
            fake_exe.write_text("exe", encoding="utf-8")

            with mock.patch.dict(os.environ, {"UNITY_PATH": str(fake_exe)}, clear=False):
                found = app_launcher.find_app_executable("unity")
                self.assertEqual(found, str(fake_exe))

    def test_shutil_which_discovery(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_exe = Path(tmpdir) / "UnrealEditor.exe"
            fake_exe.write_text("exe", encoding="utf-8")

            with (
                mock.patch.dict(os.environ, {"UNREAL_PATH": "", "UNREAL_ENGINE_PATH": ""}, clear=False),
                mock.patch("app_launcher.shutil.which", return_value=str(fake_exe)),
            ):
                found = app_launcher.find_app_executable("unreal")
                self.assertEqual(found, str(fake_exe))

    def test_glob_discovery_prefers_newest_version(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ue_old = root / "Epic Games" / "UE_5.3" / "Engine" / "Binaries" / "Win64"
            ue_new = root / "Epic Games" / "UE_5.4" / "Engine" / "Binaries" / "Win64"
            ue_old.mkdir(parents=True)
            ue_new.mkdir(parents=True)
            old_exe = ue_old / "UnrealEditor.exe"
            new_exe = ue_new / "UnrealEditor.exe"
            old_exe.write_text("old", encoding="utf-8")
            new_exe.write_text("new", encoding="utf-8")

            with (
                mock.patch.dict(os.environ, {"UNREAL_PATH": "", "UNREAL_ENGINE_PATH": ""}, clear=False),
                mock.patch("app_launcher.shutil.which", return_value=None),
                mock.patch("app_launcher._search_uninstall_registry", return_value=None),
                mock.patch("app_launcher._common_roots", return_value=[root]),
            ):
                found = app_launcher.find_app_executable("unreal_engine")
                self.assertEqual(found, str(new_exe))

    def test_unity_hub_glob_discovery(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            hub_dir = root / "Unity Hub"
            hub_dir.mkdir(parents=True)
            hub_exe = hub_dir / "Unity Hub.exe"
            hub_exe.write_text("hub", encoding="utf-8")

            with (
                mock.patch.dict(os.environ, {"UNITY_PATH": "", "UNITY_HUB_PATH": ""}, clear=False),
                mock.patch("app_launcher.shutil.which", return_value=None),
                mock.patch("app_launcher._search_uninstall_registry", return_value=None),
                mock.patch("app_launcher._common_roots", return_value=[root]),
            ):
                found = app_launcher.find_app_executable("unity")
                self.assertEqual(found, str(hub_exe))

    def test_launch_app_invokes_popen_without_shell(self):
        with mock.patch("app_launcher.find_app_executable", return_value=r"C:\Apps\Unity.exe"):
            with mock.patch("app_launcher.subprocess.Popen") as popen_mock:
                result = app_launcher.launch_app("unity")
                self.assertTrue(result)
                popen_mock.assert_called_once_with(
                    [r"C:\Apps\Unity.exe"],
                    cwd=r"C:\Apps",
                    shell=False,
                )

    def test_launch_app_returns_false_when_not_found(self):
        with mock.patch("app_launcher.find_app_executable", return_value=None):
            with mock.patch("app_launcher.subprocess.Popen") as popen_mock:
                result = app_launcher.launch_app("unreal")
                self.assertFalse(result)
                popen_mock.assert_not_called()

    def test_packs_ha_json_contains_unity_and_unreal(self):
        pack_path = Path("packs/ha.json")
        data = json.loads(pack_path.read_text(encoding="utf-8"))
        commands_by_id = {cmd["id"]: cmd for cmd in data["commands"]}
        self.assertIn("open_unity", commands_by_id)
        self.assertEqual(commands_by_id["open_unity"]["action"], {"type": "launch_app", "target": "unity"})
        self.assertIn("open_unreal", commands_by_id)
        self.assertEqual(commands_by_id["open_unreal"]["action"], {"type": "launch_app", "target": "unreal"})
        self.assertIn("open_browser", commands_by_id)
        self.assertEqual(commands_by_id["open_browser"]["action"], {"type": "launch_app", "target": "browser"})
        self.assertIn("open_chrome", commands_by_id)
        self.assertEqual(commands_by_id["open_chrome"]["action"], {"type": "launch_app", "target": "chrome"})
        self.assertIn("open_edge", commands_by_id)
        self.assertEqual(commands_by_id["open_edge"]["action"], {"type": "launch_app", "target": "edge"})
        self.assertIn("open_firefox", commands_by_id)
        self.assertEqual(commands_by_id["open_firefox"]["action"], {"type": "launch_app", "target": "firefox"})

    def test_launch_default_browser_uses_webbrowser(self):
        with mock.patch("app_launcher.webbrowser.open", return_value=True) as open_mock:
            self.assertTrue(app_launcher.launch_app("browser"))
            open_mock.assert_called_once_with("https://www.google.com")

    def test_named_browsers_glob_discovery(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            chrome_exe = root / "Google" / "Chrome" / "Application" / "chrome.exe"
            edge_exe = root / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            firefox_exe = root / "Mozilla Firefox" / "firefox.exe"
            for exe in (chrome_exe, edge_exe, firefox_exe):
                exe.parent.mkdir(parents=True, exist_ok=True)
                exe.write_text("exe", encoding="utf-8")

            with (
                mock.patch.dict(
                    os.environ,
                    {"CHROME_PATH": "", "EDGE_PATH": "", "FIREFOX_PATH": ""},
                    clear=False,
                ),
                mock.patch("app_launcher.shutil.which", return_value=None),
                mock.patch("app_launcher._search_uninstall_registry", return_value=None),
                mock.patch("app_launcher._common_roots", return_value=[root]),
            ):
                self.assertEqual(app_launcher.find_app_executable("chrome"), str(chrome_exe))
                self.assertEqual(app_launcher.find_app_executable("edge"), str(edge_exe))
                self.assertEqual(app_launcher.find_app_executable("firefox"), str(firefox_exe))


if __name__ == "__main__":
    unittest.main()
