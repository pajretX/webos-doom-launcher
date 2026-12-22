#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
storage_guard.py - Storage & SMB Share Manager for webOS Doom Launcher
Universal USB & SMB management with zero private hardcoded values.
"""
import sys
import os
import json
import subprocess
import time
import shutil
import struct
import zipfile
import re
import socket

APP_DIR = "/media/developer/apps/usr/palm/applications/com.doom.launcher"
if not os.path.isdir(APP_DIR):
    _local_dir = os.path.dirname(os.path.abspath(__file__))
    if os.path.isdir(os.path.join(_local_dir, "wads")):
        APP_DIR = _local_dir
SMB_MNT = "/media/developer/doom_smb"
ACTIVE_SYMLINK = "/media/developer/doom_active"
CONF_FILE = os.path.join(APP_DIR, "smb.conf")
JAILS = ["com.crispy.doom", "com.lzdoom", "com.doom.launcher"]
INIT_D_DIR = "/var/lib/webosbrew/init.d"
AUTO_SCRIPT = os.path.join(INIT_D_DIR, "95-doom-smb")
DEFAULT_CATALOG_URL = "https://projects.krawczyk.ninja/doom/catalog.json"
CATALOG_URL = DEFAULT_CATALOG_URL
CATALOG_CACHE = os.path.join(APP_DIR, "catalog_cache.json")
CATALOG_CONF = os.path.join(APP_DIR, "catalog.conf")
CATALOG_FILE = os.path.join(APP_DIR, "catalog.json")

def load_catalog_data():
    for p in [CATALOG_CACHE, CATALOG_FILE]:
        if os.path.isfile(p) and os.path.getsize(p) > 50:
            try:
                with open(p, "rb") as f:
                    c = f.read()
                    data = json.loads(c.decode("utf-8"))
                    if isinstance(data, dict) and data.get("packages"):
                        return data
            except Exception:
                pass
    return None

def build_catalog_lookup():
    cdata = load_catalog_data()
    lookup = {}
    if not cdata:
        return lookup
    for p in cdata.get("packages", []):
        fname = (p.get("filename") or "").replace("\\", "/").lower()
        base = os.path.basename(fname).lower()
        no_ext = os.path.splitext(base)[0].lower()
        lookup[fname] = p
        lookup[base] = p
        lookup[no_ext] = p
        pkg_id = (p.get("id") or "").lower()
        if pkg_id:
            lookup[pkg_id] = p
        rel = (p.get("rel_url") or "").replace("\\", "/").lower()
        if rel:
            lookup[rel] = p
            lookup[os.path.basename(rel).lower()] = p
            lookup[os.path.splitext(os.path.basename(rel).lower())[0]] = p
    return lookup

def is_automount_enabled():
    return os.path.isfile(AUTO_SCRIPT) and os.access(AUTO_SCRIPT, os.X_OK)

def set_automount(enable, host=None, share=None, user=None, password=None, subdir="doom"):
    host = (host or "").strip()
    share = (share or "").strip().lstrip("/\\")
    user = (user or "").strip()
    password = (password or "").strip()
    subdir = (subdir or "").strip().strip("/\\")

    # If missing parameters, read from CONF_FILE
    if (not host or not share) and os.path.isfile(CONF_FILE):
        try:
            with open(CONF_FILE, "r") as f:
                saved = json.load(f)
                host = host or saved.get("host", "")
                share = share or saved.get("share", "")
                user = user or saved.get("user", "")
                password = password or saved.get("password", "")
                subdir = subdir or saved.get("subdir", "doom")
        except Exception:
            pass

    if enable:
        if not host or not share:
            return {"returnValue": False, "error": "Brak adresu IP lub nazwy udzialu do utworzenia autostartu."}

        script_content = """#!/bin/sh
# webOS Doom SMB Autostart Mount Script
# Generated automatically by webOS Doom Launcher
SERVER_IP="%s"
SHARE_NAME="%s"
MOUNT_POINT="%s"
ACTIVE_LINK="%s"
SUBDIR="%s"
SMB_USER="%s"
SMB_PASS="%s"
APPS="com.doom.launcher com.crispy.doom com.lzdoom"

(
    mkdir -p "$MOUNT_POINT"
    # Wait up to 60s for network stack to become ready
    for attempt in $(seq 1 30); do
        if ping -c 1 -W 2 "$SERVER_IP" >/dev/null 2>&1; then
            break
        fi
        sleep 2
    done

    # Mount CIFS share
    OPTS="iocharset=utf8,noperm,uid=5433,gid=5000,file_mode=0777,dir_mode=0777"
    if [ -n "$SMB_USER" ]; then
        OPTS="$OPTS,username=$SMB_USER"
    else
        OPTS="$OPTS,guest"
    fi
    if [ -n "$SMB_PASS" ]; then
        OPTS="$OPTS,password=$SMB_PASS"
    fi

    if ! grep -qs " $MOUNT_POINT " /proc/mounts; then
        mount -t cifs -o "$OPTS" "//$SERVER_IP/$SHARE_NAME" "$MOUNT_POINT" >/dev/null 2>&1
    fi

    if grep -qs " $MOUNT_POINT " /proc/mounts; then
        # Setup active directory link
        TARGET="$MOUNT_POINT"
        if [ -n "$SUBDIR" ] && [ -d "$MOUNT_POINT/$SUBDIR" ]; then
            TARGET="$MOUNT_POINT/$SUBDIR"
        fi
        ln -sfn "$TARGET" "$ACTIVE_LINK"

        # Jail bind-mounts for native apps
        for app in $APPS; do
            jail_smb="/var/palm/jail/$app$MOUNT_POINT"
            if [ -d "/var/palm/jail/$app" ]; then
                mkdir -p "$jail_smb"
                if ! grep -qs " $jail_smb " /proc/mounts; then
                    mount --bind "$MOUNT_POINT" "$jail_smb" >/dev/null 2>&1
                fi
            fi
            jail_act="/var/palm/jail/$app$ACTIVE_LINK"
            if [ -d "/var/palm/jail/$app" ]; then
                ln -sfn "$TARGET" "$jail_act"
            fi
        done
    fi
) >/dev/null 2>&1 &

exit 0
""" % (host, share, SMB_MNT, ACTIVE_SYMLINK, subdir, user, password)

        try:
            if not os.path.isdir(INIT_D_DIR):
                os.makedirs(INIT_D_DIR)
            with open(AUTO_SCRIPT, "w") as f:
                f.write(script_content)
            os.chmod(AUTO_SCRIPT, 0o755)

            # Update smb.conf flag
            if os.path.isfile(CONF_FILE):
                try:
                    with open(CONF_FILE, "r") as f:
                        cfg = json.load(f)
                    cfg["automount"] = True
                    with open(CONF_FILE, "w") as f:
                        json.dump(cfg, f, indent=2)
                except Exception:
                    pass

            return {"returnValue": True, "automount": True, "path": AUTO_SCRIPT}
        except Exception as e:
            return {"returnValue": False, "error": "Nie udalo sie zapisac %s: %s" % (AUTO_SCRIPT, str(e))}
    else:
        try:
            if os.path.isfile(AUTO_SCRIPT):
                os.remove(AUTO_SCRIPT)

            # Update smb.conf flag
            if os.path.isfile(CONF_FILE):
                try:
                    with open(CONF_FILE, "r") as f:
                        cfg = json.load(f)
                    cfg["automount"] = False
                    with open(CONF_FILE, "w") as f:
                        json.dump(cfg, f, indent=2)
                except Exception:
                    pass

            return {"returnValue": True, "automount": False}
        except Exception as e:
            return {"returnValue": False, "error": "Nie udalo sie usunac %s: %s" % (AUTO_SCRIPT, str(e))}

README_ROOT_PL = """================================================================================
                    DOOM DLA LG webOS SMART TV - PRZEWODNIK
================================================================================

Witaj! Ten katalog (DOOM_LG) to Twoja glowna przestrzen na pliki gier Doom.
Mozesz go trzymac na pendrive USB lub na domowym dysku sieciowym (SMB / NAS).

1. GDZIE WRZUCAC GLOWNE GRY (PLIKI IWAD):
   Umiesc pliki gier bezposrednio w tym folderze (obok tego pliku):
   - DOOM.WAD        -> The Ultimate Doom (4 epizody)
   - DOOM1.WAD       -> Doom Shareware (Epizod 1: Knee-Deep in the Dead)
   - DOOM2.WAD       -> Doom II: Hell on Earth (32 poziomy)
   - PLUTONIA.WAD    -> Final Doom: The Plutonia Experiment
   - TNT.WAD         -> Final Doom: TNT: Evilution
   - freedoom1.wad   -> Darmowy Freedoom Phase 1
   - freedoom2.wad   -> Darmowy Freedoom Phase 2

2. GDZIE WRZUCAC MEGAWADY I DODATKI (PLIKI PWAD):
   Pliki dodatkowych poziomow i megawadow rowniez umieszczaj w tym katalogu:
   - SIGIL.WAD, SIGIL_II.WAD (dodatki Johna Romero)
   - NERVE.WAD (No Rest for the Living)
   - MASTERLEVELS.WAD (Master Levels for Doom II)
   - Eviternity.wad, Sunlust.wad, Scythe2.wad, AncientAliens.wad itd.

3. PODKATALOGI W TYM FOLDERZE:
   - mods/   -> Modyfikacje graficzne i rozgrywki (Brutal Doom, Voxel Doom, DHTP)
   - config/ -> Pliki konfiguracyjne silnikow (ustawienia, sterowanie padem)
   - saves/  -> Zapisy Twojego stanu gry (savegames)

4. WSKAZOWKI:
   - Nazwy plikow moga byc pisane wielkimi lub malymi literami (np. DOOM2.WAD lub doom2.wad).
   - Launcher na telewizorze automatycznie wykrywa wszystkie pliki.
   - Zyczymy udanej rzezi demonow na Twoim telewizorze LG webOS!
================================================================================
"""

README_ROOT_EN = """================================================================================
                     DOOM FOR LG webOS SMART TV - USER GUIDE
================================================================================

Welcome! This directory (DOOM_LG) is your main storage space for Doom games.
You can keep it on a USB flash drive or a home network share (SMB / NAS).

1. WHERE TO PLACE MAIN GAME FILES (IWADs):
   Place your official or free IWAD files directly in this folder:
   - DOOM.WAD        -> The Ultimate Doom (4 episodes)
   - DOOM1.WAD       -> Doom Shareware (Episode 1: Knee-Deep in the Dead)
   - DOOM2.WAD       -> Doom II: Hell on Earth (32 levels)
   - PLUTONIA.WAD    -> Final Doom: The Plutonia Experiment
   - TNT.WAD         -> Final Doom: TNT: Evilution
   - freedoom1.wad   -> Free Freedoom Phase 1
   - freedoom2.wad   -> Free Freedoom Phase 2

2. WHERE TO PLACE CUSTOM MAPS & MEGAWADS (PWADs):
   Place custom episode and campaign files directly in this folder:
   - SIGIL.WAD, SIGIL_II.WAD (John Romero episodes)
   - NERVE.WAD (No Rest for the Living)
   - MASTERLEVELS.WAD (Master Levels for Doom II)
   - Eviternity.wad, Sunlust.wad, Scythe2.wad, AncientAliens.wad, etc.

3. SUBFOLDERS:
   - mods/   -> Gameplay and graphic mods (PK3, WAD like Brutal Doom, Voxel Doom)
   - config/ -> Engine configuration files (control bindings, video settings)
   - saves/  -> Your in-game save files

4. TIPS:
   - File names are case-insensitive (e.g. DOOM2.WAD or doom2.wad).
   - The TV launcher will automatically scan and detect all files.
   - Have fun slaying demons on your LG webOS TV!
================================================================================
"""

README_MODS_PL = """================================================================================
                     KATALOG MODYFIKACJI (DOOM_LG/mods)
================================================================================

Tutaj umieszczaj mody graficzne, dzwiekowe oraz pakiety rozgrywki (PK3 i WAD).

1. OBSLUGIWANE MODY W SILNIKU LZDOOM:
   Silnik LZDoom (GLES 2.0) na telewizorze obsluguje zaawansowane mody w formacie .pk3:
   - brutalv21.pk3             -> Brutal Doom v21 (ulepszona walka, nowe animacje)
   - chex_brutalv21.pk3        -> Chex Quest Brutal Edition
   - dhtp.pk3                  -> Doom High Resolution Texture Pack (tekstury HD)
   - doom_voxel.pk3            -> Voxel Doom (trojwymiarowe woksele wrogow i broni)
   - smoothdoom.pk3            -> Smooth Doom (plynniejsze animacje broni i demonow)
   - pk_doom_sfx_20120224.wad  -> Dzwieki wysokiej jakosci Perkristian HQ SFX

2. PAKIETY TOTAL CONVERSION:
   - pirate.pk3                -> Pirate Doom
   - Castlevania.pk3           -> Castlevania: Simon's Destiny
   - ashes2063.pk3             -> Ashes 2063: Enriched Edition

3. MODY DLA CRISPY DOOM:
   - Silnik Crispy Doom obsluguje wylacznie mody w formacie .wad (nie obsluguje .pk3).
   - Perkristian HQ SFX (WAD) dziala swietnie w obu silnikach!

W launcherze TV w zakladce GRAJ mozesz jednym kliknieciem aktywowac wykryte mody.
================================================================================
"""

README_MODS_EN = """================================================================================
                       MODS DIRECTORY (DOOM_LG/mods)
================================================================================

Place your gameplay, visual and audio modification files (PK3 and WAD) here.

1. SUPPORTED MODS IN LZDOOM:
   The LZDoom engine (GLES 2.0) supports modern .pk3 modifications:
   - brutalv21.pk3             -> Brutal Doom v21 (enhanced combat, gore, animations)
   - chex_brutalv21.pk3        -> Chex Quest Brutal Edition
   - dhtp.pk3                  -> Doom High Resolution Texture Pack (HD textures)
   - doom_voxel.pk3            -> Voxel Doom (3D voxels for monsters, weapons, items)
   - smoothdoom.pk3            -> Smooth Doom (high-framerate sprite animations)
   - pk_doom_sfx_20120224.wad  -> Perkristian High Quality Sound Effects

2. TOTAL CONVERSIONS:
   - pirate.pk3                -> Pirate Doom
   - Castlevania.pk3           -> Castlevania: Simon's Destiny
   - ashes2063.pk3             -> Ashes 2063: Enriched Edition

3. CRISPY DOOM COMPATIBILITY:
   - Crispy Doom only supports classic .wad mods (does not support .pk3 archives).
   - Perkristian HQ SFX (WAD) works seamlessly with both Crispy Doom and LZDoom.

Toggle mods on or off directly on the TV launcher PLAY screen.
================================================================================
"""

README_CONFIG = """================================================================================
                     KONFIGURACJA / CONFIGURATION
