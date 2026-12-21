#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
base="$HOME/Library/Application Support/IncidentIQ/Backup"
test -f "$base/readonly"
mkdir -p "$HOME/Library/LaunchAgents"
file="$HOME/Library/LaunchAgents/local.incidentiq.oracle-backup.plist"
job="gui/$(id -u)/local.incidentiq.oracle-backup"
if launchctl print "$job" >/dev/null 2>&1; then launchctl bootout "$job"; fi
python3 - "$file" "$base" <<'PY'
from pathlib import Path
import plistlib,sys
root=Path(sys.argv[2])
src=Path("scripts/oracle-backup.sh").read_text()
src=src.replace('/.."','"').replace('.local/oracle-backups','archives').replace('$PWD/.local/oci-session','.').replace('$d/deploy','$d/readonly')
(root/'pull.sh').write_text(src)
with open(sys.argv[1],"wb") as file:
    plistlib.dump(dict(Label="local.incidentiq.oracle-backup",
        ProgramArguments=["/bin/bash",str(root/"pull.sh")],
        StartCalendarInterval=dict(Minute=17),
        StandardErrorPath=str(root/"backup.err"),
        StandardOutPath=str(root/"backup.log")),file)
PY
launchctl bootstrap "gui/$(id -u)" "$file"
launchctl kickstart "$job"
