#!/bin/bash
# ============================================================
#  Patch i_joystick.c dla LG webOS:
#
#  BUG: I_InitGamepad() robi:
#     if (strcmp(joystick_guid, "")) joystick_guid = malloc(...);
#     SDL_JoystickGetGUIDString(guid, joystick_guid, BUF);
#  Przy pierwszym uruchomieniu joystick_guid == "" (literal string),
#  wiec malloc NIE jest wolany, a SDL pisze do pamieci .rodata -> UB/crash.
#  Dodatkowo brak free() przy ponownej inicjalizacji = wyciek.
#
#  FIX: zawsze (re)alokuj wlasciwy bufor, zwalniajac poprzedni jesli byl
#  alokowany. Uzywamy statycznego bufora, wiec nie ma free() i nie ma UB.
#
#  Dodatkowo: DIAG linie zostaja usuniete (przywracamy oryginal).
# ============================================================
set -e

SRC=/home/antigravity/doom-build/crispy-doom/src/i_joystick.c
ORIG=/home/antigravity/doom-build/i_joystick.c.orig

echo "=== 1. przywracam oryginal z backupu ==="
if [ ! -f "$ORIG" ]; then
    echo "BLAD: brak backupu $ORIG"
    exit 1
fi
cp "$ORIG" "$SRC"
echo "OK ($(wc -l < "$SRC") linii)"

echo "=== 2. patch: bezpieczny bufor GUID ==="
python3 - "$SRC" <<'PYEOF'
import sys, re

path = sys.argv[1]
src = open(path, encoding='utf-8').read()

old = """    joystick_index = index;
    gamepad_type = SDL_GameControllerTypeForIndex(index);

    if (strcmp(joystick_guid, ""))
    {
        joystick_guid = malloc(GUID_STRING_BUF_SIZE);
    }

    guid = SDL_JoystickGetDeviceGUID(joystick_index);
    SDL_JoystickGetGUIDString(guid, joystick_guid, GUID_STRING_BUF_SIZE);
"""

new = """    joystick_index = index;
    gamepad_type = SDL_GameControllerTypeForIndex(index);

    // [webOS patch] joystick_guid moze wskazywac na literal "" (pamiec .rodata).
    // SDL_JoystickGetGUIDString() pisze do tego bufora, wiec MUSIMY miec
    // zapisywalna pamiec. Uzywamy statycznego bufora - bez wyciekow,
    // bez UB przy pierwszym uruchomieniu.
    {
        static char guid_buf[GUID_STRING_BUF_SIZE];

        guid = SDL_JoystickGetDeviceGUID(joystick_index);
        SDL_JoystickGetGUIDString(guid, guid_buf, GUID_STRING_BUF_SIZE);
        joystick_guid = guid_buf;
    }
"""

if old not in src:
    print("BLAD: nie znaleziono bloku do podmiany")
    sys.exit(1)

src = src.replace(old, new, 1)
open(path, 'w', encoding='utf-8').write(src)
print("OK - podmieniono blok GUID")
PYEOF

echo "=== 3. weryfikacja ==="
grep -n "guid_buf\|joystick_guid = " "$SRC" | head -20
echo
echo "=== 4. brak DIAG ==="
grep -c "DIAG" "$SRC" || echo "0 (dobrze)"