from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, OpaqueFunction
from launch.conditions import IfCondition
from launch.substitutions import Command, LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node, PushRosNamespace
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare

BASE_CONTROLLERS = ["base_controller"]
ARM_CONTROLLERS = ["arm_controller", "gripper_controller"]
ARM_2_CONTROLLERS = ["arm_2_controller", "gripper_2_controller"]

TF_REMAPPINGS = [("/tf", "tf"), ("/tf_static", "tf_static")]

VARIANT_CONTROLLERS = {
    "youbot": BASE_CONTROLLERS + ARM_CONTROLLERS,
    "youbot_arm_only": ARM_CONTROLLERS,
    "youbot_base_only": BASE_CONTROLLERS,
    "youbot_dual_arm": BASE_CONTROLLERS + ARM_CONTROLLERS + ARM_2_CONTROLLERS,
}


def spawn_controllers(context, controllers_path):
    controllers = ["joint_state_broadcaster"] + VARIANT_CONTROLLERS[LaunchConfiguration("robot").perform(context)]
    ros_args = "-r base_controller:~/tf_odometry:=tf"
    if IfCondition(LaunchConfiguration("use_mock")).evaluate(context):
        # Mock hardware has no encoder pose, so the base controller integrates velocity instead
        ros_args += " -p open_loop:=true"
    arguments = [*controllers, "--param-file", controllers_path, f"--controller-ros-args={ros_args}"]
    return [
        Node(
            package="controller_manager",
            executable="spawner",
            arguments=arguments,
        )
    ]


def start_rviz(context, rviz_cfg_path):
    has_base = "base_controller" in VARIANT_CONTROLLERS[LaunchConfiguration("robot").perform(context)]
    return [
        Node(
            package="rviz2",
            executable="rviz2",
            name="rviz2",
            arguments=["-d", rviz_cfg_path, "-f", "odom" if has_base else "base_link"],
            remappings=TF_REMAPPINGS,
        )
    ]


def generate_launch_description():
    control_pkg = FindPackageShare("youbot_control")
    bringup_pkg = FindPackageShare("youbot_bringup")

    model_path = PathJoinSubstitution([control_pkg, "robots", [LaunchConfiguration("robot"), ".urdf.xacro"]])
    controllers_path = PathJoinSubstitution([bringup_pkg, "config", "youbot_controllers.yaml"])
    rviz_cfg_path = PathJoinSubstitution([bringup_pkg, "rviz", "view_robot.rviz"])

    robot_description = ParameterValue(
        Command(
            [
                "xacro ",
                model_path,
                " use_mock_hardware:=",
                LaunchConfiguration("use_mock"),
                " config_path:=",
                LaunchConfiguration("config_path"),
            ]
        ),
        value_type=str,
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument(
                name="robot",
                default_value="youbot",
                choices=list(VARIANT_CONTROLLERS),
                description="Robot variant to load from youbot_control/robots",
            ),
            DeclareLaunchArgument(
                name="use_mock",
                default_value="false",
                description="Use mock_components/GenericSystem instead of the youBot over EtherCAT",
            ),
            DeclareLaunchArgument(
                name="config_path",
                default_value="",
                description="Directory with the youbot_driver .cfg files (empty: installed with youbot_driver)",
            ),
            DeclareLaunchArgument(
                name="rviz",
                default_value="true",
                description="Start RViz",
            ),
            DeclareLaunchArgument(
                name="ns",
                default_value="",
                description="Robot namespace (empty: none)",
            ),
            # Grouped so the namespace does not leak into a parent launch file
            GroupAction(
                [
                    PushRosNamespace(LaunchConfiguration("ns")),
                    Node(
                        package="robot_state_publisher",
                        executable="robot_state_publisher",
                        parameters=[{"robot_description": robot_description}],
                        remappings=TF_REMAPPINGS,
                    ),
                    Node(
                        package="controller_manager",
                        executable="ros2_control_node",
                        parameters=[controllers_path],
                        output="screen",
                    ),
                    OpaqueFunction(function=spawn_controllers, args=[controllers_path]),
                    OpaqueFunction(
                        function=start_rviz,
                        args=[rviz_cfg_path],
                        condition=IfCondition(LaunchConfiguration("rviz")),
                    ),
                ]
            ),
        ]
    )
