# nav_launcher

Launch files and RViz tools for the Ouster/Nav2/Autoware visualization stack. The
stack publishes a LiDAR cloud, filters and converts it for CenterPoint, runs
Nav2 and traversability, and shows the result in RViz.

Pipeline:

```text
/ouster/points
  -> crop box
  -> /ouster/points_filtered_raw
  -> PointXYZIRC converter
  -> /ouster/points_filtered
  -> CenterPoint -> /perception/object_recognition/detection/objects
                  -> /perception/detection_markers (RViz MarkerArray)
```

## Before you launch

Install and build the stack once. See `SETUP.md` for full host setup, CUDA, and
TensorRT instructions.

```bash
source /opt/ros/jazzy/setup.bash
cd ~/ouster_nav_tools_ws
bash src/nav_launcher/scripts/build_nav_stack.sh
```

If you want object detection, also install CenterPoint and build its TensorRT
engines:

```bash
bash src/nav_launcher/scripts/install_autoware_lidar_centerpoint.sh
bash src/nav_launcher/scripts/build_centerpoint_engines.sh
```

Skip the CenterPoint steps on machines without a CUDA GPU, and launch with
`use_centerpoint:=false`.

Source both environments in every terminal used to launch or record:

```bash
source /opt/ros/jazzy/setup.bash
source ~/ouster_nav_tools_ws/install/setup.bash
```

## Launch modes

### 1. Dummy PCD cloud

Publishes a sample PCD file as `/ouster/points` and starts the full stack.

```bash
ros2 launch nav_launcher dummy_lidar.launch.py
```

Use a different cloud:

```bash
ros2 launch nav_launcher dummy_lidar.launch.py pcd_path:=/path/to/cloud.pcd
```

### 2. Live Ouster sensor

Set the sensor hostname and UDP settings in
`src/nav_launcher/config/driver_params.yaml` first, then run:

```bash
ros2 launch nav_launcher ouster.launch.py
```

The checked-in driver config uses `sensor_hostname: 192.168.12.3` and
`point_type: xyzir`.

### 3. Ouster PCAP replay

Replays a recorded Ouster capture through the same stack as the live sensor:

```bash
ros2 launch nav_launcher pcap.launch.py \
  pcap_path:=/path/to/recording.pcap \
  metadata_path:=/path/to/metadata.json
```

`metadata_path` can be omitted when the metadata file is named
`recording.json` beside `recording.pcap`. Other useful options:

```bash
# Loop the recording and start playback sooner
ros2 launch nav_launcher pcap.launch.py \
  pcap_path:=/path/to/recording.pcap \
  loop:=true play_delay:=1.0

# Publish calibrated reflectivity instead of the xyzir profile
ros2 launch nav_launcher pcap.launch.py \
  pcap_path:=/path/to/recording.pcap point_type:=original
```

PCAP replay requires the `os_pcap` executable. If the launch reports that it is
missing, rebuild `ouster_ros` with `-DBUILD_PCAP=ON` as described in `SETUP.md`.

### 4. Replay a recorded ROS 2 bag

Start a complete stack and play a bag through it:

```bash
ros2 launch nav_launcher replay.launch.py \
  bag_path:=$HOME/ouster_nav_tools_ws/bags/my_bag \
  mode:=full
```

Start only RViz and play the bag without Nav2, traversability, or CenterPoint:

```bash
ros2 launch nav_launcher replay.launch.py \
  bag_path:=$HOME/ouster_nav_tools_ws/bags/my_bag \
  mode:=visualize
```

Replay options:

| Argument | Default | Purpose |
| --- | --- | --- |
| `bag_path` | required | Bag directory containing `metadata.yaml` |
| `mode` | `visualize` | `full` runs the processing stack; `visualize` only displays |
| `rate` | `1.0` | Playback speed multiplier |
| `use_sim_time` | `true` | Use the bag clock for replay timing |
| `launch_rviz` | `true` | Start an RViz window |
| `use_centerpoint` | `true` | Enable CenterPoint in `full` mode |

### 5. Disable CenterPoint

Use this on a low-power machine or when TensorRT/models are unavailable. It also
disables the RViz marker converter.

```bash
ros2 launch nav_launcher ouster.launch.py use_centerpoint:=false
ros2 launch nav_launcher dummy_lidar.launch.py use_centerpoint:=false
```

## Common launch arguments

All launch files accept the CenterPoint arguments:

| Argument | Default | Purpose |
| --- | --- | --- |
| `use_centerpoint` | `true` | Enable CenterPoint and detection markers |
| `pointcloud_topic` | `/ouster/points_filtered` | Input cloud for CenterPoint |
| `detections_topic` | `/perception/object_recognition/detection/objects` | Detection output |
| `model_path` | `~/ouster_nav_tools_ws/resources/centerpoint` | ONNX and parameter files |
| `build_only` | `false` | Build TensorRT engines and exit without inferring |

