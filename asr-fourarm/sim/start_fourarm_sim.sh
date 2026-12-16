#!/usr/bin/env bash
# One-click host launcher for the V1 four-arm clinic simulation in franka_ros2_humble.
# Usage: bash asr-fourarm/sim/start_fourarm_sim.sh [P1|P2] [true|false]
set -eo pipefail
SEATING="${1:-P1}"
GUI="${2:-true}"
docker exec -it franka_ros2_humble bash -lc "
source /opt/ros/humble/setup.bash
source /ros2_ws/install/setup.bash
ros2 launch franka_v1_sim_bringup clinic.launch.py seating:=${SEATING} mode:=B3 gui:=${GUI}
"
