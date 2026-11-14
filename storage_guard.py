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

APP_DIR = "/media/developer/apps/usr/palm/applications/com.doom.launcher"
SMB_MNT = "/media/developer/doom_smb"
ACTIVE_SYMLINK = "/media/developer/doom_active"
CONF_FILE = os.path.join(APP_DIR, "smb.conf")
JAILS = ["com.crispy.doom", "com.lzdoom", "com.doom.launcher"]
INIT_D_DIR = "/var/lib/webosbrew/init.d"
AUTO_SCRIPT = os.path.join(INIT_D_DIR, "95-doom-smb")
CATALOG_URL = "https://projects.krawczyk.ninja/doom/catalog.json"
CATALOG_CACHE = os.path.join(APP_DIR, "catalog_cache.json")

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
   - mods/   -> Gameplay and graphic mods (.pk3, .wad like Brutal Doom, Voxel Doom)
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

Tutaj umieszczaj mody graficzne, dzwiekowe oraz pakiety rozgrywki (.pk3 i .wad).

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
   - Perkristian HQ SFX (.wad) dziala swietnie w obu silnikach!

W launcherze TV w zakladce GRAJ mozesz jednym kliknieciem aktywowac wykryte mody.
================================================================================
"""

README_MODS_EN = """================================================================================
                       MODS DIRECTORY (DOOM_LG/mods)
================================================================================

Place your gameplay, visual and audio modification files (.pk3 and .wad) here.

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
   - Perkristian HQ SFX (.wad) works seamlessly with both Crispy Doom and LZDoom.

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

def scaffold_doom_structure(target):
    if not target:
        return
    try:
        dirs = ["", "mods", "config", "config/crispy", "config/lzdoom", "saves", "saves/crispy", "saves/lzdoom"]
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
            (os.path.join(target, "mods", "MODY_INSTRUKCJA_PL.txt"), README_MODS_PL),
            (os.path.join(target, "mods", "MODS_README_EN.txt"), README_MODS_EN),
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
            # Only scan top level and mods/ subfolder
            rel = os.path.relpath(root, directory)
            if rel != "." and rel != "mods":
                continue
            for f in files:
                ext = os.path.splitext(f)[1].lower()
                if ext in [".wad", ".pk3", ".pk7", ".ipk3"]:
                    wads.append(f)
    except Exception:
        pass
    return sorted(wads)

def get_device_label(dev_path):
    entry = os.path.basename(dev_path)
    clean_name = entry.replace('_', ' ').replace('-', ' ').strip()
    return clean_name if clean_name else entry

