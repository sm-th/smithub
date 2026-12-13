#!/bin/sh
# Run scripts/push-activity.sh every minute on this Mac with launchd, or stop doing so.
#
#   scripts/install-push.sh <instance>        # install and start
#   scripts/install-push.sh --remove          # stop and remove
#
# Output goes to ~/Library/Logs/smithub-push.log.
set -eu

label=xyz.smithub.push
plist=$HOME/Library/LaunchAgents/$label.plist

if [ "${1:-}" = "--remove" ]; then
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  rm -f "$plist"
  echo "removed $label"
  exit 0
fi

instance=${1:?usage: install-push.sh <instance> | --remove}
# launchd runs a copy, so the job does not depend on this checkout or Nix store path staying.
support="$HOME/Library/Application Support/smithub"
mkdir -p "$support"
install -m 755 "$(dirname "$0")/push-activity.sh" "$support/push-activity.sh"
script=$support/push-activity.sh
log=$HOME/Library/Logs/smithub-push.log

# Overrides given at install time go into the job's environment.
env=""
for name in AW_SYNC AW_SYNC_DIR SMITHUB_DATA_DIR; do
  value=$(printenv "$name" || true)
  [ -n "$value" ] && env="$env<key>$name</key><string>$value</string>"
done

mkdir -p "$HOME/Library/LaunchAgents"
cat > "$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key>
  <array><string>/bin/sh</string><string>$script</string><string>$instance</string></array>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin:$HOME/.nix-profile/bin:/etc/profiles/per-user/$(id -un)/bin:/run/current-system/sw/bin</string>$env</dict>
  <key>StartInterval</key><integer>60</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$log</string>
  <key>StandardErrorPath</key><string>$log</string>
</dict>
</plist>
EOF

launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$plist"
echo "installed $label: pushes to the Lima instance $instance every minute; log in $log"
