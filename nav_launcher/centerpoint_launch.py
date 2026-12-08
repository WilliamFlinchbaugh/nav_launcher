"""Reusable CenterPoint launch integration used by the nav_launcher stacks."""

import os

from ament_index_python.packages import get_package_share_directory, PackageNotFoundError
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    LogInfo,
    OpaqueFunction,
)
from launch.conditions import IfCondition
from launch.launch_description_sources import (
    FrontendLaunchDescriptionSource,
    PythonLaunchDescriptionSource,
)
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _centerpoint_launch(context):
    """Evaluate paths at launch time and include Autoware CenterPoint if usable."""
    model_path = LaunchConfiguration('model_path').perform(context)
    build_only = LaunchConfiguration('build_only').perform(context)

    required_files = [
        os.path.join(model_path, 'pts_voxel_encoder.onnx'),
        os.path.join(model_path, 'pts_backbone_neck_head.onnx'),
        os.path.join(model_path, 'ml_package.param.yaml'),
        os.path.join(model_path, 'detection_class_remapper.param.yaml'),
    ]
    if not all(os.path.isfile(path) for path in required_files):
        return [
            LogInfo(
                msg=(
                    'CenterPoint is disabled because one or more required model files '
                    f'were not found in {model_path}. Expected pts_voxel_encoder.onnx, '
                    'pts_backbone_neck_head.onnx, ml_package.param.yaml, and '
                    'detection_class_remapper.param.yaml.'
                ),
            )
        ]

    try:
        centerpoint_share = get_package_share_directory('autoware_lidar_centerpoint')
    except PackageNotFoundError:
        return [
            LogInfo(
                msg=(
                    'autoware_lidar_centerpoint was not found on the ament index. '
                    'Build or install Autoware CenterPoint before using it.'
                ),
            )
        ]

    launch_file_candidates = [
        os.path.join(centerpoint_share, 'launch', 'lidar_centerpoint.launch.xml'),
        os.path.join(centerpoint_share, 'launch', 'lidar_centerpoint.launch.py'),
    ]
    launch_file = next((path for path in launch_file_candidates if os.path.isfile(path)), None)
    if launch_file is None:
        return [
            LogInfo(
                msg=(
                    'Installed autoware_lidar_centerpoint has no lidar_centerpoint launch '
                    'file. Update the package/installer script to match its version.'
                ),
            )
        ]

    launch_source = (
        FrontendLaunchDescriptionSource(launch_file)
        if launch_file.endswith(('.xml', '.yaml'))
        else PythonLaunchDescriptionSource(launch_file)
    )

    return [
        IncludeLaunchDescription(
            launch_source,
            launch_arguments={
                'input/pointcloud': LaunchConfiguration('pointcloud_topic'),
                'output/objects': LaunchConfiguration('detections_topic'),
                'model_path': model_path,
                'build_only': build_only,
            }.items(),
        )
    ]


def create_centerpoint_actions():
    """Return launch args and nodes/actions for optional CenterPoint visualization."""
    workspace_root = os.environ.get(
        'OUSTER_NAV_TOOLS_WS_ROOT',
        os.path.join(os.path.expanduser('~'), 'ouster_nav_tools_ws'),
    )
    model_path = os.path.join(workspace_root, 'resources', 'centerpoint')
    use_centerpoint = LaunchConfiguration('use_centerpoint')

    try:
        get_package_share_directory('autoware_lidar_centerpoint')
        centerpoint_available = True
    except PackageNotFoundError:
        centerpoint_available = False

    actions = [
        DeclareLaunchArgument(
            'use_centerpoint',
            default_value='true',
            choices=['true', 'false'],
            description='Enable Autoware CenterPoint and its RViz marker converter.',
        ),
        DeclareLaunchArgument(
            'pointcloud_topic',
            default_value='/ouster/points_filtered',
            description='Point cloud topic used by CenterPoint.',
        ),
        DeclareLaunchArgument(
            'detections_topic',
            default_value='/perception/object_recognition/detection/objects',
            description='Autoware DetectedObjects output topic.',
        ),
        DeclareLaunchArgument(
            'model_path',
            default_value=model_path,
            description='Directory containing the CenterPoint ONNX and parameter files.',
        ),
        DeclareLaunchArgument(
            'build_only',
            default_value='false',
            choices=['true', 'false'],
            description='Build TensorRT engines and exit without running detection.',
        ),
        OpaqueFunction(function=_centerpoint_launch, condition=IfCondition(use_centerpoint)),
    ]

    if not centerpoint_available:
        actions.append(
            LogInfo(
                condition=IfCondition(use_centerpoint),
                msg=(
                    'CenterPoint is disabled because autoware_lidar_centerpoint '
                    'was not found. Run src/nav_launcher/scripts/'
                    'install_autoware_lidar_centerpoint.sh where network access '
                    'is available.'
                ),
            )
        )
        return actions, []

    marker_node = Node(
        package='nav_launcher',
        executable='detected_objects_markers',
        name='detected_objects_markers',
        output='screen',
        condition=IfCondition(use_centerpoint),
        parameters=[
            {
                'input_objects': LaunchConfiguration('detections_topic'),
                'output_markers': '/perception/detection_markers',
            }
        ],
    )
    return actions, [marker_node]
