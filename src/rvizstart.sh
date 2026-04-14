#!/usr/bin/env bash
set -e

echo "========== RViz2 Web (VNC + noVNC) 启动中 =========="

# ---------- 基础环境 ----------
export DISPLAY=:1
export XDG_RUNTIME_DIR=/tmp/runtime-root
mkdir -p $XDG_RUNTIME_DIR
chmod 700 $XDG_RUNTIME_DIR

# ---------- 防止重复启动 ----------
pkill Xvfb || true
pkill fluxbox || true
pkill x11vnc || true
pkill websockify || true

# ---------- 启动虚拟显示 ----------
echo "[1/5] 启动 Xvfb"
Xvfb :1 -screen 0 1280x800x24 &
sleep 2

# ---------- 启动桌面 ----------
echo "[2/5] 启动 fluxbox"
fluxbox &
sleep 2

# ---------- 启动 VNC ----------
echo "[3/5] 启动 x11vnc"
x11vnc -display :1 -forever -nopw -shared -rfbport 5900 &
sleep 2

# ---------- 启动 noVNC ----------
echo "[4/5] 启动 noVNC (浏览器访问端口 8888)"
websockify --web=/usr/share/novnc/ 8888 localhost:5900 &
sleep 2

# ---------- ROS 环境 ----------
echo "[5/5] 启动 MoveIt Demo (RViz2)"

source /opt/ros/humble/setup.bash \
source /home/ros2_control_ws/install/setup.bash \
source install/setup.bash 

ros2 launch fairino5_v6_moveit2_config demo.launch.py

echo "========== RViz2 Web 已退出 =========="


