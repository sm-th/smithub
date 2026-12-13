#!/bin/sh
# Push this Mac's ActivityWatch data into a smithub Lima VM: aw-sync writes it to the sync
# folder, then rsync copies the folder into the VM over Lima's SSH. Nothing is read back.
#
#   scripts/push-activity.sh <instance>
#
# Needs ActivityWatch 0.14+ running aw-server-rust. AW_SYNC overrides the aw-sync binary,
# AW_SYNC_DIR the sync folder, SMITHUB_DATA_DIR the VM's services.smithub.dataDir.
set -eu

instance=${1:?usage: push-activity.sh <instance>}
aw_sync=${AW_SYNC:-/Applications/ActivityWatch.app/Contents/Resources/aw-sync}
sync_dir=${AW_SYNC_DIR:-$HOME/ActivityWatchSync}
data_dir=${SMITHUB_DATA_DIR:-/var/lib/smithub}

# Writes this Mac's buckets to $sync_dir/<hostname>/<device id>/ and exits.
"$aw_sync" --sync-dir "$sync_dir" sync
# Copied only after aw-sync has exited, so its database files are complete.
rsync -a -e "ssh -F $HOME/.lima/$instance/ssh.config" "$sync_dir/" "lima-$instance:$data_dir/sync/"
