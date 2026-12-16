# 论文 I：云边协同舌象闭环采集的 Edge-IQA 与 LangGraph 路由

算法、实验与中英文文稿都在本目录，与 `franka_ros2` 同仓库。数字以 `experiments/results/` 和 [`docs/验证结果_全量.md`](docs/验证结果_全量.md) 为准。

> **梳理日期**：2026-12-16  
> **实验定稿**：2026-06-04（全量主矩阵 + Minor Revision 改稿）  
> **最新内部审核**：`reviews/20260604-171256/`（PI **7.8/10**，Submission Ready，行政性小修）  
> **学习手册**：[`docs/study/README.md`](docs/study/README.md)

---

## 主题

| 项 | 内容 |
|----|------|
| 中文标题 | 云边协同机器人舌象闭环采集的 Edge-IQA 与 LangGraph 置信度感知路由 |
| 英文标题 | Confidence-Aware Edge Routing with LangGraph for Closed-Loop TCM Image Acquisition on Cloud–Edge Collaborative Robots |
| 场景 | 机器人拍摄舌象并上行到云端；模糊或曝光不合格的帧不应占用带宽，也不应进入云端模型 |
| 方法 | 边侧用 Edge-IQA 给图像打分 \(Q_{img}\)，再用 LangGraph 按阈值 \(\tau\) 决定上传、重拍或失败保护 |
| 首投方向 | IEEE RA-L，备选 RCIM。学习手册记载的目标日期是 2026-09-30 |

本文做的是采集质量门控，不是舌诊辨证，也不是阻抗控制或云端大模型诊断。

## 目标

两条科学问题：

1. **SQ1**：边侧能否在实时约束下筛掉低质量上行。验收看 Edge-IQA 是否能在数十毫秒内分开清晰帧与模糊帧，并给出可复现的 \(\tau\)。
2. **SQ2**：质量置信度如何驱动采集状态机，在往返时延和重拍成本之间取舍。验收看相对「每帧都上传」的 B0，主方法 B2 的时延与有效率。

三条贡献：

1. 把图像质量评估放进边侧网关，在采集闭环里丢掉无效上行。
2. 用 \(Q_{img}\) 和 \(\tau\) 做可日志复现的置信度路由。
3. 在 ShezhenV3-COCO 上相对 B0–B4 报告时延与有效率；FR3 闭环只作辅轨，不进主表。

明确不做：临床多中心、知识图谱、电子病历、自适应阻抗、完整诊疗产品。

## 进展与成果

全量实验完成于 2026-05-31，改稿数字同步于 2026-06-04。主矩阵是 3 个随机种子、每种 500 帧。M1 来自 `sim/latency_model.py` 的仿真往返模型，不是实机网路测量。

| 成果 | 数字 | 出处 |
|------|------|------|
| 边侧阈值 \(\tau_{B2}\) | **0.465**（舌区 ROI，验证集 1144 张） | `experiments/results/recommended_tau.json` |
| 清晰/模糊分数重叠 | 负分离度 **−0.541** | 同上；主文用直方图说明分数有重叠 |
| B2 相对 B0 的时延中位数 | 374.0 → **208.3 ms** | `docs/验证结果_全量.md` |
| B2 相对 B0 的有效率 | 0.560 → **0.604**，95% CI **[0.579, 0.628]** | 同上，bootstrap |
| B2 重拍率 | **0.440** | 同上 |
| 学习型对照 B4 的有效率 | **0.936**，时延中位数 343.1 ms | Table III；有效率更高，时延也更高 |
| Edge-IQA 耗时 | p95 **9.57 ms**（512 px，CPU） | `experiments/edge_iqa/latency_benchmark.json`（9.567 ms） |
| B3 MobileNet 验证准确率 | **0.9834** | `docs/验证结果_全量.md` |

主结论是 B2：用边侧规则打分换更低的仿真往返时延，有效率只比 B0 高一截。B3/B4 有效率更高，但时延接近「每帧上传」。M6 的 Franka 辅轨用来说明闭环能跑，不拿来和主表比。

文稿与审核：

| 项 | 状态 |
|----|------|
| 中英文 PDF | `latex/main.pdf`、`latex/main-zh.pdf` 已生成（2026-06-04 汇总时核对） |
| 投稿包 | `submission/RA-L_20260529/`（Cover Letter、稿件 PDF） |
| 2026-06-03 审核 | Minor Revision，PI 7.2/10；科学向 P0–P2 已改完 |
| 2026-06-04 审核 | Submission Ready，PI 7.8/10；仍有行政项：单位与基金致谢、Graphical Abstract、通讯作者、正文去掉仓库路径、Highlights 标明仿真 RTT |
| 系统投稿回执 | 仓库里没有晚于 2026-06-04 的投稿或审稿记录 |

