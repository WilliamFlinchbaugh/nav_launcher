#!/usr/bin/env bash
# Build only the packages required by the Ouster/Nav2/traversability launcher.
# CenterPoint is already built by install_autoware_lidar_centerpoint.sh.
set -euo pipefail

ROS_DISTRO="${ROS_DISTRO:-jazzy}"
WS_ROOT="$HOME/nav_test_ws"

for arg in "$@"; do
  case "$arg" in
    -h|--help)
      cat <<'EOF'
Usage: build_nav_stack.sh [--symlink-install]
Builds only nav_launcher, nav_bag_control, and traversability_gridmap.
Use --symlink-install only from a clean build tree.
EOF
      exit 0 ;;
    --symlink-install) SYMLINK_INSTALL=true ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

: "${SYMLINK_INSTALL:=false}"

# shellcheck source=/dev/null
set +u
source "/opt/ros/${ROS_DISTRO}/setup.bash"
set -u

cd "$WS_ROOT"

# A non-symlink and symlink install cannot share the same build tree safely.
if [[ "$SYMLINK_INSTALL" == true ]]; then
  rm -rf build install log
fi

colcon build --packages-select nav_launcher nav_bag_control traversability_gridmap
