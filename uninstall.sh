#!/bin/sh
# ===================================================================
# uninstall.sh - webOS Doom Complete Uninstallation & System Cleanup
# Cleanly unmounts network shares, stops processes, removes autostart
# scripts, and deletes all webOS Doom application components from TV.
# Note: External user files (WADs, saves on USB/NAS) are NOT touched.
# ===================================================================
set -e

echo "=== 1. Terminating running Doom and bridge processes ==="
killall -9 crispy-doom crispy-main lzdoom lzdoom-main pad-reader 2>/dev/null || true
pkill -9 -f pad-bridge.js 2>/dev/null || true

echo "=== 2. Unmounting network storage shares (SMB/CIFS) ==="
for j in com.doom.launcher com.crispy.doom com.lzdoom; do
  umount -f "/var/palm/jail/$j/media/developer/roms" 2>/dev/null || true
done
umount -f /media/developer/roms 2>/dev/null || true
umount -f /tmp/doom_smb_mount 2>/dev/null || true

echo "=== 3. Removing boot scripts and temporary artifacts ==="
rm -f /var/lib/webosbrew/init.d/95-doom-smb
rm -rf /tmp/doom* /tmp/check_apps.py 2>/dev/null || true

echo "=== 4. Removing native game engines (Crispy & LZDoom) ==="
rm -rf /media/developer/apps/usr/palm/applications/com.crispy.doom
rm -rf /media/developer/apps/usr/palm/applications/com.lzdoom
rm -rf /media/developer/apps/usr/palm/packages/com.crispy.doom
rm -rf /media/developer/apps/usr/palm/packages/com.lzdoom

echo "=== 5. Removing Doom Launcher application ==="
rm -rf /media/developer/apps/usr/palm/applications/com.doom.launcher
rm -rf /media/developer/apps/usr/palm/packages/com.doom.launcher

echo "=== 6. Refreshing System Application Manager (SAM) ==="
systemctl restart sam 2>/dev/null || true

echo "=== webOS Doom has been completely removed from TV ==="
