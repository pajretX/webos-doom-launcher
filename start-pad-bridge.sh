#!/bin/sh
APP_DIR="/media/developer/apps/usr/palm/applications/com.doom.launcher"
if [ -f /tmp/doom-pad-bridge.pid ]; then
  OLD=$(cat /tmp/doom-pad-bridge.pid 2>/dev/null)
  [ -n "$OLD" ] && kill "$OLD" 2>/dev/null
fi
killall pad-reader 2>/dev/null
chmod +x "$APP_DIR/pad-reader" 2>/dev/null
nohup /usr/bin/node "$APP_DIR/pad-bridge.js" >/dev/null 2>&1 &
echo '{"ok":true}'
