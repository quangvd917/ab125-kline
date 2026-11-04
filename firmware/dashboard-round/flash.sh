#!/usr/bin/env bash
# Flash the round gauge; see ../flash.sh for all options.
HERE="$(cd "$(dirname "$0")" && pwd)"
exec "$HERE/../flash.sh" -e round "$@"
