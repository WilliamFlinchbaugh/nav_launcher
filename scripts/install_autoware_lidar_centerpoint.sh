#!/usr/bin/env bash
# Clone Autoware Universe and build only the CenterPoint package and dependencies.
# This is intentionally a full workspace import: the CenterPoint package is not
# self-contained and depends on Autoware message/utility repositories.
set -euo pipefail

ROS_DISTRO="${ROS_DISTRO:-jazzy}"
WS_ROOT="${OUSTER_NAV_TOOLS_WS_ROOT:-$HOME/ouster_nav_tools_ws}"
AUTOWARE_META_ROOT="$WS_ROOT/src/autoware"
DO_ROSDEP=true
DO_TENSORRT_CHECK=true

for arg in "$@"; do
  case "$arg" in
    --skip-rosdep) DO_ROSDEP=false ;;
    --skip-tensorrt-check) DO_TENSORRT_CHECK=false ;;
    -h|--help)
      cat <<'EOF'
Usage: install_autoware_lidar_centerpoint.sh [--skip-rosdep] [--skip-tensorrt-check]

Clones the Autoware meta workspace and its repositories and builds autoware_lidar_centerpoint.
Use --skip-tensorrt-check if TensorRT is installed but not detected.
Set OUSTER_NAV_TOOLS_WS_ROOT to use a workspace other than ~/ouster_nav_tools_ws.
EOF
      exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

for command in git colcon rosdep vcs; do
  if ! command -v "$command" >/dev/null 2>&1; then
    echo "ERROR: required command not found: $command" >&2
    exit 1
  fi
done

if [[ "$DO_TENSORRT_CHECK" == true ]]; then
  tensorrt_detected=false
  if ldconfig -p 2>/dev/null | grep -q 'libnvinfer.*\.so'; then
    tensorrt_detected=true
  elif python3 -c 'import tensorrt' >/dev/null 2>&1; then
    tensorrt_detected=true
  elif find /usr/local /usr/lib /opt -type f -name 'libnvinfer.so*' 2>/dev/null | grep -q .; then
    tensorrt_detected=true
  fi
  if [[ "$tensorrt_detected" != true ]]; then
    cat >&2 <<'EOF'
ERROR: TensorRT runtime/development libraries were not detected.
For Autoware, install CUDA, cuDNN, and TensorRT using NVIDIA or the Autoware Ansible setup:
  git clone https://github.com/autowarefoundation/autoware.git
  cd autoware
  bash ansible/scripts/install-ansible.sh
  ansible-galaxy collection install -f -r ansible-galaxy-requirements.yaml
  ansible-playbook autoware.dev_env.install_dev_env --tags nvidia --ask-become-pass

If your TensorRT is installed but not in the ld.cache, rerun with --skip-tensorrt-check.
EOF
    exit 1
  fi
fi

ROS_SETUP="/opt/ros/${ROS_DISTRO}/setup.bash"
if [[ ! -f "$ROS_SETUP" ]]; then
  echo "ERROR: ROS 2 setup file not found: $ROS_SETUP" >&2
  exit 1
fi

# ROS setup scripts use optional variables and must not be sourced under set -u.
set +u
source "$ROS_SETUP"

# Prevent FindCUDAToolkit from picking Windows CUDA when running under WSL.
local_cuda_root="$(readlink -f /usr/local/cuda 2>/dev/null || true)"
CUDA_TOOLKIT_ROOT="${CUDA_TOOLKIT_ROOT:-$local_cuda_root}"
if [[ -z "$CUDA_TOOLKIT_ROOT" || ! -d "$CUDA_TOOLKIT_ROOT" ]]; then
  echo "ERROR: could not find the Linux CUDA toolkit under /usr/local/cuda" >&2
  exit 1
fi

export CUDAToolkit_ROOT="$CUDA_TOOLKIT_ROOT"
export CUDACXX="$CUDA_TOOLKIT_ROOT/bin/nvcc"
export PATH="$CUDA_TOOLKIT_ROOT/bin:$PATH"
export CUDA_HOME="$CUDA_TOOLKIT_ROOT"

set -u

if [[ ! -d "$AUTOWARE_META_ROOT/.git" ]]; then
  echo "Cloning Autoware meta workspace..."
  git clone --depth 1 --single-branch \
    https://github.com/autowarefoundation/autoware.git \
    "$AUTOWARE_META_ROOT"
fi

# Use an absolute path for the repos file so later directory changes do not break it.
REPOS_FILE="$AUTOWARE_META_ROOT/repositories/autoware.repos"
if [[ ! -f "$REPOS_FILE" ]]; then
  REPOS_PATH="$(find "$AUTOWARE_META_ROOT" -type f -name 'autoware.repos' | head -n 1)"
  if [[ -z "$REPOS_PATH" ]]; then
    echo "ERROR: could not locate autoware.repos in $AUTOWARE_META_ROOT" >&2
    exit 1
  fi
  REPOS_FILE="$(readlink -f "$REPOS_PATH")"
fi

echo "Importing Autoware repositories from $REPOS_FILE..."
mkdir -p "$WS_ROOT/src"
cd "$WS_ROOT/src"
vcs import --recursive < "$REPOS_FILE"
cd "$WS_ROOT"

if [[ "$DO_ROSDEP" == true ]]; then
  rosdep install --rosdistro "$ROS_DISTRO" --from-paths src \
    --ignore-src --skip-keys fastdds -y
fi

echo "Building autoware_lidar_centerpoint..."
colcon build --packages-up-to autoware_lidar_centerpoint \
  --cmake-args -DCMAKE_BUILD_TYPE=Release

echo
echo 'CenterPoint built. Build TensorRT engines with:'
echo "  $WS_ROOT/src/nav_launcher/scripts/build_centerpoint_engines.sh"