2026-12-16 已在本机配好算法虚拟环境：`edge_iqa` 测试 3 项通过，合成清晰图 CLI 得到 `q_img=0.8075`。这是环境冒烟，不替换上表定稿数字。

## 路径

| 变量 | 值 |
|------|----|
| `PAPER1_ROOT` | `<franka_ros2>/doctor/paper1` |
| `FRANKA_ROS2_ROOT` | 本仓库根目录 |

`franka_api_server` 会自行解析仓库内的 `doctor/paper1`。宿主机算法解释器是 `franka_api_server/.venv`（Python 3.12）。带 `rclpy` 的 API 在容器内的 `franka_api_server/.venv-humble`。安装步骤见 [`docs-zh/sop/开发环境安装部署手册_v1.1_20261216-101204.md`](../../docs-zh/sop/开发环境安装部署手册_v1.1_20261216-101204.md)。

## 目录

| 路径 | 说明 |
|------|------|
| `docs/` | 实验数字的人类可读汇总 |
| `docs-zh/` | 大纲、规划、环境变量、科研支撑说明 |
| `scripts/` | 复现、汇总与文稿脚本 |
| `.cursor/skills/` | 双语稿、审稿、学习手册技能 |
| `edge_iqa/` | 边侧打分（清晰度与曝光；B3 为 MobileNet 对照） |
| `langgraph_router/` | 上传 / 重拍 / 失败保护 |
| `sim/` | 仿真延迟模型 |
| `experiments/` | 主矩阵、标定、报表脚本 |
| `figures/` | 论文图 |
| `latex/` | 中英文稿 |
| `reviews/` | 内部多角色审核 |
| `submission/RA-L_20260529/` | RA-L 投稿包 |
| `data/papers/` | 延伸阅读；正文引用对照见 [`data/papers/README.md`](data/papers/README.md) |
| `supplementary/` | 移出正文的在线 Walkthrough |
| `patent/` | 专利交底提纲 |

## 与执行层的关系

算法留在本目录，不放进 ROS 控制循环。机器人动作走 `franka_api_server` 的 vision、skills、motion 接口。`PAPER1_MODE=1` 时关闭刚度与碰撞一类接口。具名动作是 `go_to_tongue_pose` 和 `go_to_face_pose`。

本目录准备单独成项目。仓库根的 `scripts/paper1_*.sh` 与 `scripts/check_paper1_env.sh` 只转发到这里的 `scripts/`。需要机械臂工作区的脚本读取 `FRANKA_ROS2_ROOT`；未设置时，默认取本目录的上两级。

## 常用命令

算法检查（在本目录，使用仓库虚拟环境）：

```bash
../../franka_api_server/.venv/bin/python -m pytest edge_iqa/tests -q
../../franka_api_server/.venv/bin/python -m edge_iqa.cli \
  --image experiments/synthetic/clear/clear_0000.png --json
```

全量实验与文稿（在本目录；会重跑主矩阵，不是日常冒烟）：

```bash
bash scripts/paper1_run_tcm_full.sh
python3 experiments/reports/build_paper1_artifacts.py
bash scripts/paper1_build_draft.sh
```

复现步骤见 [`REPRODUCE.md`](REPRODUCE.md)。Franka 辅轨见 [`docs-zh/V19/REPRODUCE_franka.md`](docs-zh/V19/REPRODUCE_franka.md)。

## 关联文档

| 文档 | 路径 |
|------|------|
| 全量数字 | [`docs/验证结果_全量.md`](docs/验证结果_全量.md) |
| 快速对照 | [`docs/验证结果_快速.md`](docs/验证结果_快速.md) |
| 主题、贡献与章节 | [`docs/study/01_论文全景与定位.md`](docs/study/01_论文全景与定位.md) |
| 选刊 | [`docs/study/09_期刊选择与投稿策略.md`](docs/study/09_期刊选择与投稿策略.md) |
| 最新审核摘要 | [`reviews/20260604-171256/执行摘要.md`](reviews/20260604-171256/执行摘要.md) |
| 文档索引 | [`docs/README.md`](docs/README.md) |
