#!/bin/bash
set -e
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "Install Python 3.11+: https://python.org/downloads/"; exit 1; }
python3 scripts/manage.py install
