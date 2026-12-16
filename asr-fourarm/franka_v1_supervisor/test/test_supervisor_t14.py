"""Pytest verification for franka_v1_supervisor (T14-02)."""
from pathlib import Path

from franka_v1_supervisor.supervisor import run_t14_supervisor_suite


def test_t14_supervisor_all_branches(tmp_path: Path):
    rows = run_t14_supervisor_suite(tmp_path)
    assert len(rows) == 12
    assert all(r['verdict'] == 'PASS' for r in rows)
