#!/bin/sh
# webOS Doom SMB Autostart Mount Script
# Symlinked from /var/lib/webosbrew/init.d/95-doom-smb so uninstalling the app disables it.
# Reads credentials from app-local smb.conf (chmod 0600) — no credentials stored in this script.
APP_DIR="/media/developer/apps/usr/palm/applications/io.github.pajretx.doomlauncher"
CONF_FILE="$APP_DIR/smb.conf"

[ -f "$CONF_FILE" ] || exit 0

(
  python - "$CONF_FILE" <<'PY'
import json, os, subprocess, sys, time

conf_file = sys.argv[1]
try:
    with open(conf_file, "r") as f:
        cfg = json.load(f)
except Exception:
    sys.exit(0)

if not cfg.get("automount", False):
    sys.exit(0)

host = str(cfg.get("host", "")).strip()
share = str(cfg.get("share", "")).strip().strip("/\\")
subdir = str(cfg.get("subdir", "DOOM_LG")).strip().strip("/\\")
user = str(cfg.get("user", "")).strip()
password = str(cfg.get("password", "")).strip()
if not host or not share:
    sys.exit(0)

mnt = "/media/developer/doom_smb"
active = "/media/developer/doom_active"
if not os.path.isdir(mnt):
    os.makedirs(mnt)

# Wait up to 60s for network to come up
for _ in range(30):
    try:
        rc = subprocess.call(["ping", "-c", "1", "-W", "2", host],
                             stdout=open(os.devnull, "wb"),
                             stderr=open(os.devnull, "wb"))
        if rc == 0:
            break
    except Exception:
        pass
    time.sleep(2)

# Check if already mounted
already = False
try:
    with open("/proc/mounts", "r") as mf:
        for line in mf:
            parts = line.split()
            if len(parts) > 1 and parts[1] == mnt:
                already = True
                break
except Exception:
    pass

if not already:
    opts = ["iocharset=utf8,noperm,uid=5433,gid=5000,file_mode=0777,dir_mode=0777"]
    if user:
        opts.append("username=" + user)
    else:
        opts.append("guest")
    if password:
        opts.append("password=" + password)
    remote = "//%s/%s" % (host, share)
    for vers in ["3.0", "2.1", "2.0", "1.0"]:
        cmd = ["mount", "-t", "cifs", remote, mnt, "-o", ",".join(opts + ["vers=" + vers])]
        rc = subprocess.call(cmd, stdout=open(os.devnull, "wb"), stderr=open(os.devnull, "wb"))
        if rc == 0:
            break

if os.path.isdir(mnt):
    target = os.path.join(mnt, subdir) if subdir else mnt
    if not os.path.isdir(target):
        target = mnt
    if os.path.islink(active) or os.path.exists(active):
        try:
            os.unlink(active)
        except Exception:
            pass
    try:
        os.symlink(target, active)
    except Exception:
        pass
PY
) >/dev/null 2>&1 &
exit 0
