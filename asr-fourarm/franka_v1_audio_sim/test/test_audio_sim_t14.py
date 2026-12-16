"""Pytest verification for franka_v1_audio_sim (V01, V04, V05, V09)."""
import math
from pathlib import Path

import numpy as np

from franka_v1_audio_sim.audio_sim import (
    M0_MM,
    REF_F_MM,
    ROLE_CENTERS_MM,
    array_to_desk_azimuth,
    run_t14_handoff_scenarios,
    run_t14_localization_eval,
    two_ray_intersect_xy,
)


def test_v21_m0_geometry_self_check_angles():
    # v2.1 §4.2: M0 face-to-face patient P1 ~ +72.7 deg, +123.7 deg; doctor opposite sign
    p1 = ROLE_CENTERS_MM['P1'][:2]
    d = ROLE_CENTERS_MM['D'][:2]
    p1_m = math.degrees(math.atan2(p1[1] - M0_MM[1], p1[0] - M0_MM[0]))
    p1_f = math.degrees(math.atan2(p1[1] - REF_F_MM[1], p1[0] - REF_F_MM[0]))
    d_m = math.degrees(math.atan2(d[1] - M0_MM[1], d[0] - M0_MM[0]))
    d_f = math.degrees(math.atan2(d[1] - REF_F_MM[1], d[0] - REF_F_MM[0]))
    assert abs(p1_m - 72.7) < 0.2
    assert abs(p1_f - 123.7) < 0.2
    assert abs(d_m + 72.7) < 0.2
    assert abs(d_f + 123.7) < 0.2
    ok, pt, _ = two_ray_intersect_xy(M0_MM[:2], REF_F_MM[:2], math.radians(p1_m), math.radians(p1_f))
    assert ok and np.linalg.norm(pt - p1) < 1e-3


def test_wrap_around_eight_directions():
    for deg in (-180, -135, -90, -45, 0, 45, 90, 135, 180):
        th = array_to_desk_azimuth(math.radians(deg), 1.0, math.radians(15.0), math.radians(12.0))
        assert -math.pi <= th <= math.pi


def test_v01_localization_and_rejections(tmp_path: Path):
    rows = run_t14_localization_eval(tmp_path)
    assert all(r['verdict'] == 'PASS' for r in rows)


def test_v04_v05_v09_handoff_accounting(tmp_path: Path):
    rows = run_t14_handoff_scenarios(tmp_path)
    assert all(r['verdict'] == 'PASS' for r in rows)
