# nav_launcher

ROS 2 launch package for the Ouster/Nav2 visualization stack. Both
`ouster.launch.py` and `dummy_lidar.launch.py` now contain an optional
Autoware CenterPoint integration for visualization only:

- input: `/ouster/points_filtered`
- detections: `/perception/object_recognition/detection/objects` (Autoware `DetectedObjects`)
- RViz markers: `/perception/detection_markers`

## Model files

The ONNX model files and parameters are expected at
`~/nav_test_ws/resources/centerpoint/`. Override the location with
`model_path:=...` on either launch script.

## Installing the Autoware CenterPoint package

This workspace has no general internet access, so the package was not cloned
here. On a network-connected host run:

```bash
~/nav_test_ws/src/nav_launcher/scripts/install_autoware_lidar_centerpoint.sh
```

The script imports the Autoware workspace, runs rosdep, and builds only
`autoware_lidar_centerpoint` plus its dependencies. CenterPoint is not standalone;
building only its package directory without the supporting Autoware
message/utility packages will fail.

The node needs CUDA and TensorRT. The installer checks for the TensorRT runtime
and dev libraries. If it is installed in a nonstandard location, pass
`--skip-tensorrt-check`.

A common way to install the supported NVIDIA dependencies is from an Autoware
meta checkout:

```bash
bash ansible/scripts/install-ansible.sh
ansible-galaxy collection install -f -r ansible-galaxy-requirements.yaml
ansible-playbook autoware.dev_env.install_dev_env
```

To install only the NVIDIA side when CUDA is already working, use the TensorRT
tag or install the TensorRT development packages manually following the Autoware
TensorRT role documentation. `nvidia-smi` only proves driver/GPU access; the
CenterPoint C++ build also needs TensorRT development libraries/headers.

## Quick NVIDIA checks

```bash
nvidia-smi
nvcc --version
ldconfig -p | grep -E 'libnvinfer|libcudnn'
python3 -c 'import tensorrt; print(tensorrt.__version__)'
find /usr/local /usr/lib /opt -type f \
  \( -name NvInfer.h -o -name 'libnvinfer.so*' \)
```

## Building detection engines

After CenterPoint is installed and CUDA/TensorRT are working:

```bash
~/nav_test_ws/src/nav_launcher/scripts/build_centerpoint_engines.sh
```

This creates `pts_voxel_encoder.engine` and `pts_backbone_neck_head.engine`
beside the ONNX files. You can also launch one of the visualization stacks with
`build_only:=true`.

## Running

```bash
# Real sensor
ros2 launch nav_launcher ouster.launch.py

# File replay
ros2 launch nav_launcher dummy_lidar.launch.py pcd_path:=/path/to/cloud.pcd

# Disable CenterPoint
ros2 launch nav_launcher dummy_lidar.launch.py use_centerpoint:=false

# Ouster PCAP replay
ros2 launch nav_launcher pcap.launch.py \
  pcap_path:=/path/to/recording.pcap \
  metadata_path:=/path/to/metadata.json
```

## Ouster PCAP replay

`pcap.launch.py` uses `ouster_ros/replay_pcap.launch.xml` to publish the PCAP as
`/ouster/points`, so the converter, Nav2, traversability, CenterPoint, and RViz
behave like the live sensor stack.

- `pcap_path` is required.
- `metadata_path` is required by `os_pcap`; it defaults to the PCAP path with a
  `.json` extension.
- `loop:=true` repeats the recording.
- `play_delay:=2.0` delays playback so subscribers can start first.
- `point_type:=xyzir` matches the live Ouster configuration. Use
  `point_type:=original` if you want the converter to see calibrated
  `reflectivity`.
- `use_system_default_qos:=true` keeps replay subscribers reliable.

The stock Ubuntu `ros-jazzy-ouster-ros` package may not include `os_pcap`. Build
`ouster_ros` from source with PCAP support before using this launch:

```bash
sudo apt install -y libpcap-dev libtins-dev

mkdir -p ~/nav_test_ws/src/ouster_ros_src
git clone -b ros2 --recurse-submodules \
  https://github.com/ouster-lidar/ouster-ros.git \
  ~/nav_test_ws/src/ouster_ros_src
cd ~/nav_test_ws
colcon build --packages-select ouster_ros --cmake-args -DBUILD_PCAP=ON
source install/setup.bash
ros2 pkg executables ouster_ros | grep os_pcap
```

The launch reports a clear error if the installed `ouster_ros` lacks `os_pcap`.

## Recording and replaying bags from RViz

The RViz configuration includes a **Bag Control** panel built by
`nav_bag_control`. It is designed for operators who do not use a terminal.

1. Launch a stack normally, for example `ros2 launch nav_launcher ouster.launch.py`.
2. In RViz, choose **Ouster point cloud only** or **All topics** under **Record a new bag**.
3. Press **Start Recording** and **Stop Recording**. Bags are saved in
   `~/nav_test_ws/bags/`.
4. Select a bag and choose a replay mode:
   - **Play in this window** sends the bag to the currently running system.
   - **Open full-system replay** starts Nav2, traversability, CenterPoint, RViz,
     and playback in a new window.
   - **Open RViz-only replay** starts RViz and playback without the processing nodes.

RViz-only replay uses `rviz/replay.rviz`, which shows the recorded raw cloud and
hides the processed cloud. This avoids drawing two overlapping point clouds in
the same view.

The panel is built by `bash src/nav_launcher/scripts/build_nav_stack.sh` together
with `nav_launcher` and `traversability_gridmap`.

## RViz

Add a `MarkerArray` display for `/perception/detection_markers` if you are not
using the checked-in RViz configuration. The display should use the current
fixed frame (`map`).

## Intensity behavior

The XYZIRC converter writes Autoware's 8-bit `intensity` field. By default it
prefers the Ouster `reflectivity` field when present because it is already a
calibrated 0-255 value. If only `intensity` exists, it auto-scales once per
recording: normalized 0-1 values map to 0-255, while wider raw signal values
are scaled to the observed range. The scale is locked after the first valid
frame so colors do not flicker frame to frame.

Override the behavior on the converter node with:

```bash
ros2 run nav_launcher pointcloud_xyzirc_converter --ros-args \
  -p intensity_source:=intensity \
  -p intensity_scale:=0.25
```

`intensity_source` accepts `auto`, `intensity`, or `reflectivity`. A positive
`intensity_scale` disables auto-scaling and applies the given multiplier.

The default Ouster `xyzir` profile contains raw `intensity` but not
`reflectivity`; the converter auto-scales that field. To use calibrated
reflectivity directly, select an Ouster point type that publishes it.

## Cloud-field caveat

CenterPoint expects a four-feature cloud (commonly `x,y,z,intensity` plus return
channel in Autoware versions). The Ouster driver is currently set to `xyzir`,
and some replay PCDs only include `x,y,z` or `x,y,z,intensity,reflectivity`. If
the voxelization node reports missing fields, either select an Ouster point type
that includes the required fields or preprocess the cloud before CenterPoint.
