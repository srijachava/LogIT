#!/usr/bin/env bash
# Run on the Mac. Use the pinned Oracle host key and project-specific deployment key.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
dir="$PWD/.local/oracle-backups"
mkdir -p "$dir"
target="$dir/$(date -u +%Y%m%d).dump"
[[ ! -e "$target" ]] || exit 0
tmp=$(mktemp "$dir/.transfer.XXXXXX")
trap 'rm -f "$tmp"' EXIT
d="$PWD/.local/oci-session"
/usr/bin/ssh -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$d/hosts" -i "$d/deploy" -o ConnectTimeout=20 -o ServerAliveInterval=30 "ubuntu@$(cat "$d/ip")" \
  'cd ~/incidentiq && sudo docker compose exec -T postgres pg_dump --format=custom --no-owner -U incidentiq incidentiq'  > "$tmp"
"${PG_BIN:-/opt/homebrew/opt/postgresql@17/bin}/pg_restore" --list "$tmp" >/dev/null
mv "$tmp" "$target"
echo "Archive received and catalog checked: $target"
