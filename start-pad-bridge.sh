#!/bin/sh
APP_DIR="/media/developer/apps/usr/palm/applications/io.github.pajretx.doomlauncher"
if [ -f /tmp/doom-pad-bridge.pid ]; then
  OLD=$(cat /tmp/doom-pad-bridge.pid 2>/dev/null)
  [ -n "$OLD" ] && kill "$OLD" 2>/dev/null
  rm -f /tmp/doom-pad-bridge.pid
fi
killall pad-reader 2>/dev/null
chmod +x "$APP_DIR/pad-reader" 2>/dev/null
/sbin/start-stop-daemon -S -b -m -p /tmp/doom-pad-bridge.pid -x /usr/bin/node -- "$APP_DIR/pad-bridge.js"
echo '{"ok":true}'
