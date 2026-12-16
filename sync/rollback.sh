#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
exec python3 -B src/sync_server.py rollback
