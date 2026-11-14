#!/bin/sh
# ===================================================================
# launch.sh - DOOM Launcher Backend for LG webOS TV
#
# Prepares configuration files and starts Crispy Doom or LZDoom
# via Luna Application Manager.
# ===================================================================

# Dynamic storage resolution
DOOM_DIR=""
if [ -d /media/developer/doom_active ]; then
  DOOM_DIR="/media/developer/doom_active"
elif [ -d /media/developer/doom_smb/doom ]; then
  DOOM_DIR="/media/developer/doom_smb/doom"
elif [ -d /media/developer/doom_smb ]; then
  DOOM_DIR="/media/developer/doom_smb"
elif [ -d /media/developer/roms/doom ]; then
  DOOM_DIR="/media/developer/roms/doom"
elif [ -d /media/developer/roms ]; then
  DOOM_DIR="/media/developer/roms"
else
  for u in /media/usb/* /tmp/usb/*; do
    if [ -d "$u/DOOM_LG" ]; then DOOM_DIR="$u/DOOM_LG"; break; fi
    if [ -d "$u/doom" ]; then DOOM_DIR="$u/doom"; break; fi
  done
fi
[ -n "$DOOM_DIR" ] || DOOM_DIR="/media/developer/apps/usr/palm/applications/com.doom.launcher/wads"

APP_ROOT="/media/developer/apps/usr/palm/applications/com.doom.launcher"
FACTORY_CONF="$APP_ROOT/factory_defaults"
INTERNAL_CONF="$APP_ROOT/internal_config"

CONF_DIR="$DOOM_DIR/config"
CR_CONF_DIR="$CONF_DIR/crispy"
LZ_CONF_DIR="$CONF_DIR/lzdoom"
LOG_FILE="$CONF_DIR/launcher.log"

log() {
  local ts=$(date '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo "timestamp")
  echo "[$ts] $*" >> "$LOG_FILE" 2>/dev/null
  echo "[$ts] $*"
}

# Default parameters
ENGINE="lzdoom"
IWAD="DOOM.WAD"
MEGAWAD=""
MUSIC="sc55"
SFX="classic"
RES="720p"
FILTER="none"
DYNLIGHTS="1"
EXTRAFX="1"
VSYNC="1"
WIDE="1"
MODS=""
CR_UNCAPPED="1"
CR_BLOOD="1"
CR_CORPSES="1"
CR_HUD="1"
CR_FULLSND="1"
CR_WIDE="1"
DRY_RUN="0"

CLEAN_RAM_TARGETS=""

# Parse arguments
while [ $# -gt 0 ]; do
  case "$1" in
    --storage-status)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py status
      exit 0
      ;;
    --smb-mount)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py mount "$2" "$3" "$4" "$5" "$6" "$7"
      exit 0
      ;;
    --smb-automount)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py automount "$2" "$3" "$4" "$5" "$6" "$7"
      exit 0
      ;;
    --smb-unmount)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py unmount
      exit 0
      ;;
    --usb-init)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py init_usb "$2"
      exit 0
      ;;
    --check-ram)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/ram_guard.py check
      exit 0
      ;;
    --reset-factory-config)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py reset_factory
      exit 0
      ;;
    --fetch-catalog)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py catalog
      exit 0
      ;;
    --download-package)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py download "$2" "$3" "$4"
      exit 0
      ;;
    --delete-package)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py delete_pkg "$2"
      exit 0
      ;;
    --scan-network)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py scan_net
      exit 0
      ;;
    --list-saves)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py list_saves "$2"
      exit 0
      ;;
    --delete-save)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py delete_save "$2"
      exit 0
      ;;
    --delete-all-saves)
      python /media/developer/apps/usr/palm/applications/com.doom.launcher/storage_guard.py delete_all_saves "$2"
      exit 0
      ;;
    --clean-ram)
      CLEAN_RAM_TARGETS="$2"
      shift 2
      if [ $# -eq 0 ]; then
        python /media/developer/apps/usr/palm/applications/com.doom.launcher/ram_guard.py clean "$CLEAN_RAM_TARGETS"
        exit 0
      fi
      ;;
    --close-launcher)
      if [ -f /tmp/doom-return-watchdog.pid ]; then
        OLD_WD=$(cat /tmp/doom-return-watchdog.pid 2>/dev/null)
        [ -n "$OLD_WD" ] && kill "$OLD_WD" 2>/dev/null
        rm -f /tmp/doom-return-watchdog.pid
      fi
      luna-send -n 1 luna://com.webos.applicationManager/closeByAppId '{"id":"com.doom.launcher"}'
      exit 0
      ;;
    --engine) ENGINE="$2"; shift 2 ;;
    --iwad) IWAD="$2"; shift 2 ;;
    --megawad) MEGAWAD="$2"; shift 2 ;;
    --music) MUSIC="$2"; shift 2 ;;
    --sfx) SFX="$2"; shift 2 ;;
    --res) RES="$2"; shift 2 ;;
    --filter) FILTER="$2"; shift 2 ;;
    --dynlights) DYNLIGHTS="$2"; shift 2 ;;
    --extrafx) EXTRAFX="$2"; shift 2 ;;
    --vsync) VSYNC="$2"; shift 2 ;;
    --wide) WIDE="$2"; shift 2 ;;
    --mods) MODS="$2"; shift 2 ;;
    --cr-uncapped) CR_UNCAPPED="$2"; shift 2 ;;
    --cr-blood) CR_BLOOD="$2"; shift 2 ;;
    --cr-corpses) CR_CORPSES="$2"; shift 2 ;;
    --cr-hud) CR_HUD="$2"; shift 2 ;;
    --cr-fullsnd) CR_FULLSND="$2"; shift 2 ;;
    --cr-wide) CR_WIDE="$2"; shift 2 ;;
    --dry-run) DRY_RUN="1"; shift 1 ;;
    *) shift 1 ;;
  esac
done

mkdir -p "$CONF_DIR" "$CR_CONF_DIR" "$LZ_CONF_DIR" 2>/dev/null

# Auto-migrate legacy root crispy configs if present
if [ -f "$CONF_DIR/crispy-doom.cfg" ] && [ ! -f "$CR_CONF_DIR/crispy-doom.cfg" ]; then
  cp -n "$CONF_DIR/crispy-doom.cfg" "$CR_CONF_DIR/" 2>/dev/null
  cp -n "$CONF_DIR/default.cfg" "$CR_CONF_DIR/" 2>/dev/null
  cp -n "$CONF_DIR/iwad.txt" "$CR_CONF_DIR/" 2>/dev/null
  cp -n "$CONF_DIR/extra.txt" "$CR_CONF_DIR/" 2>/dev/null
fi

# Seed missing config files from factory_defaults
if [ ! -f "$CR_CONF_DIR/crispy-doom.cfg" ] && [ -f "$FACTORY_CONF/crispy/crispy-doom.cfg" ]; then
  cp -n "$FACTORY_CONF/crispy/crispy-doom.cfg" "$CR_CONF_DIR/" 2>/dev/null
  cp -n "$FACTORY_CONF/crispy/default.cfg" "$CR_CONF_DIR/" 2>/dev/null
fi
if [ ! -f "$LZ_CONF_DIR/lzdoom.ini" ] && [ -f "$FACTORY_CONF/lzdoom/lzdoom.ini" ]; then
  cp -n "$FACTORY_CONF/lzdoom/lzdoom.ini" "$LZ_CONF_DIR/" 2>/dev/null
fi
log "=== Żądanie startu DOOM: engine=$ENGINE, iwad=$IWAD, megawad=$MEGAWAD, dry_run=$DRY_RUN ==="

if [ -n "$CLEAN_RAM_TARGETS" ]; then
  log "Optymalizacja RAM: zamykanie aplikacji [$CLEAN_RAM_TARGETS] i zrzucanie pamieci podrecznej..."
  python /media/developer/apps/usr/palm/applications/com.doom.launcher/ram_guard.py clean "$CLEAN_RAM_TARGETS" >> "$LOG_FILE" 2>&1
fi

# Helper to update key=value in an ini file safely over CIFS
update_ini_kv() {
  local file="$1"
  local key="$2"
  local val="$3"

  if [ -f "$file" ]; then
    if grep -q "^${key}=" "$file" 2>/dev/null; then
      sed "s|^${key}=.*|${key}=${val}|" "$file" > /tmp/doom_sed.tmp && cp /tmp/doom_sed.tmp "$file"
    else
      echo "${key}=${val}" >> "$file"
    fi
    rm -f /tmp/doom_sed.tmp
  fi
}

# Helper to update key <whitespace> value in crispy cfg file safely over CIFS
update_cfg_kv() {
  local file="$1"
  local key="$2"
  local val="$3"

  if [ -f "$file" ]; then
    if grep -q "^${key}[[:space:]]" "$file" 2>/dev/null; then
      sed "s|^${key}[[:space:]].*|${key}           ${val}|" "$file" > /tmp/doom_sed.tmp && cp /tmp/doom_sed.tmp "$file"
    else
      echo "${key}           ${val}" >> "$file"
    fi
    rm -f /tmp/doom_sed.tmp
  fi
}

# Helper to resolve relative or absolute wad/mod path inside DOOM_DIR
resolve_doom_path() {
  case "$1" in
    /*) echo "$1" ;;
    *) echo "$DOOM_DIR/$1" ;;
  esac
}

append_megawads_to_file() {
  local target="$1"
  if [ -z "$MEGAWAD" ]; then return; fi
  local old_ifs="$IFS"
  IFS=";|,"
  for f in $MEGAWAD; do
    f=$(echo "$f" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')
    if [ -n "$f" ]; then
      local full=$(resolve_doom_path "$f")
      echo "$(quote_path_for_file_arg "$full")" >> "$target"
      log "  Dodano megawad/PWAD: $full"
    fi
  done
  IFS="$old_ifs"
}

# Helper: format a path for the engine's -file list.
# Note: crispy-main and lzdoom-main pass each line directly to execv() argv[],
# so lines must NOT be wrapped in literal shell quotes.
quote_path_for_file_arg() {
  printf '%s' "$1"
}

if [ "$ENGINE" = "crispy" ]; then
  # 1. Write iwad.txt
  log "Konfiguracja Crispy Doom: iwad=$IWAD"
  echo "$IWAD" > "$CR_CONF_DIR/iwad.txt"

  # 2. Write extra.txt (Perkristian HQ SFX przed megawadami, zeby nie nadpisywal wlasnych dzwiekow moda)
  EXTRA_TXT="$CR_CONF_DIR/extra.txt"
  echo "# Generated by DOOM Launcher" > "$EXTRA_TXT"

  if [ "$SFX" = "pk_hq" ]; then
    echo "$DOOM_DIR/mods/pk_doom_sfx_20120224.wad" >> "$EXTRA_TXT"
    log "  Dodano Perkristian HQ SFX do extra.txt"
  fi

  append_megawads_to_file "$EXTRA_TXT"

  # 3. Update default.cfg + crispy-doom.cfg
  CR_CFG="$CR_CONF_DIR/crispy-doom.cfg"
  CR_DEF_CFG="$CR_CONF_DIR/default.cfg"
  CR_TIMIDITY_CFG="$DOOM_DIR/music-packs/timidity/freepats-tv.cfg"

  if [ -f "$CR_DEF_CFG" ]; then
    cp "$CR_DEF_CFG" "${CR_DEF_CFG}.bak" 2>/dev/null
  fi

  if [ -f "$CR_CFG" ]; then
    cp "$CR_CFG" "${CR_CFG}.bak" 2>/dev/null
    update_cfg_kv "$CR_CFG" "crispy_uncapped" "$CR_UNCAPPED"
    update_cfg_kv "$CR_CFG" "crispy_coloredblood" "$CR_BLOOD"
    update_cfg_kv "$CR_CFG" "crispy_flipcorpses" "$CR_CORPSES"
    update_cfg_kv "$CR_CFG" "crispy_coloredhud" "$CR_HUD"
    update_cfg_kv "$CR_CFG" "crispy_soundfull" "$CR_FULLSND"
    update_cfg_kv "$CR_CFG" "crispy_widescreen" "$CR_WIDE"

    # Autoload directory (BUG: NAS cfg had a broken path without the slash:
    # .../com.crispy.doomautoload). Point it at the app's own autoload dir.
    CR_AUTOLOAD="/media/developer/apps/usr/palm/applications/com.crispy.doom/autoload"
    update_cfg_kv "$CR_CFG" "autoload_path" "\"$CR_AUTOLOAD\""

    # Cleanup misplaced snd_musicdevice from crispy-doom.cfg (belongs in default.cfg)
    if grep -q "^snd_musicdevice[[:space:]]" "$CR_CFG" 2>/dev/null; then
      grep -v "^snd_musicdevice[[:space:]]" "$CR_CFG" > /tmp/doom_sed.tmp && cp /tmp/doom_sed.tmp "$CR_CFG"
      rm -f /tmp/doom_sed.tmp
    fi

    # Music source: sc55 (OGG pack) / opl (FM) / default (megawad/TC built-in).
    # snd_musicdevice lives in default.cfg: 3 = Sound Blaster (OPL3 FM), 8 = General MIDI (SDL_mixer).
    case "$MUSIC" in
      sc55)
        update_cfg_kv "$CR_CFG" "music_pack_path" "\"$DOOM_DIR/music-packs\""
        update_cfg_kv "$CR_CFG" "timidity_cfg_path" "\"$CR_TIMIDITY_CFG\""
        update_cfg_kv "$CR_DEF_CFG" "snd_musicdevice" "8"
        log "  Muzyka: Roland SC-55 (pak OGG z $DOOM_DIR/music-packs + TiMidity freepats)"
        ;;
      opl)
        update_cfg_kv "$CR_CFG" "music_pack_path" "\"\""
        update_cfg_kv "$CR_DEF_CFG" "snd_musicdevice" "3"
        log "  Muzyka: OPL3 FM (snd_musicdevice=3 w default.cfg, bez paka OGG)"
        ;;
      default|custom)
        update_cfg_kv "$CR_CFG" "music_pack_path" "\"\""
        update_cfg_kv "$CR_CFG" "timidity_cfg_path" "\"$CR_TIMIDITY_CFG\""
        update_cfg_kv "$CR_DEF_CFG" "snd_musicdevice" "8"
        log "  Muzyka: domyslna gry/moda (snd_musicdevice=8 + TiMidity freepats, bez paka OGG)"
        ;;
      *)
        update_cfg_kv "$CR_CFG" "music_pack_path" "\"\""
        update_cfg_kv "$CR_CFG" "timidity_cfg_path" "\"$CR_TIMIDITY_CFG\""
        update_cfg_kv "$CR_DEF_CFG" "snd_musicdevice" "8"
        log "  Muzyka: nieznany tryb '$MUSIC' -> domyslna gry/moda (TiMidity)"
        ;;
    esac
  fi

  TARGET_APP="com.crispy.doom"

else
  # Engine: LZDoom
  log "Konfiguracja LZDoom: iwad=$IWAD"
  echo "$IWAD" > "$LZ_CONF_DIR/iwad.txt"

  # Wykryj Total Conversion (Castlevania, Ashes, Pirate Doom)
  IS_TC=0
  case "$MEGAWAD" in
    *[Cc]astlevania*|*[Aa]shes*|*[Pp]irate*)
      IS_TC=1
      log "  Wykryto Total Conversion ($MEGAWAD)"
      ;;
  esac

  # 2. Write mods.txt
  MODS_TXT="$LZ_CONF_DIR/mods.txt"
  echo "# Generated by DOOM Launcher" > "$MODS_TXT"

  if [ "$IS_TC" -eq 1 ]; then
    # Total Conversions: wlasne sprajty, bronie, dzwieki i mechaniki.
    # Wszelkie mody rozgrywki/wizualne i generyczne paki SFX musza byc pominiete.
    log "  Total Conversion: blokowanie modow rozgrywki (brutal/voxel/smooth/dhtp) oraz generycznego SFX"
    append_megawads_to_file "$MODS_TXT"
  else
    # 2a. Globalne audio podstawowe (musi byc przed megawadami)
    if [ "$SFX" = "pk_hq" ]; then
      echo "$DOOM_DIR/mods/pk_doom_sfx_20120224.wad" >> "$MODS_TXT"
      log "  Dodano Perkristian HQ SFX do mods.txt"
    fi

    # 2b. Megawad / PWAD
    append_megawads_to_file "$MODS_TXT"

    # 2c. Mody rozgrywki i wizualne z obsluga wzajemnego wykluczenia (brutal vs voxel/smooth)
    case "$MODS" in
      *brutal*)
        echo "$DOOM_DIR/mods/brutalv21.pk3" >> "$MODS_TXT"
        log "  Dodano Brutal Doom v21 (pomijam voxel i smooth ze wzgledu na konflikt DECORATE)"
        ;;
      *)
        case "$MODS" in
          *voxel*)
            if [ "$IWAD" = "DOOM.WAD" ]; then
              echo "$DOOM_DIR/mods/cheello_voxels_v1.pk3" >> "$MODS_TXT"
            else
              echo "$DOOM_DIR/mods/cheello_voxels_v2_1.pk3" >> "$MODS_TXT"
            fi
            log "  Dodano Voxel Doom"
            ;;
        esac

        case "$MODS" in
          *smooth*)
            echo "$DOOM_DIR/mods/smoothdoom.pk3" >> "$MODS_TXT"
            log "  Dodano Smooth Doom"
            ;;
        esac
        ;;
    esac

    case "$MODS" in
      *dhtp*)
        echo "$DOOM_DIR/mods/dhtp.pk3" >> "$MODS_TXT"
        log "  Dodano DHTP HD Textures"
        ;;
    esac
  fi

  # ---- LZDoom: tryb muzyki (sc55/opl/default) ----
  # sc55    -> pak OGG z music-packs (aliasy SNDINFO -> .ogg) + FluidSynth fallback (-5)
  # opl     -> syntezator OPL3 FM (snd_mididevice = -3), bez paka OGG
  # default -> muzyka z megawada/moda/IWAD (FluidSynth -5), bez paka OGG
  MUSIC_PACKS_DIR="$DOOM_DIR/music-packs"
  if [ "$IS_TC" -eq 1 ]; then
    # Total Conversions maja wlasny unikalny soundtrack wbudowany w moda
    LZ_MUSIC_DEVICE="-5"
    log "  Muzyka: domyslna sciezka dzwiekowa Total Conversion (FluidSynth -5, bez SC-55)"
  else
    case "$MUSIC" in
      sc55)
        # Wybor paka na podstawie IWAD-a (DOOM.WAD -> doom1; reszta -> doom2)
        case "$IWAD" in
          *[Dd][Oo][Oo][Mm].[Ww][Aa][Dd])
            case "$IWAD" in
              *[Dd][Oo][Oo][Mm]2*|*[Pp][Ll][Uu][Tt][Oo][Nn][Ii][Aa]*|*[Tt][Nn][Tt]*)
                MP_PACK="doom2-music" ;;
              *) MP_PACK="doom1-music" ;;
            esac
            ;;
          *) MP_PACK="doom2-music" ;;
        esac
        MP_PACK_DIR="$MUSIC_PACKS_DIR/$MP_PACK"
        MUSIC_SNDINFO="$MP_PACK_DIR/SNDINFO.txt"
        LZ_MUSIC_DEVICE="-5"
        if [ -d "$MP_PACK_DIR" ]; then
          # Generuj SNDINFO wewnatrz katalogu paka z bezposrednimi nazwami plikow:
          # LZDoom montuje zawartosc katalogu -file w rootcie wirtualnego FS (ns_global),
          # wiec prefix "$MP_PACK/" nie istnieje i powodowal cichy fallback na FluidSynth.
          {
            echo "// Auto-generowane przez DOOM Launcher - aliasy muzyki OGG"
            echo "// pak: $MP_PACK"
            for f in "$MP_PACK_DIR"/*.ogg; do
              [ -f "$f" ] || continue
              base=$(basename "$f" .ogg)
              echo "\$musicalias $base $base.ogg"
            done
          } > "$MUSIC_SNDINFO" 2>/dev/null
          MP_ALIAS_COUNT=$(grep -c '^\$musicalias' "$MUSIC_SNDINFO" 2>/dev/null)
          [ -n "$MP_ALIAS_COUNT" ] || MP_ALIAS_COUNT=0
          if [ "$MP_ALIAS_COUNT" -gt 0 ]; then
            # Podaj sam katalog paka przez -file (zawiera zarowno .ogg jak i SNDINFO.txt)
            echo "$MP_PACK_DIR" >> "$MODS_TXT"
            log "  Muzyka: Roland SC-55 (pak OGG '$MP_PACK', $MP_ALIAS_COUNT aliasow)"
          else
            log "  OSTRZEZENIE: brak plikow .ogg w $MP_PACK_DIR - pomijam pak OGG"
          fi
        else
          log "  OSTRZEZENIE: katalog paka muzyki nie istnieje: $MP_PACK_DIR"
        fi
        ;;
      opl)
        LZ_MUSIC_DEVICE="-3"
        log "  Muzyka: OPL3 FM (snd_mididevice=-3, bez paka OGG)"
        ;;
      default|custom)
        LZ_MUSIC_DEVICE="-5"
        log "  Muzyka: domyslna gry/moda (FluidSynth -5, bez paka OGG)"
        ;;
      *)
        LZ_MUSIC_DEVICE="-5"
        log "  Muzyka: nieznany tryb '$MUSIC' -> domyslnie FluidSynth (-5)"
        ;;
    esac
  fi
  # ---- /LZDoom: tryb muzyki ----

  # 3. Update lzdoom.ini
  LZ_INI="$LZ_CONF_DIR/lzdoom.ini"
  if [ -f "$LZ_INI" ]; then
    cp "$LZ_INI" "${LZ_INI}.bak" 2>/dev/null

    # Resolution
    if [ "$RES" = "1080p" ]; then
      update_ini_kv "$LZ_INI" "vid_defwidth" "1920"
      update_ini_kv "$LZ_INI" "vid_defheight" "1080"
    else
      update_ini_kv "$LZ_INI" "vid_defwidth" "1280"
      update_ini_kv "$LZ_INI" "vid_defheight" "720"
    fi

    # Texture filter (0 = pixel art, 4 = trilinear)
    if [ "$FILTER" = "trilinear" ]; then
      update_ini_kv "$LZ_INI" "gl_texture_filter" "4"
    else
      update_ini_kv "$LZ_INI" "gl_texture_filter" "0"
    fi

    # Dynamic Lights
    if [ "$DYNLIGHTS" = "1" ]; then
      update_ini_kv "$LZ_INI" "gl_lights" "true"
    else
      update_ini_kv "$LZ_INI" "gl_lights" "false"
    fi

    # Bloom & sprite shadows
    if [ "$EXTRAFX" = "1" ]; then
      update_ini_kv "$LZ_INI" "gl_bloom" "true"
      update_ini_kv "$LZ_INI" "r_actorspriteshadow" "1"
    else
      update_ini_kv "$LZ_INI" "gl_bloom" "false"
      update_ini_kv "$LZ_INI" "r_actorspriteshadow" "0"
    fi

    # VSync
    if [ "$VSYNC" = "1" ]; then
      update_ini_kv "$LZ_INI" "vid_vsync" "true"
    else
      update_ini_kv "$LZ_INI" "vid_vsync" "false"
    fi

    # Always modern controls: walk by default, sprint on LT/L3
    update_ini_kv "$LZ_INI" "cl_run" "false"

    # Tryb muzyki: opl -> -3 (OPL3 FM), default/sc55 -> -5 (FluidSynth)
    # Ustawiamy ZAWSZE, aby uniknac pozostawania starej wartosci z poprzedniego uruchomienia.
    [ -n "$LZ_MUSIC_DEVICE" ] || LZ_MUSIC_DEVICE="-5"
    update_ini_kv "$LZ_INI" "snd_mididevice" "$LZ_MUSIC_DEVICE"
    update_ini_kv "$LZ_INI" "fluid_patchset" "lzdoom"
    update_ini_kv "$LZ_INI" "mus_enabled" "true"
  fi

  TARGET_APP="com.lzdoom"
fi

log "Konfiguracja zapisana pomyslnie. Docelowa aplikacja: $TARGET_APP"

if [ "$DRY_RUN" = "1" ]; then
  log "[DRY RUN] Pomijam wywolanie luna-send launch dla $TARGET_APP"
  echo "{\"returnValue\":true,\"status\":\"dry_run_success\",\"targetApp\":\"$TARGET_APP\"}"
  exit 0
fi

# Stop pad-bridge cleanly so game gets exclusive pad control
if [ -f /tmp/doom-pad-bridge.pid ]; then
  PAD_PID=$(cat /tmp/doom-pad-bridge.pid 2>/dev/null)
  [ -n "$PAD_PID" ] && kill "$PAD_PID" 2>/dev/null
  rm -f /tmp/doom-pad-bridge.pid
fi
killall pad-reader 2>/dev/null

# Real launch
log "Wywoluje: luna-send com.webos.applicationManager/launch $TARGET_APP"
luna-send -n 1 luna://com.webos.applicationManager/launch "{\"id\":\"$TARGET_APP\"}" >> "$LOG_FILE" 2>&1

# Auto-return watchdog: wait for game process to start, then when it exits, relaunch DOOM Launcher
if [ -f /tmp/doom-return-watchdog.pid ]; then
  OLD_WD=$(cat /tmp/doom-return-watchdog.pid 2>/dev/null)
  [ -n "$OLD_WD" ] && kill "$OLD_WD" 2>/dev/null
  rm -f /tmp/doom-return-watchdog.pid
fi

(
  echo $$ > /tmp/doom-return-watchdog.pid
  sleep 4
  while pidof lzdoom >/dev/null 2>&1 || pidof crispy-doom >/dev/null 2>&1 || pidof lzdoom-main >/dev/null 2>&1 || pidof crispy-main >/dev/null 2>&1; do
    sleep 1
  done
  rm -f /tmp/doom-return-watchdog.pid
  sleep 1.5

  # Synchronize active configs from USB/SMB to internal backup for offline safety
  if [ -d "$CONF_DIR" ] && [ "$CONF_DIR" != "$INTERNAL_CONF" ]; then
    mkdir -p "$INTERNAL_CONF/crispy" "$INTERNAL_CONF/lzdoom" 2>/dev/null
    [ -f "$CR_CONF_DIR/crispy-doom.cfg" ] && cp -f "$CR_CONF_DIR/crispy-doom.cfg" "$INTERNAL_CONF/crispy/" 2>/dev/null
    [ -f "$CR_CONF_DIR/default.cfg" ] && cp -f "$CR_CONF_DIR/default.cfg" "$INTERNAL_CONF/crispy/" 2>/dev/null
    [ -f "$LZ_CONF_DIR/lzdoom.ini" ] && cp -f "$LZ_CONF_DIR/lzdoom.ini" "$INTERNAL_CONF/lzdoom/" 2>/dev/null
  fi

  echo "[$(date '+%Y-%m-%d %H:%M:%S' 2>/dev/null)] Gra zakonczona. Automatyczny powrot do DOOM Launcher (com.doom.launcher)..." >> "$LOG_FILE" 2>/dev/null
  luna-send -n 1 luna://com.webos.applicationManager/launch '{"id":"com.doom.launcher"}' >> "$LOG_FILE" 2>&1
) >/dev/null 2>&1 &

# Close launcher after launching game
sleep 1
luna-send -n 1 luna://com.webos.applicationManager/closeByAppId '{"id":"com.doom.launcher"}' >> "$LOG_FILE" 2>&1

echo "{\"returnValue\":true,\"status\":\"launched\",\"targetApp\":\"$TARGET_APP\"}"
exit 0
