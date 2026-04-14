#!/usr/bin/env python3.10
"""
背烧仿真节点 - Fairino FR5 机械臂
在机械臂上方设置目标点，末端依次靠近，使用 MoveIt2 规划轨迹。
"""

import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from rclpy.duration import Duration

import math
import time

from geometry_msgs.msg import PoseStamped, Pose, Point, Quaternion
from visualization_msgs.msg import Marker, MarkerArray
from std_msgs.msg import ColorRGBA, Header
from moveit_msgs.srv import GetPositionIK
from moveit_msgs.msg import (
    PositionIKRequest, RobotState, Constraints,
    JointConstraint, MoveItErrorCodes
)
from moveit_msgs.action import MoveGroup
from moveit_msgs.msg import (
    MotionPlanRequest, WorkspaceParameters,
    Constraints, JointConstraint,
    BoundingVolume, PositionConstraint, OrientationConstraint
)
from shape_msgs.msg import SolidPrimitive
from control_msgs.action import FollowJointTrajectory
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint
from sensor_msgs.msg import JointState

# 目标点定义：在机械臂基座坐标系中，机械臂上方的几个点
# FR5 臂展约 924mm
# 仰态背烧：目标点在机械臂正上方高处（模拟顶部工件），
# 末端执行器朝上靠近目标点（仰焊姿态，末端法向量朝+Z）
# 5个目标点排列在正前方上方的一条横向弧线上
TARGET_POINTS = [
    # (x, y, z, label)  单位: 米，相对 base_link
    (0.25,  0.28, 0.82, "P1"),
    (0.30,  0.14, 0.84, "P2"),
    (0.32,  0.00, 0.84, "P3"),
    (0.30, -0.14, 0.84, "P4"),
    (0.25, -0.28, 0.82, "P5"),
]

# 仰态姿态：末端朝上，wrist3_link Z轴指向 +Z（世界坐标朝上）
# FR5 URDF 分析：wrist3_link Z轴默认朝 -Y，需绕世界Z轴旋转使Z轴朝上
# 四元数 (x=0, y=0, z=0, w=1) 即单位旋转，使 wrist3_link Z轴 = [0,0,1]（朝上）
END_EFFECTOR_ORIENTATION = Quaternion(x=0.0, y=0.0, z=0.0, w=1.0)

JOINT_NAMES = ["j1", "j2", "j3", "j4", "j5", "j6"]
PLANNING_GROUP = "fairino5_v6_group"
EEF_LINK = "wrist3_link"
BASE_FRAME = "base_link"

# Home：仰态背烧预备姿态（末端朝上）
# j5=+1.5708 使末端Z轴朝上，j2/j3/j4 使手臂前伸偏高
HOME_JOINTS = [0.0, -1.2, 0.8, -1.0, 1.5708, 0.0]