Example override:

```bash
ros2 launch nav_launcher dummy_lidar.launch.py \
  model_path:=/data/centerpoint \
  pointcloud_topic:=/ouster/points_filtered
```

## Record and replay bags

### From the RViz Bag Control panel

The checked-in `config.rviz` includes a **Bag Control** panel. Start RViz with
any normal stack (`dummy_lidar`, `ouster`, `pcap`, or `replay.launch.py`
`mode:=full`), and make sure that terminal was sourced as shown above.

To record:

1. Choose **Ouster point cloud only** (`/ouster/points`) or **All topics**
   (every non-hidden topic).
2. Press **Start Recording**, then **Stop Recording** when done.
3. Bags are written to `~/ouster_nav_tools_ws/bags/<preset>_<timestamp>`.

To replay:

1. Select a bag (or use **Browse...** for a bag outside the default folder).
2. Choose a replay mode:
   - **Play in this window** plays the bag into the currently running stack.
   - **Open full-system replay** starts Nav2, traversability, CenterPoint,
     RViz, and playback in a new window.
   - **Open RViz-only replay** starts RViz and playback without processing.
3. Press **Start Replay**, then **Stop Replay** when done.

Recording and replaying cannot run at the same time from the panel. **Play in
this window** expects a stack running on wall time (the normal dummy, Ouster,
or PCAP stack); use the full-system replay option to replay with the bag clock.
A full-system bag contains the extra data needed by `mode:=full`.

### From a terminal

Record only the LiDAR cloud:

```bash
mkdir -p ~/ouster_nav_tools_ws/bags
ros2 bag record -o ~/ouster_nav_tools_ws/bags/cloud_bag /ouster/points
```

Record every non-hidden topic for full-system replay:

```bash
ros2 bag record --all-topics -o ~/ouster_nav_tools_ws/bags/full_bag
```

Inspect a recording:

```bash
ros2 bag info ~/ouster_nav_tools_ws/bags/cloud_bag
```

Play a bag into an already running stack:

```bash
ros2 bag play ~/ouster_nav_tools_ws/bags/cloud_bag
```

Play a bag with its own processing stack or RViz-only view:

```bash
ros2 launch nav_launcher replay.launch.py \
  bag_path:=$HOME/ouster_nav_tools_ws/bags/full_bag mode:=full

ros2 launch nav_launcher replay.launch.py \
  bag_path:=$HOME/ouster_nav_tools_ws/bags/cloud_bag mode:=visualize
```

## Verify the running stack

Important topics:

| Topic | Contents |
| --- | --- |
| `/ouster/points` | Raw dummy, Ouster, PCAP, or bag cloud |
| `/ouster/points_filtered_raw` | Crop-box-filtered cloud |
| `/ouster/points_filtered` | `PointXYZIRC` cloud used by CenterPoint |
| `/perception/object_recognition/detection/objects` | Autoware detections |
| `/perception/detection_markers` | RViz marker array |

```bash
ros2 topic list
ros2 topic hz /ouster/points
ros2 topic echo --once /perception/object_recognition/detection/objects
```

In RViz, the `MarkerArray` display should use
`/perception/detection_markers` and the current fixed frame (`map`).

## Troubleshooting

- **CenterPoint is disabled:** required model files are missing, or
  `autoware_lidar_centerpoint` was not built/sourced. Check for
  `pts_voxel_encoder.onnx`, `pts_backbone_neck_head.onnx`,
  `ml_package.param.yaml`, and `detection_class_remapper.param.yaml` under
  `${OUSTER_NAV_TOOLS_WS_ROOT:-$HOME/ouster_nav_tools_ws}/resources/centerpoint/`, run the
  installer, then source
  `install/setup.bash`.
- **`nvidia-smi` works but detection fails:** CUDA/cuDNN/TensorRT is incomplete.
  Verify with `ldconfig -p | grep -E 'libnvinfer|libcudnn'` and rebuild the
  engines with `build_centerpoint_engines.sh`.
- **`os_pcap` is missing:** the installed `ouster_ros` was built without PCAP
  support. Rebuild it with `-DBUILD_PCAP=ON`.
- **Bag Control cannot find ROS 2:** launch RViz from a terminal that has sourced
  `/opt/ros/jazzy/setup.bash` and `~/ouster_nav_tools_ws/install/setup.bash`.
- **Detections are empty:** confirm the detections topic exists, the cloud has
  the fields CenterPoint expects, and the TensorRT engines match this machine.
- **Paths are wrong after moving the workspace:** the scripts and launch
  defaults use `~/ouster_nav_tools_ws`; set `OUSTER_NAV_TOOLS_WS_ROOT` to relocate the workspace.
