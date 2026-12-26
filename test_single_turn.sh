#!/usr/bin/env bash
set -euo pipefail
exec bash "$(dirname "$0")/run/evaluate.sh" single_turn
