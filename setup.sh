#!/bin/bash
set -eu
cd "$(dirname "$0")/runtime"
exec bash ./setup.sh "$@"
