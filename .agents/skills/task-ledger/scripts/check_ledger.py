#!/usr/bin/env python3
"""校验 mypapers 工作区任务台账（docs/todo、docs/sop、docs/design）。

只读台账及其直接入口，不做全库扫描。退出码 0 表示通过。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

OPEN_STATUSES = ("待核实", "待依赖", "待执行", "进行中", "待验证", "阻塞")
CLOSED_STATUSES = ("已完成", "已取消")
STATUSES = OPEN_STATUSES + CLOSED_STATUSES
PRIORITIES = ("P0", "P1", "P2", "P3")
TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \+08:00$")
ID_RE = re.compile(r"^(GOV-\d+|T\d+)$")
LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)]+)\)")
FIELD_RE = re.compile(
    r"^(任务ID|所属大项|优先级|状态|台账位置|依赖|创建时间|最近更新)[：:]\s*(.*)$"
)
FENCE_RE = re.compile(r"```.*?```", re.S)
NEXT_ID_RE = re.compile(r"^下一可用编号：GOV-(\d+)、T(\d+)、G(\d+)\s*$", re.M)
SCALAR_RE = {
    "现行小任务": re.compile(r"^现行小任务：(\d+)\s*$", re.M),
    "现行小任务已验收": re.compile(r"^现行小任务已验收：(\d+)\s*$", re.M),
    "当前主执行任务": re.compile(r"^当前主执行任务：(\S+)\s*$", re.M),
}
QUEUE_ITEM_RE = re.compile(
    r"\[([^\]]+)\]\(tasks/([^)]+)\)（(G\d+)，(P[0-3])，([^）]+)）"
)


def table_cells(line: str) -> list[str] | None:
    """解析一行表格。分隔行返回空列表，非表格行返回 None。"""
    stripped = line.strip()
    if not stripped.startswith("|"):
        return None
    cells = [cell.strip() for cell in stripped.strip("|").split("|")]
    if cells and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
        return []
    return cells


def strip_fences(text: str) -> str:
    return FENCE_RE.sub("", text)


def section(text: str, key: str) -> str:
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.startswith("## ") and key in line:
            start = index + 1
            break
    if start is None:
        return ""
    end = len(lines)
    for index in range(start, len(lines)):
        if lines[index].startswith("## "):
            end = index
            break
    return "\n".join(lines[start:end])


def find_table(text: str, header: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    capturing = False
    for line in text.splitlines():
        cells = table_cells(line)
        if cells is None:
            if capturing:
                break
            continue
        if cells == []:
            continue
        if not capturing:
            if cells[: len(header)] == header:
                capturing = True
            continue
        rows.append(cells)
    return rows


def parse_fields(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in text.splitlines():
        match = FIELD_RE.match(line.strip())
        if match and match.group(1) not in fields:
            fields[match.group(1)] = match.group(2).strip()
    return fields


def dependency_ids(raw: str) -> list[str]:
    value = raw.strip().rstrip("。")
    if value in ("", "无"):
        return []
    parts = re.split(r"[、,，\s]+", value)
    return [part for part in parts if part and part != "无"]


def subtask_block(text: str) -> str:
    return section(text, "有序小任务")


def evidence_block(text: str) -> str:
    return section(text, "验证与证据")


def fmt_gov(number: int) -> str:
    return f"GOV-{number:03d}"


def fmt_t(number: int) -> str:
    return f"T{number:02d}" if number < 100 else f"T{number}"


def fmt_g(number: int) -> str:
    return f"G{number:02d}"


class Checker:
    def __init__(self, root: Path, docs_name: str) -> None:
        self.root = root.resolve()
        self.docs = self.root / docs_name
        self.todo = self.docs / "todo"
        self.errors: list[str] = []

    def err(self, message: str) -> None:
        self.errors.append(message)

    def read(self, path: Path) -> str:
        if not path.is_file():
            self.err(f"缺少文件：{path.relative_to(self.root)}")
            return ""
        return path.read_text(encoding="utf-8")

    def check_links(self, path: Path, text: str) -> None:
        for match in LINK_RE.finditer(strip_fences(text)):
            dest = match.group(2).strip()
            if dest.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target = (path.parent / dest.split("#", 1)[0]).resolve()
            if not target.exists():
                shown = path.relative_to(self.root)
                self.err(f"断链：{shown} → {dest}")

    def iter_markdown(self, directory: Path) -> list[Path]:
        if not directory.is_dir():
            self.err(f"缺少目录：{directory.relative_to(self.root)}")
            return []
        return sorted(directory.rglob("*.md"))

    def load_tasks(self, directory: Path) -> list[tuple[Path, str, dict[str, str]]]:
        loaded = []
        if not directory.is_dir():
            self.err(f"缺少目录：{directory.relative_to(self.root)}")
            return loaded
        for path in sorted(directory.glob("*.md")):
            if path.name == "README.md":
                continue
            text = path.read_text(encoding="utf-8")
            loaded.append((path, text, parse_fields(text)))
        return loaded

    def check_task_file(
        self,
        path: Path,
        text: str,
        fields: dict[str, str],
        *,
        closed: bool,
    ) -> str:
        rel = path.relative_to(self.root)
        for key in ("任务ID", "所属大项", "优先级", "状态", "台账位置", "依赖", "创建时间", "最近更新"):
            if key not in fields or not fields[key]:
                self.err(f"{rel} 缺少字段 {key}")
        task_id = fields.get("任务ID", "")
        if not ID_RE.fullmatch(task_id):
            self.err(f"{rel} 任务 ID 不合法：{task_id}")
        if task_id and not path.name.startswith(task_id + "_"):
            self.err(f"{rel} 文件名与任务 ID 不一致")
        status = fields.get("状态", "")
        if status not in STATUSES:
            self.err(f"{rel} 状态不在枚举内：{status}")
        if fields.get("优先级", "") not in PRIORITIES:
            self.err(f"{rel} 优先级不合法：{fields.get('优先级', '')}")
        group = fields.get("所属大项", "")
        if task_id.startswith("GOV-") and group != "G00":
            self.err(f"{rel} 管理任务必须属于 G00")
        if task_id.startswith("T") and group == "G00":
            self.err(f"{rel} 业务任务不能放进 G00")
        expected_place = "历史台账" if closed else "当前有效台账"
        if fields.get("台账位置") != expected_place:
            self.err(f"{rel} 台账位置应为{expected_place}")
        if closed and status not in CLOSED_STATUSES:
            self.err(f"{rel} 在归档目录，状态却是 {status}")
        if not closed and status not in OPEN_STATUSES:
            self.err(f"{rel} 在现行目录，状态却是 {status}")
        for key in ("创建时间", "最近更新"):
            if key in fields and not TIME_RE.fullmatch(fields[key]):
                self.err(f"{rel} {key} 格式应为 YYYY-MM-DD HH:MM:SS +08:00")
        if status == "已完成":
            evidence = evidence_block(text).strip()
            if len(evidence) < 8 or evidence in ("无", "（无）"):
                self.err(f"{rel} 已完成但验证与证据为空")
            for line in subtask_block(text).splitlines():
                if re.match(r"\s*-\s+\[ \]", line) and "取消" not in line:
                    self.err(f"{rel} 已完成仍有未勾选小任务：{line.strip()}")
        self.check_links(path, text)
        return task_id

    def check(self) -> list[str]:
        rule = self.root / ".cursor/rules/task-ledger.mdc"
        skill = self.root / ".agents/skills/task-ledger/SKILL.md"
        rule_text = self.read(rule)
        skill_text = self.read(skill)
        if "alwaysApply: true" not in rule_text:
            self.err("任务规则未设为始终生效")
        for needle in ("docs/todo/CURRENT.md", ".agents/skills/task-ledger/SKILL.md", "子仓"):
            if needle not in rule_text:
                self.err(f"任务规则缺少：{needle}")
        for needle in ("docs/todo/CURRENT.md", "check_ledger.py", "待验证", "archive/tasks"):
            if needle not in skill_text:
                self.err(f"任务技能缺少：{needle}")

        current = self.read(self.todo / "CURRENT.md")
        history_ptr = self.read(self.todo / "HISTORY.md")
        indexes = sorted(self.todo.glob("*项目任务统一索引.md"))
        histories = sorted((self.todo / "archive").glob("*历史台账.md"))
        if len(indexes) != 1:
            self.err(f"现行统一索引必须恰好一份，实际 {len(indexes)} 份")
        if len(histories) != 1:
            self.err(f"历史台账必须恰好一份，实际 {len(histories)} 份")
        index_path = indexes[0] if len(indexes) == 1 else None
        history_path = histories[0] if len(histories) == 1 else None
        if index_path and index_path.name not in current:
            self.err("CURRENT.md 没有指向唯一现行索引")
        if history_path and history_path.name not in history_ptr:
            self.err("HISTORY.md 没有指向唯一历史台账")

        index_text = self.read(index_path) if index_path else ""
        history_text = self.read(history_path) if history_path else ""

        open_tasks = self.load_tasks(self.todo / "tasks")
        closed_tasks = self.load_tasks(self.todo / "archive" / "tasks")
        by_id: dict[str, tuple[Path, str, dict[str, str]]] = {}
        open_ids: list[str] = []
        closed_ids: list[str] = []
        for path, text, fields in open_tasks:
            task_id = self.check_task_file(path, text, fields, closed=False)
            open_ids.append(task_id)
            if task_id in by_id:
                self.err(f"任务 ID 重复：{task_id}")
            by_id[task_id] = (path, text, fields)
        for path, text, fields in closed_tasks:
            task_id = self.check_task_file(path, text, fields, closed=True)
            closed_ids.append(task_id)
            if task_id in by_id:
                self.err(f"任务 ID 重复：{task_id}")
            by_id[task_id] = (path, text, fields)

        for task_id, (path, _text, fields) in by_id.items():
            for dep in dependency_ids(fields.get("依赖", "无")):
                if not ID_RE.fullmatch(dep):
                    self.err(f"{path.name} 依赖无法识别：{dep}")
                elif dep not in by_id:
                    self.err(f"{path.name} 依赖不存在：{dep}")
                elif dep == task_id:
                    self.err(f"{path.name} 依赖自身")
        self._check_cycles(by_id)

        self._check_counts(index_text, by_id, open_ids)
        self._check_queue(index_text, by_id, open_ids)
        self._check_groups(by_id)
        self._check_history(history_text, by_id, closed_ids)
        self._check_next_ids(index_text, by_id)

        for path in self.iter_markdown(self.todo):
            self.check_links(path, path.read_text(encoding="utf-8"))
        for path in self.iter_markdown(self.docs / "sop"):
            self.check_links(path, path.read_text(encoding="utf-8"))
        for path in self.iter_markdown(self.docs / "design"):
            self.check_links(path, path.read_text(encoding="utf-8"))
        return self.errors

    def _check_cycles(self, by_id: dict[str, tuple[Path, str, dict[str, str]]]) -> None:
        graph = {
            task_id: dependency_ids(fields.get("依赖", "无"))
            for task_id, (_path, _text, fields) in by_id.items()
        }
        visiting: set[str] = set()
        visited: set[str] = set()

        def walk(task_id: str, trail: list[str]) -> None:
            if task_id in visiting:
                loop = " → ".join(trail[trail.index(task_id):] + [task_id])
                self.err(f"依赖成环：{loop}")
                return
            if task_id in visited or task_id not in graph:
                return
            visiting.add(task_id)
            for dep in graph[task_id]:
                walk(dep, trail + [task_id])
            visiting.remove(task_id)
            visited.add(task_id)

        for task_id in graph:
            walk(task_id, [])

    def _check_counts(
        self,
        index_text: str,
        by_id: dict[str, tuple[Path, str, dict[str, str]]],
        open_ids: list[str],
    ) -> None:
        header = ["状态", "管理建设", "业务任务"]
        rows = find_table(section(index_text, "状态汇总"), header)
        if not rows:
            self.err("现行索引缺少未归档状态表")
            return
        expected = {status: [0, 0] for status in OPEN_STATUSES}
        for task_id in open_ids:
            fields = by_id[task_id][2]
            column = 0 if task_id.startswith("GOV-") else 1
            status = fields.get("状态", "")
            if status in expected:
                expected[status][column] += 1
        seen = set()
        for cells in rows:
            if len(cells) < 3 or cells[0] not in expected:
                self.err(f"状态表有无法识别的行：{' | '.join(cells)}")
                continue
            seen.add(cells[0])
            for column, actual in enumerate(expected[cells[0]]):
                if cells[column + 1] != str(actual):
                    side = "管理建设" if column == 0 else "业务任务"
                    self.err(
                        f"状态计数不一致：{cells[0]} / {side} 索引为 {cells[column + 1]}，任务文件为 {actual}"
                    )
        for status in OPEN_STATUSES:
            if status not in seen:
                self.err(f"状态表缺少：{status}")

        archived_header = ["口径", "未归档", "已归档"]
        archived_rows = find_table(section(index_text, "状态汇总"), archived_header)
        gov_open = sum(task_id.startswith("GOV-") for task_id in open_ids)
        gov_closed = sum(
            task_id.startswith("GOV-") and task_id not in open_ids for task_id in by_id
        )
        task_open = sum(task_id.startswith("T") for task_id in open_ids)
        task_closed = sum(task_id.startswith("T") and task_id not in open_ids for task_id in by_id)
        wanted = {
            "管理建设（GOV）": (gov_open, gov_closed),
            "业务任务（T）": (task_open, task_closed),
        }
        if not archived_rows:
            self.err("现行索引缺少管理/业务分计表")
        for cells in archived_rows:
            if cells[0] not in wanted or len(cells) < 3:
                continue
            left, right = wanted[cells[0]]
            if cells[1] != str(left) or cells[2] != str(right):
                self.err(
                    f"分计不一致：{cells[0]} 索引为 {cells[1]}/{cells[2]}，任务文件为 {left}/{right}"
                )

        subtasks = 0
        accepted = 0
        for task_id in open_ids:
            block = subtask_block(by_id[task_id][1])
            subtasks += len(re.findall(r"^\s*-\s+\[[ xX]\]", block, re.M))
            accepted += len(re.findall(r"^\s*-\s+\[[xX]\]", block, re.M))
        for label, actual in (("现行小任务", subtasks), ("现行小任务已验收", accepted)):
            match = SCALAR_RE[label].search(index_text)
            if not match:
                self.err(f"现行索引缺少：{label}")
            elif int(match.group(1)) != actual:
                self.err(f"{label} 索引为 {match.group(1)}，任务文件为 {actual}")

    def _check_queue(
        self,
        index_text: str,
        by_id: dict[str, tuple[Path, str, dict[str, str]]],
        open_ids: list[str],
    ) -> None:
        body = section(index_text, "唯一执行队列")
        if not body:
            self.err("现行索引缺少唯一执行队列")
            return
        items = QUEUE_ITEM_RE.findall(body)
        queued: list[str] = []
        if "无未归档任务" in body:
            if items:
                self.err("执行队列写了无未归档任务，同时又列出了任务")
        else:
            for label, filename, group, priority, status in items:
                task_id = label.split()[0]
                queued.append(task_id)
                record = by_id.get(task_id)
                if record is None:
                    self.err(f"执行队列中的任务不存在：{task_id}")
                    continue
                path, _text, fields = record
                if path.parent.name != "tasks":
                    self.err(f"执行队列含已归档任务：{task_id}")
                if fields.get("所属大项") != group or fields.get("优先级") != priority:
                    self.err(f"执行队列与任务文件的大项或优先级不一致：{task_id}")
                if fields.get("状态") != status:
                    self.err(f"执行队列状态与任务文件不一致：{task_id}")
                if not filename.startswith(task_id + "_"):
                    self.err(f"执行队列文件名与任务 ID 不一致：{filename}")
        if sorted(queued) != sorted(task_id for task_id in open_ids if task_id):
            self.err(
                "执行队列与现行任务目录不一致："
                f"队列 {queued or '空'}，目录 {open_ids or '空'}"
            )
        match = SCALAR_RE["当前主执行任务"].search(index_text)
        if not match:
            self.err("现行索引缺少：当前主执行任务")
            return
        current = match.group(1)
        if not queued and current != "无":
            self.err("队列为空时，当前主执行任务应为无")
        if queued and current != queued[0]:
            self.err(f"当前主执行任务应为队列第一项 {queued[0]}，实际为 {current}")

    def _check_groups(self, by_id: dict[str, tuple[Path, str, dict[str, str]]]) -> None:
        group_dir = self.todo / "groups"
        group_files = [path for path in sorted(group_dir.glob("G*.md"))]
        groups: dict[str, tuple[Path, str]] = {}
        for path in group_files:
            text = path.read_text(encoding="utf-8")
            match = re.search(r"^大项ID[：:]\s*(G\d+)\s*$", text, re.M)
            if not match:
                self.err(f"{path.name} 缺少大项ID")
                continue
            group_id = match.group(1)
            if not path.name.startswith(group_id + "_"):
                self.err(f"{path.name} 文件名与大项 ID 不一致")
            groups[group_id] = (path, text)
            self._check_group_table(path, text, by_id, group_id)

        index_path = next(self.todo.glob("*项目任务统一索引.md"), None)
        if index_path is None:
            return
        index_text = index_path.read_text(encoding="utf-8")
        rows = find_table(
            section(index_text, "大项"),
            ["大项", "标题", "状态", "已完成", "已取消", "未归档", "文件"],
        )
        if not rows:
            self.err("现行索引缺少大项表")
            return
        listed = [cells[0] for cells in rows if cells]
        if sorted(listed) != sorted(groups):
            self.err(f"索引大项与 groups/ 不一致：索引 {listed}，目录 {sorted(groups)}")
        for cells in rows:
            if len(cells) < 7 or cells[0] not in groups:
                continue
            path, text = groups[cells[0]]
            status_match = re.search(r"^状态[：:]\s*(\S+)\s*$", text, re.M)
            if not status_match or status_match.group(1) != cells[2]:
                self.err(f"{cells[0]} 索引状态与大项文件不一致")
            tasks = [
                fields
                for _task_id, (_task_path, _task_text, fields) in by_id.items()
                if fields.get("所属大项") == cells[0]
            ]
            done = sum(item.get("状态") == "已完成" for item in tasks)
            cancelled = sum(item.get("状态") == "已取消" for item in tasks)
            opened = sum(item.get("状态") in OPEN_STATUSES for item in tasks)
            if cells[3] != str(done) or cells[4] != str(cancelled) or cells[5] != str(opened):
                self.err(
                    f"{cells[0]} 大项计数不一致：索引 {cells[3]}/{cells[4]}/{cells[5]}，"
                    f"任务文件 {done}/{cancelled}/{opened}"
                )
            self.check_links(index_path, "|".join(cells))

    def _check_group_table(
        self,
        path: Path,
        text: str,
        by_id: dict[str, tuple[Path, str, dict[str, str]]],
        group_id: str,
    ) -> None:
        rows = find_table(text, ["任务ID", "标题", "优先级", "状态", "台账", "任务文件"])
        data = [cells for cells in rows if cells and cells[0] not in ("（暂无）", "暂无")]
        counts = {
            "必要任务数": len(data),
            "已完成": 0,
            "已取消": 0,
            "现行未归档": 0,
            "进行中": 0,
            "阻塞": 0,
        }
        for cells in data:
            if len(cells) < 6:
                self.err(f"{path.name} 任务表行列数不足")
                continue
            task_id, _title, priority, status, place, _link = cells[:6]
            record = by_id.get(task_id)
            if record is None:
                self.err(f"{path.name} 列出了不存在的任务 {task_id}")
                continue
            _task_path, _task_text, fields = record
            if fields.get("所属大项") != group_id:
                self.err(f"{path.name} 中的 {task_id} 实际属于 {fields.get('所属大项')}")
            if fields.get("优先级") != priority or fields.get("状态") != status:
                self.err(f"{path.name} 中的 {task_id} 优先级或状态与任务文件不一致")
            archived = "archive/tasks/" in cells[5]
            if status in CLOSED_STATUSES and not archived:
                self.err(f"{path.name} 中的 {task_id} 已关闭，链接仍指向现行目录")
            if status in OPEN_STATUSES and archived:
                self.err(f"{path.name} 中的 {task_id} 未关闭，链接却指向归档")
            if place not in ("历史", "当前有效"):
                self.err(f"{path.name} 中的 {task_id} 台账列应为历史或当前有效")
            if status == "已完成":
                counts["已完成"] += 1
            elif status == "已取消":
                counts["已取消"] += 1
            elif status in OPEN_STATUSES:
                counts["现行未归档"] += 1
            if status == "进行中":
                counts["进行中"] += 1
            if status == "阻塞":
                counts["阻塞"] += 1
        for label, actual in counts.items():
            match = re.search(rf"^(?:-\s*)?{re.escape(label)}[：:]\s*(\d+)\s*$", text, re.M)
            if not match:
                self.err(f"{path.name} 缺少进度：{label}")
            elif int(match.group(1)) != actual:
                self.err(f"{path.name} {label} 为 {match.group(1)}，任务表为 {actual}")

    def _check_history(
        self,
        history_text: str,
        by_id: dict[str, tuple[Path, str, dict[str, str]]],
        closed_ids: list[str],
    ) -> None:
        rows = find_table(
            section(history_text, "已归档任务"),
            ["ID", "标题", "大项", "终态", "归档时间", "任务文件", "关联方案"],
        )
        if not rows and closed_ids:
            self.err("历史台账缺少已归档任务表")
            return
        listed = []
        for cells in rows:
            if len(cells) < 7:
                self.err("历史台账有残缺行")
                continue
            task_id, _title, group, status = cells[:4]
            listed.append(task_id)
            record = by_id.get(task_id)
            if record is None:
                self.err(f"历史台账登记了不存在的任务 {task_id}")
                continue
            path, _text, fields = record
            if path.parent.name != "tasks" or path.parent.parent.name != "archive":
                self.err(f"历史台账中的 {task_id} 不在 archive/tasks/")
            if fields.get("所属大项") != group or fields.get("状态") != status:
                self.err(f"历史台账与任务文件不一致：{task_id}")
        if sorted(listed) != sorted(task_id for task_id in closed_ids if task_id):
            self.err("历史台账与 archive/tasks/ 的任务集合不一致")

    def _check_next_ids(
        self,
        index_text: str,
        by_id: dict[str, tuple[Path, str, dict[str, str]]],
    ) -> None:
        match = NEXT_ID_RE.search(index_text)
        if not match:
            self.err("现行索引缺少下一可用编号：GOV-xxx、Txx、Gxx")
            return
        gov_numbers = [
            int(task_id.split("-")[1]) for task_id in by_id if task_id.startswith("GOV-")
        ]
        t_numbers = [int(task_id[1:]) for task_id in by_id if task_id.startswith("T")]
        group_numbers = []
        for path in (self.todo / "groups").glob("G*.md"):
            found = re.search(r"^大项ID[：:]\s*G(\d+)\s*$", path.read_text(encoding="utf-8"), re.M)
            if found and int(found.group(1)) != 0:
                group_numbers.append(int(found.group(1)))
        expected = (
            fmt_gov((max(gov_numbers) if gov_numbers else 0) + 1),
            fmt_t((max(t_numbers) if t_numbers else 0) + 1),
            fmt_g((max(group_numbers) if group_numbers else 0) + 1),
        )
        actual = (fmt_gov(int(match.group(1))), fmt_t(int(match.group(2))), fmt_g(int(match.group(3))))
        if actual != expected:
            self.err(f"下一可用编号应为 {'、'.join(expected)}，索引为 {'、'.join(actual)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 docs/todo 任务台账")
    parser.add_argument("--root", default=".", help="仓库根目录")
    parser.add_argument("--docs", default="docs", help="文档根目录名")
    args = parser.parse_args()
    checker = Checker(Path(args.root), args.docs)
    errors = checker.check()
    if errors:
        unique = list(dict.fromkeys(errors))
        print(f"失败 {len(unique)} 项", file=sys.stderr)
        for item in unique:
            print(f"- {item}", file=sys.stderr)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
