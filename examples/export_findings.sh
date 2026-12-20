#!/usr/bin/env bash
# Export ARTEX findings with artex-cli.
#
#   export ARTEX_URL=https://artex.example
#   export ARTEX_TOKEN=...          # or run `artex-cli login` first
#
#   examples/export_findings.sh                 # every format, into ./exports
#   examples/export_findings.sh reports 3       # only task 3, into ./reports
set -euo pipefail

out="${1:-exports}"
task="${2:-}"
stamp="$(date +%F)"
mkdir -p "$out"

scope=(-p scope=all)
if [ -n "$task" ]; then
  scope=(-p scope=filtered -p "task=$task")
fi

export_as() {  # export_as FORMAT EXTENSION
  artex-cli api GET /exploration/findings/export \
    -p "format=$1" "${scope[@]}" \
    --output-file "$out/findings-$stamp.$2"
}

export_as json json
export_as csv csv
export_as md-single md
export_as md-zip zip

# A summary line per finding, straight from the list.
artex-cli findings list ${task:+-p "task=$task"} -o table > "$out/findings-$stamp.txt"

ls -l "$out"