================================================================================
PL: W tym folderze launcher oraz silniki zapisuja pliki ustawien:
    - config/crispy/ (default.cfg & crispy-doom.cfg - sterowanie, grafika Crispy Doom)
    - config/lzdoom/ (lzdoom.ini - wyswietlanie, shadery, audio, pad dla LZDoom)

EN: This folder stores engine configuration and state files:
    - config/crispy/ (default.cfg & crispy-doom.cfg - Crispy Doom controls, display)
    - config/lzdoom/ (lzdoom.ini - LZDoom graphics, audio, gamepad mappings)
================================================================================
"""

README_SAVES = """================================================================================
                     ZAPISY GRY / SAVEGAMES
================================================================================
PL: W tym folderze przechowywane sa Twoje stany zapisu gry:
    - saves/crispy/ (zapisy Crispy Doom)
    - saves/lzdoom/ (zapisy LZDoom)

    Dzieki temu, ze znajduja sie na USB lub udziale sieciowym SMB, Twoje postepy
    w grze sa bezpieczne i nigdy nie zostana utracone przy aktualizacji aplikacji.

EN: Your game save files are stored here:
    - saves/crispy/ (Crispy Doom saves)
    - saves/lzdoom/ (LZDoom saves)

    Because they reside on your USB or SMB share, your progress is always safe
    and will never be lost when reinstalling or updating the app.
================================================================================
"""

def migrate_saves_if_needed(target):
    """
    Preserve progress: if target/saves/ is empty, copy existing savegames
    from internal TV memory to the USB or SMB share.
    """
    if not target or not os.path.isdir(target):
        return

    target_crispy = os.path.join(target, "saves", "crispy")
    target_lzdoom = os.path.join(target, "saves", "lzdoom")
    if not os.path.isdir(target_crispy):
        try: os.makedirs(target_crispy)
        except Exception: pass
    if not os.path.isdir(target_lzdoom):
        try: os.makedirs(target_lzdoom)
        except Exception: pass

    # Check if target saves already contain user savegames
    has_crispy = any(f.lower().endswith(('.dsg', '.sav')) for f in os.listdir(target_crispy)) if os.path.isdir(target_crispy) else False
    has_lzdoom = any(f.lower().endswith('.zds') for f in os.listdir(target_lzdoom)) if os.path.isdir(target_lzdoom) else False

    sources = [
        os.path.join(APP_DIR, "wads", "saves"),
        os.path.join(APP_DIR, "saves"),
        os.path.join(APP_DIR, "internal_config", "saves")
    ]

    # Migrate Crispy saves (.dsg, .sav)
    if not has_crispy:
        for s in sources:
            src_c = os.path.join(s, "crispy") if os.path.isdir(os.path.join(s, "crispy")) else s
            if os.path.isdir(src_c):
                for f in os.listdir(src_c):
                    if f.lower().endswith(('.dsg', '.sav')):
                        sf = os.path.join(src_c, f)
                        df = os.path.join(target_crispy, f)
                        if os.path.isfile(sf) and not os.path.isfile(df):
                            try: shutil.copy2(sf, df)
                            except Exception: pass

    # Migrate LZDoom saves (.zds)
    if not has_lzdoom:
        for s in sources:
            src_l = os.path.join(s, "lzdoom") if os.path.isdir(os.path.join(s, "lzdoom")) else s
            if os.path.isdir(src_l):
                for f in os.listdir(src_l):
                    if f.lower().endswith('.zds'):
                        sf = os.path.join(src_l, f)
                        df = os.path.join(target_lzdoom, f)
                        if os.path.isfile(sf) and not os.path.isfile(df):
                            try: shutil.copy2(sf, df)
                            except Exception: pass


README_IWADS_PL = """================================================================================
                    FOLDER GIER BAZOWYCH (DOOM_LG/iwads)
================================================================================
Tutaj umieszczaj glowne pliki gier (IWAD) z legalnych zrodel (Steam, GOG, CD):

Obslugiwane pliki IWAD:
  - DOOM.WAD      - The Ultimate DOOM (4 epizody)
  - DOOM2.WAD     - DOOM II: Hell on Earth
  - PLUTONIA.WAD  - Final DOOM: The Plutonia Experiment
  - TNT.WAD       - Final DOOM: TNT Evilution
  - DOOM1.WAD     - DOOM Shareware (darmowy, wbudowany w launcher)
  - FREEDOOM1.WAD - FreeDoom Phase 1 (darmowy projekt open-source)
  - FREEDOOM2.WAD - FreeDoom Phase 2 (darmowy projekt open-source)
  - HERETIC.WAD   - Heretic: Shadow of the Serpent Riders
  - HEXEN.WAD     - Hexen: Beyond Heretic

Wielkosc liter w nazwach plikow nie ma znaczenia (doom2.wad, DOOM2.WAD dzialaja identycznie).
"""

README_IWADS_EN = """================================================================================
                    BASE GAME IWAD FOLDER (DOOM_LG/iwads)
================================================================================
Place your official base game IWAD files here (from Steam, GOG, or CD releases):

Supported IWAD files:
  - DOOM.WAD      - The Ultimate DOOM (4 episodes)
  - DOOM2.WAD     - DOOM II: Hell on Earth
  - PLUTONIA.WAD  - Final DOOM: The Plutonia Experiment
  - TNT.WAD       - Final DOOM: TNT Evilution
  - DOOM1.WAD     - DOOM Shareware (free, included out-of-the-box)
  - FREEDOOM1.WAD - FreeDoom Phase 1 (open-source)
  - FREEDOOM2.WAD - FreeDoom Phase 2 (open-source)
  - HERETIC.WAD   - Heretic: Shadow of the Serpent Riders
  - HEXEN.WAD     - Hexen: Beyond Heretic

Case-insensitive filenames are supported (doom2.wad, DOOM2.WAD work identically).
"""

README_MEGAWADS_PL = """================================================================================
                    KATALOG MEGAWADOW (DOOM_LG/megawads)
================================================================================
Tutaj umieszczaj dodatkowe kampanie, epizody i megawady (WAD).
Przyklady:
  - sigil.wad / sigil_v1_21.wad / sigil2.wad
  - eviternity.wad
  - ancient_aliens.wad
  - sunlust.wad
  - scythe.wad / scythe2.wad

Megawady mozesz takze pobierac bezposrednio z poziomu zakladki Pobieralnia w launcherze.
"""

README_MEGAWADS_EN = """================================================================================
                    MEGAWADS FOLDER (DOOM_LG/megawads)
================================================================================
Place additional campaigns, community episodes, and megawad files (WAD) here.
Examples:
  - sigil.wad / sigil2.wad
  - eviternity.wad
  - ancient_aliens.wad
  - sunlust.wad
  - scythe.wad

You can also download megawads directly inside the launcher Download section.
"""

README_SOUNDFONTS_PL = """================================================================================
                    BANKI BRZMIEN I MUZYKA (DOOM_LG/soundfonts)
================================================================================
Tutaj umieszczaj banki brzmien SoundFont (SF2) oraz cyfrowe paczki muzyczne.
Przyklady:
  - SC-55.sf2          - oryginalne brzmienie syntezatora Roland SC-55
  - GeneralUser-GS.sf2 - zbalansowany, uniwersalny bank GS
  - FluidR3_GM.sf2     - wysokiej jakosci bank General MIDI
  - PSXDOOM.sf2        - bank brzmien z PlayStation Doom
  - idkfa.wad          - nagrany ciezki metalowy soundtrack Andrew Hulshulta
  - psx_music.pk3      - oryginalna mroczna muzyka konsolowa Aubrey Hodgesa
"""

README_SOUNDFONTS_EN = """================================================================================
                    SOUNDFONTS AND MUSIC (DOOM_LG/soundfonts)
================================================================================
Place SoundFont files (SF2) and high-quality digital music packs (ZIP, PK3, WAD) here.
Examples:
  - SC-55.sf2          - authentic Roland Sound Canvas SC-55 bank
  - GeneralUser-GS.sf2 - balanced, clean General MIDI bank
  - FluidR3_GM.sf2     - studio-quality General MIDI bank
  - PSXDOOM.sf2        - PlayStation Doom instrument bank
  - idkfa.wad          - metal soundtrack by Andrew Hulshult
  - psx_music.pk3      - ambient soundtrack by Aubrey Hodges
