#!/usr/bin/env bash
# Build Autoware CenterPoint TensorRT engines from the ONNX files under resources/.
set -euo pipefail

ROS_DISTRO="${ROS_DISTRO:-jazzy}"
WS_ROOT="${OUSTER_NAV_TOOLS_WS_ROOT:-$HOME/ouster_nav_tools_ws}"
MODEL_PATH="${1:-$WS_ROOT/resources/centerpoint}"

for required in \
  pts_voxel_encoder.onnx \
  pts_backbone_neck_head.onnx \
  ml_package.param.yaml \
  detection_class_remapper.param.yaml; do
  if [[ ! -f "$MODEL_PATH/$required" ]]; then
    echo "ERROR: missing CenterPoint model file: $MODEL_PATH/$required" >&2
    exit 1
  fi
done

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
  "$WS_ROOT/install/setup.bash" \
  "$WS_ROOT/install/autoware_lidar_centerpoint/share/autoware_lidar_centerpoint/local_setup.bash"; do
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
