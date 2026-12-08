import os

from ament_index_python.packages import get_package_prefix, get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.conditions import IfCondition
from launch.launch_description_sources import (
    AnyLaunchDescriptionSource,
    PythonLaunchDescriptionSource,
)
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare

from nav_launcher.centerpoint_launch import create_centerpoint_actions


def _pcap_replay(context):
    """Validate PCAP inputs and include the Ouster PCAP replay launch."""
    pcap_path = LaunchConfiguration('pcap_path').perform(context).strip()
    metadata_path = LaunchConfiguration('metadata_path').perform(context).strip()

    if not pcap_path:
        raise RuntimeError(
            'Missing pcap_path. Pass pcap_path:=/path/to/recording.pcap.'
        )
    pcap_path = os.path.abspath(os.path.expanduser(pcap_path))
    if not os.path.isfile(pcap_path):
        raise RuntimeError(f'PCAP file does not exist: {pcap_path}')

    if not metadata_path:
        metadata_path = os.path.splitext(pcap_path)[0] + '.json'
    metadata_path = os.path.abspath(os.path.expanduser(metadata_path))
    if not os.path.isfile(metadata_path):
        raise RuntimeError(
            'Missing Ouster metadata JSON. Pass metadata_path:=/path/to/metadata.json '
            f'(looked for {metadata_path}).'
        )

    os_pcap = os.path.join(
        get_package_prefix('ouster_ros'), 'lib', 'ouster_ros', 'os_pcap')
    if not os.path.isfile(os_pcap):
        raise RuntimeError(
            'This ouster_ros installation has no os_pcap executable, so PCAP replay '
            'cannot run. Rebuild ouster_ros from source with -DBUILD_PCAP=ON, or install '
            'an ouster_ros build that includes os_pcap.'
        )

    ouster_launch_dir = os.path.join(get_package_share_directory('ouster_ros'), 'launch')
    return [
        IncludeLaunchDescription(
            AnyLaunchDescriptionSource(
                os.path.join(ouster_launch_dir, 'replay_pcap.launch.xml')),
            launch_arguments={
                'pcap_file': pcap_path,
                'metadata': metadata_path,
                'viz': 'false',
                'loop': LaunchConfiguration('loop'),
                'play_delay': LaunchConfiguration('play_delay'),
                'point_type': LaunchConfiguration('point_type'),
                'timestamp_mode': LaunchConfiguration('timestamp_mode'),
                'use_system_default_qos': LaunchConfiguration('use_system_default_qos'),
            }.items(),
        )
    ]


def generate_launch_description():
    """Replay an Ouster PCAP through the same stack used by the live sensor."""
    tf_map_odom = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        arguments=['0', '0', '0', '0', '0', '0', 'map', 'odom'],
    )
    tf_odom_base = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        arguments=['0', '0', '0', '0', '0', '0', 'odom', 'base_link'],
    )
    tf_base_os = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        arguments=['0', '0', '0', '0', '0', '0.6', 'base_link', 'os_sensor'],
    )
    tf_base_footprint = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        arguments=['0', '0', '0', '0', '0', '0', 'base_link', 'base_footprint'],
    )

    xyzirc_converter = Node(
        package='nav_launcher',
        executable='pointcloud_xyzirc_converter',
        name='pointcloud_xyzirc_converter',
        output='screen',
        parameters=[{
            'input_topic': '/ouster/points_filtered_raw',
            'output_topic': '/ouster/points_filtered',
        }],
    )

    crop_box_filter = Node(
        package='pcl_ros',
        executable='filter_crop_box_node',
        name='crop_box',
        remappings=[
            ('input', '/ouster/points'),
            ('output', '/ouster/points_filtered_raw'),
        ],
        parameters=[{
            'min_x': -0.5,
            'max_x': 0.5,
            'min_y': -0.5,
            'max_y': 0.5,
            'min_z': -2.0,
            'max_z': 2.0,
            'negative': True,
            'input_frame': 'base_link',
            'output_frame': 'base_link',
        }],
    )

    traversability_node = Node(
        package='traversability_gridmap',
        executable='traversability_node',
        remappings=[('/point_cloud', '/ouster/points_filtered')],
        parameters=[{
            'global_mapping': False,
            'resolution': 0.05,
        }],
    )

    nav2_params_path = os.path.join(
        get_package_share_directory('nav_launcher'), 'config', 'nav2_params.yaml')
    nav2_launch_dir = os.path.join(get_package_share_directory('nav2_bringup'), 'launch')
    nav2_node = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(nav2_launch_dir, 'navigation_launch.py')),
        launch_arguments={
            'use_sim_time': 'false',
            'params_file': nav2_params_path,
        }.items(),
    )

    rviz_config_file = PathJoinSubstitution(
        [FindPackageShare('nav_launcher'), 'rviz', 'config.rviz'])
    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        output='screen',
        condition=IfCondition(LaunchConfiguration('launch_rviz')),
        arguments=['-d', rviz_config_file],
    )

    centerpoint_args, centerpoint_actions = create_centerpoint_actions()

    return LaunchDescription([
        DeclareLaunchArgument(
            'pcap_path',
            default_value='',
            description='Path to the Ouster .pcap recording.',
        ),
        DeclareLaunchArgument(
            'metadata_path',
            default_value='',
            description='Path to the Ouster metadata JSON; defaults to <pcap_stem>.json.',
        ),
        DeclareLaunchArgument(
            'loop',
            default_value='false',
            choices=['true', 'false'],
            description='Loop the PCAP when it reaches the end.',
        ),
        DeclareLaunchArgument(
            'play_delay',
            default_value='2.0',
            description='Delay before PCAP playback starts, in seconds.',
        ),
        DeclareLaunchArgument(
            'point_type',
            default_value='xyzir',
            description='Ouster point type to publish; xyzir matches the live stack.',
        ),
        DeclareLaunchArgument(
            'timestamp_mode',
            default_value='TIME_FROM_INTERNAL_OSC',
            description='Timestamp mode for the replayed packets.',
        ),
        DeclareLaunchArgument(
            'use_system_default_qos',
            default_value='true',
            choices=['true', 'false'],
            description='Use reliable system QoS for replay subscribers.',
        ),
        DeclareLaunchArgument(
            'launch_rviz',
            default_value='true',
            choices=['true', 'false'],
            description='Start the nav_launcher RViz configuration.',
        ),
        *centerpoint_args,
        tf_map_odom,
        tf_odom_base,
        tf_base_os,
        tf_base_footprint,
        xyzirc_converter,
        crop_box_filter,
        traversability_node,
        rviz_node,
        nav2_node,
        OpaqueFunction(function=_pcap_replay),
        *centerpoint_actions,
    ])
