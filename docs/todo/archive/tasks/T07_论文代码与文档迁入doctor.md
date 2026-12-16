# T07 论文代码与文档迁入 doctor

任务ID：T07
所属大项：G04
优先级：P0
状态：已完成
台账位置：历史台账
责任人：benben
来源：用户要求把与 doctor 中论文相关的代码及文档全部迁入其下，下一步再独立为单独项目
依赖：无
实施方案：无
依据与证据边界：无
创建时间：2026-12-16 10:09:08 +08:00
最近更新：2026-12-16 10:13:32 +08:00
归档时间：2026-12-16 10:13:32 +08:00
归档原因：文档、复现脚本和技能已进入 `doctor/paper1`，路径检查通过

## 范围

做：

- 将 `docs-zh/paper1/` 与论文 I 科研支撑说明迁入 `doctor/paper1/docs-zh/`
- 将论文复现、汇总、环境检查脚本迁入 `doctor/paper1/scripts/`，并按论文目录为根修正路径
- 将论文 Cursor 技能迁入 `doctor/paper1/.cursor/skills/`，原位置保留符号链接
- 仓库根 `scripts/` 保留一层转发入口
- 更新现行入口文档中的路径

不做：

- 不把 `doctor/` 拆成新的 git 仓库
- 不搬迁 `franka_api_server` 的 vision、skills、`PAPER1_MODE` 网关
- 不重跑全量实验，不改实验数字

## 有序小任务

- [x] T07-01 文档迁入 `doctor/paper1/docs-zh`
- [x] T07-02 脚本迁入 `doctor/paper1/scripts` 并修正根路径
- [x] T07-03 技能、兼容入口与现行文档路径
- [x] T07-04 语法检查与残留路径抽查

## 完成条件

论文文档与复现脚本的正文位于 `doctor/paper1` 下。从仓库根执行 `bash scripts/check_paper1_env.sh` 仍能转到新位置。`bash -n` 与 `py_compile` 通过。台账校验退出码为 0。

## 当前进展与下一步

- 当前小任务：无
- 实际结果：论文树已自洽。机器人网关仍在 `franka_api_server`
- 下一步：无。拆成独立 git 仓库不在本任务内

## 验证与证据

- `bash -n` 覆盖 `doctor/paper1/scripts/*.sh` 与仓库根 `scripts/*.sh`，退出码 0
- `python3 -m py_compile` 覆盖 `paper1_summarize_full_run.py`、`paper1_merge_table_ii.py`、`validate_jsonl.py`，退出码 0
- `python3 scripts/knowhow/knowhow.py check`：错误 0
- `bash scripts/check_paper1_env.sh`：`PAPER1_ROOT` 为 `.../doctor/paper1`，机器人仓为仓库根。通过 22 项。退出码 1，失败项是本机没有 `install/setup.bash`、没有 ROS Jazzy、没有 `experiments/logs/run_001.jsonl`。这三项在迁移前就会失败
- ENV 与安装手册 v1.1 的相对链接能解析到现文件

改过的主要路径：`doctor/paper1/docs-zh/`、`doctor/paper1/scripts/`、`doctor/paper1/.cursor/`、仓库根 `scripts/` 转发入口、`docs-zh/sop/开发环境安装部署手册_v1.1_20261216-101204.md`、`docs-zh/paper1/README.md`（只留跳转）。

## 状态变更记录

| 时间 | 原状态 → 新状态 | 原因 | 证据 |
|------|-----------------|------|------|
| 2026-12-16 10:09:08 +08:00 | （无）→ 进行中 | 用户要求迁入并准备独立 | 本文件 |
| 2026-12-16 10:13:32 +08:00 | 进行中 → 已完成 | 文档与脚本已在 `doctor/paper1`，语法和入口检查通过 | 见验证与证据 |