"""

def scaffold_doom_structure(target):
    if not target:
        return
    try:
        dirs = [
            "", "iwads", "megawads", "mods", "soundfonts", "sound-packs",
            "config", "config/crispy", "config/lzdoom", "saves", "saves/crispy", "saves/lzdoom"
        ]
        for d in dirs:
            p = os.path.join(target, d)
            if not os.path.isdir(p):
                os.makedirs(p)

        # Auto-seed initial configs from factory_defaults if missing on target
        factory_dir = os.path.join(APP_DIR, "factory_defaults")
        if os.path.isdir(factory_dir):
            for eng in ["crispy", "lzdoom"]:
                s_dir = os.path.join(factory_dir, eng)
                t_dir = os.path.join(target, "config", eng)
                if os.path.isdir(s_dir):
                    for fn in os.listdir(s_dir):
                        src_f = os.path.join(s_dir, fn)
                        dst_f = os.path.join(t_dir, fn)
                        if os.path.isfile(src_f) and not os.path.isfile(dst_f):
                            try:
                                shutil.copy2(src_f, dst_f)
                            except Exception:
                                pass

        # Preserve progress: migrate existing saves from internal memory if target saves/ is empty
        migrate_saves_if_needed(target)

        files = [
            (os.path.join(target, "JAK_DODAWAC_GRY_PL.txt"), README_ROOT_PL),
            (os.path.join(target, "HOW_TO_ADD_GAMES_EN.txt"), README_ROOT_EN),
            (os.path.join(target, "iwads", "IWADS_INSTRUKCJA_PL.txt"), README_IWADS_PL),
            (os.path.join(target, "iwads", "IWADS_README_EN.txt"), README_IWADS_EN),
            (os.path.join(target, "megawads", "MEGAWADS_INSTRUKCJA_PL.txt"), README_MEGAWADS_PL),
            (os.path.join(target, "megawads", "MEGAWADS_README_EN.txt"), README_MEGAWADS_EN),
            (os.path.join(target, "mods", "MODY_INSTRUKCJA_PL.txt"), README_MODS_PL),
            (os.path.join(target, "mods", "MODS_README_EN.txt"), README_MODS_EN),
            (os.path.join(target, "soundfonts", "SOUNDFONTS_INSTRUKCJA_PL.txt"), README_SOUNDFONTS_PL),
            (os.path.join(target, "soundfonts", "SOUNDFONTS_README_EN.txt"), README_SOUNDFONTS_EN),
            (os.path.join(target, "config", "KONFIGURACJA_PL_EN.txt"), README_CONFIG),
            (os.path.join(target, "saves", "ZAPISY_GRY_PL_EN.txt"), README_SAVES),
        ]
        for fpath, content in files:
            if not os.path.isfile(fpath):
                with open(fpath, "w") as f:
                    f.write(content)
    except Exception:
        pass

def read_mounts():
    mounts = []
    try:
        with open("/proc/mounts", "r") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) >= 3:
                    mounts.append({
                        "device": parts[0],
                        "mountpoint": parts[1],
                        "fstype": parts[2]
                    })
    except Exception:
        pass
    return mounts

def is_mounted(path):
    path = os.path.realpath(path) if os.path.exists(path) else path
    for m in read_mounts():
        if m["mountpoint"] == path:
            return True
    return False

def ping_host(host):
    if not host:
        return False
    devnull = open(os.devnull, "wb")
    try:
        rc = subprocess.call(["ping", "-c", "1", "-W", "2", host], stdout=devnull, stderr=devnull)
        return (rc == 0)
    except Exception:
        return False
    finally:
        devnull.close()

def scan_installed(directory):
    items = []
    if not directory or not os.path.isdir(directory):
        return items
    try:
        for root, dirs, files in os.walk(directory):
            rel = os.path.relpath(root, directory)
            if rel == ".":
                for f in files:
                    items.append(f)
            else:
                rel_norm = rel.replace("\\", "/")
                for f in files:
                    items.append(rel_norm + "/" + f)
                for d in dirs:
                    items.append(rel_norm + "/" + d)
    except Exception:
        pass
    return items

def scan_wads(directory):
    wads = []
    if not os.path.isdir(directory):
        return wads
    try:
        for root, dirs, files in os.walk(directory):
            rel = os.path.relpath(root, directory)
            if rel != "." and rel != "mods" and rel != "megawads" and rel != "iwads":
                continue
            for f in files:
                ext = os.path.splitext(f)[1].lower()
                if ext in [".wad", ".pk3", ".pk7", ".ipk3"]:
                    wads.append(f)
    except Exception:
        pass
    return sorted(wads)

def inspect_doom_file(filepath):
    ext = os.path.splitext(filepath)[1].lower()
    fn_lower = os.path.basename(filepath).lower()
    res = {
        'type': 'unknown',
        'category': 'unknown',
        'iwad': 'any',
        'engine': 'all',
        'is_tc': False,
        'conflicts': []
    }
    
    # Pre-assign conflicts based on known names
    if 'brutal' in fn_lower:
        res['conflicts'] = ['voxel', 'smooth']
    elif 'voxel' in fn_lower:
        res['conflicts'] = ['brutal']
    elif 'smooth' in fn_lower:
        res['conflicts'] = ['brutal']

    if ext == '.wad':
        try:
            with open(filepath, 'rb') as f:
                hdr = f.read(12)
                if len(hdr) < 12:
                    return res
                ident, numlumps, infotableofs = struct.unpack('<4sII', hdr)
                ident_str = ident.decode('latin1', errors='ignore')
                res['type'] = ident_str
                if ident_str == 'IWAD':
                    res['category'] = 'iwads'
                    return res
                
                f.seek(infotableofs)
                lump_data = f.read(min(numlumps * 16, 25000 * 16))
                actual_read = len(lump_data) // 16
                lumps = set()
                for i in range(actual_read):
                    pos = i * 16
                    name_b = lump_data[pos+8:pos+16]
                    name = name_b.split(b'\0')[0].decode('latin1', errors='ignore').strip().upper()
                    lumps.add(name)
                
                has_d1_maps = any(re.match(r'^E[1-9]M[0-9]$', l) for l in lumps)
                has_d2_maps = any(re.match(r'^MAP[0-9]{2}$', l) for l in lumps)
                has_sfx = any(l.startswith('DS') or l in ['SNDINFO', 'SNDSEQ'] for l in lumps)
                has_music = any(l.startswith('D_') for l in lumps)
                
                if has_d1_maps or has_d2_maps:
                    res['category'] = 'megawads'
                    if has_d1_maps and not has_d2_maps:
                        res['iwad'] = 'DOOM.WAD'
                    else:
                        res['iwad'] = 'DOOM2.WAD'
                elif has_code:
                    res['category'] = 'mods'
                elif has_sfx or has_music:
                    res['category'] = 'soundpacks'
                    res['is_sfx'] = bool(has_sfx and not has_music)
                else:
                    res['category'] = 'mods'
        except Exception:
            pass
            
    elif ext in ['.pk3', '.ipk3', '.zip']:
        res['type'] = 'PK3'
        res['engine'] = 'lzdoom'
        try:
            with zipfile.ZipFile(filepath, 'r') as z:
                names = [n.lower() for n in z.namelist()]
                has_maps = any(n.startswith('maps/') or (n.endswith('.wad') and not n.startswith('actors/')) for n in names)
                has_code = any('zscript' in n or 'decorate' in n or 'actors/' in n for n in names)
                has_voxels = any('voxels/' in n or 'voxeldef' in n for n in names)
                has_sfx = any(n.startswith('sounds/') or n.startswith('sound/') or 'sndinfo' in n for n in names)
                has_music = any(n.startswith('music/') or 'music' in n for n in names)
                
                # Total conversion detection (Ashes, Castlevania, etc.)
                if has_maps and has_code and ('brutal' not in fn_lower and 'smooth' not in fn_lower):
                    res['category'] = 'megawads'
                    res['is_tc'] = True
                    res['iwad'] = 'DOOM2.WAD'
                elif has_maps and ('brutal' not in fn_lower and 'smooth' not in fn_lower):
                    res['category'] = 'megawads'
                    res['iwad'] = 'DOOM2.WAD'
                elif not has_maps and not has_code and (has_sfx or has_music):
                    res['category'] = 'soundpacks'
                    res['is_sfx'] = bool(has_sfx and not has_music)
                else:
                    res['category'] = 'mods'
                    if has_voxels and 'brutal' not in res['conflicts']:
                        res['conflicts'].append('brutal')
        except Exception:
            pass
            
    elif ext == '.sf2':
        res['type'] = 'SF2'
        res['category'] = 'soundpacks'
        res['engine'] = 'all'
            
    return res

def scan_categories(directory):
    res = {
        "iwads": [],
        "megawads": [],
        "mods": [],
        "soundpacks": []
    }
    if not directory or not os.path.isdir(directory):
        return res

    catalog_lookup = build_catalog_lookup()

    STANDARD_IWADS = {
        "doom.wad": {
            "title": "DOOM",
            "full_title": "The Ultimate Doom (1993)",
            "subtitle": "4 epizody • Knee-Deep in the Dead, Shores of Hell, Inferno, Thy Flesh Consumed",
            "subtitle_en": "4 episodes • Knee-Deep in the Dead, Shores of Hell, Inferno, Thy Flesh Consumed",
            "badge": "1993",
            "maps": 36,
            "year": 1993
        },
        "doom2.wad": {
            "title": "DOOM II",
            "full_title": "DOOM II: Hell on Earth (1994)",
            "subtitle": "30 map • Super Shotgun i inwazja piekieł na Ziemię",
            "subtitle_en": "30 maps • Super Shotgun & Hell's invasion of Earth",
            "badge": "1994",
            "maps": 30,
            "year": 1994
        },
        "plutonia.wad": {
            "title": "Plutonia",
            "full_title": "Final Doom: The Plutonia Experiment (1996)",
            "subtitle": "32 mapy • Legendarny poziom trudności braci Casali",
            "subtitle_en": "32 maps • Legendary challenge by the Casali brothers",
            "badge": "1996",
            "maps": 32,
            "year": 1996
        },
        "tnt.wad": {
            "title": "TNT",
            "full_title": "Final Doom: TNT Evilution (1996)",
            "subtitle": "32 mapy • TeamTNT i autorska ścieżka dźwiękowa",
            "subtitle_en": "32 maps • TeamTNT campaign & original soundtrack",
            "badge": "1996",
            "maps": 32,
            "year": 1996
        },
        "nerve.wad": {
            "title": "No Rest for the Living",
            "full_title": "No Rest for the Living (2010)",
            "subtitle": "9 map • Oficjalny dodatek Nerve Software (BFG Edition)",
            "subtitle_en": "9 maps • Official Nerve Software expansion (BFG Edition)",
            "badge": "BFG",
            "maps": 9,
            "year": 2010
        },
        "masterlevels.wad": {
            "title": "Master Levels for DOOM II",
            "full_title": "Master Levels for DOOM II (1995)",
            "subtitle": "20 map • Najlepsze poziomy społeczności na zlecenie id Software",
            "subtitle_en": "20 maps • Curated community maps commissioned by id Software",
            "badge": "1995",
            "maps": 20,
            "year": 1995
        },
        "heretic.wad": {
            "title": "Heretic",
            "full_title": "Heretic: Shadow of the Serpent Riders (1994)",
            "subtitle": "5 epizodów • Mroczne fantasy Raven Software",
            "subtitle_en": "5 episodes • Dark fantasy action by Raven Software",
            "badge": "RAVEN",
            "maps": 45,
            "year": 1994
        },
        "hexen.wad": {
            "title": "Hexen",
            "full_title": "Hexen: Beyond Heretic (1995)",
            "subtitle": "3 klasy postaci • System hubów i łamigłówki Raven",
            "subtitle_en": "3 character classes • Hub-based exploration & puzzles",
            "badge": "RAVEN",
            "maps": 31,
            "year": 1995
        },
        "strife0.wad": {
            "title": "Strife",
            "full_title": "Strife: Quest for the Sigil (1996)",
            "subtitle": "FPS/RPG Rogue Entertainment • Dialogi i misje",
            "subtitle_en": "FPS/RPG by Rogue Entertainment • Dialogue & quests",
            "badge": "RPG",
            "maps": 34,
            "year": 1996
        },
        "chex.wad": {
            "title": "Chex Quest",
            "full_title": "Chex Quest (1996)",
            "subtitle": "5 poziomów • Kultowa rodzinna konwersja Digital Cafe",
            "subtitle_en": "5 levels • Cult family-friendly conversion by Digital Cafe",
            "badge": "FREEWARE",
            "maps": 5,
            "year": 1996,
            "is_freeware": True
        },
        "doom1.wad": {
            "title": "DOOM Shareware",
            "full_title": "DOOM: Knee-Deep in the Dead (Shareware 1993)",
            "subtitle": "Epizod 1 • 9 kultowych poziomów Johna Romero",
            "subtitle_en": "Episode 1 • 9 iconic levels by John Romero",
            "badge": "FREEWARE",
            "maps": 9,
            "year": 1993,
            "is_freeware": True
        },
        "freedoom1.wad": {
            "title": "FreeDoom 1",
            "full_title": "Freedoom: Phase 1 (Open Source)",
            "subtitle": "36 darmowych poziomów • Zgodne z Ultimate Doom",
            "subtitle_en": "36 free levels • Compatible with Ultimate Doom",
            "badge": "FREEWARE",
            "maps": 36,
            "year": 2024,
            "is_freeware": True
        },
        "freedoom2.wad": {
            "title": "FreeDoom 2",
            "full_title": "Freedoom: Phase 2 (Open Source)",
            "subtitle": "32 darmowe poziomy • Pełna gra społeczności (baza Doom II)",
            "subtitle_en": "32 free levels • Full community game (Doom II base)",
            "badge": "FREEWARE",
            "maps": 32,
            "year": 2024,
            "is_freeware": True
        },
        "hacx.wad": {
            "title": "Hacx",
            "full_title": "Hacx: Twitch 'n Kill (1997)",
            "subtitle": "Cyberpunkowa konwersja komercyjna Banjo Software",
            "subtitle_en": "Cyberpunk total conversion by Banjo Software",
            "badge": "FREEWARE",
            "maps": 21,
            "year": 1997,
            "is_freeware": True
        }
    }

    def fmt_size(sz):
        if sz >= 1024 * 1024 * 1024:
            return "%.1f GB" % (sz / (1024.0 * 1024.0 * 1024.0))
        if sz >= 1024 * 1024:
            return "%.1f MB" % (sz / (1024.0 * 1024.0))
        if sz >= 1024:
            return "%.0f KB" % (sz / 1024.0)
        return "%d B" % sz

    def clean_title(fname):
        name = os.path.splitext(os.path.basename(fname))[0]
        name = name.replace("_", " ").replace("-", " ")
        return name.title()

    seen_iwads = set()
    seen_mw = set()
    seen_mods = set()
    seen_snd = set()

    for root, dirs, files in os.walk(directory):
        rel_root = os.path.relpath(root, directory).replace("\\", "/")
        is_top = (rel_root == ".")

        # Check directories for sound packs
        if rel_root in ["sound-packs", "music-packs"]:
            for d in dirs:
                d_lower = d.lower()
                if "sc55" in d_lower or "timidity" in d_lower or "music" in d_lower or "sound" in d_lower:
                    rel_d = rel_root + "/" + d
                    if rel_d.lower() not in seen_snd:
                        seen_snd.add(rel_d.lower())
                        meta = catalog_lookup.get(rel_d.lower()) or catalog_lookup.get(d_lower) or {}
                        res["soundpacks"].append({
                            "filename": rel_d,
                            "rel_path": rel_d,
                            "title": meta.get("title") or clean_title(d),
                            "subtitle": meta.get("description_pl") or "Pakiet muzyki OGG",
                            "badge": meta.get("badge") or "OGG",
                            "kind": "music",
                            "engine": meta.get("engine", "all"),
                            "is_dir": True,
                            "size_fmt": "Folder"
                        })

        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext not in [".wad", ".pk3", ".pk7", ".ipk3", ".zip", ".sf2"]:
                continue

            full_p = os.path.join(root, f)
            rel_p = f if is_top else (rel_root + "/" + f)
            f_lower = f.lower()
            sz = os.path.getsize(full_p) if os.path.isfile(full_p) else 0
            sz_str = fmt_size(sz)

            meta = catalog_lookup.get(rel_p.lower()) or catalog_lookup.get(f_lower) or catalog_lookup.get(os.path.splitext(f_lower)[0]) or {}
            inspected = inspect_doom_file(full_p)

            # Determine target category: catalog > path > lump inspection
            target_cat = meta.get("category")
            if ext == ".sf2" or "soundfont" in rel_p.lower() or "pk_doom_sfx" in f_lower or "sfx" in f_lower or inspected.get("category") == "soundpacks":
                target_cat = "soundpack"
            elif not target_cat:
                if rel_root.startswith("iwads"):
                    target_cat = "iwad"
                elif rel_root.startswith("sound-packs") or rel_root.startswith("music-packs") or rel_root.startswith("soundfonts"):
                    target_cat = "soundpack"
                elif "music" in f_lower or "sound" in f_lower or "audio" in f_lower:
                    target_cat = "soundpack"
                elif rel_root.startswith("mods"):
                    # Check if it's actually a Total Conversion megawad like PirateDoom or Castlevania
                    if inspected.get("is_tc") or inspected.get("category") == "megawads":
                        target_cat = "megawad"
                    else:
                        target_cat = "mod"
                elif rel_root.startswith("megawads"):
                    target_cat = "megawad"
                else:
                    # File located in top-level root
                    if inspected.get("category") == "iwads" or f_lower in STANDARD_IWADS:
                        target_cat = "iwad"
                    elif inspected.get("category") == "megawads":
                        target_cat = "megawad"
                    else:
                        target_cat = "mod"

            # Compatibility parameters
            req_iwad = meta.get("iwad")
            if not req_iwad or req_iwad == "any":
                req_iwad = inspected.get("iwad", "any")
            if "sigil" in f_lower:
                req_iwad = "DOOM.WAD"

            req_engine = meta.get("engine")
            if not req_engine:
                req_engine = inspected.get("engine", "all")

            is_tc = meta.get("is_tc") or inspected.get("is_tc", False)
            conflicts = meta.get("conflicts") or inspected.get("conflicts", [])

            # 1. IWAD
            if target_cat == "iwad":
                # Check if it's a compatibility symlink to a freeware wad
                if f_lower == "doom.wad":
                    try:
                        if os.path.islink(full_p) and os.path.realpath(full_p).lower().endswith("doom1.wad"):
                            continue
                        if sz > 0 and abs(sz - 4196020) < 100:
                            continue
                    except Exception:
                        pass
                elif f_lower == "doom2.wad":
                    try:
                        if os.path.islink(full_p) and os.path.realpath(full_p).lower().endswith("freedoom2.wad"):
                            continue
                        if sz > 0 and abs(sz - 28787748) < 100:
                            continue
                    except Exception:
                        pass

                if f_lower not in seen_iwads:
                    seen_iwads.add(f_lower)
                    std = STANDARD_IWADS.get(f_lower)
                    is_freeware = std.get("is_freeware", False) if std else False
                    if std:
                        title = meta.get("title") or std["title"]
                        full_title = std["full_title"]
                        sub = meta.get("description_pl") or std["subtitle"]
                        sub_en = meta.get("description_en") or std.get("subtitle_en") or sub
                        badge = meta.get("badge") or std["badge"]
                        maps = std["maps"]
                        year = std["year"]
                    else:
                        title = meta.get("title") or clean_title(f)
                        full_title = title
                        sub = meta.get("description_pl") or "Gra bazowa"
                        sub_en = meta.get("description_en") or "Base game"
                        badge = "IWAD"
                        maps = 0
                        year = 0

                    res["iwads"].append({
                        "filename": f,
                        "rel_path": rel_p,
                        "title": title,
                        "full_title": full_title,
                        "subtitle": sub,
                        "subtitle_en": sub_en,
                        "badge": badge,
                        "maps": maps,
                        "year": year,
                        "size_fmt": sz_str,
                        "is_freeware": is_freeware,
                        "is_builtin": False,
                        "is_present": True
                    })
                continue

            # 2. Soundpacks
            if target_cat == "soundpack":
                if rel_p.lower() not in seen_snd:
                    seen_snd.add(rel_p.lower())
                    
                    # Detect kind: "soundfont", "sfx", "music"
                    kind = "music"
                    if ext == ".sf2" or "soundfont" in rel_p.lower():
                        kind = "soundfont"
                    elif "sfx" in f_lower or "pk_doom_sfx" in f_lower or inspected.get("is_sfx"):
                        kind = "sfx"
                    
                    if meta.get("title"):
                        title = meta["title"]
                        badge = meta.get("badge") or ("SF2" if ext == ".sf2" else "AUDIO")
                        subtitle = meta.get("description_pl") or ("Bank brzmień SoundFont (MIDI)" if kind == "soundfont" else ("Pakiet efektów dźwiękowych" if kind == "sfx" else "Ścieżka dźwiękowa"))
                    else:
                        title = f
                        badge = "WŁASNY"
                        subtitle = "Własny bank brzmień" if kind == "soundfont" else ("Własne efekty SFX" if kind == "sfx" else "Własny pakiet audio")

                    res["soundpacks"].append({
                        "filename": f,
                        "rel_path": rel_p,
                        "title": title,
                        "subtitle": subtitle,
                        "badge": badge,
                        "kind": kind,
                        "engine": req_engine,
                        "is_dir": False,
                        "size_fmt": sz_str
                    })
                continue

            # 3. Mods
            if target_cat == "mod":
                if rel_p.lower() not in seen_mods:
                    seen_mods.add(rel_p.lower())
                    if meta.get("title"):
                        title = meta["title"]
                        sub = meta.get("description_pl") or "Modyfikacja rozgrywki"
                        badge = meta.get("badge") or ext.lstrip(".").upper()
                    else:
                        title = f
                        sub = "Własny plik (" + rel_p + ")"
                        badge = "WŁASNY"
                    res["mods"].append({
                        "filename": f,
                        "rel_path": rel_p,
                        "title": title,
                        "subtitle": sub,
                        "badge": badge,
                        "engine": req_engine,
                        "iwad": req_iwad,
                        "conflicts": conflicts,
                        "size_fmt": sz_str
                    })
                continue

            # 4. Megawads / PWADs
            if rel_p.lower() not in seen_mw:
                seen_mw.add(rel_p.lower())
                if meta.get("title"):
                    title = meta["title"]
                    sub = meta.get("description_pl") or ("Total Conversion" if is_tc else "Kampania społeczności")
                    badge = meta.get("badge") or ("TC" if is_tc else ("Cacoward" if "cacoward" in sub.lower() else ext.lstrip(".").upper()))
                else:
                    title = f
                    sub = "Własny plik (" + rel_p + ")"
                    badge = "WŁASNY"
                res["megawads"].append({
                    "filename": f,
                    "rel_path": rel_p,
                    "title": title,
                    "subtitle": sub,
                    "badge": badge,
                    "engine": req_engine,
                    "iwad": req_iwad,
                    "is_tc": is_tc,
                    "conflicts": conflicts,
                    "size_fmt": sz_str
                })

    # Always merge built-in freeware IWADs from APP_DIR/wads if not already present
    builtin_wads_dir = os.path.join(APP_DIR, "wads")
    if os.path.isdir(builtin_wads_dir):
        try:
            for bf in sorted(os.listdir(builtin_wads_dir)):
                bf_lower = bf.lower()
                b_full = os.path.join(builtin_wads_dir, bf)
                if not os.path.isfile(b_full):
                    continue
                # Skip symlinks that point to other wads in builtin dir
                if os.path.islink(b_full) and (bf_lower in ["doom.wad", "doom2.wad"]):
                    continue
                if bf_lower in ["doom.wad", "doom2.wad"]:
                    b_sz = os.path.getsize(b_full)
                    if abs(b_sz - 4196020) < 100 or abs(b_sz - 28787748) < 100:
                        continue

                if bf_lower in STANDARD_IWADS and STANDARD_IWADS[bf_lower].get("is_freeware"):
                    if bf_lower not in seen_iwads:
                        seen_iwads.add(bf_lower)
                        std = STANDARD_IWADS[bf_lower]
                        b_sz = os.path.getsize(b_full)
                        res["iwads"].append({
                            "filename": bf,
                            "rel_path": bf,
                            "title": std["title"],
                            "full_title": std["full_title"],
                            "subtitle": std["subtitle"],
                            "subtitle_en": std.get("subtitle_en") or std["subtitle"],
                            "badge": std["badge"],
                            "maps": std["maps"],
                            "year": std["year"],
                            "size_fmt": fmt_size(b_sz),
                            "is_freeware": True,
                            "is_builtin": True,
                            "is_present": True
                        })
        except Exception:
            pass

    # Clean, intuitive sorting: commercial games first (classic order), then freeware games
    def iwad_sort_key(item):
        fn = item.get("filename", "").lower()
        order = {
            "doom.wad": 10,
            "doom2.wad": 20,
            "plutonia.wad": 30,
            "tnt.wad": 40,
            "nerve.wad": 50,
            "masterlevels.wad": 60,
            "heretic.wad": 70,
            "hexen.wad": 80,
            "strife0.wad": 90,
            "doom1.wad": 100,
            "freedoom2.wad": 110,
            "freedoom1.wad": 120,
            "chex.wad": 130,
            "hacx.wad": 140
        }
        return order.get(fn, 200)

    res["iwads"].sort(key=iwad_sort_key)

    return res

def get_friendly_usb_info(mount_path):
    disk = None
    real_p = os.path.realpath(mount_path)
    
    # 1. Match from /proc/mounts
    if os.path.isfile('/proc/mounts'):
        try:
            with open('/proc/mounts', 'r') as f:
                for line in f:
                    parts = line.strip().split()
                    if len(parts) >= 3 and parts[0].startswith('/dev/sd'):
                        mnt = os.path.realpath(parts[1])
                        if real_p == mnt or real_p.startswith(mnt.rstrip('/') + '/'):
                            m = re.search(r'sd[a-z]', parts[0])
                            if m:
                                disk = m.group(0)
                                break
        except Exception:
            pass

    # 2. Fallback regex on mount_path
    if not disk:
        m = re.search(r'sd[a-z]', mount_path)
        if m:
            disk = m.group(0)

    vendor, model, product, label, gb = '', '', '', '', None
    if disk:
        v_p = '/sys/block/' + disk + '/device/vendor'
        m_p = '/sys/block/' + disk + '/device/model'
        p_p = '/sys/block/' + disk + '/device/../../../../product'
        sz_p = '/sys/block/' + disk + '/size'

        try:
            if os.path.isfile(v_p):
                with open(v_p) as f: vendor = f.read().strip()
        except Exception: pass
        try:
            if os.path.isfile(m_p):
                with open(m_p) as f: model = f.read().strip()
        except Exception: pass
        try:
            if os.path.isfile(p_p):
                with open(p_p) as f: product = f.read().strip()
        except Exception: pass
        try:
            if os.path.isfile(sz_p):
                with open(sz_p) as f: sz = int(f.read().strip()) * 512
                gb = round(sz / (1024.0 ** 3), 1)
        except Exception: pass

        try:
            out = subprocess.check_output(['blkid', '/dev/' + disk + '1']).decode('utf-8', errors='ignore')
            if 'LABEL="' in out:
                label = out.split('LABEL="')[1].split('"')[0]
        except Exception:
            pass

    parts = []
    if vendor and vendor.lower() not in ('generic', 'usb', 'unknown'):
        parts.append(vendor)
    if model and model.lower() not in ('generic', 'usb flash disk', 'mass storage', 'disk'):
        parts.append(model)
    elif product and product.lower() not in ('usb mass storage device', 'mass storage'):
        parts.append(product)

    base_name = ' '.join(parts).strip()
    if not base_name:
        if vendor or model:
            base_name = (vendor + ' ' + model).strip()
        else:
            base_name = 'Pendrive USB'

    if label and label.lower() not in ('usb', 'none', 'untitled'):
        display_name = '%s (%s)' % (label, base_name)
    else:
        display_name = base_name

    if gb:
        display_name += ' [%s GB]' % gb

    return display_name, disk

def get_device_label(dev_path):
    friendly, _ = get_friendly_usb_info(dev_path)
    return friendly

def get_mount_info(path):
    fs_type = "unknown"
    is_ro = False
    best_len = -1
    try:
        real_p = os.path.realpath(path)
        if os.path.isfile("/proc/mounts"):
            with open("/proc/mounts", "r") as f:
                for line in f:
                    parts = line.strip().split()
                    if len(parts) >= 4:
                        mnt_pt = parts[1]
                        if real_p == mnt_pt or real_p.startswith(mnt_pt.rstrip("/") + "/"):
                            if len(mnt_pt) >= best_len:
                                best_len = len(mnt_pt)
                                fs_type = parts[2]
                                opts = parts[3].split(",")
                                is_ro = ("ro" in opts) and ("rw" not in opts)
    except Exception:
        pass
    return fs_type, is_ro

def test_path_writable(path):
    if not os.path.isdir(path):
        return False
    test_f = os.path.join(path, ".doom_write_test")
    try:
        with open(test_f, "w") as tf:
            tf.write("w")
        os.remove(test_f)
        return True
    except Exception:
        return False

def detect_usb():
    results = []
    seen_paths = set()

    # 1. Primary: scan real mounted block devices from /proc/mounts
    if os.path.isfile("/proc/mounts"):
        try:
            with open("/proc/mounts", "r") as f:
                for line in f:
                    parts = line.strip().split()
                    if len(parts) >= 3 and parts[0].startswith("/dev/sd"):
                        dev_node = parts[0]
                        mnt_pt = parts[1]
                        fs_type = parts[2]
                        opts = parts[3].split(",") if len(parts) >= 4 else []
                        is_ro = ("ro" in opts) and ("rw" not in opts)

                        if mnt_pt in seen_paths or not os.path.isdir(mnt_pt):
                            continue
                        seen_paths.add(mnt_pt)

                        is_writable = (not is_ro) and test_path_writable(mnt_pt)
                        friendly_name, disk = get_friendly_usb_info(mnt_pt)

                        doom_lg = os.path.join(mnt_pt, "DOOM_LG")
                        has_doom = os.path.isdir(doom_lg)
                        doom_sub = os.path.join(mnt_pt, "doom")
                        if not has_doom and os.path.isdir(doom_sub):
                            doom_lg = doom_sub
                            has_doom = True

                        wads = scan_wads(doom_lg) if has_doom else []
                        results.append({
                            "path": mnt_pt,
                            "dev_node": dev_node,
                            "name": friendly_name,
                            "label": friendly_name,
                            "disk": disk or "usb",
                            "doom_dir": doom_lg if has_doom else os.path.join(mnt_pt, "DOOM_LG"),
                            "has_doom_lg": has_doom,
                            "is_writable": is_writable,
                            "is_readonly": not is_writable,
                            "fs_type": fs_type,
                            "wad_count": len(wads),
                            "wads": wads[:10]
                        })
        except Exception:
            pass

    # 2. Fallback: inspect directories in search roots if /proc/mounts yielded nothing
    if not results:
        search_roots = ["/media/usb", "/tmp/usb", "/mnt/usb"]
        for sroot in search_roots:
            if not os.path.isdir(sroot):
                continue
            try:
                for entry in os.listdir(sroot):
                    full = os.path.join(sroot, entry)
                    if os.path.isdir(full) and full not in seen_paths:
                        subs = [os.path.join(full, s) for s in os.listdir(full) if os.path.isdir(os.path.join(full, s)) and s.startswith('sd')]
                        target_paths = subs if subs else [full]
                        for tp in target_paths:
                            if tp in seen_paths:
                                continue
                            seen_paths.add(tp)
                            fs_type, is_ro = get_mount_info(tp)
                            is_writable = (not is_ro) and test_path_writable(tp)
                            friendly_name, disk = get_friendly_usb_info(tp)

                            doom_lg = os.path.join(tp, "DOOM_LG")
                            has_doom = os.path.isdir(doom_lg)
                            doom_sub = os.path.join(tp, "doom")
                            if not has_doom and os.path.isdir(doom_sub):
                                doom_lg = doom_sub
                                has_doom = True

                            wads = scan_wads(doom_lg) if has_doom else []
                            results.append({
                                "path": tp,
                                "name": friendly_name,
                                "label": friendly_name,
                                "disk": disk or "usb",
                                "doom_dir": doom_lg if has_doom else os.path.join(tp, "DOOM_LG"),
                                "has_doom_lg": has_doom,
                                "is_writable": is_writable,
                                "is_readonly": not is_writable,
                                "fs_type": fs_type,
                                "wad_count": len(wads),
                                "wads": wads[:10]
                            })
            except Exception:
                pass
    return results

def get_storage_status():
    smb_mounted = is_mounted(SMB_MNT)
    smb_path = SMB_MNT if smb_mounted else ""

    usb_list = detect_usb()
    active_dir = ""
    active_mode = "none"

    # Read active symlink if valid
    if os.path.islink(ACTIVE_SYMLINK) or os.path.isdir(ACTIVE_SYMLINK):
        active_dir = os.path.realpath(ACTIVE_SYMLINK)

    # Autodetect active mode if not explicitly set
    if active_dir and os.path.isdir(active_dir):
        if "usb" in active_dir.lower():
            active_mode = "usb"
        elif "smb" in active_dir.lower():
            active_mode = "smb"
        else:
            active_mode = "local"
    else:
        # Fallback detection
        for u in usb_list:
            if u["has_doom_lg"]:
                active_dir = u["doom_dir"]
                active_mode = "usb"
                break
        if not active_dir and smb_mounted:
            active_dir = os.path.join(smb_path, "doom") if os.path.isdir(os.path.join(smb_path, "doom")) else smb_path
            active_mode = "smb"

        # Out-of-the-box fallback: internal built-in storage
        if not active_dir:
            builtin_wads = os.path.join(APP_DIR, "wads")
            if os.path.isdir(builtin_wads):
                active_dir = builtin_wads
                active_mode = "internal"

    wads = scan_wads(active_dir) if active_dir else []
    installed_items = scan_installed(active_dir) if active_dir else []
    categories = scan_categories(active_dir) if active_dir else scan_categories(os.path.join(APP_DIR, "wads"))

    # Read saved smb.conf if available
    saved_cfg = {}
    if os.path.isfile(CONF_FILE):
        try:
            with open(CONF_FILE, "r") as f:
                saved_cfg = json.load(f)
        except Exception:
            pass

    return {
        "returnValue": True,
        "active_mode": active_mode,
        "active_dir": active_dir,
        "smb_mounted": smb_mounted,
        "smb_path": smb_path,
        "saved_smb": saved_cfg,
        "automount_enabled": is_automount_enabled(),
        "usb_list": usb_list,
        "wad_count": len(wads),
        "wads_sample": wads[:12],
        "installed_items": installed_items,
        "categories": categories
    }

def mount_smb(host=None, share=None, user=None, password=None, subdir="doom", automount=None):
    host = (host or "").strip()
    share = (share or "").strip().lstrip("/\\")
    user = (user or "").strip()
    password = (password or "").strip()
    subdir = (subdir or "").strip().strip("/\\")

    if not host or not share:
        saved = load_saved_smb()
        if saved and saved.get("host") and saved.get("share"):
            host = (saved.get("host") or "").strip()
            share = (saved.get("share") or "").strip().lstrip("/\\")
            if not user: user = (saved.get("user") or "").strip()
            if not password: password = (saved.get("password") or "").strip()
            if not subdir or subdir == "doom": subdir = (saved.get("subdir") or "doom").strip().strip("/\\")
            if automount is None: automount = saved.get("automount", False)

    if not host or not share:
        return {"returnValue": False, "error": "Brak adresu IP/hosta lub nazwy udzialu (share)."}

    # Ping test
    if not ping_host(host):
        return {"returnValue": False, "error": "Serwer %s nie odpowiada (brak odpowiedzi ping / timeout)." % host}

    try:
        if not os.path.isdir(SMB_MNT):
            os.makedirs(SMB_MNT)
    except Exception as e:
        return {"returnValue": False, "error": "Nie udalo sie utworzyc %s: %s" % (SMB_MNT, str(e))}

    # Unmount previous if mounted
    if is_mounted(SMB_MNT):
        unmount_smb()
        time.sleep(1)

    opts = "iocharset=utf8,noperm,uid=5433,gid=5000,file_mode=0777,dir_mode=0777"
    if user:
        opts += ",username=%s" % user
    else:
        opts += ",guest"
    if password:
        opts += ",password=%s" % password

    unc = "//%s/%s" % (host, share)
    cmd = ["mount", "-t", "cifs", "-o", opts, unc, SMB_MNT]
    devnull = open(os.devnull, "wb")
    rc = 1
    try:
        rc = subprocess.call(cmd, stdout=devnull, stderr=devnull)
    except Exception as ex:
        devnull.close()
        return {"returnValue": False, "error": "Wyjatek podczas mount.cifs: %s" % str(ex)}
    finally:
        devnull.close()

    if rc != 0 or not is_mounted(SMB_MNT):
        return {"returnValue": False, "error": "Blad polecenia mount.cifs (kod %d). Sprawdz login, haslo lub uprawnienia udzialu." % rc}

    # Test write permissions on the mounted SMB share
    test_f = os.path.join(SMB_MNT, ".doom_write_test")
    is_writable = False
    try:
        with open(test_f, "w") as tf:
            tf.write("w")
        os.remove(test_f)
        is_writable = True
    except Exception as e:
        is_writable = False

    if not is_writable:
        unmount_smb()
        return {
            "returnValue": False,
            "is_readonly": True,
            "error": "Brak uprawnień zapisu na udziale SMB (udział zamontowany tylko do odczytu). Sprawdź uprawnienia zapisu (Read/Write) dla użytkownika '%s' na serwerze/NAS." % (user or "guest")
        }

    # Bind mount into jail directories
    for app in JAILS:
        jail_mnt = "/var/palm/jail/%s%s" % (app, SMB_MNT)
        if os.path.isdir("/var/palm/jail/%s" % app):
            try:
                if not os.path.isdir(jail_mnt):
                    os.makedirs(jail_mnt)
                subprocess.call(["mount", "--bind", SMB_MNT, jail_mnt])
            except Exception:
                pass

    # Resolve active directory inside share
    target_active = SMB_MNT
    if subdir:
        sub_full = os.path.join(SMB_MNT, subdir)
        if os.path.isdir(sub_full):
            target_active = sub_full
        else:
            try:
                os.makedirs(sub_full)
                target_active = sub_full
            except Exception:
                target_active = SMB_MNT

    # Create/update active symlink
    try:
        if os.path.islink(ACTIVE_SYMLINK) or os.path.exists(ACTIVE_SYMLINK):
            os.remove(ACTIVE_SYMLINK)
        os.symlink(target_active, ACTIVE_SYMLINK)
    except Exception:
        pass

    # Scaffold directories and instructional bilingual README files on SMB
    scaffold_doom_structure(target_active)

    # Save configuration
    try:
        is_auto = is_automount_enabled()
        if automount is not None:
            is_auto = True if (automount in [True, 1, "1", "true", "True", "yes"]) else False
            set_automount(is_auto, host, share, user, password, subdir)

        cfg = {
            "host": host,
            "share": share,
            "user": user,
            "password": password,
            "subdir": subdir,
            "automount": is_auto,
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        with open(CONF_FILE, "w") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass

    wads = scan_wads(target_active)
    return {
        "returnValue": True,
        "status": "mounted",
        "unc": unc,
        "active_dir": target_active,
        "automount": is_auto,
        "wad_count": len(wads),
        "wads_sample": wads[:10]
    }

def unmount_smb():
    # Unmount jail bind mounts first
    for app in JAILS:
        jail_mnt = "/var/palm/jail/%s%s" % (app, SMB_MNT)
        if is_mounted(jail_mnt):
            try:
                subprocess.call(["umount", "-f", jail_mnt])
            except Exception:
                pass

    if is_mounted(SMB_MNT):
        try:
            rc = subprocess.call(["umount", "-f", SMB_MNT])
            if rc == 0:
                if os.path.islink(ACTIVE_SYMLINK):
                    try: os.remove(ACTIVE_SYMLINK)
                    except Exception: pass
                return {"returnValue": True, "status": "unmounted"}
            else:
                return {"returnValue": False, "error": "umount zwrocil kod %d" % rc}
        except Exception as e:
            return {"returnValue": False, "error": str(e)}
    return {"returnValue": True, "status": "already_unmounted"}

def delete_smb():
    unmount_smb()
    set_automount(False)
    if os.path.isfile(CONF_FILE):
        try: os.remove(CONF_FILE)
        except Exception: pass
    if os.path.islink(ACTIVE_SYMLINK):
        try:
            target = os.readlink(ACTIVE_SYMLINK)
            if SMB_MNT in target:
                os.remove(ACTIVE_SYMLINK)
        except Exception: pass
    return {"returnValue": True, "status": "deleted"}

def init_usb(usb_path):
    if not usb_path or not os.path.isdir(usb_path):
        return {"returnValue": False, "error": "Podana sciezka USB nie istnieje: %s" % usb_path}

    target = os.path.join(usb_path, "DOOM_LG")
    try:
        scaffold_doom_structure(target)

        # Set active symlink to this USB
        if os.path.islink(ACTIVE_SYMLINK) or os.path.exists(ACTIVE_SYMLINK):
            try: os.remove(ACTIVE_SYMLINK)
            except Exception: pass
        try: os.symlink(target, ACTIVE_SYMLINK)
        except Exception: pass

        return {"returnValue": True, "status": "initialized", "path": target}
    except Exception as e:
        return {"returnValue": False, "error": "Blad tworzenia struktury na USB: %s" % str(e)}

def reset_factory(target=None):
    if not target:
        if os.path.islink(ACTIVE_SYMLINK) or os.path.isdir(ACTIVE_SYMLINK):
            target = os.path.realpath(ACTIVE_SYMLINK)

    factory_dir = os.path.join(APP_DIR, "factory_defaults")
    internal_dir = os.path.join(APP_DIR, "internal_config")

    if not os.path.isdir(factory_dir):
        return {"returnValue": False, "error": "Brak katalogu factory_defaults: %s" % factory_dir}

    try:
        # 1. Reset target (active storage, e.g. USB or SMB share) if present
        if target and os.path.isdir(target):
            for eng in ["crispy", "lzdoom"]:
                s_dir = os.path.join(factory_dir, eng)
                t_dir = os.path.join(target, "config", eng)
                if not os.path.isdir(t_dir):
                    os.makedirs(t_dir)
                if os.path.isdir(s_dir):
                    for fn in os.listdir(s_dir):
                        shutil.copy2(os.path.join(s_dir, fn), os.path.join(t_dir, fn))

        # 2. Reset internal working config
        for eng in ["crispy", "lzdoom"]:
            s_dir = os.path.join(factory_dir, eng)
            t_dir = os.path.join(internal_dir, eng)
            if not os.path.isdir(t_dir):
                os.makedirs(t_dir)
            if os.path.isdir(s_dir):
                for fn in os.listdir(s_dir):
                    shutil.copy2(os.path.join(s_dir, fn), os.path.join(t_dir, fn))

        return {"returnValue": True, "status": "factory_reset", "target": target or "internal"}
    except Exception as e:
        return {"returnValue": False, "error": str(e)}

def get_catalog_url():
    if os.path.isfile(CATALOG_CONF):
        try:
            with open(CATALOG_CONF, "r") as f:
                saved = json.load(f)
                u = (saved.get("url") or "").strip()
                if u:
                    return u
        except Exception:
            pass
    return DEFAULT_CATALOG_URL

def set_catalog_url(url):
    u = (url or "").strip()
    if not u or u == DEFAULT_CATALOG_URL:
        if os.path.isfile(CATALOG_CONF):
            try:
                os.remove(CATALOG_CONF)
            except Exception:
                pass
        return {"returnValue": True, "url": DEFAULT_CATALOG_URL, "is_default": True}
    try:
        with open(CATALOG_CONF, "w") as f:
            json.dump({"url": u, "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}, f)
        return {"returnValue": True, "url": u, "is_default": False}
    except Exception as e:
        return {"returnValue": False, "error": str(e)}

def fetch_catalog(custom_url=None):
    target_url = (custom_url or "").strip() or get_catalog_url()
    cmd = ["curl", "-s", "-k", "-m", "8", target_url]
    devnull = open(os.devnull, "wb")
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = p.communicate()
        if p.returncode == 0 and out:
            data = json.loads(out.decode("utf-8"))
            try:
                with open(CATALOG_CACHE, "wb") as f:
                    f.write(out if isinstance(out, bytes) else out.encode("utf-8"))
            except Exception:
                pass
            return {"returnValue": True, "source": "online", "url": target_url, "catalog": data}
    except Exception:
        pass
    finally:
        devnull.close()

    cdata = load_catalog_data()
    if cdata:
        return {"returnValue": True, "source": "cached", "url": target_url, "catalog": cdata}

    return {"returnValue": False, "url": target_url, "error": "Nie udało się pobrać katalogu pobieralni z: %s" % target_url}

DL_PROGRESS_PREFIX = "/tmp/doom_dl_progress_"

def _safe_dl_id(pkg_id, fallback_name=""):
    raw_id = str(pkg_id or fallback_name or "default")
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", raw_id)[:64]

def _dl_progress_path(safe_id):
    return DL_PROGRESS_PREFIX + safe_id + ".json"

def _write_dl_progress(safe_id, pkg_id, downloaded, total, status="downloading"):
    if not safe_id:
        return
    pct = 0
    if status == "extracting":
        pct = 99
    elif status == "done":
        pct = 100
    elif total and total > 0:
        pct = int((float(downloaded) * 100.0) / float(total))
        if pct < 0:
            pct = 0
        if pct > 99:
            pct = 99
    data = {
        "pkg_id": str(pkg_id or safe_id),
        "downloaded": int(downloaded or 0),
        "total": int(total or 0),
        "percent": pct,
        "status": status
    }
    dst = _dl_progress_path(safe_id)
    tmp = dst + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(json.dumps(data).encode("utf-8"))
        try:
            os.rename(tmp, dst)
        except Exception:
            if os.path.isfile(dst):
                os.remove(dst)
            os.rename(tmp, dst)
    except Exception:
        pass

def _remove_dl_progress(safe_id):
    if not safe_id:
        return
    for path in [_dl_progress_path(safe_id), _dl_progress_path(safe_id) + ".tmp"]:
        try:
            if os.path.isfile(path):
                os.remove(path)
        except Exception:
            pass

def _parse_content_length(headers_path):
    if not headers_path or not os.path.isfile(headers_path):
        return 0
    last_len = 0
    try:
        with open(headers_path, "rb") as f:
            content = f.read().decode("latin1", errors="ignore")
        cur_len = 0
        for line in content.splitlines():
            low = line.strip().lower()
            if low.startswith("http/"):
                cur_len = 0
            elif low.startswith("content-length:"):
                val = low.split(":", 1)[1].strip()
                try:
                    n = int(val)
                    if n > 0:
                        cur_len = n
                except Exception:
                    pass
        last_len = cur_len
    except Exception:
        pass
    return last_len

def get_download_progress(pkg_id=""):
    progress = {}
    if pkg_id:
        safe_id = _safe_dl_id(pkg_id)
        p_path = _dl_progress_path(safe_id)
        if os.path.isfile(p_path):
            try:
                with open(p_path, "rb") as f:
                    d = json.loads(f.read().decode("utf-8"))
                    progress[d.get("pkg_id", pkg_id)] = d
            except Exception:
                pass
    else:
        try:
            for fn in os.listdir("/tmp"):
                if fn.startswith("doom_dl_progress_") and fn.endswith(".json"):
                    full_p = os.path.join("/tmp", fn)
                    try:
                        with open(full_p, "rb") as f:
                            d = json.loads(f.read().decode("utf-8"))
                            k = d.get("pkg_id") or fn[len("doom_dl_progress_"):-5]
                            progress[k] = d
                    except Exception:
                        pass
        except Exception:
            pass
    return {"returnValue": True, "progress": progress}

def download_package(url, target_subpath, is_zip=False, pkg_id="", total_bytes=0):
    status = get_storage_status()
    active_mode = status.get("active_mode", "none")
    active_dir = status.get("active_dir", "")

    if active_mode not in ["usb", "smb"] or not active_dir or not os.path.isdir(active_dir):
        return {
            "returnValue": False,
            "error": "Pobieranie zablokowane: brak aktywnej pamięci zewnętrznej (USB lub SMB). Podłącz nośnik USB lub skonfiguruj udział SMB w zakładce Ustawienia."
        }

    clean_subpath = target_subpath.strip("/\\").replace("\\", "/")

    # Auto-resolve canonical subfolder if clean_subpath has no folder or is miscategorized
    if "/" not in clean_subpath or clean_subpath.startswith("music-packs/"):
        catalog_lookup = build_catalog_lookup()
        f_lower = os.path.basename(clean_subpath).lower()
        meta = catalog_lookup.get(f_lower) or catalog_lookup.get(os.path.splitext(f_lower)[0]) or {}
        cat = meta.get("category")
        if cat == "megawad":
            clean_subpath = "megawads/" + os.path.basename(clean_subpath)
        elif cat == "iwad":
            clean_subpath = "iwads/" + os.path.basename(clean_subpath)
        elif cat == "soundpack":
            if clean_subpath.lower().endswith(".sf2"):
                clean_subpath = "soundfonts/" + os.path.basename(clean_subpath)
            else:
                clean_subpath = "sound-packs/" + os.path.basename(clean_subpath)
        elif cat == "mod":
            clean_subpath = "mods/" + os.path.basename(clean_subpath)
        else:
            ext = os.path.splitext(f_lower)[1]
            if ext == ".sf2":
                clean_subpath = "soundfonts/" + os.path.basename(clean_subpath)
            elif ext in [".pk3", ".pk7", ".ipk3"]:
                clean_subpath = "mods/" + os.path.basename(clean_subpath)
            elif ext == ".wad":
                STANDARD_IWADS = ["doom.wad", "doom2.wad", "plutonia.wad", "tnt.wad", "heretic.wad", "hexen.wad", "strife0.wad", "chex.wad", "doom1.wad", "freedoom1.wad", "freedoom2.wad", "hacx.wad"]
                if f_lower in STANDARD_IWADS:
                    clean_subpath = "iwads/" + os.path.basename(clean_subpath)
                else:
                    clean_subpath = "megawads/" + os.path.basename(clean_subpath)

    full_dest = os.path.join(active_dir, clean_subpath)
    dest_dir = os.path.dirname(full_dest)
    if dest_dir and not os.path.isdir(dest_dir):
        try:
            os.makedirs(dest_dir)
        except Exception as e:
            return {"returnValue": False, "error": "Nie udało się utworzyć katalogu %s: %s" % (dest_dir, str(e))}

    is_zip_bool = True if is_zip in [True, 1, "1", "true", "True", "yes"] else False
    tmp_dest = full_dest + ".part"
    if os.path.isfile(tmp_dest):
        try: os.remove(tmp_dest)
        except Exception: pass

    try:
        hint_total = int(total_bytes) if total_bytes else 0
    except Exception:
        hint_total = 0

    safe_id = _safe_dl_id(pkg_id, os.path.basename(clean_subpath))
    headers_file = "/tmp/doom_dl_headers_" + safe_id + ".txt"
    if os.path.isfile(headers_file):
        try: os.remove(headers_file)
        except Exception: pass

    _write_dl_progress(safe_id, pkg_id or os.path.basename(clean_subpath), 0, hint_total, "downloading")

    curl_cmd = [
        "curl", "-L", "-k", "--fail", "--retry", "2",
        "--connect-timeout", "10",
        "-D", headers_file,
        "-o", tmp_dest,
        url
    ]
    devnull = open(os.devnull, "wb")
    rc = 1
    try:
        proc = subprocess.Popen(curl_cmd, stdout=devnull, stderr=devnull)
        known_total = hint_total
        last_sz = -1
        while proc.poll() is None:
            hdr_len = _parse_content_length(headers_file)
            if hdr_len > 0:
                known_total = hdr_len
            cur_sz = 0
            if os.path.isfile(tmp_dest):
                try:
                    cur_sz = os.path.getsize(tmp_dest)
                except Exception:
                    cur_sz = 0
            if cur_sz != last_sz or hdr_len > 0:
                _write_dl_progress(safe_id, pkg_id or os.path.basename(clean_subpath), cur_sz, known_total, "downloading")
                last_sz = cur_sz
            time.sleep(0.2)
        rc = proc.returncode
        if rc == 0 and os.path.isfile(tmp_dest):
            final_sz = os.path.getsize(tmp_dest)
            _write_dl_progress(safe_id, pkg_id or os.path.basename(clean_subpath), final_sz, max(known_total, final_sz), "downloading")
    except Exception as ex:
        _remove_dl_progress(safe_id)
        try:
            if os.path.isfile(headers_file): os.remove(headers_file)
        except Exception: pass
        return {"returnValue": False, "error": "Błąd polecenia curl: %s" % str(ex)}
    finally:
        devnull.close()
        try:
            if os.path.isfile(headers_file): os.remove(headers_file)
        except Exception: pass

    if rc != 0 or not os.path.isfile(tmp_dest):
        _remove_dl_progress(safe_id)
        if os.path.isfile(tmp_dest):
            try: os.remove(tmp_dest)
            except Exception: pass
        return {"returnValue": False, "error": "Pobieranie nie powiodło się (kod błędu curl: %d)." % rc}

    if is_zip_bool:
        try:
            _write_dl_progress(safe_id, pkg_id or os.path.basename(clean_subpath), 0, 0, "extracting")
            import zipfile
            extract_target = os.path.dirname(full_dest) or active_dir
            with zipfile.ZipFile(tmp_dest, 'r') as zip_ref:
                zip_ref.extractall(extract_target)
            os.remove(tmp_dest)
        except Exception as e:
            _remove_dl_progress(safe_id)
            return {"returnValue": False, "error": "Błąd rozpakowywania ZIP: %s" % str(e)}
    else:
        try:
            if os.path.isfile(full_dest):
                os.remove(full_dest)
            os.rename(tmp_dest, full_dest)
        except Exception as e:
            _remove_dl_progress(safe_id)
            return {"returnValue": False, "error": "Nie udało się zapisać pliku: %s" % str(e)}

    _remove_dl_progress(safe_id)

    try:
        execute_storage_tidy()
    except Exception:
        pass

    wads = scan_wads(active_dir)
    return {
        "returnValue": True,
        "status": "downloaded",
        "path": full_dest,
        "wad_count": len(wads)
    }

def delete_package(target_subpath):
    status = get_storage_status()
    active_dir = status.get("active_dir", "")
    if not active_dir or not os.path.isdir(active_dir):
        return {"returnValue": False, "error": "Brak aktywnego katalogu."}
    clean_subpath = target_subpath.strip("/\\")
    full_path = os.path.join(active_dir, clean_subpath)
    if not os.path.exists(full_path):
        base_f = os.path.basename(clean_subpath)
        for cand_dir in ["megawads", "mods", "sound-packs", "soundfonts", "iwads", "music-packs", ""]:
            cand_p = os.path.join(active_dir, cand_dir, base_f) if cand_dir else os.path.join(active_dir, base_f)
            if os.path.exists(cand_p):
                full_path = cand_p
                break
    if os.path.isfile(full_path):
        try:
            os.remove(full_path)
            return {"returnValue": True, "status": "deleted", "path": full_path}
        except Exception as e:
            return {"returnValue": False, "error": str(e)}
    elif os.path.isdir(full_path):
        try:
            shutil.rmtree(full_path)
            return {"returnValue": True, "status": "deleted", "path": full_path}
        except Exception as e:
            return {"returnValue": False, "error": str(e)}
    return {"returnValue": False, "error": "Plik nie istnieje: %s" % clean_subpath}

def scan_network_smb():
    import socket, threading
    local_ip = "192.168.1.100"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass

    parts = local_ip.split(".")
    if len(parts) != 4:
        return {"returnValue": True, "local_ip": local_ip, "servers": []}

    subnet = ".".join(parts[:3])
    found_ips = []
    lock = threading.Lock()

    def check_ip(ip):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.35)
            res = sock.connect_ex((ip, 445))
            sock.close()
            if res == 0:
                with lock:
                    found_ips.append(ip)
        except Exception:
            pass

    threads = []
    for i in range(1, 255):
        t = threading.Thread(target=check_ip, args=("%s.%d" % (subnet, i),))
        t.daemon = True
        threads.append(t)
        t.start()

    for t in threads:
        t.join(timeout=0.6)

    def ip_key(ip):
        try: return [int(p) for p in ip.split(".")]
        except: return []

    sorted_ips = sorted(found_ips, key=ip_key)
    results = []
    for ip in sorted_ips:
        results.append({"ip": ip, "label": ip})

    return {"returnValue": True, "local_ip": local_ip, "servers": results}


def list_remote_shares(ip, user="", password=""):
    ip = (ip or "").strip()
    if not ip:
        return {"returnValue": False, "error": "Brak adresu IP"}

    last_error = ""
    for attempt in range(2):
        s = None
        try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(3.0)
                s.connect((ip, 445))

                def recv_exact(n):
                    buf = bytearray()
                    while len(buf) < n:
                        chunk = s.recv(n - len(buf))
                        if not chunk:
                            raise Exception("Polaczenie zamkniete przez serwer")
                        buf.extend(chunk)
                    return bytes(buf)

                def recv_msg():
                    hdr = recv_exact(4)
                    length = struct.unpack('!I', hdr)[0]
                    return recv_exact(length)

                # 1. Negotiate
                hdr = bytearray(64)
                hdr[0:4] = b'\xfeSMB'
                struct.pack_into('<H', hdr, 4, 64)
                struct.pack_into('<H', hdr, 12, 0)
                struct.pack_into('<H', hdr, 14, 1)

                body = bytearray(40)
                struct.pack_into('<H', body, 0, 36)
                struct.pack_into('<H', body, 2, 2)
                struct.pack_into('<H', body, 4, 1)
                struct.pack_into('<H', body, 36, 0x0202)
                struct.pack_into('<H', body, 38, 0x0210)

                p = hdr + body
                s.sendall(struct.pack('!I', len(p)) + p)
                res_data = recv_msg()

                # 2. Session Setup 1
                t1 = b'NTLMSSP\x00\x01\x00\x00\x00\x07\x82\x08\xa2\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x06\x01\xb1\x1d\x00\x00\x00\x0f'
                shdr = bytearray(64)
                shdr[0:4] = b'\xfeSMB'
                struct.pack_into('<H', shdr, 4, 64)
                struct.pack_into('<H', shdr, 12, 1)
                struct.pack_into('<H', shdr, 14, 1)
                struct.pack_into('<Q', shdr, 24, 1)

                sbody = bytearray(24)
                struct.pack_into('<H', sbody, 0, 25)
                struct.pack_into('<H', sbody, 12, 64 + 24)
                struct.pack_into('<H', sbody, 14, len(t1))

                p = shdr + sbody + t1
                s.sendall(struct.pack('!I', len(p)) + p)
                res_data = recv_msg()
                session_id = struct.unpack_from('<Q', res_data, 40)[0]

                # 3. Session Setup 2 (Anonymous)
                t3 = bytearray(64)
                t3[0:8] = b'NTLMSSP\x00'
                struct.pack_into('<I', t3, 8, 3)
                struct.pack_into('<HHI', t3, 12, 0, 0, 64)
                struct.pack_into('<HHI', t3, 20, 0, 0, 64)
                struct.pack_into('<HHI', t3, 28, 0, 0, 64)
                struct.pack_into('<HHI', t3, 36, 0, 0, 64)
                struct.pack_into('<HHI', t3, 44, 0, 0, 64)
                struct.pack_into('<HHI', t3, 52, 0, 0, 64)
                struct.pack_into('<I', t3, 60, 0xe2088235)

                shdr3 = bytearray(64)
                shdr3[0:4] = b'\xfeSMB'
                struct.pack_into('<H', shdr3, 4, 64)
                struct.pack_into('<H', shdr3, 12, 1)
                struct.pack_into('<H', shdr3, 14, 1)
                struct.pack_into('<Q', shdr3, 24, 2)
                struct.pack_into('<Q', shdr3, 40, session_id)

                sbody3 = bytearray(24)
                struct.pack_into('<H', sbody3, 0, 25)
                struct.pack_into('<H', sbody3, 12, 64 + 24)
                struct.pack_into('<H', sbody3, 14, len(t3))

                p3 = shdr3 + sbody3 + t3
                s.sendall(struct.pack('!I', len(p3)) + p3)
                res_data = recv_msg()
                session_id = struct.unpack_from('<Q', res_data, 40)[0]

                # 4. Tree Connect to IPC$
                unc = (u"\\\\%s\\IPC$" % ip).encode('utf-16le')
                thdr = bytearray(64)
                thdr[0:4] = b'\xfeSMB'
                struct.pack_into('<H', thdr, 4, 64)
                struct.pack_into('<H', thdr, 12, 3)
                struct.pack_into('<H', thdr, 14, 1)
                struct.pack_into('<Q', thdr, 24, 3)
                struct.pack_into('<Q', thdr, 40, session_id)

                tbody = bytearray(8)
                struct.pack_into('<H', tbody, 0, 9)
                struct.pack_into('<H', tbody, 4, 64 + 8)
                struct.pack_into('<H', tbody, 6, len(unc))

                tp = thdr + tbody + unc
                s.sendall(struct.pack('!I', len(tp)) + tp)
                res_data = recv_msg()
                tree_id = struct.unpack_from('<I', res_data, 36)[0]

                # 5. Open srvsvc
                pipe_name = u"srvsvc".encode('utf-16le')
                chdr = bytearray(64)
                chdr[0:4] = b'\xfeSMB'
                struct.pack_into('<H', chdr, 4, 64)
                struct.pack_into('<H', chdr, 12, 5)
                struct.pack_into('<H', chdr, 14, 1)
                struct.pack_into('<Q', chdr, 24, 4)
                struct.pack_into('<I', chdr, 36, tree_id)
                struct.pack_into('<Q', chdr, 40, session_id)

                cbody = bytearray(56)
                struct.pack_into('<H', cbody, 0, 57)
                struct.pack_into('<I', cbody, 4, 2)
                struct.pack_into('<I', cbody, 24, 0x0012019f)
                struct.pack_into('<I', cbody, 32, 7)
                struct.pack_into('<I', cbody, 36, 1)
                struct.pack_into('<H', cbody, 44, 64 + 56)
                struct.pack_into('<H', cbody, 46, len(pipe_name))

                cp = chdr + cbody + pipe_name
                s.sendall(struct.pack('!I', len(cp)) + cp)
                res_data = recv_msg()
                c_status = struct.unpack_from('<I', res_data, 8)[0]

                shares = []
                if c_status == 0:
                    file_id = res_data[128:144]

                    # 6. MSRPC BIND (srvsvc)
                    srvsvc_uuid = struct.pack('<IHH', 0x4b324fc8, 0x1670, 0x01d3) + b'\x12\x78\x5a\x47\xbf\x6e\xe1\x88'
                    ndr_uuid = struct.pack('<IHH', 0x8a885d04, 0x1ceb, 0x11c9) + b'\x9f\xe8\x08\x00\x2b\x10\x48\x60'

                    rpc_bind = bytearray(72)
                    rpc_bind[0] = 5
                    rpc_bind[1] = 0
                    rpc_bind[2] = 11
                    rpc_bind[3] = 3
                    rpc_bind[4:8] = b'\x10\x00\x00\x00'
                    struct.pack_into('<H', rpc_bind, 8, 72)
                    struct.pack_into('<I', rpc_bind, 12, 1)
                    struct.pack_into('<H', rpc_bind, 16, 4280)
                    struct.pack_into('<H', rpc_bind, 18, 4280)
                    struct.pack_into('<I', rpc_bind, 24, 1)
                    struct.pack_into('<H', rpc_bind, 30, 1)
                    rpc_bind[32:48] = srvsvc_uuid
                    struct.pack_into('<H', rpc_bind, 48, 3)
                    rpc_bind[52:68] = ndr_uuid
                    struct.pack_into('<I', rpc_bind, 68, 2)

                    whdr = bytearray(64)
                    whdr[0:4] = b'\xfeSMB'
                    struct.pack_into('<H', whdr, 4, 64)
                    struct.pack_into('<H', whdr, 12, 9)
                    struct.pack_into('<H', whdr, 14, 1)
                    struct.pack_into('<Q', whdr, 24, 5)
                    struct.pack_into('<I', whdr, 36, tree_id)
                    struct.pack_into('<Q', whdr, 40, session_id)

                    wbody = bytearray(48)
                    struct.pack_into('<H', wbody, 0, 49)
                    struct.pack_into('<H', wbody, 2, 64 + 48)
                    struct.pack_into('<I', wbody, 4, len(rpc_bind))
                    wbody[16:32] = file_id

                    wp = whdr + wbody + rpc_bind
                    s.sendall(struct.pack('!I', len(wp)) + wp)
                    recv_msg()

                    # Read Bind_Ack
                    rhdr = bytearray(64)
                    rhdr[0:4] = b'\xfeSMB'
                    struct.pack_into('<H', rhdr, 4, 64)
                    struct.pack_into('<H', rhdr, 12, 8)
                    struct.pack_into('<H', rhdr, 14, 1)
                    struct.pack_into('<Q', rhdr, 24, 6)
                    struct.pack_into('<I', rhdr, 36, tree_id)
                    struct.pack_into('<Q', rhdr, 40, session_id)

                    rbody = bytearray(49)
                    struct.pack_into('<H', rbody, 0, 49)
                    struct.pack_into('<I', rbody, 4, 1024)
                    rbody[16:32] = file_id

                    rp = rhdr + rbody
                    s.sendall(struct.pack('!I', len(rp)) + rp)
                    recv_msg()

                    # 7. MSRPC NetrShareEnumAll (Opnum 15)
                    server_unc = (u"\\\\%s\x00" % ip).encode('utf-16le')
                    srv_ndr = bytearray()
                    srv_ndr.extend(struct.pack('<I', 0x00020000))
                    char_count = len(server_unc) // 2
                    srv_ndr.extend(struct.pack('<III', char_count, 0, char_count))
                    srv_ndr.extend(server_unc)
                    if len(srv_ndr) % 4 != 0:
                        srv_ndr.extend(b'\x00' * (4 - (len(srv_ndr) % 4)))

                    ndr_body = bytearray()
                    ndr_body.extend(srv_ndr)
                    ndr_body.extend(struct.pack('<I', 1))
                    ndr_body.extend(struct.pack('<I', 1))
                    ndr_body.extend(struct.pack('<I', 0x00020004))
                    ndr_body.extend(struct.pack('<II', 0, 0))
                    ndr_body.extend(struct.pack('<I', 0xffffffff))
                    ndr_body.extend(struct.pack('<I', 0))

                    rpc_req = bytearray(24)
                    rpc_req[0] = 5
                    rpc_req[1] = 0
                    rpc_req[2] = 0
                    rpc_req[3] = 3
                    rpc_req[4:8] = b'\x10\x00\x00\x00'
                    struct.pack_into('<H', rpc_req, 8, 24 + len(ndr_body))
                    struct.pack_into('<I', rpc_req, 12, 2)
                    struct.pack_into('<I', rpc_req, 16, len(ndr_body))
                    struct.pack_into('<H', rpc_req, 20, 0)
                    struct.pack_into('<H', rpc_req, 22, 15)

                    req_payload = rpc_req + ndr_body

                    whdr = bytearray(64)
                    whdr[0:4] = b'\xfeSMB'
                    struct.pack_into('<H', whdr, 4, 64)
                    struct.pack_into('<H', whdr, 12, 9)
                    struct.pack_into('<H', whdr, 14, 1)
                    struct.pack_into('<Q', whdr, 24, 7)
                    struct.pack_into('<I', whdr, 36, tree_id)
                    struct.pack_into('<Q', whdr, 40, session_id)

                    wbody = bytearray(48)
                    struct.pack_into('<H', wbody, 0, 49)
                    struct.pack_into('<H', wbody, 2, 64 + 48)
                    struct.pack_into('<I', wbody, 4, len(req_payload))
                    wbody[16:32] = file_id

                    s.sendall(struct.pack('!I', len(whdr + wbody + req_payload)) + whdr + wbody + req_payload)
                    recv_msg()

                    # Read Response
                    rhdr = bytearray(64)
                    rhdr[0:4] = b'\xfeSMB'
                    struct.pack_into('<H', rhdr, 4, 64)
                    struct.pack_into('<H', rhdr, 12, 8)
                    struct.pack_into('<H', rhdr, 14, 1)
                    struct.pack_into('<Q', rhdr, 24, 8)
                    struct.pack_into('<I', rhdr, 36, tree_id)
                    struct.pack_into('<Q', rhdr, 40, session_id)

                    rbody = bytearray(49)
                    struct.pack_into('<H', rbody, 0, 49)
                    struct.pack_into('<I', rbody, 4, 8192)
                    rbody[16:32] = file_id

                    s.sendall(struct.pack('!I', len(rhdr + rbody)) + rhdr + rbody)
                    res_data = recv_msg()
                    r_status = struct.unpack_from('<I', res_data, 8)[0]

                    if r_status == 0:
                        data_off = struct.unpack_from('<B', res_data, 64 + 2)[0]
                        data_len = struct.unpack_from('<I', res_data, 64 + 4)[0]
                        rpc_resp = res_data[data_off:data_off+data_len]

                        if len(rpc_resp) >= 44:
                            level, switch, ptr, count, buf_ptr = struct.unpack_from('<IIIII', rpc_resp, 24)
                            offset = 24 + 20 + 4
                            items = []
                            for i in range(count):
                                name_ptr, stype, comment_ptr = struct.unpack_from('<III', rpc_resp, offset)
                                items.append({'type': stype})
                                offset += 12

                            for item in items:
                                max_c, off, act_c = struct.unpack_from('<III', rpc_resp, offset)
                                offset += 12
                                name = rpc_resp[offset:offset + act_c * 2].decode('utf-16le').rstrip(u'\x00')
                                offset += act_c * 2
                                if offset % 4 != 0: offset += (4 - (offset % 4))

                                max_c, off, act_c = struct.unpack_from('<III', rpc_resp, offset)
                                offset += 12
                                comment = rpc_resp[offset:offset + act_c * 2].decode('utf-16le').rstrip(u'\x00')
                                offset += act_c * 2
                                if offset % 4 != 0: offset += (4 - (offset % 4))

                                if name != u'IPC$' and not name.endswith(u'$') and item['type'] == 0:
                                    shares.append({
                                        'name': name,
                                        'comment': comment,
                                        'type': item['type']
                                    })

                # Fallback to probing common candidate names if srvsvc was restricted
                if not shares:
                    candidates = [
                        'roms', 'games', 'doom', 'share', 'public', 'media', 'storage', 
                        'data', 'downloads', 'isos', 'appdata', 'filmy', 'gry', 'wads', 'doom_lg'
                    ]
                    msg_id = 10
                    for sh in candidates:
                        c_unc = (u"\\\\%s\\%s" % (ip, sh)).encode('utf-16le')
                        thdr = bytearray(64)
                        thdr[0:4] = b'\xfeSMB'
                        struct.pack_into('<H', thdr, 4, 64)
                        struct.pack_into('<H', thdr, 12, 3)
                        struct.pack_into('<H', thdr, 14, 1)
                        struct.pack_into('<Q', thdr, 24, msg_id)
                        struct.pack_into('<Q', thdr, 40, session_id)
                        msg_id += 1

                        tbody = bytearray(8)
                        struct.pack_into('<H', tbody, 0, 9)
                        struct.pack_into('<H', tbody, 4, 64 + 8)
                        struct.pack_into('<H', tbody, 6, len(c_unc))

                        s.sendall(struct.pack('!I', len(thdr + tbody + c_unc)) + thdr + tbody + c_unc)
                        res_data = recv_msg()
                        t_stat = struct.unpack_from('<I', res_data, 8)[0]
                        if t_stat in [0x00000000, 0xC0000022]:
                            shares.append({'name': sh, 'comment': 'Dostepny udzial SMB', 'type': 0})

                s.close()
                return {"returnValue": True, "host": ip, "shares": shares}

        except Exception as e:
            last_error = str(e)
            if s:
                try: s.close()
                except: pass
            if attempt == 0:
                time.sleep(0.25)

    return {"returnValue": False, "host": ip, "shares": [], "error": last_error}


def check_share_auth(ip, share):
    ip = (ip or "").strip()
    share = (share or "").strip().lstrip("/\\")
    if not ip or not share:
        return {"returnValue": False, "error": "Brak adresu IP lub nazwy udzialu"}

    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(2.5)
        s.connect((ip, 445))

        def recv_exact(n):
            buf = bytearray()
            while len(buf) < n:
                chunk = s.recv(n - len(buf))
                if not chunk:
                    raise Exception("Polaczenie zamkniete")
                buf.extend(chunk)
            return bytes(buf)

        def recv_msg():
            hdr = recv_exact(4)
            length = struct.unpack("!I", hdr)[0]
            return recv_exact(length)

        # 1. SMB2 Negotiate
        hdr = bytearray(64)
        hdr[0:4] = b"\xfeSMB"
        struct.pack_into("<H", hdr, 4, 64)
        struct.pack_into("<H", hdr, 14, 1)
        body = bytearray(40)
        struct.pack_into("<H", body, 0, 36)
        struct.pack_into("<H", body, 2, 2)
        struct.pack_into("<H", body, 36, 0x0202)
        struct.pack_into("<H", body, 38, 0x0210)
        p = hdr + body
        s.sendall(struct.pack("!I", len(p)) + p)
        recv_msg()

        # 2. Session setup 1
        t1 = b"NTLMSSP\x00\x01\x00\x00\x00\x07\x82\x08\xa2\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x06\x01\xb1\x1d\x00\x00\x00\x0f"
        shdr = bytearray(64)
        shdr[0:4] = b"\xfeSMB"
        struct.pack_into("<H", shdr, 4, 64)
        struct.pack_into("<H", shdr, 12, 1)
        struct.pack_into("<H", shdr, 14, 1)
        struct.pack_into("<Q", shdr, 24, 1)
        sbody = bytearray(24)
        struct.pack_into("<H", sbody, 0, 25)
        struct.pack_into("<H", sbody, 12, 64 + 24)
        struct.pack_into("<H", sbody, 14, len(t1))
        p = shdr + sbody + t1
        s.sendall(struct.pack("!I", len(p)) + p)
        res = recv_msg()
        session_id = struct.unpack_from("<Q", res, 40)[0]

        # 3. Session setup 2 (Anonymous)
        t3 = bytearray(64)
        t3[0:8] = b"NTLMSSP\x00"
        struct.pack_into("<I", t3, 8, 3)
        struct.pack_into("<HHI", t3, 12, 0, 0, 64)
        struct.pack_into("<HHI", t3, 20, 0, 0, 64)
        struct.pack_into("<HHI", t3, 28, 0, 0, 64)
        struct.pack_into("<HHI", t3, 36, 0, 0, 64)
        struct.pack_into("<HHI", t3, 44, 0, 0, 64)
        struct.pack_into("<HHI", t3, 52, 0, 0, 64)
        struct.pack_into("<I", t3, 60, 0xe2088235)
        shdr3 = bytearray(64)
        shdr3[0:4] = b"\xfeSMB"
        struct.pack_into("<H", shdr3, 4, 64)
        struct.pack_into("<H", shdr3, 12, 1)
        struct.pack_into("<H", shdr3, 14, 1)
        struct.pack_into("<Q", shdr3, 24, 2)
        struct.pack_into("<Q", shdr3, 40, session_id)
        sbody3 = bytearray(24)
        struct.pack_into("<H", sbody3, 0, 25)
        struct.pack_into("<H", sbody3, 12, 64 + 24)
        struct.pack_into("<H", sbody3, 14, len(t3))
        p3 = shdr3 + sbody3 + t3
        s.sendall(struct.pack("!I", len(p3)) + p3)
        res = recv_msg()
        session_id = struct.unpack_from("<Q", res, 40)[0]

        # 4. Tree connect to requested share
        unc = ("\\\\%s\\%s" % (ip, share)).encode("utf-16le")
        thdr = bytearray(64)
        thdr[0:4] = b"\xfeSMB"
        struct.pack_into("<H", thdr, 4, 64)
        struct.pack_into("<H", thdr, 12, 3)
        struct.pack_into("<H", thdr, 14, 1)
        struct.pack_into("<Q", thdr, 24, 3)
        struct.pack_into("<Q", thdr, 40, session_id)
        tbody = bytearray(8)
        struct.pack_into("<H", tbody, 0, 9)
        struct.pack_into("<H", tbody, 4, 64 + 8)
        struct.pack_into("<H", tbody, 6, len(unc))
        tp = thdr + tbody + unc
        s.sendall(struct.pack("!I", len(tp)) + tp)
        res = recv_msg()
        status = struct.unpack_from("<I", res, 8)[0]
        s.close()

        auth_required = (status != 0)
        return {"returnValue": True, "ip": ip, "share": share, "auth_required": auth_required, "status_code": hex(status)}
    except Exception as ex:
        if s:
            try:
                s.close()
            except Exception:
                pass
        return {"returnValue": False, "ip": ip, "share": share, "auth_required": True, "error": str(ex)}


def list_saves(filter_engine=None):
    status = get_storage_status()
    active_dir = status.get("active_dir", "")
    if not active_dir or not os.path.isdir(active_dir):
        return {"returnValue": True, "saves": [], "total_count": 0}

    saves_list = []
    engines = [filter_engine] if filter_engine in ["lzdoom", "crispy"] else ["lzdoom", "crispy"]

    for eng in engines:
        search_dirs = [
            os.path.join(active_dir, "saves", eng),
            os.path.join(active_dir, "config", eng),
            os.path.join(active_dir, "saves"),
        ]
        scanned_files = set()

        for sdir in search_dirs:
            if not os.path.isdir(sdir):
                continue
            try:
                for fname in sorted(os.listdir(sdir)):
                    full_p = os.path.join(sdir, fname)
                    if not os.path.isfile(full_p) or full_p in scanned_files:
                        continue
                    scanned_files.add(full_p)

                    ext = os.path.splitext(fname)[1].lower()

                    if eng == "lzdoom" and ext == ".zds":
                        st = os.stat(full_p)
                        title = fname
                        current_map = ""
                        comment = ""
                        screenshot_b64 = None
                        creation_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))

                        try:
                            import zipfile, base64
                            with zipfile.ZipFile(full_p, "r") as z:
                                namelist = z.namelist()
                                if "info.json" in namelist:
                                    raw_info = z.read("info.json")
                                    try:
                                        info_obj = json.loads(raw_info.decode("utf-8", "ignore"))
                                        title = info_obj.get("Title") or title
                                        current_map = info_obj.get("Current Map") or ""
                                        comment = info_obj.get("Comment") or ""
                                        if info_obj.get("Creation Time"):
                                            creation_time = info_obj.get("Creation Time")
                                    except Exception:
                                        pass
                                if "savepic.png" in namelist:
                                    img_data = z.read("savepic.png")
                                    if img_data:
                                        screenshot_b64 = "data:image/png;base64," + base64.b64encode(img_data).decode("ascii")
                        except Exception:
                            pass

                        size_fmt = "%.1f MB" % (st.st_size / (1024.0 * 1024.0)) if st.st_size >= 1048576 else "%.1f KB" % (st.st_size / 1024.0)

                        saves_list.append({
                            "engine": "lzdoom",
                            "engine_label": "LZDoom (GLES)",
                            "filename": fname,
                            "path": full_p,
                            "title": title,
                            "current_map": current_map,
                            "comment": comment,
                            "creation_time": creation_time,
                            "size_bytes": st.st_size,
                            "size_fmt": size_fmt,
                            "screenshot": screenshot_b64
                        })

                    elif eng == "crispy" and ext == ".dsg":
                        st = os.stat(full_p)
                        title = fname
                        creation_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))
                        try:
                            with open(full_p, "rb") as f:
                                raw_header = f.read(24)
                                clean_t = raw_header.decode("ascii", errors="ignore").strip("\x00").strip()
                                if clean_t:
                                    title = clean_t
                        except Exception:
                            pass

                        size_fmt = "%.1f KB" % (st.st_size / 1024.0)
                        saves_list.append({
                            "engine": "crispy",
                            "engine_label": "Crispy Doom (DOS)",
                            "filename": fname,
                            "path": full_p,
                            "title": title,
                            "current_map": "",
                            "comment": "",
                            "creation_time": creation_time,
                            "size_bytes": st.st_size,
                            "size_fmt": size_fmt,
                            "screenshot": None
                        })
            except Exception:
                pass

    saves_list.sort(key=lambda s: s.get("creation_time", ""), reverse=True)
    return {"returnValue": True, "saves": saves_list, "total_count": len(saves_list)}

def delete_save(file_path):
    if not file_path or not os.path.isfile(file_path):
        return {"returnValue": False, "error": "Plik zapisu nie istnieje: %s" % file_path}
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in [".zds", ".dsg"]:
        return {"returnValue": False, "error": "Niedozwolony typ pliku: %s" % ext}
    try:
        os.remove(file_path)
        return {"returnValue": True, "status": "deleted", "path": file_path}
    except Exception as e:
        return {"returnValue": False, "error": str(e)}

def delete_all_saves(engine):
    if engine not in ["lzdoom", "crispy", "all"]:
        return {"returnValue": False, "error": "Nieprawidlowy silnik: %s" % engine}
    res = list_saves(engine if engine != "all" else None)
    saves = res.get("saves", [])
    deleted = 0
    errors = []
    for s in saves:
        p = s.get("path")
        if p and os.path.isfile(p):
            try:
                os.remove(p)
                deleted += 1
            except Exception as e:
                errors.append(str(e))
    return {"returnValue": True, "deleted_count": deleted, "errors": errors}

def check_storage_tidy():
    status = get_storage_status()
    active_dir = status.get("active_dir")
    active_mode = status.get("active_mode", "none")
    if not active_dir or not os.path.isdir(active_dir) or active_mode not in ["usb", "smb"]:
        return {"returnValue": True, "needs_tidy": False, "reason": "no_external_storage"}

    fs_type, is_ro = get_mount_info(active_dir)
    if is_ro or not test_path_writable(active_dir):
        return {"returnValue": True, "needs_tidy": False, "reason": "read_only"}

    catalog_lookup = build_catalog_lookup()

    STANDARD_IWADS_LOWER = [
        "doom.wad", "doom2.wad", "plutonia.wad", "tnt.wad", "nerve.wad", "masterlevels.wad",
        "heretic.wad", "hexen.wad", "strife0.wad", "chex.wad", "doom1.wad", "freedoom1.wad", "freedoom2.wad", "hacx.wad"
    ]

    candidates = []

    for root, dirs, files in os.walk(active_dir):
        rel_root = os.path.relpath(root, active_dir).replace("\\", "/")
        is_top = (rel_root == ".")

        if not is_top:
            top_sub = rel_root.split("/")[0]
            if top_sub in ["config", "saves"] or top_sub.startswith("."):
                continue

        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext not in [".wad", ".pk3", ".pk7", ".ipk3", ".zip"]:
                continue

            full_p = os.path.join(root, f)
            rel_p = f if is_top else (rel_root + "/" + f)
            f_lower = f.lower()

            meta = catalog_lookup.get(rel_p.lower()) or catalog_lookup.get(f_lower) or catalog_lookup.get(os.path.splitext(f_lower)[0]) or {}
            inspected = inspect_doom_file(full_p)

            target_cat = meta.get("category")
            if not target_cat:
                if f_lower in STANDARD_IWADS_LOWER or inspected.get("category") == "iwads":
                    target_cat = "iwad"
                elif inspected.get("is_tc") or inspected.get("category") == "megawads":
                    target_cat = "megawad"
                elif inspected.get("category") == "soundpacks":
                    target_cat = "soundpack"
                else:
                    target_cat = "mod"

            target_folder = "mods"
            reason = "Modyfikacja rozgrywki"
            if target_cat == "iwad":
                target_folder = "iwads"
                reason = "Gra bazowa (IWAD)"
            elif target_cat == "megawad":
                target_folder = "megawads"
                reason = "Kampania / Megawad"
            elif target_cat == "soundpack":
                target_folder = "sound-packs"
                reason = "Pakiet dźwiękowy"

            current_folder = "" if is_top else rel_root.split("/")[0]
            if is_top or (current_folder != target_folder and not (target_cat == "megawad" and current_folder == "mods" and inspected.get("is_tc"))):
                dst_rel = target_folder + "/" + f
                candidates.append({
                    "filename": f,
                    "src_rel": rel_p,
                    "dst_rel": dst_rel,
                    "target_folder": target_folder,
                    "current_folder": current_folder if current_folder else "(katalog główny)",
                    "reason": reason,
                    "title": meta.get("title") or os.path.splitext(f)[0].replace("_", " ").title()
                })

    return {
        "returnValue": True,
        "needs_tidy": len(candidates) > 0,
        "count": len(candidates),
        "candidates": candidates,
        "active_dir": active_dir
    }

def execute_storage_tidy():
    check = check_storage_tidy()
    if not check.get("returnValue") or not check.get("needs_tidy"):
        return {"returnValue": True, "success": True, "moved_count": 0, "moved_items": [], "message": "Brak plików do uporządkowania"}

    active_dir = check.get("active_dir")
    candidates = check.get("candidates", [])
    moved = []
    errors = []

    for c in candidates:
        src_full = os.path.join(active_dir, c["src_rel"].replace("/", os.sep))
        dst_folder = os.path.join(active_dir, c["target_folder"])
        dst_full = os.path.join(active_dir, c["dst_rel"].replace("/", os.sep))

        if not os.path.isfile(src_full):
            continue

        c["file"] = c["filename"]
        c["from"] = "DOOM_LG/" + c["src_rel"]
        c["to"] = "DOOM_LG/" + c["dst_rel"]

        try:
            if not os.path.isdir(dst_folder):
                os.makedirs(dst_folder)

            if os.path.exists(dst_full):
                if os.path.getsize(src_full) == os.path.getsize(dst_full):
                    os.remove(src_full)
                    moved.append(c)
                else:
                    base, ext = os.path.splitext(c["filename"])
                    alt_dst = os.path.join(dst_folder, base + "_copy" + ext)
                    shutil.move(src_full, alt_dst)
                    c["dst_rel"] = c["target_folder"] + "/" + base + "_copy" + ext
                    c["to"] = "DOOM_LG/" + c["dst_rel"]
                    moved.append(c)
            else:
                shutil.move(src_full, dst_full)
                moved.append(c)

            comp_list = []
            src_dir = os.path.dirname(src_full)
            base_name = os.path.splitext(c["filename"])[0]
            for ext in [".txt", ".deh", ".cfg", ".bex"]:
                comp_src = os.path.join(src_dir, base_name + ext)
                comp_dst = os.path.join(dst_folder, base_name + ext)
                if os.path.isfile(comp_src) and not os.path.exists(comp_dst):
                    try:
                        shutil.move(comp_src, comp_dst)
                        comp_list.append(base_name + ext)
                    except Exception:
                        pass
            c["companions"] = comp_list
        except Exception as e:
            errors.append({"file": c["filename"], "error": str(e)})

    return {
        "returnValue": True,
        "success": True,
        "moved_count": len(moved),
        "moved_items": moved,
        "errors": errors
    }

def get_storage_sig():
    active_dir = ""
    mode = "none"
    try:
        if os.path.islink(ACTIVE_SYMLINK) or os.path.isdir(ACTIVE_SYMLINK):
            real_p = os.path.realpath(ACTIVE_SYMLINK)
            if os.path.isdir(real_p):
                active_dir = real_p
                if real_p.startswith(SMB_MNT):
                    mode = "smb"
                elif "/usb/" in real_p or real_p.startswith("/tmp/usb"):
                    mode = "usb"
                else:
                    mode = "local"
    except Exception:
        pass

    entries = []
    if active_dir and os.path.isdir(active_dir):
        skip_dirs = set(["config", "saves", "timidity", "doom1-music", "doom2-music"])
        try:
            for root, dirs, files in os.walk(active_dir):
                dirs[:] = sorted([d for d in dirs if d.lower() not in skip_dirs])
                rel_root = os.path.relpath(root, active_dir).replace("\\", "/")
                for f in sorted(files):
                    if f.endswith(".part") or f.endswith(".txt") or f.endswith(".bak"):
                        continue
                    fp = os.path.join(root, f)
                    try:
                        st = os.stat(fp)
                        rel_f = f if rel_root == "." else (rel_root + "/" + f)
                        entries.append("%s:%d" % (rel_f, int(st.st_size)))
                    except Exception:
                        pass
        except Exception:
            pass

    sig_str = "%s|%s|%d|%s" % (mode, active_dir, len(entries), ",".join(entries))
    return {"returnValue": True, "active_mode": mode, "active_dir": active_dir, "sig": sig_str}

if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "status"

    if action == "status_sig":
        print(json.dumps(get_storage_sig()))
    elif action in ["status", "check"]:
        print(json.dumps(get_storage_status()))
    elif action in ["scan_net", "scan_network"]:
        print(json.dumps(scan_network_smb()))
    elif action in ["list_saves", "saves"]:
        eng = sys.argv[2] if len(sys.argv) > 2 else None
        print(json.dumps(list_saves(eng)))
    elif action in ["delete_save"]:
        p = sys.argv[2] if len(sys.argv) > 2 else ""
        print(json.dumps(delete_save(p)))
    elif action in ["delete_all_saves"]:
        eng = sys.argv[2] if len(sys.argv) > 2 else "all"
        print(json.dumps(delete_all_saves(eng)))
    elif action in ["mount", "mount_smb"]:
        host = sys.argv[2] if len(sys.argv) > 2 else ""
        share = sys.argv[3] if len(sys.argv) > 3 else ""
        user = sys.argv[4] if len(sys.argv) > 4 else ""
        password = sys.argv[5] if len(sys.argv) > 5 else ""
        subdir = sys.argv[6] if len(sys.argv) > 6 else "doom"
        automount = sys.argv[7] if len(sys.argv) > 7 else None
        print(json.dumps(mount_smb(host, share, user, password, subdir, automount)))
    elif action in ["automount", "set_automount"]:
        enable = (sys.argv[2] in ["1", "true", "True", "yes"]) if len(sys.argv) > 2 else False
        host = sys.argv[3] if len(sys.argv) > 3 else ""
        share = sys.argv[4] if len(sys.argv) > 4 else ""
        user = sys.argv[5] if len(sys.argv) > 5 else ""
        password = sys.argv[6] if len(sys.argv) > 6 else ""
        subdir = sys.argv[7] if len(sys.argv) > 7 else "doom"
        print(json.dumps(set_automount(enable, host, share, user, password, subdir)))
    elif action in ["list_remote_shares", "list_shares", "shares"]:
        target_ip = sys.argv[2] if len(sys.argv) > 2 else ""
        user = sys.argv[3] if len(sys.argv) > 3 else ""
        password = sys.argv[4] if len(sys.argv) > 4 else ""
        print(json.dumps(list_remote_shares(target_ip, user, password)))
    elif action in ["check_auth", "check_share_auth"]:
        target_ip = sys.argv[2] if len(sys.argv) > 2 else ""
        target_share = sys.argv[3] if len(sys.argv) > 3 else ""
        print(json.dumps(check_share_auth(target_ip, target_share)))
    elif action in ["unmount", "umount", "unmount_smb"]:
        print(json.dumps(unmount_smb()))
    elif action in ["delete_smb", "forget_smb", "remove_smb"]:
        print(json.dumps(delete_smb()))
    elif action in ["init_usb", "usb_init"]:
        usb_path = sys.argv[2] if len(sys.argv) > 2 else ""
        print(json.dumps(init_usb(usb_path)))
    elif action in ["reset_factory", "factory_reset"]:
        target = sys.argv[2] if len(sys.argv) > 2 else None
        print(json.dumps(reset_factory(target)))
    elif action in ["catalog", "fetch_catalog"]:
        target_url = sys.argv[2] if len(sys.argv) > 2 else None
        print(json.dumps(fetch_catalog(target_url)))
    elif action in ["get_catalog_url", "catalog_url"]:
        print(json.dumps({"returnValue": True, "url": get_catalog_url(), "is_default": (get_catalog_url() == DEFAULT_CATALOG_URL)}))
    elif action in ["set_catalog_url"]:
        new_url = sys.argv[2] if len(sys.argv) > 2 else ""
        print(json.dumps(set_catalog_url(new_url)))
    elif action in ["download", "download_package"]:
        url = sys.argv[2] if len(sys.argv) > 2 else ""
        target_sub = sys.argv[3] if len(sys.argv) > 3 else ""
        is_zip = sys.argv[4] if len(sys.argv) > 4 else False
        pkg_id = sys.argv[5] if len(sys.argv) > 5 else ""
        total_bytes = sys.argv[6] if len(sys.argv) > 6 else 0
        print(json.dumps(download_package(url, target_sub, is_zip, pkg_id, total_bytes)))
    elif action in ["dl_progress", "download_progress"]:
        pkg_id = sys.argv[2] if len(sys.argv) > 2 else ""
        print(json.dumps(get_download_progress(pkg_id)))
    elif action in ["delete_pkg", "delete_package"]:
        target_sub = sys.argv[2] if len(sys.argv) > 2 else ""
        print(json.dumps(delete_package(target_sub)))
    elif action in ["scaffold", "scaffold_structure", "init_structure"]:
        target = sys.argv[2] if len(sys.argv) > 2 else ""
        if not target:
            if os.path.islink(ACTIVE_SYMLINK) or os.path.isdir(ACTIVE_SYMLINK):
                target = os.path.realpath(ACTIVE_SYMLINK)
        if target:
            if not os.path.isdir(target):
                try: os.makedirs(target)
                except Exception: pass
            if os.path.isdir(target):
                scaffold_doom_structure(target)
                print(json.dumps({"returnValue": True, "path": target}))
            else:
                print(json.dumps({"returnValue": False, "error": "Nie udało się utworzyć folderu: %s" % target}))
        else:
            print(json.dumps({"returnValue": False, "error": "Brak aktywnego folderu pamięci"}))
    elif action in ["check_tidy", "tidy_check"]:
        print(json.dumps(check_storage_tidy()))
    elif action in ["execute_tidy", "tidy_storage", "tidy_execute"]:
        print(json.dumps(execute_storage_tidy()))
    else:
        print(json.dumps({"returnValue": False, "error": "Nieznana akcja: %s" % action}))
