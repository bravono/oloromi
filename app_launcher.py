"""Dynamic application discovery and launching for Windows."""

from __future__ import annotations

import os
import shutil
import subprocess
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows fallback
    winreg = None


@dataclass(frozen=True)
class AppSpec:
    """Configuration for discovering and launching an application."""

    name: str
    env_vars: tuple[str, ...]
    executables: tuple[str, ...]
    registry_keywords: tuple[str, ...]
    glob_patterns: tuple[str, ...]


APP_SPECS: dict[str, AppSpec] = {
    "blender": AppSpec(
        name="Blender",
        env_vars=("BLENDER_PATH",),
        executables=("blender.exe", "blender"),
        registry_keywords=("blender",),
        glob_patterns=(
            "Blender Foundation/Blender */blender.exe",
            "Blender Foundation/Blender/blender.exe",
        ),
    ),
    "unity": AppSpec(
        name="Unity",
        env_vars=("UNITY_PATH", "UNITY_HUB_PATH"),
        executables=("Unity Hub.exe", "Unity.exe"),
        registry_keywords=("unity hub", "unity"),
        glob_patterns=(
            "Unity Hub/Unity Hub.exe",
            "Unity/Hub/Editor/*/Editor/Unity.exe",
            "Unity/Editor/Unity.exe",
        ),
    ),
    "unreal": AppSpec(
        name="Unreal Engine",
        env_vars=("UNREAL_PATH", "UNREAL_ENGINE_PATH"),
        executables=("UnrealEditor.exe", "UE4Editor.exe", "EpicGamesLauncher.exe"),
        registry_keywords=("unreal engine", "epic games launcher"),
        glob_patterns=(
            "Epic Games/UE_*/Engine/Binaries/Win64/UnrealEditor.exe",
            "Epic Games/UE_*/Engine/Binaries/Win64/UE4Editor.exe",
            "Epic Games/Launcher/Portal/Binaries/Win64/EpicGamesLauncher.exe",
        ),
    ),
    "chrome": AppSpec(
        name="Google Chrome",
        env_vars=("CHROME_PATH",),
        executables=("chrome.exe",),
        registry_keywords=("google chrome",),
        glob_patterns=(
            "Google/Chrome/Application/chrome.exe",
        ),
    ),
    "edge": AppSpec(
        name="Microsoft Edge",
        env_vars=("EDGE_PATH",),
        executables=("msedge.exe",),
        registry_keywords=("microsoft edge",),
        glob_patterns=(
            "Microsoft/Edge/Application/msedge.exe",
        ),
    ),
    "firefox": AppSpec(
        name="Mozilla Firefox",
        env_vars=("FIREFOX_PATH",),
        executables=("firefox.exe",),
        registry_keywords=("mozilla firefox",),
        glob_patterns=(
            "Mozilla Firefox/firefox.exe",
        ),
    ),
}

APP_ALIASES: dict[str, str] = {
    "unreal_engine": "unreal",
    "unreal engine": "unreal",
    "ue": "unreal",
    "unity_hub": "unity",
    "unity hub": "unity",
    "google chrome": "chrome",
    "microsoft edge": "edge",
    "mozilla firefox": "firefox",
    "default_browser": "browser",
}


def _normalize_target(target: str) -> str:
    key = target.strip().lower()
    return APP_ALIASES.get(key, key)


def _common_roots() -> list[Path]:
    """Return existing Windows installation root directories."""
    env_keys = ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "ProgramW6432")
    roots: list[Path] = []
    seen: set[str] = set()
    for key in env_keys:
        val = os.environ.get(key)
        if not val:
            continue
        norm = os.path.normcase(val)
        if norm in seen:
            continue
        seen.add(norm)
        path = Path(val)
        if path.is_dir():
            roots.append(path)
    return roots


def _clean_registry_path(raw: str) -> str:
    """Strip quotes and icon/argument suffixes from a registry path string."""
    cleaned = raw.strip().strip('"')
    if "," in cleaned:
        cleaned = cleaned.split(",", 1)[0].strip().strip('"')
    return cleaned


def _search_uninstall_registry(spec: AppSpec) -> str | None:
    """Search Windows Uninstall registry keys for a matching executable."""
    if winreg is None:
        return None

    uninstall_paths = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    )

    for hive, subkey_path in uninstall_paths:
        try:
            with winreg.OpenKey(hive, subkey_path) as key:
                subkey_count = winreg.QueryInfoKey(key)[0]
                for idx in range(subkey_count):
                    try:
                        subkey_name = winreg.EnumKey(key, idx)
                        with winreg.OpenKey(key, subkey_name) as subkey:
                            display_name = _query_reg_str(subkey, "DisplayName") or ""
                            lower_name = display_name.lower()
                            if not any(kw in lower_name for kw in spec.registry_keywords):
                                continue

                            display_icon = _query_reg_str(subkey, "DisplayIcon")
                            if display_icon:
                                icon_path = _clean_registry_path(display_icon)
                                if icon_path.lower().endswith(".exe") and os.path.isfile(icon_path):
                                    return icon_path

                            install_loc = _query_reg_str(subkey, "InstallLocation")
                            if install_loc:
                                loc_path = Path(_clean_registry_path(install_loc))
                                for exe_name in spec.executables:
                                    candidate = loc_path / exe_name
                                    if candidate.is_file():
                                        return str(candidate)
                    except OSError:
                        continue
        except OSError:
            continue
    return None


def _query_reg_str(key, value_name: str) -> str | None:
    try:
        value, _ = winreg.QueryValueEx(key, value_name)
        return str(value) if value else None
    except OSError:
        return None


def _search_glob_roots(spec: AppSpec, roots: Iterable[Path]) -> str | None:
    """Search common installation roots using glob patterns, preferring newer versions."""
    for pattern in spec.glob_patterns:
        matches: list[Path] = []
        for root in roots:
            try:
                matches.extend(p for p in root.glob(pattern) if p.is_file())
            except OSError:
                continue
        if matches:
            matches.sort(key=lambda p: str(p), reverse=True)
            return str(matches[0])
    return None


def find_app_executable(target: str) -> str | None:
    """Discover the executable path for a supported application without fixed paths."""
    key = _normalize_target(target)
    spec = APP_SPECS.get(key)
    if spec is None:
        return None

    for env_var in spec.env_vars:
        env_path = os.environ.get(env_var)
        if env_path and os.path.isfile(env_path):
            return env_path

    for exe_name in spec.executables:
        which_path = shutil.which(exe_name)
        if which_path and os.path.isfile(which_path):
            return which_path

    reg_path = _search_uninstall_registry(spec)
    if reg_path:
        return reg_path

    return _search_glob_roots(spec, _common_roots())


def launch_app(target: str) -> bool:
    """Find and launch the requested application. Returns True if launched."""
    key = _normalize_target(target)
    if key == "browser":
        print("[DEBUG] Launching default browser.")
        return bool(webbrowser.open("https://www.google.com"))

    spec = APP_SPECS.get(key)
    label = spec.name if spec else target

    exe_path = find_app_executable(target)
    if not exe_path:
        print(f"[DEBUG] ERROR: {label} executable not found on this system.")
        return False

    print(f"[DEBUG] Launching {label} from: {exe_path}")
    subprocess.Popen([exe_path], cwd=os.path.dirname(exe_path), shell=False)
    return True
