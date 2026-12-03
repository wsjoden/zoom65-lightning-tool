# Zoom65 Lighting (Windows)

A small Windows app for adjusting the RGB lighting on a **Meletrix Zoom65 Essential Edition V2**. It talks to the keyboard directly over USB using the same VIA protocol the VIA app uses, so you don't have to open usevia.app just to change a colour.

![screenshot](docs/screenshot.png)

## Features

- **Effect** picker (solid colour, breathing, rainbow, snake, knight, gradient, twinkle, …)
- **Brightness**, **effect speed**, **hue** and **saturation** sliders, with a live preview on the keyboard
- A colour picker and quick colour swatches
- One-click **lights off / on**
- **Presets**: six built-in ones, plus your own (saved in `%APPDATA%\Zoom65Lighting\presets.json`)
- **Save to keyboard**, which stores the settings so they survive unplugging and sleep
- A **Keyboard shortcuts** tab listing the settings that only the firmware can change (Bluetooth slots, Win/Mac mode, NKRO, factory reset, …)
- A **command-line mode** for scripts and hotkeys

## Getting started

Before you start, plug the keyboard in with a **USB cable**, press **FN + Space** to switch it to wired mode, and **close VIA**.

### Option A: run from source (needs Python)

1. Install **Python 3.9+** from <https://www.python.org/downloads/>. Tick **"Add python.exe to PATH"** during setup.
2. Clone the repo:
   ```
   git clone https://github.com/<you>/zoom65-lighting.git
   ```
3. Double-click **`run.bat`**.

The first run creates a private `.venv` folder and installs the single dependency, `hidapi`. Runs after that start straight away.

### Option B: standalone .exe (no Python needed)

- **From GitHub:** this repo has an Actions workflow that builds `Zoom65Lighting.exe`.
  - **Manual build:** open *Actions → Build Windows exe → Run workflow*, then download the exe from the run's artifacts.
  - **Release build:** push a tag (`git tag v1.0 && git push --tags`) and the exe is attached to a GitHub Release automatically.
- **Locally:** double-click **`build_exe.bat`**, which creates `dist\Zoom65Lighting.exe`.

You can copy the exe to any Windows PC and run it. Windows SmartScreen may warn about an unsigned app; click *More info → Run anyway*.

## Tips

- Only one program can talk to the keyboard at a time, so close VIA (including any browser tab with usevia.app open).
- Lighting can only be changed over **USB**. It can't be changed over Bluetooth or 2.4 GHz.
- Changes show up on the keyboard immediately. Click **Save to keyboard** to make them permanent. If you close the app with unsaved changes, it asks whether to save them.
- The Zoom65 runs Meletrix's own wireless firmware, not stock QMK, so a few effect numbers may show a different animation than their names suggest. Try them and save the ones you like as presets.

## Command line

```
.venv\Scripts\python zoom65_lighting.py --list
.venv\Scripts\python zoom65_lighting.py --effect 1 --hue 170 --sat 255 --brightness 200 --save
.venv\Scripts\python zoom65_lighting.py --preset "Warm white" --save
.venv\Scripts\python zoom65_lighting.py --effect 0          :: lights off (not saved)
```

## Other Zoom65 EE V2 settings

| Setting | How to change it |
|---|---|
| RGB effect, brightness, speed, colour | **This app** (or VIA) |
| Key remapping on 4 layers, knob actions, macros | [usevia.app](https://usevia.app) with the Zoom65 V2 JSON (sideload it in *Settings → Design*) |
| Win / Mac mode, Bluetooth slots, wired mode, NKRO, charging indicator, factory reset | Key combos only, listed in the app's *Keyboard shortcuts* tab |

## How it works

The app finds the keyboard's VIA interface (HID usage page `0xFF60`) and sends 32-byte VIA commands on the `qmk_rgblight` channel:

| | VIA protocol ≥ 11 | Older (legacy) |
|---|---|---|
| set | `07 02 <id> <data>` | `07 <0x80+id> <data>` |
| get | `08 02 <id>` | `08 <0x80+id>` |
| save | `09 02` | `09` |

The ids are brightness = 1, effect = 2, speed = 3 and colour = 4 (hue and saturation). The dialect is picked automatically from the protocol version the keyboard reports. If the keyboard rejects it, the app tries the other one. You can also force a dialect in the *Protocol* box.

## Troubleshooting

| Problem | Fix |
|---|---|
| "No keyboard found" | Use a data-capable USB cable, press FN + Space, close VIA, then click Refresh. |
| "Could not open the keyboard" | Another app (VIA, a browser tab running usevia.app) has the keyboard open. Close it. |
| Sliders move but nothing happens | Set *Protocol* to the other option and reconnect. |
| Settings reset after unplugging | Click **Save to keyboard**. |
| `run.bat` says Python wasn't found | Reinstall Python with "Add python.exe to PATH" ticked, or install the *py launcher*. |

---
This is an unofficial tool and isn't affiliated with Meletrix or Wuque Studio. It only changes lighting values that VIA can also change.
