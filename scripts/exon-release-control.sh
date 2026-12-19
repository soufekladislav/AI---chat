#!/bin/bash
# Same forced-command entry point. Install together with the pinned Python file.
set -euo pipefail
umask 077
export PATH=/usr/local/bin:/usr/bin:/bin
unset BASH_ENV ENV CDPATH PYTHONPATH PYTHONHOME LD_PRELOAD LD_LIBRARY_PATH
exec python3 -I "$HOME/.fresh-ops/exon-release-control.py"
