"""
背烧仿真完整启动文件
启动: MoveIt2仿真环境 + RViz + 背烧演示节点
"""
import os
from launch import LaunchDescription
from launch.actions import ExecuteProcess, TimerAction, DeclareLaunchArgument
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
from moveit_configs_utils import MoveItConfigsBuilder


ROBOT_NAME = "fairino5_v6_robot"
CONFIG_PKG = "fairino5_v6_moveit2_config"
CONTROLLER_NAME = "fairino5_controller"


def generate_launch_description():
    moveit_config = (
        MoveItConfigsBuilder(ROBOT_NAME, package_name=CONFIG_PKG)
        .robot_description(file_path="config/" + ROBOT_NAME + ".urdf.xacro")
        .trajectory_execution(file_path="config/moveit_controllers.yaml")
        .planning_pipelines(pipelines=["ompl"])
        .to_moveit_configs()
    )

    # MoveGroup 节点
    move_group_node = Node(
        package="moveit_ros_move_group",
        executable="move_group",
        output="screen",
        parameters=[moveit_config.to_dict()],
    )

    # RViz
    rviz_config = os.path.join(
        get_package_share_directory("backburn_demo"), "config", "backburn.rviz"
    )
    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2",
        output="log",
        arguments=["-d", rviz_config],
        parameters=[
            moveit_config.robot_description,
            moveit_config.robot_description_semantic,
            moveit_config.robot_description_kinematics,
        ],
    )

    # Static TF: world -> base_link
    static_tf = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="static_transform_publisher",
        output="log",
        arguments=["--frame-id", "world", "--child-frame-id", "base_link"],
    )

    # Robot State Publisher
    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        name="robot_state_publisher",
        output="both",
        parameters=[moveit_config.robot_description],
    )

    # ros2_control node（仿真用 mock hardware）
    ros2_controllers_path = os.path.join(
        get_package_share_directory(CONFIG_PKG), "config", "ros2_controllers.yaml"
    )
    ros2_control_node = Node(
        package="controller_manager",
        executable="ros2_control_node",
        parameters=[moveit_config.robot_description, ros2_controllers_path],
        output="screen",
    )

    # 加载控制器
    spawn_joint_state_broadcaster = ExecuteProcess(
        cmd=["ros2", "run", "controller_manager", "spawner", "joint_state_broadcaster"],
        output="screen",
    )
    spawn_fairino_controller = ExecuteProcess(
        cmd=["ros2", "run", "controller_manager", "spawner", CONTROLLER_NAME],
        output="screen",
    )

    # 背烧演示节点（延迟 6 秒等待 MoveIt 就绪）
    backburn_node = TimerAction(
        period=6.0,
        actions=[
            Node(
                package="backburn_demo",
                executable="backburn_node.py",
                name="backburn_demo_node",
                output="screen",
                parameters=[moveit_config.to_dict()],
            )
        ],
    )

    return LaunchDescription([
        static_tf,
        robot_state_publisher,
        ros2_control_node,
        spawn_joint_state_broadcaster,
        spawn_fairino_controller,
        move_group_node,
        rviz_node,
        backburn_node,
    ])
