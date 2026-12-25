# oloromi
Oloromi (Oní ọ̀rọ̀ mi) — Open-source voice command layer for controlling your PC in Hausa, Yoruba, and Igbo. Built on extensible language packs so anyone can command technology in their own words.

## Application Launching

`app_launcher.py` discovers installed applications dynamically on Windows without relying on fixed file paths:

- **Blender** (`target: "blender"`): checks `BLENDER_PATH`, `PATH`, Windows Uninstall registry keys, and standard `Program Files` / `LOCALAPPDATA` installation directories.
- **Unity** (`target: "unity"`): checks `UNITY_PATH` / `UNITY_HUB_PATH`, `PATH`, Windows Uninstall registry keys, and standard `Unity Hub` / `Unity` installation directories.
- **Unreal Engine** (`target: "unreal"`): checks `UNREAL_PATH` / `UNREAL_ENGINE_PATH`, `PATH`, Windows Uninstall registry keys, and standard `Epic Games` (`UE_*` / `EpicGamesLauncher.exe`) installation directories.

## Running Tests

```powershell
python -m unittest discover -s tests -v
```
