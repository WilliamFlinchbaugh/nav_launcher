import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare
from nav_launcher.centerpoint_launch import create_centerpoint_actions


def generate_launch_description():
    # Arguments
    workspace_root = os.environ.get(
        'OUSTER_NAV_TOOLS_WS_ROOT',
        os.path.join(os.path.expanduser('~'), 'ouster_nav_tools_ws'),
    )
    pcd_path_arg = DeclareLaunchArgument(
        'pcd_path',
        default_value=os.path.join(workspace_root, 'resources', 'frame_000016.pcd'),
        description='Path to .pcd pointcloud to publish'
    )
    pcd_path = LaunchConfiguration('pcd_path')

    # Dummy Static Transforms
    tf_map_odom = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        arguments=['0', '0', '0', '0', '0', '0', 'map', 'odom']
    )
    tf_odom_base = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        arguments=['0', '0', '0', '0', '0', '0', 'odom', 'base_link']
    )
    tf_base_os = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        arguments=['0', '0', '0.6', '0', '0', '0', 'base_link', 'os_sensor']
    )
    tf_base_footprint = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        arguments=['0', '0', '0', '0', '0', '0', 'base_link', 'base_footprint']
    )

    # Convert generic point cloud into Autoware PointXYZIRC.
    xyzirc_converter = Node(
        package='nav_launcher',
        executable='pointcloud_xyzirc_converter',
        name='pointcloud_xyzirc_converter',
        output='screen',
        parameters=[{
            'input_topic': '/ouster/points_filtered_raw',
            'output_topic': '/ouster/points_filtered',
        }]
    )

    # CropBox Filter
    crop_box_filter = Node(
        package='pcl_ros',
        executable='filter_crop_box_node',
        name='crop_box',
        remappings=[
            ('input', '/ouster/points'),
            ('output', '/ouster/points_filtered_raw')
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
            'output_frame': 'base_link'
        }]
    )

    # Traversability Map
    traversability_node = Node(
        package='traversability_gridmap',
        executable='traversability_node',
        remappings=[('/point_cloud', '/ouster/points_filtered')],
        parameters=[{
            'global_mapping': False,
            'resolution': 0.05
        }]
    )

    # Nav2 Stack
    nav2_params_path = os.path.join(
        get_package_share_directory('nav_launcher'), 'config', 'nav2_params.yaml')
    nav2_launch_dir = os.path.join(get_package_share_directory('nav2_bringup'), 'launch')
    nav2_node = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(nav2_launch_dir, 'navigation_launch.py')),
        launch_arguments={
            'use_sim_time': 'false',
            'params_file': nav2_params_path
        }.items()
    )

    # Rviz
    rviz_config_file = PathJoinSubstitution(
        [FindPackageShare('nav_launcher'), 'rviz', 'config.rviz']
    )
    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        output='screen',
        arguments=['-d', rviz_config_file],
    )

    # Dummy Lidar
    dummy_lidar_node = Node(
        package='pcl_ros',
        executable='pcd_to_pointcloud',
        remappings=[('/cloud_pcd', '/ouster/points')],
        parameters=[{
            'file_name': pcd_path,
            'tf_frame': 'os_sensor',
            'publishing_period_ms': 100
        }]
    )

    centerpoint_args, centerpoint_actions = create_centerpoint_actions()

    return LaunchDescription([
        pcd_path_arg,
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
        dummy_lidar_node,
        *centerpoint_actions
    ])
