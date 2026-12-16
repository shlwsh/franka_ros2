# V1 四轴主动拾音臂

本目录集中维护诊室四轴主动拾音臂的设计资料、三维模型、ROS 2 仿真功能包、实时交互控制台与全链路验证数据。四个串联旋转关节依次负责底座偏航（J1）、肩部抬升（J2）、肘部伸展（J3）和腕部调平（J4）；随动主阵列 **M** 安装在腕部，固定参考阵列 **F** 提供第二条声源方位线并在调位期间承接 M ↔ F 音频交接。

[最新设计 v2.1](docs/智能语音诊疗机器人-V1智能寻声与主动调位高清拾音系统详细设计方案-v2.1-20261216.md) · [仿真效果与使用手册 v1.0](docs/v1.0_20261216_V1四轴语音臂仿真效果总结与使用说明手册.md) · [仿真实施方案](docs/v1.0_20261216-132804_V1主动拾音机械臂franka_ros2仿真实施方案.md) · [T15 配对验证总结](docs/validation/t15-summary.md) · [三维构件查看器](docs/assets/v1-active-2.1/viewer.html)

![四轴拾音臂、参考阵列与控制盒总装标注](docs/assets/v1-active-2.1/overview.png)

## 实施与验收

从[本仓任务台账](../docs/todo/CURRENT.md)进入[执行队列](../docs/todo/v1.0_20261216-093331_项目任务统一索引.md)，在 [G08 四轴臂大项](../docs/todo/groups/G08_V1主动拾音机械臂仿真.md)查看任务、验收记录和旧编号对照。实现、测试与交付在本目录进行，进度仅回写本仓台账。

## 仿真功能包与验证进展

目录内共维护 **6 个** `franka_v1_*` ROS 2 功能包，已完成 **T11–T15 全链路仿真闭环验证**（实测汇总见[仿真效果与使用手册](docs/v1.0_20261216_V1四轴语音臂仿真效果总结与使用说明手册.md)）：

| 功能包 | 职责 | 关键验证结果与数据 |
|---|---|---|
| [`franka_v1_description`](franka_v1_description/) | 四轴臂 URDF/SDF 模型生成器、5 件 STL 网格、装配与间隙校核 | 五工位定位误差 `< 0.06 mm`（[installed-stations.csv](docs/validation/installed-stations.csv)）；T12 16 条边扫描中 `M0↔MP/MD/MH` 净空 `20.383 mm`（PASS），`M0↔MX` 为 `18.142 mm`（`MARGINAL_REVIEW`，见 [t12-edge-clearance.csv](docs/validation/t12-edge-clearance.csv)） |
| [`franka_v1_sim_bringup`](franka_v1_sim_bringup/) | Gazebo Fortress 诊室启动、RViz 2 配置、无头工位验证、PyQt5 实时手工拖动控制台（`interactive_drag`） | 支持 Gazebo + RViz 2（3D InteractiveMarker）+ PyQt5 双平面解析 IK 拖拽三端联动；容器镜像已内置文泉驿中文字体 |
| [`franka_v1_motion`](franka_v1_motion/) | 五工位与合法边配置、轨迹引擎、动力学敏感性与故障安全矩阵 | T13 5 工位 × 20 次重复误差 P95 `0.56–0.90 mm`（[t13-edge-repeatability.csv](docs/validation/t13-edge-repeatability.csv)）；12 类故障 × 5 阶段 **60/60 PASS**（[t13-fault-matrix.csv](docs/validation/t13-fault-matrix.csv)） |
| [`franka_v1_audio_sim`](franka_v1_audio_sim/) | M/F 双阵列合成声场、声源定位与 M ↔ F 音频交接仿真 | T14 角度中位误差 `1.24°–1.35°`、跨角色错误 `0`（[t14-localization-eval.csv](docs/validation/t14-localization-eval.csv)）；6 类交接场景 **6/6 PASS**（[t14-asrbot-handoff.csv](docs/validation/t14-asrbot-handoff.csv)） |
| [`franka_v1_supervisor`](franka_v1_supervisor/) | K1–K5 安全联锁、主动调位许可状态机、收益复核与自动回退 | T14 12 项边界用例 **12/12 PASS**（[t14-supervisor-cases.csv](docs/validation/t14-supervisor-cases.csv)） |
| [`franka_v1_eval`](franka_v1_eval/) | B0–B3 策略 256 次配对仿真（64 块）与 V05–V09 自动复算 | T15 `B3−B1` 弱方中位 SNR 净增益 **`+2.976 dB`**（门槛 `≥ +2.0 dB`），CER 恶化 `≤ 1.00 pp`，V05–V09 全 PASS（[t15-summary.md](docs/validation/t15-summary.md)） |

> 物理安全停距、独立硬件急停/硬断麦、真实双 USB 阵列声场及无人假载保护试验仍须在实物台架签核，不以软件仿真替代。

## 快速启动仿真

以下操作均以已运行 `franka_ros2_humble` 容器为前提（环境部署见[安装手册](../docs-zh/sop/开发环境安装部署手册_v1.2_20261216-103646.md)）。

### 1. 一键启动实时交互仿真（Gazebo + RViz 2 + 拖动控制台）

