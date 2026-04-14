#!/usr/bin/env bash
# 背烧仿真完整启动 + 录制脚本
set -e

OUTPUT_DIR="/home"
VIDEO_FILE="$OUTPUT_DIR/backburn_simulation.mp4"
LOG_DIR="/tmp/backburn_logs"
mkdir -p $LOG_DIR

echo "============================================"
echo "  法奥机械臂背烧仿真 启动脚本"
echo "============================================"

# ---------- 环境 ----------
export DISPLAY=:1
export XDG_RUNTIME_DIR=/tmp/runtime-root
mkdir -p $XDG_RUNTIME_DIR
chmod 700 $XDG_RUNTIME_DIR

# ---------- 清理残留进程 ----------
pkill -f "Xvfb" 2>/dev/null || true
pkill -f "fluxbox" 2>/dev/null || true
pkill -f "rviz2" 2>/dev/null || true
pkill -f "move_group" 2>/dev/null || true
pkill -f "ros2_control_node" 2>/dev/null || true
pkill -f "backburn_node" 2>/dev/null || true
pkill -f "ffmpeg.*x11grab" 2>/dev/null || true
sleep 2

# ---------- 启动虚拟显示 ----------
echo "[1/6] 启动 Xvfb (1280x900x24)..."
Xvfb :1 -screen 0 1280x900x24 -ac &
XVFB_PID=$!
sleep 2

echo "[2/6] 启动 fluxbox 桌面..."
DISPLAY=:1 fluxbox &
FLUXBOX_PID=$!
sleep 1

# ---------- ROS 环境 ----------
source /opt/ros/humble/setup.bash
source /home/ros2_ws/install/setup.bash
source /home/ros2_ws/src/install/setup.bash 2>/dev/null || true

# ---------- 启动仿真 ----------
echo "[3/6] 启动 MoveIt2 仿真 + RViz..."
DISPLAY=:1 ros2 launch backburn_demo backburn_sim.launch.py \
    > $LOG_DIR/ros2.log 2>&1 &
ROS_PID=$!

# 等待 RViz 完全启动
echo "[4/6] 等待 RViz 就绪 (15秒)..."
sleep 15

# ---------- 开始录制 ----------
echo "[5/6] 开始录制 RViz 画面..."
ffmpeg -y \
    -f x11grab \
    -framerate 25 \
    -video_size 1280x900 \
    -i :1.0 \
    -c:v libx264 \
    -preset fast \
    -crf 23 \
    -pix_fmt yuv420p \
    "$VIDEO_FILE" \
    > $LOG_DIR/ffmpeg.log 2>&1 &
FFMPEG_PID=$!

echo "录制已开始 (PID=$FFMPEG_PID)，视频: $VIDEO_FILE"
echo ""

# ---------- 等待仿真完成 ----------
echo "[6/6] 等待背烧仿真完成..."
echo "      预计时长: ~90秒"
echo ""

# 等待 ROS 节点运行（背烧演示预计 90 秒内完成）
sleep 100

# 检查仿真是否还在运行
if kill -0 $ROS_PID 2>/dev/null; then
    echo "仿真仍在运行，再等待 30 秒..."
    sleep 30
fi

# ---------- 停止录制 ----------
echo ""
echo "停止录制..."
kill -SIGINT $FFMPEG_PID 2>/dev/null || true
sleep 3

# 强制停止
kill $FFMPEG_PID 2>/dev/null || true
wait $FFMPEG_PID 2>/dev/null || true

# ---------- 停止仿真 ----------
echo "停止 ROS2 进程..."
kill $ROS_PID 2>/dev/null || true
pkill -f "rviz2" 2>/dev/null || true
pkill -f "move_group" 2>/dev/null || true
pkill -f "ros2_control_node" 2>/dev/null || true
pkill -f "backburn_node" 2>/dev/null || true
sleep 2

kill $FLUXBOX_PID 2>/dev/null || true
kill $XVFB_PID 2>/dev/null || true

# ---------- 验证视频 ----------
echo ""
echo "============================================"
if [ -f "$VIDEO_FILE" ]; then
    SIZE=$(du -sh "$VIDEO_FILE" | cut -f1)
    echo "  视频录制成功!"
    echo "  文件: $VIDEO_FILE"
    echo "  大小: $SIZE"
    # 获取视频信息
    ffmpeg -i "$VIDEO_FILE" 2>&1 | grep -E "Duration|Video:" || true
else
    echo "  警告: 视频文件不存在，检查日志: $LOG_DIR/ffmpeg.log"
fi
echo "============================================"
