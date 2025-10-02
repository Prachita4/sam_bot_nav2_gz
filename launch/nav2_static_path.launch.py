import launch
from launch_ros.actions import Node
from launch.actions import (
    ExecuteProcess,
    DeclareLaunchArgument,
    LogInfo,
    RegisterEventHandler,
    TimerAction,
)
from launch.conditions import IfCondition
from launch.substitutions import (
    LaunchConfiguration,
    PathJoinSubstitution,
    NotSubstitution,
)
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.substitutions import FindPackageShare
from launch.events.process import ProcessIO
from launch.event_handlers import OnProcessIO

def on_matching_output(matcher: str, result: launch.SomeActionsType):
    def on_output(event: ProcessIO):
        for line in event.text.decode().splitlines():
            if matcher in line:
                return result
    return on_output

def generate_launch_description():
    diff_drive_loaded_message = (
        "Successfully loaded controller diff_drive_base_controller into state active"
    )
    navigation_ready_message = "Creating bond timer"

    run_headless = LaunchConfiguration("run_headless")
    world_file = LaunchConfiguration("world_file")

    bringup = ExecuteProcess(
        name="launch_bringup",
        cmd=[
            "ros2",
            "launch",
            PathJoinSubstitution([
                FindPackageShare("sam_bot_nav2_gz"),
                "launch",
                "display.launch.py",
            ]),
            "use_rviz:=false",
            ["run_headless:=", run_headless],
            "use_localization:=false",
            ["world_file:=", world_file],
            ["model:=", LaunchConfiguration("model")],
        ],
        shell=False,
        output="screen",
    )

    map_server = Node(
        package="nav2_map_server",
        executable="map_server",
        name="map_server",
        output="screen",
        parameters=[{
            "use_sim_time": True,
            "yaml_filename": LaunchConfiguration("map_yaml")
        }]
    )

    navigation = ExecuteProcess(
        name="launch_navigation",
        cmd=[
            "ros2",
            "launch",
            PathJoinSubstitution([
                FindPackageShare("nav2_bringup"),
                "launch",
                "navigation_launch.py",
            ]),
            "use_sim_time:=True",
            ["params_file:=", LaunchConfiguration("params_file")]
        ],
        shell=False,
        output="screen",
    )

    rviz_node = Node(
        condition=IfCondition(NotSubstitution(run_headless)),
        package="rviz2",
        executable="rviz2",
        name="rviz2",
        output="screen",
        arguments=["-d", LaunchConfiguration("rvizconfig")],
    )

    depth_camera_bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        name="depth_camera_bridge",
        output="screen",
        arguments=[
            "/depth/image_raw@sensor_msgs/msg/Image[gz.msgs.Image",
            "/depth/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo",
        ],
    )

    lifecycle_manager = Node(
        package="nav2_lifecycle_manager",
        executable="lifecycle_manager",
        name="lifecycle_manager_path_only",
        output="screen",
        parameters=[{
            "use_sim_time": True,
            "autostart": True,
            "node_names": [
                "controller_server",
                "planner_server",
                "recoveries_server",
                "bt_navigator",
                "waypoint_follower",
                "map_server"
            ],
        }],
    )

    waiting_success = RegisterEventHandler(
        OnProcessIO(
            target_action=navigation,
            on_stdout=on_matching_output(
                navigation_ready_message,
                [LogInfo(msg="Ready for navigation!")],
            ),
        )
    )

    return launch.LaunchDescription([
        DeclareLaunchArgument(
            "params_file",
            default_value=[FindPackageShare("sam_bot_nav2_gz"), "/config/nav2_params.yaml"],
            description="Full path to the ROS2 parameters file to use for all launched nodes",
        ),
        DeclareLaunchArgument(
            name="rvizconfig",
            default_value=[FindPackageShare("sam_bot_nav2_gz"), "/rviz/navigation_config.rviz"],
            description="Absolute path to rviz config file",
        ),
        DeclareLaunchArgument(
            name="run_headless",
            default_value="False",
            description="Start GZ in headless mode and don't start RViz (overrides use_rviz)",
        ),
        DeclareLaunchArgument(
            name="world_file",
            default_value="empty.sdf",
        ),
        DeclareLaunchArgument(
            name="model",
            default_value=PathJoinSubstitution([
                FindPackageShare("sam_bot_nav2_gz"),
                "src/description/sam_bot_description.urdf.xacro"
            ]),
            description="Path to URDF or XACRO file"
        ),
        DeclareLaunchArgument(
            name="map_yaml",
            default_value=PathJoinSubstitution([
                FindPackageShare("sam_bot_nav2_gz"),
                "maps/final_map.yaml"
            ]),
            description="Path to the saved static map YAML"
        ),
        bringup,
        map_server,
        navigation,
        lifecycle_manager,
        rviz_node,
        depth_camera_bridge,
        waiting_success,
    ])

