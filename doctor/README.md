# doctor

这里只保留兼容入口。论文 I 的代码、实验、文稿和数据集已经迁到独立项目 `p1-image`。

| 路径 | 实际位置 |
|------|----------|
| `paper1/` | `../../p1-image/paper1` |
| `datasets/` | `../../p1-image/datasets` |
| `STRUCTURE.md` | `../../p1-image/STRUCTURE.md` |

从本仓库执行 `cd doctor/paper1` 会进入那份算法树。`franka_api_server` 在未设置 `PAPER1_ROOT` 时也会找到它。容器需要把 `p1-image` 挂到 `/ros2_ws/p1-image`，`docker-compose.yml` 已包含该挂载。

仍留在本仓库的部分：`franka_api_server` 的 vision、skills 和 `PAPER1_MODE`。
