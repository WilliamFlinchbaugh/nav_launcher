#!/usr/bin/env bash
# Build Autoware CenterPoint TensorRT engines from the ONNX files under resources/.
set -euo pipefail

ROS_DISTRO="${ROS_DISTRO:-jazzy}"
MODEL_PATH="${1:-$HOME/nav_test_ws/resources/centerpoint}"

if [[ ! -f "$MODEL_PATH/pts_voxel_encoder.onnx" || ! -f "$MODEL_PATH/pts_backbone_neck_head.onnx" ]]; then
  echo "ERROR: CenterPoint ONNX files not found in $MODEL_PATH" >&2
  exit 1
fi

# ROS setup scripts use optional variables and must not be sourced under set -u.
set +u
source "/opt/ros/${ROS_DISTRO}/setup.bash"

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
for setup_file in \
  "$HOME/nav_test_ws/install/setup.bash" \
  "$HOME/nav_test_ws/install/autoware_lidar_centerpoint/share/autoware_lidar_centerpoint/local_setup.bash"; do
  if [[ -f "$setup_file" ]]; then
    # shellcheck source=/dev/null
    source "$setup_file"
    break
  fi
done
set -u

ros2 launch autoware_lidar_centerpoint lidar_centerpoint.launch.xml \
  model_path:="$MODEL_PATH" \
  build_only:=true