首次使用 GUI 前在宿主机执行 `xhost +local:docker`，随后在仓库根目录运行 [start_fourarm_sim.sh](sim/start_fourarm_sim.sh)：

```bash
# 语法：bash asr-fourarm/sim/start_fourarm_sim.sh [P1|P2] [true|false]
bash asr-fourarm/sim/start_fourarm_sim.sh P1 true
```

启动后将同步打开 Gazebo Fortress 物理场景、RViz 2（支持 3D 青色球体拖拽）与 **V1 四轴拾音臂实时手工拖动控制台**（支持 X-Y 俯视图 / R-Z 侧视图鼠标拖拽、J1–J4 滑块、腕部自动调平、五工位一键切换与自动演示）。

### 2. 无头自动化工位验证与先导复现

```bash
# 方式 A：宿主机一键复现先导 9 段工位往返测试（M0→MP→M0→MD→M0→MH→M0→MX→M0）
bash asr-fourarm/sim/run.sh > /tmp/v1-stations.csv
cat /tmp/v1-stations.csv

# 方式 B：容器内通过 launch 启动无头模式验证
docker exec -it franka_ros2_humble bash -lc "
  source /opt/ros/humble/setup.bash
  source /ros2_ws/install/setup.bash
  ros2 launch franka_v1_sim_bringup clinic.launch.py seating:=P1 mode:=B3 gui:=false
"
```

### 3. 在容器内构建并运行 T12–T15 自动化测试

```bash
source /opt/ros/humble/setup.bash
source /ros2_ws/install/setup.bash
work=$(mktemp -d)
cd "$work"
colcon build --base-paths /ros2_ws/src/asr-fourarm \
  --packages-up-to franka_v1_sim_bringup franka_v1_motion franka_v1_audio_sim franka_v1_supervisor franka_v1_eval
source install/setup.bash

# 工位物理回归验证
ros2 launch franka_v1_sim_bringup verify_stations.launch.xml

# T13–T15 单元测试
pytest /ros2_ws/src/asr-fourarm/franka_v1_motion/test/test_motion_t13.py \
       /ros2_ws/src/asr-fourarm/franka_v1_audio_sim/test/test_audio_sim_t14.py \
       /ros2_ws/src/asr-fourarm/franka_v1_supervisor/test/test_supervisor_t14.py \
       /ros2_ws/src/asr-fourarm/franka_v1_eval/test/test_eval_t15.py
```

日志中 `V1 output` 指向本次运行目录（含 `model.urdf`、`world.sdf`、`result.csv` 及控制器日志），可与[安装后运行记录](docs/validation/installed-stations.csv)、[首轮记录](sim/stations.csv)及[复跑记录](sim/replay.csv)对照。独立自动化检查可直接用 `ros2 run franka_v1_sim_bringup verify_stations` 的退出码。

## 查阅设计与模型

| 用途 | 文件 |
|---|---|
| 仿真总结与手册 | [仿真效果与使用手册 v1.0](docs/v1.0_20261216_V1四轴语音臂仿真效果总结与使用说明手册.md) · [T15 配对总结](docs/validation/t15-summary.md) |
| 核对结构 | [59 件构件及作用](docs/assets/v1-active-2.1/components.csv) · [实体与仿真刚体映射](sim/links.csv) · [关节分解图](docs/assets/v1-active-2.1/articulation.png) |
| 查看装配 | [M0 中位](docs/assets/v1-active-2.0/active-M0.step) · [MP 患者侧](docs/assets/v1-active-2.0/active-MP.step) · [安装细节](docs/assets/v1-active-2.1/mount.png) · [控制盒](docs/assets/v1-active-2.1/operator.png) |
| 理解决策 | [离线调位演示](docs/assets/v1-active-2.0/decision.html) · [配对试验空表](docs/assets/v1-active-2.0/paired-pilot.csv) |
| 追溯早期设计 | [被动臂 v1.0](docs/智能语音诊疗机器人-V1机械臂与语音拾音设备详细设计方案-v1.0-20261216.md) · [主动臂 v2.0](docs/智能语音诊疗机器人-V1智能寻声与主动调位高清拾音系统详细设计方案-v2.0-20261216.md) |

两个 HTML 文件可直接在本地浏览器打开。v2.1 继续引用 v2.0 的 STEP 与配对清单。原始开题报告链接按 `mypapers/franka_ros2` 的工作区布局解析，单独检出子仓时仍可使用本目录内的模型和仿真程序。

## 装配核对与重建外观网格

将生成的 `model.urdf` 复制到安装了 CadQuery、NumPy 和 SciPy 的环境，在子仓根目录可执行装配对齐核对（结果可对照[两套 STEP 核对表](docs/validation/step-m0-mp.csv)）：

```bash
python3 asr-fourarm/franka_v1_description/test/check_assemblies.py model.urdf > alignment.csv
```

目录已包含 5 个 STL 外观网格，普通运行无需重新生成。若修改了机械装配，可在装有 CadQuery 的环境中输出到临时目录并比对：

```bash
script="$PWD/asr-fourarm/sim/meshes.py"
out=$(mktemp -d)
(cd "$out" && python3 "$script")
diff -u asr-fourarm/sim/links.csv "$out/links.csv"
```
