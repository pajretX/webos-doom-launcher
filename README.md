# webOS Doom Launcher

All-in-one **DOOM** launcher for rooted **LG webOS Smart TVs**, bundling two native engines in a single package:

- **LZDoom (GLES)** — modern engine with dynamic lighting, bloom, widescreen, `.pk3`/`.pk7`/`.ipk3` mods, Total Conversions, SoundFonts (`.sf2`), and GPU shader caching (`shadercache.zdsc`).
- **Crispy Doom** — authentic retro engine with 60 FPS uncapped support, OPL3 FM / OGG music packs, and Perkristian HQ SFX.

## Key Features

- **Full Gamepad & Remote UI** — built for 10-foot TV viewing with Xbox / PlayStation / generic controller support and high-contrast English & Polish UI (defaults to English).
- **Dynamic USB & SMB Storage** — automatically detects and scans `DOOM_LG/` on USB drives or network shares (SMB/NAS) with a built-in LAN scanner, auto-mount support, and automatic file organization.
- **Smart Memory Guard** — checks free TV RAM before launch, estimates memory requirements based on the selected engine, megawad, and mods, and offers one-click cleanup of background apps/caches (with an optional automatic mode) to prevent OOM crashes on heavy packs like *Eviternity II* or *Brutal Doom*.
- **Smart Compatibility Guards** — filters IWADs, megawads, mods, and audio packs per engine and file format, prevents conflicting Total Conversion / gameplay mod combinations, and safely falls back when switching engines.
- **Built-in Downloader & Save Manager** — download community megawads, mods, and audio packs with a live progress bar, or point the launcher to your own custom `catalog.json` URL. Manage saves for both engines directly from the TV.
- **Out-of-the-Box Freeware** — bundles **DOOM Shareware (`DOOM1.WAD`)** and **Freedoom: Phase 2 (`freedoom2.wad`)** inside the release `.ipk` so you can play immediately after installation.

## Requirements & Notes

- **Requires a rooted LG webOS TV with Homebrew Channel** (uses `luna://org.webosbrew.hbchannel.service/exec` for storage management and launching native engine binaries).
- **No commercial game files included:** you must supply your own legally owned IWADs (`DOOM.WAD`, `DOOM2.WAD`, `PLUTONIA.WAD`, `TNT.WAD`, etc.) by placing them in `DOOM_LG/iwads/` on your USB drive or SMB share.
- Gamepad support tested on **Xbox Wireless Controller (Series X)** with dynamic GUID detection and twin-stick freelook.

## Installation

### From Release (CLI on rooted TV via SSH)

Download `com.doom.launcher_1.0.0_arm.ipk` from [Releases](https://github.com/pajretX/webos-doom-launcher/releases/latest), copy it to `/tmp/` on your TV, and run:

```bash
luna-send -i -f luna://com.webos.appInstallService/dev/install '{"id":"com.doom.launcher","ipkUrl":"/tmp/com.doom.launcher_1.0.0_arm.ipk","subscribe":true}'
```

Or from a PC using the webOS CLI:

```bash
ares-install com.doom.launcher_1.0.0_arm.ipk
```

## Directory Layout (`DOOM_LG/`)

```text
DOOM_LG/
├── iwads/        # Place your commercial IWADs here (DOOM.WAD, DOOM2.WAD, etc.)
├── megawads/     # Campaigns & megawads (.wad)
├── mods/         # Gameplay/visual mods & Total Conversions (.pk3, .pk7, .ipk3, .wad)
├── sound-packs/  # SFX & music packs (.wad, .pk3, TiMidity)
├── soundfonts/   # General MIDI SoundFonts (.sf2, LZDoom only)
├── music-packs/  # OGG music packs (e.g. Roland SC-55)
├── config/       # Per-engine configuration files & logs
└── saves/        # Per-engine savegames
```

## Credits & Licenses

- **webOS Doom Launcher** code in this repository is licensed under the **MIT License** (see [`LICENSE`](LICENSE)).
- Bundled third-party components in release `.ipk` packages retain their respective licenses:
  - **LZDoom** — GNU GPLv3
  - **Crispy Doom** — GNU GPLv2
  - **Freedoom: Phase 2 (`freedoom2.wad`)** — BSD License
  - **DOOM Shareware (`DOOM1.WAD`)** — id Software shareware release terms
