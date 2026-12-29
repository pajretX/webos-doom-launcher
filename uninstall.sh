#!/bin/sh
# Manual cleanup script for webOS Doom Launcher (io.github.pajretx.doomlauncher)
# NOTE: webOS never executes prerm/postrm automatically.
# Run this via SSH if you want to remove the SMB mount, boot hook symlink, and leftover files.

echo "=== 1. Stopping active Doom processes and pad bridge ==="
killall crispy-doom crispy-main lzdoom lzdoom-main pad-reader 2>/dev/null || true
if [ -f /tmp/doom-pad-bridge.pid ]; then
  PAD_PID=$(cat /tmp/doom-pad-bridge.pid 2>/dev/null)
  [ -n "$PAD_PID" ] && kill "$PAD_PID" 2>/dev/null || true
  rm -f /tmp/doom-pad-bridge.pid
fi
if [ -f /tmp/doom-return-watchdog.pid ]; then
  WD_PID=$(cat /tmp/doom-return-watchdog.pid 2>/dev/null)
  [ -n "$WD_PID" ] && kill "$WD_PID" 2>/dev/null || true
  rm -f /tmp/doom-return-watchdog.pid
fi

echo "=== 2. Removing SMB boot hook symlink ==="
rm -f /var/lib/webosbrew/init.d/95-doom-smb

echo "=== 3. Unmounting SMB share and removing active symlink ==="
if [ -L /media/developer/doom_active ]; then
  rm -f /media/developer/doom_active
fi
if grep -qs " /media/developer/doom_smb " /proc/mounts; then
  umount /media/developer/doom_smb 2>/dev/null || umount -l /media/developer/doom_smb 2>/dev/null || true
fi
rmdir /media/developer/doom_smb 2>/dev/null || true

echo "=== 4. Cleaning temporary files ==="
rm -rf /tmp/doom* 2>/dev/null || true

echo "=== 5. Removing application directory (if still present) ==="
rm -rf /media/developer/apps/usr/palm/applications/io.github.pajretx.doomlauncher
rm -rf /media/developer/apps/usr/palm/packages/io.github.pajretx.doomlauncher

echo "=== Cleanup complete ==="