class BackburnDemoNode(Node):
    def __init__(self):
        super().__init__("backburn_demo_node")

        # 目标点可视化发布
        self._marker_pub = self.create_publisher(
            MarkerArray, "/backburn_targets", 10
        )

        # IK 服务客户端
        self._ik_client = self.create_client(
            GetPositionIK, "/compute_ik"
        )

        # MoveGroup Action 客户端（用于规划）
        self._move_group_client = ActionClient(
            self, MoveGroup, "/move_action"
        )

        # FollowJointTrajectory Action（用于执行）
        self._fjtc = ActionClient(
            self,
            FollowJointTrajectory,
            "/fairino5_controller/follow_joint_trajectory",
        )

        # 当前关节状态
        self._current_joints = [0.0] * 6
        self._joint_state_sub = self.create_subscription(
            JointState, "/joint_states", self._joint_state_cb, 10
        )

        self.get_logger().info("BackburnDemo 节点已启动，等待服务...")

    def _joint_state_cb(self, msg: JointState):
        name_to_idx = {n: i for i, n in enumerate(msg.name)}
        for i, jname in enumerate(JOINT_NAMES):
            if jname in name_to_idx:
                self._current_joints[i] = msg.position[name_to_idx[jname]]

    # ------------------------------------------------------------------
    # 发布目标点球体 Marker
    # ------------------------------------------------------------------
    def publish_markers(self, highlight_idx: int = -1):
        ma = MarkerArray()
        colors = [
            (1.0, 0.2, 0.2, 1.0),   # 红
            (1.0, 0.6, 0.0, 1.0),   # 橙
            (0.2, 0.9, 0.2, 1.0),   # 绿
            (0.2, 0.5, 1.0, 1.0),   # 蓝
            (0.8, 0.2, 0.9, 1.0),   # 紫
        ]

        for i, (x, y, z, label) in enumerate(TARGET_POINTS):
            # 球体
            m = Marker()
            m.header.frame_id = BASE_FRAME
            m.header.stamp = self.get_clock().now().to_msg()
            m.ns = "backburn_targets"
            m.id = i
            m.type = Marker.SPHERE
            m.action = Marker.ADD
            m.pose.position = Point(x=x, y=y, z=z)
            m.pose.orientation.w = 1.0
            # 当前激活的球体放大
            scale = 0.08 if i == highlight_idx else 0.06
            m.scale.x = scale
            m.scale.y = scale
            m.scale.z = scale
            r, g, b, a = colors[i % len(colors)]
            # 当前激活球体更亮
            if i == highlight_idx:
                m.color = ColorRGBA(r=1.0, g=1.0, b=0.0, a=1.0)
            else:
                m.color = ColorRGBA(r=r, g=g, b=b, a=a)
            ma.markers.append(m)

            # 文字标签
            t = Marker()
            t.header.frame_id = BASE_FRAME
            t.header.stamp = m.header.stamp
            t.ns = "backburn_labels"
            t.id = i + 100
            t.type = Marker.TEXT_VIEW_FACING
            t.action = Marker.ADD
            t.pose.position = Point(x=x, y=y, z=z + 0.08)
            t.pose.orientation.w = 1.0
            t.scale.z = 0.05
            t.color = ColorRGBA(r=1.0, g=1.0, b=1.0, a=1.0)
            t.text = label
            ma.markers.append(t)

        self._marker_pub.publish(ma)

    # ------------------------------------------------------------------
    # 用 MoveGroup action 规划并执行到目标位姿
    # ------------------------------------------------------------------
    def move_to_pose(self, target_pose: Pose, description: str = "") -> bool:
        self.get_logger().info(f"规划前往: {description}")

        if not self._move_group_client.wait_for_server(timeout_sec=10.0):
            self.get_logger().error("MoveGroup action server 未就绪")
            return False

        # 构建规划请求
        goal = MoveGroup.Goal()
        req = MotionPlanRequest()
        req.group_name = PLANNING_GROUP
        req.num_planning_attempts = 10
        req.allowed_planning_time = 5.0
        req.max_velocity_scaling_factor = 0.3   # 速度30%，稳定
        req.max_acceleration_scaling_factor = 0.2

        # 起始状态（当前状态，让 MoveGroup 自己从 /joint_states 获取）
        req.start_state.is_diff = True

        # 目标：末端位姿约束
        goal_constraints = Constraints()

        # 位置约束
        pos_constraint = PositionConstraint()
        pos_constraint.header.frame_id = BASE_FRAME
        pos_constraint.link_name = EEF_LINK
        pos_constraint.target_point_offset.x = 0.0
        pos_constraint.target_point_offset.y = 0.0
        pos_constraint.target_point_offset.z = 0.0

        bv = BoundingVolume()
        sp = SolidPrimitive()
        sp.type = SolidPrimitive.SPHERE
        sp.dimensions = [0.01]   # 允许 1cm 误差
        bv.primitives = [sp]

        pose_stamped = PoseStamped()
        pose_stamped.header.frame_id = BASE_FRAME
        pose_stamped.pose = target_pose
        bv.primitive_poses = [pose_stamped.pose]
        pos_constraint.constraint_region = bv
        pos_constraint.weight = 1.0
        goal_constraints.position_constraints = [pos_constraint]

        # 姿态约束
        ori_constraint = OrientationConstraint()
        ori_constraint.header.frame_id = BASE_FRAME
        ori_constraint.link_name = EEF_LINK
        ori_constraint.orientation = target_pose.orientation
        ori_constraint.absolute_x_axis_tolerance = 0.3
        ori_constraint.absolute_y_axis_tolerance = 0.3
        ori_constraint.absolute_z_axis_tolerance = 0.3
        ori_constraint.weight = 0.5
        goal_constraints.orientation_constraints = [ori_constraint]

        req.goal_constraints = [goal_constraints]
        goal.request = req
        goal.planning_options.plan_only = False
        goal.planning_options.look_around = False
        goal.planning_options.replan = True
        goal.planning_options.replan_attempts = 3

        future = self._move_group_client.send_goal_async(goal)
        rclpy.spin_until_future_complete(self, future, timeout_sec=15.0)

        if not future.done():
            self.get_logger().error("MoveGroup goal 超时")
            return False

        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error("MoveGroup goal 被拒绝")
            return False

        result_future = goal_handle.get_result_async()
        rclpy.spin_until_future_complete(self, result_future, timeout_sec=30.0)

        if not result_future.done():
            self.get_logger().error("MoveGroup result 超时")
            return False

        result = result_future.result().result
        ec = result.error_code.val
        if ec == MoveItErrorCodes.SUCCESS:
            self.get_logger().info(f"成功到达: {description}")
            return True
        else:
            self.get_logger().warn(f"规划失败 error_code={ec}，尝试关节空间回退")
            return False

    # ------------------------------------------------------------------
    # 用 IK + FollowJointTrajectory 直接执行（备用方案）
    # ------------------------------------------------------------------
    def move_to_joints_direct(self, joint_positions: list, duration_sec: float = 4.0) -> bool:
        if not self._fjtc.wait_for_server(timeout_sec=10.0):
            self.get_logger().error("FollowJointTrajectory server 未就绪")
            return False

        goal = FollowJointTrajectory.Goal()
        traj = JointTrajectory()
        traj.joint_names = JOINT_NAMES

        # 插值：当前 -> 目标（5个中间点让运动平滑）
        steps = 20
        pts = []
        for s in range(1, steps + 1):
            alpha = s / steps
            # 三次缓动（ease in/out）
            alpha_smooth = alpha * alpha * (3 - 2 * alpha)
            pt = JointTrajectoryPoint()
            pt.positions = [
                self._current_joints[i] + alpha_smooth * (joint_positions[i] - self._current_joints[i])
                for i in range(6)
            ]
            pt.velocities = [0.0] * 6
            t = duration_sec * s / steps
            pt.time_from_start.sec = int(t)
            pt.time_from_start.nanosec = int((t - int(t)) * 1e9)
            pts.append(pt)

        traj.points = pts
        goal.trajectory = traj

        future = self._fjtc.send_goal_async(goal)
        rclpy.spin_until_future_complete(self, future, timeout_sec=15.0)
        if not future.done():
            return False

        gh = future.result()
        if not gh.accepted:
            return False

        result_future = gh.get_result_async()
        rclpy.spin_until_future_complete(self, result_future, timeout_sec=duration_sec + 5.0)
        return result_future.done()

    # ------------------------------------------------------------------
    # 用 MoveGroup 规划到关节目标
    # ------------------------------------------------------------------
    def move_to_joints_via_moveit(self, joint_positions: list, description: str = "") -> bool:
        self.get_logger().info(f"规划关节目标: {description}")

        if not self._move_group_client.wait_for_server(timeout_sec=10.0):
            return False

        goal = MoveGroup.Goal()
        req = MotionPlanRequest()
        req.group_name = PLANNING_GROUP
        req.num_planning_attempts = 10
        req.allowed_planning_time = 5.0
        req.max_velocity_scaling_factor = 0.25
        req.max_acceleration_scaling_factor = 0.2
        req.start_state.is_diff = True

        goal_constraints = Constraints()
        for i, (jname, jval) in enumerate(zip(JOINT_NAMES, joint_positions)):
            jc = JointConstraint()
            jc.joint_name = jname
            jc.position = jval
            jc.tolerance_above = 0.01
            jc.tolerance_below = 0.01
            jc.weight = 1.0
            goal_constraints.joint_constraints.append(jc)

        req.goal_constraints = [goal_constraints]
        goal.request = req
        goal.planning_options.plan_only = False
        goal.planning_options.replan = True
        goal.planning_options.replan_attempts = 3

        future = self._move_group_client.send_goal_async(goal)
        rclpy.spin_until_future_complete(self, future, timeout_sec=15.0)
        if not future.done():
            return False

        gh = future.result()
        if not gh.accepted:
            return False

        result_future = gh.get_result_async()
        rclpy.spin_until_future_complete(self, result_future, timeout_sec=30.0)
        if not result_future.done():
            return False

        result = result_future.result().result
        ec = result.error_code.val
        if ec == MoveItErrorCodes.SUCCESS:
            self.get_logger().info(f"关节目标到达: {description}")
            return True
        else:
            self.get_logger().warn(f"关节规划失败 error_code={ec}")
            return False

    # ------------------------------------------------------------------
    # 计算 IK
    # ------------------------------------------------------------------
    def compute_ik(self, target_pose: Pose, seed_joints: list = None) -> list:
        if not self._ik_client.wait_for_service(timeout_sec=10.0):
            self.get_logger().error("IK 服务未就绪")
            return None

        req = GetPositionIK.Request()
        ik_req = PositionIKRequest()
        ik_req.group_name = PLANNING_GROUP
        ik_req.ik_link_name = EEF_LINK
        ik_req.avoid_collisions = True
        ik_req.timeout.sec = 1
        ik_req.timeout.nanosec = 0

        ps = PoseStamped()
        ps.header.frame_id = BASE_FRAME
        ps.header.stamp = self.get_clock().now().to_msg()
        ps.pose = target_pose
        ik_req.pose_stamped = ps

        # 种子状态
        if seed_joints is not None:
            js = JointState()
            js.name = JOINT_NAMES
            js.position = seed_joints
            ik_req.robot_state.joint_state = js
        else:
            ik_req.robot_state.is_diff = True

        req.ik_request = ik_req

        future = self._ik_client.call_async(req)
        rclpy.spin_until_future_complete(self, future, timeout_sec=5.0)

        if not future.done():
            self.get_logger().error("IK 服务调用超时")
            return None

        resp = future.result()
        if resp.error_code.val != MoveItErrorCodes.SUCCESS:
            self.get_logger().warn(f"IK 求解失败，error_code={resp.error_code.val}")
            return None

        js = resp.solution.joint_state
        result = []
        name_to_pos = dict(zip(js.name, js.position))
        for jname in JOINT_NAMES:
            if jname not in name_to_pos:
                self.get_logger().warn(f"IK 结果缺少关节 {jname}")
                return None
            result.append(name_to_pos[jname])
        return result

    # ------------------------------------------------------------------
    # 主流程
    # ------------------------------------------------------------------
    def run(self):
        self.get_logger().info("=== 背烧仿真开始 ===")

        # 等待关节状态订阅建立
        self.get_logger().info("等待关节状态...")
        for _ in range(50):
            rclpy.spin_once(self, timeout_sec=0.1)
        time.sleep(1.0)

        # 持续发布 markers（先发布几帧让 RViz 显示）
        self.get_logger().info("发布目标点 Markers...")
        for _ in range(10):
            self.publish_markers(highlight_idx=-1)
            rclpy.spin_once(self, timeout_sec=0.05)
        time.sleep(0.5)

        # 先回到 Home
        self.get_logger().info("回到 Home 位置...")
        ok = self.move_to_joints_via_moveit(HOME_JOINTS, "Home")
        if not ok:
            # 备用：直接下发轨迹
            self.get_logger().warn("MoveIt Home 失败，尝试直接轨迹")
            self.move_to_joints_direct(HOME_JOINTS, duration_sec=5.0)
        time.sleep(1.5)

        # 依次访问每个目标点
        prev_joints = HOME_JOINTS[:]

        for i, (x, y, z, label) in enumerate(TARGET_POINTS):
            self.get_logger().info(f"\n{'='*40}")
            self.get_logger().info(f"  前往目标点 {label}: ({x:.2f}, {y:.2f}, {z:.2f})")
            self.get_logger().info(f"{'='*40}")

            # 高亮当前目标点
            for _ in range(5):
                self.publish_markers(highlight_idx=i)
                rclpy.spin_once(self, timeout_sec=0.05)

            # 构建目标位姿（末端朝上，仰态背烧姿态）
            target_pose = Pose()
            target_pose.position.x = x
            target_pose.position.y = y
            target_pose.position.z = z
            target_pose.orientation = END_EFFECTOR_ORIENTATION

            # 先用 IK 求解关节角度
            ik_joints = self.compute_ik(target_pose, seed_joints=prev_joints)

            if ik_joints is not None:
                self.get_logger().info(f"IK 求解成功: {[f'{v:.3f}' for v in ik_joints]}")
                # 用 MoveIt 规划（保证无碰撞、平滑轨迹）
                ok = self.move_to_joints_via_moveit(ik_joints, f"目标{label}")
                if ok:
                    prev_joints = ik_joints[:]
                else:
                    self.get_logger().warn("MoveIt 规划失败，尝试直接位姿规划")
                    ok = self.move_to_pose(target_pose, label)
                    if not ok:
                        self.get_logger().warn("位姿规划也失败，跳过此点")
            else:
                self.get_logger().warn("IK 失败，尝试直接位姿规划")
                ok = self.move_to_pose(target_pose, label)

            # 到达后停顿 2.5 秒（模拟背烧停留，时间稍长更真实）
            for _ in range(50):
                self.publish_markers(highlight_idx=i)
                rclpy.spin_once(self, timeout_sec=0.05)
            time.sleep(2.0)

        # 全部完成，再次高亮所有点（闪烁效果）
        self.get_logger().info("\n=== 背烧完成！返回 Home ===")
        for _ in range(5):
            self.publish_markers(highlight_idx=-1)
            rclpy.spin_once(self, timeout_sec=0.1)

        # 返回 Home
        self.move_to_joints_via_moveit(HOME_JOINTS, "Home（完成）")
        time.sleep(2.0)

        # 持续发布 markers 保持显示
        for _ in range(30):
            self.publish_markers(highlight_idx=-1)
            rclpy.spin_once(self, timeout_sec=0.1)

        self.get_logger().info("背烧仿真完成！")


def main(args=None):
    rclpy.init(args=args)
    node = BackburnDemoNode()
    try:
        node.run()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
