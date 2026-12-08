#!/usr/bin/env bash
# Build only the packages required by the Ouster/Nav2/traversability launcher.
# CenterPoint is already built by install_autoware_lidar_centerpoint.sh.
set -euo pipefail

ROS_DISTRO="${ROS_DISTRO:-jazzy}"
WS_ROOT="${OUSTER_NAV_TOOLS_WS_ROOT:-$HOME/ouster_nav_tools_ws}"

for arg in "$@"; do
  case "$arg" in
    -h|--help)
      cat <<'EOF'
Usage: build_nav_stack.sh [--symlink-install]
Builds only nav_launcher, nav_bag_control, and traversability_gridmap.
With --symlink-install, cleans only those packages' build/install directories,
then passes --symlink-install to colcon. Other workspace installs, including
Autoware/CenterPoint, are preserved.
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
# Clean only the packages rebuilt here so the Autoware/CenterPoint install is
# never removed by this script.
if [[ "$SYMLINK_INSTALL" == true ]]; then
  echo "Cleaning selected package build/install directories..."
  rm -rf \
    build/nav_launcher build/nav_bag_control build/traversability_gridmap \
    install/nav_launcher install/nav_bag_control install/traversability_gridmap
fi

build_args=(--packages-select nav_launcher nav_bag_control traversability_gridmap)
if [[ "$SYMLINK_INSTALL" == true ]]; then
  build_args+=(--symlink-install)
fi
colcon build "${build_args[@]}"
