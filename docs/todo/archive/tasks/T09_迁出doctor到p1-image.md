# T09 迁出 doctor 到 p1-image

任务ID：T09
所属大项：G06
优先级：P0
状态：已完成
台账位置：历史台账
责任人：benben
来源：用户要求把 doctor 全量迁到 /home/bot/work/mypapers/p1-image，作为独立项目，并保证继续可运行
依赖：无
实施方案：无
依据与证据边界：无
创建时间：2026-12-16 10:33:00 +08:00
最近更新：2026-12-16 10:42:00 +08:00
归档时间：2026-12-16 10:42:00 +08:00
归档原因：论文树已在 p1-image，符号链接与 edge_iqa 测试通过。本次未提交。

状态改为已完成或已取消后，同一轮把本文件移入 `docs/todo/archive/tasks/`，文首改成历史台账，现行目录不留副本。

## 范围

做：把 `doctor/paper1` 与 `datasets` 迁入 `p1-image`。本仓用符号链接保持 `doctor/paper1`。修正机器人仓查找。容器增加对 `p1-image` 的挂载。

不做：不提交、不推送。不改实验数字。不搬 `franka_api_server` 网关。

## 有序小任务

- [x] T09-01 迁入 p1-image 并建立符号链接
- [x] T09-02 修正机器人仓路径与容器挂载
- [x] T09-03 用现有虚拟环境跑通 edge_iqa 测试

## 完成条件

`p1-image/paper1/edge_iqa` 存在。`franka_ros2/doctor/paper1` 指向它。`pytest edge_iqa/tests` 通过。

## 当前进展与下一步

- 当前小任务：无
- 实际结果：`p1-image/paper1` 与 `datasets` 已就位。`doctor/paper1` 指向 `../../p1-image/paper1`。
- 下一步：无。用户未要求提交。

## 验证与证据

HEAD 里 `doctor/` 的 763 个文件中，除顶层 `README.md` 改为本仓说明外，其余 762 个都在 `p1-image`。`settings.paper1_root` 为 `/home/bot/work/mypapers/p1-image/paper1`，`edge_iqa` 存在。

在该目录用 `franka_api_server/.venv` 执行 `pytest edge_iqa/tests -q`：3 passed。从 `cd doctor/paper1` 再用文档中的探测命令重跑：3 passed。CLI：`q_img=0.8075`。

`bash scripts/check_paper1_env.sh`：机器人仓 `/home/bot/work/mypapers/franka_ros2`，`PAPER1_ROOT` 指向 `p1-image/paper1`。通过 22，失败 3（`install/setup.bash`、ROS Jazzy、`run_001.jsonl`，迁移前已如此），退出码 1。

## 状态变更记录

| 时间 | 原状态 → 新状态 | 原因 | 证据 |
|------|-----------------|------|------|
| 2026-12-16 10:33:00 +08:00 | （无）→ 进行中 | 用户要求迁出并保持可运行 | 本文件 |
| 2026-12-16 10:42:00 +08:00 | 进行中 → 已完成 | 独立项目可运行，机器人仓符号链接可用 | 上文验证 |
