# Franka Robotics 科研机器人的 ROS 2 集成

[![CI](https://github.com/frankarobotics/franka_ros2/actions/workflows/ci.yml/badge.svg)](https://github.com/frankarobotics/franka_ros2/actions/workflows/ci.yml)

> **注意：** _franka_ros2_ 官方不支持 Windows。WSL 中可以运行。

## 本仓库现行入口（2026-12-16）

本机为 Ubuntu 24.04 / aarch64。下面是上游说明的中文译文。本机安装、编译和论文 I 环境以中文手册为准。

| 要做的事 | 入口 |
|----------|------|
| 安装、编译、论文 I 环境 | [docs-zh/sop/开发环境安装部署手册_v1.0_20261216-093331.md](docs-zh/sop/开发环境安装部署手册_v1.0_20261216-093331.md) |
| 按任务找文档 | [项目说明手册.md](项目说明手册.md) |
| 登记和推进任务 | [docs/todo/CURRENT.md](docs/todo/CURRENT.md) |
| 文档怎么修订 | [docs-md/dev/通用项目文档管理规范_v1.1_20261215-101129.md](docs-md/dev/通用项目文档管理规范_v1.1_20261215-101129.md) |
| 任务怎么分级 | [docs/sop/README.md](docs/sop/README.md) |

已在该手册对应的环境里验证：Docker Humble 镜像可启动，容器内 17 个包编译通过，假硬件控制器可激活，论文 I 的 Edge-IQA 与 `PAPER1_MODE` API 冒烟通过。本仓库 `docker-compose.yml` 里的容器名是 `franka_ros2_humble`。

## 目录

- [关于](#关于)
- [注意](#注意)
- [安装与配置](#安装与配置)
  - [本机安装](#本机安装)
  - [Docker 容器安装](#docker-容器安装)
- [测试构建](#测试构建)
- [测试配置](#测试配置)
- [故障排除](#故障排除)
  - [libfranka: UDP receive: Timeout error](#libfranka-udp-receive-timeout-error)
- [贡献指南](#贡献指南)
- [许可证](#许可证)
- [联系方式](#联系方式)

## 关于

**franka_ros2** 提供 **libfranka** 的 **ROS 2** 集成，用于在 ROS 2 中控制 Franka Robotics 科研机械臂。

仓库附带 `Dockerfile` 和 `docker-compose.yml`。也可以在本机直接构建，但需要自行安装一部分依赖，其余依赖由 ROS 2 构建系统（例如 **rosdep**）安装。本机安装会带入大量库，可能和现有环境冲突。Docker 把这些依赖放进容器，并在不同机器上保持同一套构建环境。因此推荐使用 Docker。

## 注意

此包仍在快速开发中，可能出现不兼容变更。发现问题请到 [GitHub Issues](https://github.com/frankarobotics/franka_ros2/issues) 反馈。

## 安装与配置

## Franka ROS 2 依赖设置

仓库中的 `.repos` 文件用于克隆 Franka ROS 2 所需的外部依赖。

## 前置要求

## 本机安装

1. **安装 ROS 2 开发环境**

    **franka_ros2** 基于 **ROS 2 Humble**。

    安装步骤见官方 [Humble 安装指南](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html)。指南里有两种安装范围：**桌面版**和**基础版**。

    ### 选择其中一种

    - **桌面版**（`ros-humble-desktop`）
      含 GUI 和可视化组件（如 RViz、Gazebo）。需要仿真或可视化时选用。

    - **基础版**（`ros-humble-ros-base`）
      只含 ROS 2 核心库。适合资源紧张或无图形界面的机器。

    ```bash
    # 将 <YOUR CHOICE> 换成 ros-humble-desktop 或 ros-humble-ros-base
    sudo apt install <YOUR CHOICE>
    ```

    再安装开发工具：

    ```bash
    sudo apt install ros-dev-tools
    ```

    安装完成后一般会自动加载 ROS 2 环境。若当前终端尚未加载，执行：

    ```bash
    source /opt/ros/humble/setup.sh
    ```

    Ubuntu 24.04 不能用 apt 安装 Humble。本机请改用文首手册中的 Docker 流程。

2. **创建 ROS 2 工作空间**

   ```bash
   mkdir -p ~/franka_ros2_ws/src
   cd ~/franka_ros2_ws  # 停在工作空间根目录，不要进入 src
   ```

3. **克隆仓库**

    ```bash
    git clone https://github.com/frankarobotics/franka_ros2.git src
    ```

4. **导入依赖仓库**

    ```bash
    vcs import src < src/dependency.repos --recursive --skip-existing
    ```

5. **安装系统依赖**

   ```bash
   rosdep install --from-paths src --ignore-src --rosdistro humble -y
   ```

6. **编译**

   ```bash
   # --symlink-install 减少磁盘占用，并让源码修改更快反映到安装空间
   colcon build --symlink-install --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTS=OFF
   ```

   在本机 Docker Humble 中，还需要同时加上 `-DBUILD_TESTING=OFF`，见文首手册。

7. **加载工作空间**

   ```bash
   source install/setup.sh
   ```

## Docker 容器安装

`Dockerfile` 和 `docker-compose.yml` 让你不必在宿主机安装 ROS 2 就能使用这些包。仓库也提供 Visual Studio Code Dev Container 配置。

VS Code 开发容器的准备步骤见 [开发容器教程](https://code.visualstudio.com/docs/devcontainers/tutorial)。

1. **克隆仓库**

    ```bash
    git clone https://github.com/frankarobotics/franka_ros2.git
    cd franka_ros2
    ```

    命令行和 VS Code 二选一。

    - 选项 A：只用命令行和 Docker Compose。
    - 选项 B：用 VS Code 的开发容器。

### 选项 A：使用 Docker Compose

2. **写入当前用户的 UID 和 GID**

    ```bash
    echo -e "USER_UID=$(id -u $USER)\nUSER_GID=$(id -g $USER)" > .env
    ```

    容器挂载本目录时用这两个值对齐文件属主。

3. **构建镜像**

    ```bash
    docker compose build
    ```

    宿主机代理指向 `127.0.0.1` 时，按文首手册使用 `--network=host` 构建。

4. **启动容器**

    ```bash
    docker compose up -d
    ```

5. **进入容器**

    ```bash
    docker exec -it franka_ros2_humble /bin/bash
    ```

    本仓库 compose 文件中的容器名是 `franka_ros2_humble`。

6. **导入最新依赖**

    ```bash
    vcs import src < src/dependency.repos --recursive --skip-existing
    ```

    本仓库已把依赖放在 `src/`。重复导入时使用 `--skip-existing`。

7. **编译工作空间**

    ```bash
    colcon build --symlink-install --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTS=OFF -DBUILD_TESTING=OFF
    ```

8. **加载编译结果**

    ```bash
    source install/setup.bash
    ```

9. **退出并删除容器**

    ```bash
    docker compose down -t 0
    ```

    `install/` 在容器层。删除容器后需要重新编译。

### 选项 B：在 Visual Studio Code 中使用开发容器

2. **用 VS Code 打开 `franka_ros2` 文件夹。**

3. **提示出现时选择「在容器中重新打开」（Reopen in Container）。**

    容器会按需要自动构建。

4. **导入依赖**

    ```bash
    vcs import src < src/dependency.repos --recursive --skip-existing
    ```

5. **在终端中编译**

    ```bash
    colcon build --symlink-install --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTS=OFF -DBUILD_TESTING=OFF
    ```

6. **加载工作空间**

    ```bash
    source install/setup.bash
    ```

## 测试构建

```bash
colcon test
```

> franka_ros2 仍在开发中，出现警告是预期情况。

## 测试配置

### 运行示例应用

没有实体机器人时，可以用假硬件检查环境：

```bash
ros2 launch franka_fr3_moveit_config moveit.launch.py robot_ip:=dont-care use_fake_hardware:=true
```

`load_gripper` 用来打开或关闭末端执行器，`ee_id` 用来选择型号。默认启用 Franka Hand。

若要使用命名空间，传入 `namespace`，并在 `moveit.rviz` 的 `Move Group Namespace` 中填入同一个名字。

### 运行示例控制器

先在 `franka.config.yaml` 中写好配置，再启动：

```bash
ros2 launch franka_bringup example.launch.py controller_name:=your_desired_controller
```

控制器名称见 `controllers.yaml`。

### 为不同机器人指定不同控制器

多台机器人可以分别指定控制器。下面是三台机器人的例子：

```bash
ros2 launch franka_bringup example.launch.py controller_names:="cartesian_elbow_example_controller,joint_impedance_example_controller,cartesian_velocity_example_controller"
```

若控制器数量少于机器人数量，所有机器人都使用第一个控制器。也可以使用 TMR 控制器。

### 移动 TMRv0.2

在 `franka_bringup/config/tmr.config.yaml` 中填写机器人 IP，需要时再改命名空间。

使用 Xbox 手柄：

```bash
ros2 launch franka_bringup mobile_teleop.launch.py
```

该启动文件会拉起遥控所需的附加节点。

使用键盘时，一个终端启动：

```bash
ros2 launch franka_bringup example.launch.py controller_names:="swerve_drive_controller" robot_config_file:="tmr.config.yaml"
```

另一个终端启动：

```bash
ros2 run teleop_twist_keyboard teleop_twist_keyboard --ros-args -p stamped:=true --remap /cmd_vel:=/swerve_drive_controller/cmd_vel
```

### 用 Gazebo 运行示例

Gazebo 示例见 [franka_gazebo](./franka_gazebo/README.md)。

## 故障排除

### `libfranka: UDP receive: Timeout error`

与机器人通信出现 UDP 接收超时时，不要使用 Docker Desktop。它往往不具备与机器人通信所需的实时能力。使用 Docker Engine 即可。

稳定通信还需要实时内核。设置方法见 [Franka Linux 安装文档](https://frankarobotics.github.io/docs/installation_linux.html#setting-up-the-real-time-kernel)。

## 贡献指南

欢迎贡献。请阅读 [CONTRIBUTING.md](https://github.com/frankarobotics/franka_ros2/blob/humble/CONTRIBUTING.md)。

## 许可证

franka_ros2 的全部包使用 Apache 2.0 许可证。

## 联系方式

问题和支持请提交到 [GitHub Issues](https://github.com/frankarobotics/franka_ros2/issues)。

更多接口说明见 [Franka 控制接口（FCI）文档](https://frankarobotics.github.io/docs)。
