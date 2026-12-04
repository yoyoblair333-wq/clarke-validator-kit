#!/bin/bash
# Installs glv-autopilot on a validator server. Run from the kit:
#   sudo bash tools/glv-autopilot/install.sh
# It copies two files, writes a config (if none exists), asks for your bot token with the
# input hidden, and installs the systemd unit. It does NOT start the service: you do that
# after the dry run. Re-running it is safe and keeps your config and token.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${GLV_ROOT:-}"                      # tests install into a temporary root
OPT="$ROOT/opt/glv-autopilot"; ETC="$ROOT/etc/glv-autopilot"; UNIT="$ROOT/etc/systemd/system"
[ -n "$ROOT" ] || [ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
umask 077
install -d -m 755 "$OPT"; install -d -m 700 "$ETC"; install -d -m 755 "$UNIT"
install -m 755 "$HERE/glv_autopilot.py" "$OPT/glv_autopilot.py"
install -m 644 "$HERE/../glv-doctor/glv_doctor.py" "$OPT/glv_doctor.py"
if [ ! -e "$ETC/glv-autopilot.ini" ]; then
  install -m 600 "$HERE/glv-autopilot.ini.example" "$ETC/glv-autopilot.ini"
  echo "Wrote $ETC/glv-autopilot.ini"
else
  echo "Kept your existing $ETC/glv-autopilot.ini"
fi
if [ ! -s "$ETC/telegram.token" ]; then
  if [ -n "${GLV_TOKEN_STDIN:-}" ]; then read -r T; else read -rsp 'Paste your bot token from @BotFather (hidden), then Enter: ' T; echo; fi
  [ -n "$T" ] || { echo "No token entered. Run this again when you have it."; exit 1; }
  printf '%s\n' "$T" > "$ETC/telegram.token"; unset T
  chmod 600 "$ETC/telegram.token"; echo "Saved the token to $ETC/telegram.token (mode 600)."
fi
install -m 644 "$HERE/glv-autopilot.service" "$UNIT/glv-autopilot.service"
ln -sf "$OPT/glv_autopilot.py" "$ROOT/usr/local/bin/glv-autopilot" 2>/dev/null || true
[ -n "$ROOT" ] || systemctl daemon-reload
echo "Installed. Next: README steps 3-5 (find-chat, dry run, start)."
