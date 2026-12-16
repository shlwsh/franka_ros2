# Franka ROS 2 Docker（Humble）开发环境说明

> **现行入口已改为** [sop/开发环境安装部署手册_v1.2_20261216-103646.md](./sop/开发环境安装部署手册_v1.2_20261216-103646.md)。本文只保留当时的短篇记录，不再单独作为安装步骤。

> 对应官方 [README.md](../README.md) 的 **Docker Container Installation / Option A**。  
> 适用本机：Ubuntu 24.04（Noble）/ aarch64；主机无本机 Humble apt 包，故采用容器内 Humble。

## 1. 当前状态（2026-12-16）

| 项 | 状态 |
|----|------|
| 镜像 | `franka_ros2-franka_ros2_humble` 已构建 |
| 容器名 | `franka_ros2_humble`（与 README 中的 `franka_ros2` 不同，以 `docker-compose.yml` 为准） |
| 依赖 | `src/franka_description`、`src/libfranka`、`src/olvx_descriptions_module` 已导入 |
| 编译 | 容器内 `colcon build`：**17 packages finished**（`-DBUILD_TESTING=OFF`） |
| 冒烟 | `moveit.launch.py` + fake hardware：`fr3_arm_controller` / `joint_state_broadcaster` 已加载并激活 |

## 2. 一次性准备

```bash
cd /path/to/franka_ros2

# UID/GID（挂载权限）
echo -e "USER_UID=$(id -u)\nUSER_GID=$(id -g)" > .env

# 外部依赖（仓库约定放在 src/；勿再在仓库根目录放同名包，否则会重复）
# 本机无 apt 版 vcstool 时可用 git：
git clone --branch 2.7.0 --depth 1 https://github.com/frankarobotics/franka_description.git src/franka_description
git clone --branch 0.20.4 --recursive --depth 1 https://github.com/frankarobotics/libfranka.git src/libfranka
git clone --branch main --depth 1 https://github.com/olive-robotics/olvx_descriptions_module.git src/olvx_descriptions_module
```

已有 `vcstool` 时：

```bash
vcs import src < dependency.repos --recursive --skip-existing
```

## 3. 构建镜像（本机代理注意）

容器构建阶段若继承宿主机 `HTTP_PROXY=http://127.0.0.1:7897`，**容器内的 127.0.0.1 不是宿主机**，apt 会失败。本机实测可用方式：

```bash
mkdir -p /tmp/docker-noproxy
printf '%s\n' '{' '  "proxies": {}' '}' > /tmp/docker-noproxy/config.json
export DOCKER_CONFIG=/tmp/docker-noproxy
export HTTP_PROXY=http://127.0.0.1:7897 HTTPS_PROXY=http://127.0.0.1:7897
export http_proxy=$HTTP_PROXY https_proxy=$HTTPS_PROXY

docker buildx build --network=host --load \
  --build-arg USER_UID=$(id -u) --build-arg USER_GID=$(id -g) \
  --build-arg http_proxy=http://127.0.0.1:7897 \
  --build-arg https_proxy=http://127.0.0.1:7897 \
  --build-arg HTTP_PROXY=http://127.0.0.1:7897 \
  --build-arg HTTPS_PROXY=http://127.0.0.1:7897 \
  -t franka_ros2-franka_ros2_humble \
  -f Dockerfile .
```

无本地代理、且容器默认网络可直连外网时，可改用 README 的 `docker compose build`。

### 相对上游的本地修补

- `.dockerignore`：排除 `src/` 等，避免 COPY 后再 `vcs import` 产生重复包。
- `Dockerfile` `rosdep --skip-keys`：增加 `python3-pytest-asyncio-pip`、`python3-httpx-pip`、`python3-pytest-playwright-pip`（`franka_api_server` 测试用 pip 键，rosdep 无定义）。

## 4. 启动与进入容器

```bash
docker compose up -d
docker exec -it franka_ros2_humble /bin/bash
```

## 5. 容器内编译与加载

```bash
source /opt/ros/humble/setup.bash
cd /ros2_ws
colcon build --symlink-install --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTS=OFF -DBUILD_TESTING=OFF
source install/setup.bash
```

说明：

- 仅 `-DBUILD_TESTS=OFF` **不够**：`franka_hardware` 仍会编测试目标；需同时 `-DBUILD_TESTING=OFF`。
- `docker-compose.yml` 只挂载 `./` → `/ros2_ws/src`，**`build/` / `install/` / `log/` 在容器可写层**。`docker compose down` 后需重新 `colcon build`。

## 6. 假硬件验证

```bash
source /opt/ros/humble/setup.bash
source /ros2_ws/install/setup.bash
ros2 launch franka_fr3_moveit_config moveit.launch.py robot_ip:=dont-care use_fake_hardware:=true
```

期望看到 `controller_manager` 加载并激活 `fr3_arm_controller`、`joint_state_broadcaster`。无显示器或超时掐断时，`move_group`/`rviz2` 可能异常退出，不影响“硬件接口 + 控制器”冒烟结论。

## 7. 停止

```bash
docker compose down -t 0
```

## 8. 论文 I 课题 Python

算法虚拟环境在宿主机 `franka_api_server/.venv`；带 `rclpy` 的 API 环境在容器内 `franka_api_server/.venv-humble`。变量见 [paper1/V19/ENV.md](../doctor/paper1/docs-zh/V19/ENV.md)，安装步骤见 [sop/开发环境安装部署手册_v1.2_20261216-103646.md](./sop/开发环境安装部署手册_v1.2_20261216-103646.md)。

## 9. 与本机 Jazzy 文档的关系

主机为 Ubuntu 24.04 时，本地脚本（如 `scripts/start.sh`）默认找 `/opt/ros/jazzy`。那是另一条路径，见 [install-guide-jazzy.md](./install-guide-jazzy.md)。  
**官方 README 推荐且与 CI 一致的是 Humble**；本说明走 Docker Humble。
