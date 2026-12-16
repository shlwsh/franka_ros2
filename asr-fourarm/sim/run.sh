#!/bin/bash
# Run from host. No bind-mount writes or system-wide process cleanup.
set -eo pipefail
cd "$(dirname "$0")"
tar -cf - *.py *.stl controllers.yaml | docker exec -i franka_ros2_humble bash -lc '
set -e
source /opt/ros/humble/setup.bash
source /ros2_ws/install/setup.bash
dir=$(mktemp -d)
echo "container: $dir" >&2
cd "$dir"
tar --no-same-owner -xf -
export ROS_DOMAIN_ID=$((30 + RANDOM % 60)) ROS_LOCALHOST_ONLY=1 IGN_IP=127.0.0.1
export IGN_PARTITION="v1_$RANDOM" IGN_GAZEBO_SYSTEM_PLUGIN_PATH="/opt/ros/humble/lib:$IGN_GAZEBO_SYSTEM_PLUGIN_PATH"
export GZ_PARTITION="$IGN_PARTITION" ROS_LOG_DIR="$dir/log"
python3 model.py
check_urdf model.urdf >&2
python3 launch.py
'