def get_mount_info(path):
    fs_type = "unknown"
    is_ro = False
    try:
        real_p = os.path.realpath(path)
        if os.path.isfile("/proc/mounts"):
            with open("/proc/mounts", "r") as f:
                for line in f:
                    parts = line.strip().split()
                    if len(parts) >= 4:
                        mnt_pt = parts[1]
                        if real_p == mnt_pt or real_p.startswith(mnt_pt.rstrip("/") + "/"):
                            fs_type = parts[2]
                            opts = parts[3].split(",")
                            if "ro" in opts:
                                is_ro = True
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
    search_roots = ["/media/usb", "/tmp/usb", "/mnt/usb"]
    for sroot in search_roots:
        if not os.path.isdir(sroot):
            continue
        try:
            for entry in os.listdir(sroot):
                full = os.path.join(sroot, entry)
                if os.path.isdir(full):
                    fs_type, is_ro = get_mount_info(full)
                    is_writable = (not is_ro) and test_path_writable(full)

                    # Check if mounted or valid mountpoint
                    doom_lg = os.path.join(full, "DOOM_LG")
                    has_doom = os.path.isdir(doom_lg)
                    doom_sub = os.path.join(full, "doom")
                    if not has_doom and os.path.isdir(doom_sub):
                        doom_lg = doom_sub
                        has_doom = True

                    wads = scan_wads(doom_lg) if has_doom else []
                    results.append({
                        "path": full,
                        "name": get_device_label(full),
                        "doom_dir": doom_lg if has_doom else os.path.join(full, "DOOM_LG"),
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
    smb_mounted = is_mounted(SMB_MNT) or is_mounted("/media/developer/roms")
    smb_path = ""
    if is_mounted(SMB_MNT):
        smb_path = SMB_MNT
    elif is_mounted("/media/developer/roms"):
        smb_path = "/media/developer/roms"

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
        elif "smb" in active_dir.lower() or "roms" in active_dir.lower():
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

    wads = scan_wads(active_dir) if active_dir else []
    installed_items = scan_installed(active_dir) if active_dir else []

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
        "installed_items": installed_items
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

def fetch_catalog():
    cmd = ["curl", "-s", "-k", "-m", "6", CATALOG_URL]
    devnull = open(os.devnull, "wb")
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = p.communicate()
        if p.returncode == 0 and out:
            data = json.loads(out.decode("utf-8"))
            try:
                with open(CATALOG_CACHE, "w") as f:
                    f.write(out.decode("utf-8"))
            except Exception:
                pass
            return {"returnValue": True, "source": "online", "catalog": data}
    except Exception:
        pass
    finally:
        devnull.close()

    if os.path.isfile(CATALOG_CACHE):
        try:
            with open(CATALOG_CACHE, "r") as f:
                data = json.load(f)
            return {"returnValue": True, "source": "cached", "catalog": data}
        except Exception:
            pass

    return {"returnValue": False, "error": "Nie udalo sie pobrac katalogu pobieralni."}

def download_package(url, target_subpath, is_zip=False):
    status = get_storage_status()
    active_mode = status.get("active_mode", "none")
    active_dir = status.get("active_dir", "")

    if active_mode not in ["usb", "smb"] or not active_dir or not os.path.isdir(active_dir):
        return {
            "returnValue": False,
            "error": "Pobieranie zablokowane: brak aktywnej pamięci zewnętrznej (USB lub SMB). Podłącz nośnik USB lub skonfiguruj udział SMB w zakładce Ustawienia."
        }

    clean_subpath = target_subpath.strip("/\\")
    full_dest = os.path.join(active_dir, clean_subpath)
    dest_dir = os.path.dirname(full_dest)
    if dest_dir and not os.path.isdir(dest_dir):
        try:
            os.makedirs(dest_dir)
        except Exception as e:
            return {"returnValue": False, "error": "Nie udalo sie utworzyc katalogu %s: %s" % (dest_dir, str(e))}

    is_zip_bool = True if is_zip in [True, 1, "1", "true", "True", "yes"] else False
    tmp_dest = full_dest + ".part"
    if os.path.isfile(tmp_dest):
        try: os.remove(tmp_dest)
        except Exception: pass

    curl_cmd = [
        "curl", "-L", "-k", "--fail", "--retry", "2",
        "--connect-timeout", "10",
        "-o", tmp_dest,
        url
    ]
    devnull = open(os.devnull, "wb")
    rc = 1
    try:
        rc = subprocess.call(curl_cmd, stdout=devnull, stderr=devnull)
    except Exception as ex:
        devnull.close()
        return {"returnValue": False, "error": "Blad polecenia curl: %s" % str(ex)}
    finally:
        devnull.close()

    if rc != 0 or not os.path.isfile(tmp_dest):
        if os.path.isfile(tmp_dest):
            try: os.remove(tmp_dest)
            except Exception: pass
        return {"returnValue": False, "error": "Pobieranie nie powiodlo sie (kod błędu curl: %d)." % rc}

    if is_zip_bool:
        try:
            import zipfile
            extract_target = os.path.dirname(full_dest) or active_dir
            with zipfile.ZipFile(tmp_dest, 'r') as zip_ref:
                zip_ref.extractall(extract_target)
            os.remove(tmp_dest)
        except Exception as e:
            return {"returnValue": False, "error": "Blad rozpakowywania zip: %s" % str(e)}
    else:
        try:
            if os.path.isfile(full_dest):
                os.remove(full_dest)
            os.rename(tmp_dest, full_dest)
        except Exception as e:
            return {"returnValue": False, "error": "Nie udalo sie zapisac pliku: %s" % str(e)}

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
        label = ip
        if ip == "192.168.1.72":
            label = "192.168.1.72 (Unraid / NiNjA)"
        results.append({"ip": ip, "label": label})

    return {"returnValue": True, "local_ip": local_ip, "servers": results}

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

if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "status"

    if action in ["status", "check"]:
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
    elif action in ["unmount", "umount", "unmount_smb"]:
        print(json.dumps(unmount_smb()))
    elif action in ["init_usb", "usb_init"]:
        usb_path = sys.argv[2] if len(sys.argv) > 2 else ""
        print(json.dumps(init_usb(usb_path)))
    elif action in ["reset_factory", "factory_reset"]:
        target = sys.argv[2] if len(sys.argv) > 2 else None
        print(json.dumps(reset_factory(target)))
    elif action in ["catalog", "fetch_catalog"]:
        print(json.dumps(fetch_catalog()))
    elif action in ["download", "download_package"]:
        url = sys.argv[2] if len(sys.argv) > 2 else ""
        target_sub = sys.argv[3] if len(sys.argv) > 3 else ""
        is_zip = sys.argv[4] if len(sys.argv) > 4 else False
        print(json.dumps(download_package(url, target_sub, is_zip)))
    elif action in ["delete_pkg", "delete_package"]:
        target_sub = sys.argv[2] if len(sys.argv) > 2 else ""
        print(json.dumps(delete_package(target_sub)))
    else:
        print(json.dumps({"returnValue": False, "error": "Nieznana akcja: %s" % action}))
