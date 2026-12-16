# doctor — 论文与数据集

本目录收拢论文 I，准备下一步整目录拆成单独项目。

| 路径 | 说明 |
|------|------|
| [paper1/](paper1/) | 算法、实验、中英文文稿、中文文档、复现脚本、Cursor 技能 |
| `datasets/` | 数据集（与 paper1 实验共用） |

仍留在 `franka_ros2` 的部分：

- `franka_api_server` 的 vision、skills 和 `PAPER1_MODE` 网关
- 开发环境安装手册（`docs-zh/sop/`）

拆出之后，机器人仓用 `PAPER1_ROOT` 指向 `paper1/`。需要机械臂的脚本读取 `FRANKA_ROS2_ROOT`。

环境变量的现行说明：[paper1/docs-zh/V19/ENV.md](paper1/docs-zh/V19/ENV.md)。
