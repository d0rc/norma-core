#!/bin/sh
# Starts the packaged console on a profile of its own, or starts it again, and waits until its agent link answers.
#
#   launch.sh PROFILE_DIR [--restart | --quit] [--sampled] [--window WxH+X+Y] [--port N] [--app "/path/NormaCore Cockpit.app"] [--holding-is-fine]
#
#   --restart   quit the console running on this profile first (only that one: it is found by the profile's own lock)
#   --quit      quit the console running on this profile, and start none: closing its window only hides it (it stays
#               in the tray, answering the link), so a console of your own is put away with this
#   --sampled   also wait until every site's history is sampled (the timeline says "sampling history" until then)
#   --window    the window's outer size and place in screen points, written before the start (a window larger than
#               the screen is clamped by the system)
#   --port      the agent link's port, where 47632 is another console's (COCKPIT_AGENT_PORT)
#
# macOS only: it starts the app with `open -n --env`, clear of whatever the calling shell has set. (The binary run
# straight from a shell works too, as long as COCKPIT_DEV_URL and COCKPIT_STATION are not inherited: with the first
# set the window loads that address in place of the app's own page, and where nothing serves it no call is answered.)
#
# A restart is not free. It turns Motion off on every site (only a person turns it on again), and the console comes
# back with the layout it makes by itself: the layout, the named cameras, the pinned lanes and every kind made with
# component.define are kept in memory only, and so is the list of changes console.restore goes back by. Each site
# also samples its history again (up to a minute and a half on a long recording). Only the sites, what was said of
# each bench and the window's place are kept. So: snapshot.py save before, snapshot.py restore after.
# It refuses to quit or restart while a joint is holding (unless --holding-is-fine): Motion comes back off, and
# servos.release is refused until a person turns it on again.
set -eu
[ $# -ge 1 ] || { sed -n '2,22p' "$0"; exit 2; }
PROFILE=$1; shift
RESTART=0; QUIT=0; SAMPLED=0; WINDOW=; APP=; PORT=; HOLDING_FINE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --restart) RESTART=1 ;;
    --quit) QUIT=1 ;;
    --port) PORT=$2; shift ;;
    --sampled) SAMPLED=1 ;;
    --window) WINDOW=$2; shift ;;
    --app) APP=$2; shift ;;
    --holding-is-fine) HOLDING_FINE=1 ;;
    *) echo "unknown: $1" >&2; exit 2 ;;
  esac
  shift
done
# The window's size and place is checked before anything is quit: a bad one must not leave no console running.
if [ -n "$WINDOW" ] && ! printf '%s' "$WINDOW" | grep -Eq '^[0-9]+x[0-9]+\+-?[0-9]+\+-?[0-9]+$'; then
  echo "--window is WIDTHxHEIGHT+X+Y in screen points, e.g. 1600x1000+40+40" >&2; exit 2
fi
HERE=$(cd "$(dirname "$0")" && pwd)
PACKAGE=${COCKPIT_DIR:-$(cd "$HERE/../../../.." && pwd)}
[ -n "$APP" ] || APP="$PACKAGE/release/mac-arm64/NormaCore Cockpit.app"
[ "$QUIT" -eq 1 ] || [ -d "$APP" ] || { echo "no app at $APP: build it with 'npm run package:dir' in $PACKAGE, or pass --app" >&2; exit 1; }
[ "$QUIT" -eq 1 ] && [ ! -d "$PROFILE" ] && { echo "no console is running on $PROFILE: there is no such folder"; exit 0; }
mkdir -p "$PROFILE"

# The console on this profile, by the lock Chromium keeps in it: a link named host-pid. A crashed console leaves the
# lock behind and its pid may since belong to anything, so the pid counts only if that process is this app.
APP_BINARY=$(basename "$APP" .app)
running() {
  lock=$(readlink "$PROFILE/SingletonLock" 2>/dev/null || true)
  pid=${lock##*-}
  [ -n "$lock" ] && [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null || return 1
  case "$(ps -p "$pid" -o command= 2>/dev/null)" in
    *"$APP_BINARY"*) echo "$pid" ;;
    *) echo "the profile's lock names pid $pid, which is not $APP_BINARY: a stale lock, left alone" >&2; return 1 ;;
  esac
}

