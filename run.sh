#!/bin/sh
cd "$(dirname "$(readlink -f "$0")")" || exit 1
export GDK_BACKEND=x11
exec python3 main.py
