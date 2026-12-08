import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    ExecuteProcess,
    GroupAction,
    IncludeLaunchDescription,
    TimerAction,
)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare

from nav_launcher.centerpoint_launch import create_centerpoint_actions


def generate_launch_description():
    """Replay a bag with either the full stack or only RViz."""
    bag_path = LaunchConfiguration('bag_path')
    mode = LaunchConfiguration('mode')
    use_sim_time = ParameterValue(LaunchConfiguration('use_sim_time'), value_type=bool)

    full_system = IfCondition(
        PythonExpression(["'", mode, "' == 'full'"])
    )
    full_rviz = IfCondition(PythonExpression([
        "'", LaunchConfiguration('launch_rviz'), "' == 'true' and '",
        mode, "' == 'full'"
    ]))
    visualize_rviz = IfCondition(PythonExpression([
        "'", LaunchConfiguration('launch_rviz'), "' == 'true' and '",
        mode, "' == 'visualize'"
    ]))

    # Static transforms keep the recorded cloud visible even when the bag does not
    # contain TF data.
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
        condition=full_system,
        parameters=[{
            'input_topic': '/ouster/points_filtered_raw',
            'output_topic': '/ouster/points_filtered',
        }],
    )

    crop_box_filter = Node(
        package='pcl_ros',
        executable='filter_crop_box_node',
        name='crop_box',
        output='screen',
        condition=full_system,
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
        condition=full_system,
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
        condition=full_system,
        launch_arguments={
            'use_sim_time': LaunchConfiguration('use_sim_time'),
            'params_file': nav2_params_path,
        }.items(),
    )

    rviz_config = PathJoinSubstitution(
        [FindPackageShare('nav_launcher'), 'rviz', 'config.rviz'])
    replay_rviz_config = PathJoinSubstitution(
        [FindPackageShare('nav_launcher'), 'rviz', 'replay.rviz'])
    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        output='screen',
        condition=full_rviz,
        arguments=['-d', rviz_config],
        parameters=[{'use_sim_time': use_sim_time}],
    )
    replay_rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        output='screen',
        condition=visualize_rviz,
        arguments=['-d', replay_rviz_config],
        parameters=[{'use_sim_time': use_sim_time}],
    )

    centerpoint_args, centerpoint_actions = create_centerpoint_actions()
    centerpoint_group = GroupAction(
        actions=[*centerpoint_args, *centerpoint_actions], condition=full_system)

    bag_player = ExecuteProcess(
        cmd=[
            'ros2', 'bag', 'play',
            '--clock',
            '--disable-keyboard-controls',
            '--rate', LaunchConfiguration('rate'),
            bag_path,
        ],
        output='screen',
    )

    return LaunchDescription([
        DeclareLaunchArgument(
            'bag_path',
            description='Directory created by ros2 bag record.',
        ),
        DeclareLaunchArgument(
            'mode',
            default_value='visualize',
            choices=['full', 'visualize'],
            description=(
                'full runs Nav2/traversability/CenterPoint; '
                'visualize only displays the bag.'
            ),
        ),
        DeclareLaunchArgument(
            'launch_rviz',
            default_value='true',
            choices=['true', 'false'],
            description='Start an RViz window for the replay.',
        ),
        DeclareLaunchArgument(
            'use_sim_time',
            default_value='true',
            choices=['true', 'false'],
            description='Use the bag clock for replay timing.',
        ),
        DeclareLaunchArgument(
            'rate',
            default_value='1.0',
            description='Bag playback speed multiplier.',
        ),
        tf_map_odom,
        tf_odom_base,
        tf_base_os,
        tf_base_footprint,
        xyzirc_converter,
        crop_box_filter,
        traversability_node,
        nav2_node,
        centerpoint_group,
        rviz_node,
        replay_rviz_node,
        TimerAction(period=2.0, actions=[bag_player]),
    ])
