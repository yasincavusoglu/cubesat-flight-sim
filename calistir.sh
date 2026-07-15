#!/usr/bin/env bash
# CubeSat-1 flight-software launcher (PC1 / on-board computer side).
# Starts the autonomous flight software; the ground-station panel runs separately
# (see baslatici_pc2.py). Set CUBESAT_GUI_MODE=1 to launch with the Qt panels.
cd "$(dirname "$0")"
export CUBESAT_GUI_MODE="${CUBESAT_GUI_MODE:-0}"
echo "[CubeSat-1] starting flight software..."
python3 baslatici_pc1.py
