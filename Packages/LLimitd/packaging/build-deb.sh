#!/usr/bin/env bash
# Preserve the original Debian-only entry point and arguments.
exec "$(dirname "$0")/build-linux.sh" deb "$@"
