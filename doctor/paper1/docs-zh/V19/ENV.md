# 论文 I 环境变量（单仓库：franka_ros2）

> 算法与执行均在 **本仓库** 内，无需挂载 `ppt-builder`。

## 路径

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `FRANKA_ROS2_ROOT` | `/root/work/franka_ros2` | 本仓库根目录 |
| `PAPER1_ROOT` | `$FRANKA_ROS2_ROOT/doctor/paper1` | 论文 I 算法与实验（`edge_iqa/`、`langgraph_router/` 等） |

```bash
export FRANKA_ROS2_ROOT="/root/work/franka_ros2"
export PAPER1_ROOT="${FRANKA_ROS2_ROOT}/doctor/paper1"
# 可省略：franka_api_server 会自动解析仓库内 doctor/paper1
```

## API

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `FRANKA_API_BASE` | `http://127.0.0.1:8000/api/v1` | 边侧 FastAPI |
| `FRANKA_API_KEY` | `franka-api-default-key` | 与 `franka_api_server/config/api_server.yaml` 一致 |

## 论文模式

| 变量 | 说明 |
|------|------|
| `PAPER1_MODE=1` | 禁用 `controller`（刚度/碰撞）路由，仅论文 I 实验 |

## 快速检查

```bash
cd /root/work/franka_ros2
bash scripts/check_paper1_env.sh
```

## 启动顺序（辅轨闭环）

1. `colcon build --symlink-install`（本仓）  
2. `scripts/testall.sh`（MoveIt fake HW + API）  
3. `cd "$PAPER1_ROOT" && python -m langgraph_router.run ...`（阶段 3 起）  
4. 或 `scripts/paper1_closed_loop.sh`（阶段 3 起）

## 本机落地（Ubuntu 24.04 / aarch64，2026-12-16）

主机没有 ROS Jazzy。算法与 API 分成两套 Python 环境。完整安装步骤见 [开发环境安装部署手册](../../../../docs-zh/sop/开发环境安装部署手册_v1.1_20261216-101204.md)。

| 环境 | 路径 | Python | 用途 |
|------|------|--------|------|
| 课题算法 | `franka_api_server/.venv` | 3.12（宿主机） | `edge_iqa`、实验脚本、`pytest` |
| 边侧 API | `franka_api_server/.venv-humble` | 3.10（容器，`--system-site-packages`） | `rclpy` + FastAPI + Edge-IQA 子进程 |

两套环境都安装 `doctor/paper1/requirements-paper1.txt`，以及 `fastapi`、`uvicorn`、`pydantic`、`python-multipart`。目录已写入 `.gitignore`。

算法侧：

```bash
cd doctor/paper1
../../franka_api_server/.venv/bin/python -m pytest edge_iqa/tests -q
../../franka_api_server/.venv/bin/python -m edge_iqa.cli --image experiments/synthetic/clear/clear_0000.png --json
```

API 侧（容器网络为 host，需先 `docker compose up -d`）：

```bash
docker exec -u user franka_ros2_humble bash -lc '
source /opt/ros/humble/setup.bash
source /ros2_ws/install/setup.bash
export PAPER1_MODE=1
export PAPER1_ROOT=/ros2_ws/src/doctor/paper1
cd /ros2_ws/src
exec franka_api_server/.venv-humble/bin/python -m uvicorn franka_api_server.app:app --host 127.0.0.1 --port 8000
'
```

`PAPER1_MODE=1` 时 `/api/v1/controller/*` 返回 404。`scripts/check_paper1_env.sh` 仍检查 `/opt/ros/jazzy` 与宿主机 `install/setup.bash`，在本机上这两项不会通过；课题冒烟以上面两条命令为准。
