# Astral

English | [简体中文](README.md)

A lightweight third-party launcher and all-in-one mod loader for the STOVE PC client, supporting Windows and Linux (Wine / Proton).

> **Disclaimer**: This is an unofficial third-party open-source tool, not affiliated with Smilegate / STOVE.
> It is provided for personal study and research only; any commercial use is prohibited. Using it may violate the
> target service's terms of service and put your account at risk — you use it entirely at your own risk.
>
> **This project is free and open source. If you paid for it, request a refund immediately and report the seller to the platform.**

## Features

- **Dark UI** built with Flet (Material 3): Home / Mods / Logs / Settings tabs.
- **Three login methods**: QR login with the STOVE mobile app, browser Google OAuth login, and password login (with interactive captcha).
- **One-click launch**: handles token renewal, token exchange, named-pipe keep-alive, and UAC elevation; supports Safecut Direct and ucldr boot modes.
- **All-in-one ModLoader**: detects and backs up the original executable, composes `modloader.js` from `mods/`, exposes per-mod options, and restores the clean exe in one click.
- **Bundled mods**: SpeedMod & Auto-T2S (enabled by default), SkinRender, and SkinUnlocker (Beta).
- **Extras**: Chinese/English switching, system tray, redacted log export, and Wine / Proton support.

## Quick Start

### Packaged Release

1. Download the zip from [Releases](https://github.com/Maple0474/Astral/releases) and extract it into the `Astral` folder.
2. Run `Astral.exe`.
3. Click **Collect offline info** to auto-detect the game path; if that fails, click **Choose game path** and pick the folder that contains the `bin` subfolder.
4. Sign in.
5. Adjust mods on the **Mods** page if needed, then click **Launch game**.

Credentials are stored in `state.json` — treat it like your password and never share it.

### From Source

```bash
pip install -r requirements.txt
python main.py
```

## Bundled Mods

| Mod | Author | Default | Description |
|---|---|---|---|
| **SpeedMod & Auto-T2S** (`speedmod`) | 9S | Enabled | Global speed-up, animation skip, local Traditional→Simplified conversion, and log export |
| **SkinRender** (`skinrender`) | 夜瞳 / 如果那时 | Disabled | Skin rendering and variant card art without touching asset archives or account data |
| **SkinUnlocker** (`skinunlocker`) | Astral | Disabled | Local skin unlock (Beta); disable SkinRender while it is enabled |

You can also drop mod folders containing a `mod.json` or standalone `.js` files into `mods/`, then refresh the list on the Mods page.

## ModLoader and Boot Modes

- **ModLoader master switch**: when on, `bin\modloader.js` is composed before launch from the enabled mods in `mods/` in order; when off, the game starts without JS mods.
- **Boot mode**: Safecut Direct by default (applies the Safecut patch and skips `ucldr`); alternatively launch through the official `ucldr` bootstrapper.
- **Restore clean exe**: the first modification saves a `.orig` backup; **Settings** can restore the original executable and remove `modloader.js` at any time.

## Requirements

- Windows 10/11 x64 (or Linux + Wine / Proton)
- The game client installed
- Python 3.12 to run from source

## Building and Release

- Run `build_flet.bat` locally to produce `dist\Astral\Astral.exe` (requires `vendor\flet-windows.zip`; version and checksum are in the script).
- On every push / PR / manual run, GitHub Actions builds the zip and uploads it as an artifact.
- Pushing a `v*` tag additionally creates a Draft Release with the zip attached.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Credits and License

- Derived from **yporoc**'s open-source project (originally released under GPL-3.0; the upstream repository is now private).
- Licensed under **GNU General Public License v3.0** — see [LICENSE](LICENSE).
- Assets under `assets/` and individual mods under `mods/` remain subject to their respective authors and licenses, and are not part of the launcher itself.