PID=$(running || true)
if [ -z "$PID" ] && [ "$QUIT" -eq 1 ]; then
  if [ -e "$PROFILE/agent.json" ]; then
    rm -f "$PROFILE/agent.json"
    echo "no console is running on $PROFILE: the agent.json a killed one left behind is removed"
  else
    echo "no console is running on $PROFILE"
  fi
  exit 0
fi
if [ -n "$PID" ]; then
  if [ "$RESTART" -eq 0 ] && [ "$QUIT" -eq 0 ]; then
    echo "a console is already running on $PROFILE (pid $PID); pass --restart to start it again"
    [ -z "$WINDOW" ] || echo "--window was not used: the window of a running console is not moved" >&2
    if [ "$SAMPLED" -eq 1 ]; then
      exec python3 -I "$HERE/cockpit.py" --profile "$PROFILE" wait --sampled --timeout 150
    fi
    exec python3 -I "$HERE/cockpit.py" --profile "$PROFILE" wait
  fi
  if [ "$HOLDING_FINE" -eq 0 ]; then
    python3 -I - "$HERE" "$PROFILE" <<'EOF' || exit 1
import sys
sys.path.insert(0, sys.argv[1])
from cockpit import Console
answer = Console(sys.argv[2]).call('servos.list', {'detail': 'full'}, timeout=10)
holding = [f"{site['id']}: {bus.get('label') or 'bus ' + bus['serial']}: {[m.get('name') or m['id'] for m in bus['motors'] if m.get('torque')]}"
           for site in (answer.get('result') or {}).get('sites', []) for bus in site['buses'] if any(m.get('torque') for m in bus['motors'])]
if holding:
    sys.exit('joints are holding (' + '; '.join(holding) + '): a console started again has Motion off, and they could not be let go '
             'until a person turns it on again. Bring them to rest and release them first, or pass --holding-is-fine.')
EOF
  fi
  # SIGTERM is the quit Electron takes as a person's quit: the window's place is saved and agent.json is removed on the
  # way out (a killed console leaves a stale agent.json behind).
  kill -TERM "$PID"
  i=0; while kill -0 "$PID" 2>/dev/null; do i=$((i + 1)); [ $i -gt 40 ] && { echo "pid $PID did not quit" >&2; exit 1; }; /bin/sleep 0.5; done
  if [ "$QUIT" -eq 1 ]; then
    echo "the console on $PROFILE has quit"
    exit 0
  fi
fi

if [ -n "$WINDOW" ]; then
  python3 -I - "$PROFILE" "$WINDOW" <<'EOF'
import json, re, sys
w, h, x, y = map(int, re.fullmatch(r'(\d+)x(\d+)\+(-?\d+)\+(-?\d+)', sys.argv[2]).groups())
json.dump({'x': x, 'y': y, 'width': w, 'height': h, 'maximized': False}, open(sys.argv[1] + '/window-state.json', 'w'))
EOF
fi

rm -f "$PROFILE/agent.json"
# An absolute profile path: a relative one is resolved against the app's own working folder.
PROFILE=$(cd "$PROFILE" && pwd)
if [ -n "$PORT" ]; then
  open -n --env COCKPIT_USER_DATA="$PROFILE" --env COCKPIT_AGENT_PORT="$PORT" "$APP"
else
  open -n --env COCKPIT_USER_DATA="$PROFILE" "$APP"
fi
if [ "$SAMPLED" -eq 1 ]; then
  exec python3 -I "$HERE/cockpit.py" --profile "$PROFILE" wait --sampled --timeout 150
fi
exec python3 -I "$HERE/cockpit.py" --profile "$PROFILE" wait
