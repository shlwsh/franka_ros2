"""Pytest verification for T13 (V02 repeatability, V03 fault matrix, dynamics & gatekeeper)."""
from pathlib import Path

from franka_v1_motion.motion_engine import (
    APPROVED_EDGES,
    MotionGatekeeper,
    StationRequest,
    evaluate_edge_kinematics,
    run_fault_injection_matrix,
    run_repeatability_20x,
    simulate_step_inertia_sensitivity,
    static_shoulder_torque_nm,
)


def test_v21_worst_case_static_torque():
    tau_j2, tau_j3, tau_j4 = static_shoulder_torque_nm(0.0, 0.0, 0.0, cable_pull_n=0.50)
    assert abs(tau_j2 - 3.136) < 0.02
    assert tau_j2 < 5.0  # J2 rated torque 5.0 N*m
    assert tau_j3 < 2.0
    assert tau_j4 < 0.5


def test_step_and_inertia_sensitivity_reproduction():
    # Coarse 1 ms step / 5 ms ctrl reproduces failure; 0.1 ms step / 1 ms ctrl passes
    bad_ctrl = simulate_step_inertia_sensitivity(('MH', 'M0'), 1.0, 5.0, 0.0002)
    assert bad_ctrl['verdict'] == 'FAIL_SENSITIVE'
    bad_inertia = simulate_step_inertia_sensitivity(('MX', 'M0'), 1.0, 1.0, 0.0015)
    assert bad_inertia['verdict'] == 'FAIL_SENSITIVE'
    good_mx = simulate_step_inertia_sensitivity(('MX', 'M0'), 0.1, 1.0, 0.0002)
    assert good_mx['verdict'] == 'PASS'
    good_mh = simulate_step_inertia_sensitivity(('MH', 'M0'), 0.1, 1.0, 0.0002)
    assert good_mh['verdict'] == 'PASS'


def test_gatekeeper_permissions_and_idempotency():
    gk = MotionGatekeeper()
    # Unregistered outer-to-outer edge rejected
    ok, reason = gk.request_move(StationRequest('R1', 'P1', 1, 'M0', 'MP', 'v2.1-t13', 20.0, 5.0))
    assert ok and reason == 'approved_and_executed'
    # Duplicate key returns same result without executing a second time
    ok_dup, reason_dup = gk.request_move(StationRequest('R1', 'P1', 1, 'M0', 'MP', 'v2.1-t13', 20.0, 6.0))
    assert ok_dup and reason_dup == 'approved_and_executed' and gk.executed_count == 1
    # MP -> MD direct edge is unregistered
    ok_bad, reason_bad = gk.request_move(StationRequest('R1', 'P1', 2, 'MP', 'MD', 'v2.1-t13', 20.0, 7.0))
    assert not ok_bad and reason_bad == 'rejected_unregistered_edge'
    # Missing F confirmation rejected
    ok_f, reason_f = gk.request_move(
        StationRequest('R1', 'P1', 3, 'MP', 'M0', 'v2.1-t13', 20.0, 8.0, f_handoff_confirmed=False)
    )
    assert not ok_f and reason_f == 'rejected_f_handoff_unconfirmed'
    # K4 disabled rejected
    ok_k4, reason_k4 = gk.request_move(
        StationRequest('R1', 'P1', 4, 'MP', 'M0', 'v2.1-t13', 20.0, 8.0, k4_enabled=False)
    )
    assert not ok_k4 and reason_k4 == 'rejected_k4_disabled'
    # Controller restart prevents auto-home
    gk.restart_controller()
    ok_rst, reason_rst = gk.request_move(StationRequest('R1', 'P2', 5, 'MP', 'M0', 'v2.1-t13', 30.0, 9.0))
    assert not ok_rst and 'SAFE_HOLD_AFTER_RESTART' in reason_rst


def test_repeatability_v02_and_all_eight_edges():
    for src, dst in APPROVED_EDGES:
        stats = evaluate_edge_kinematics(src, dst)
        assert stats['peak_joint_vel_deg_s'] <= 6.0
        assert stats['peak_mic_vel_mm_s'] <= 30.0
        assert stats['peak_mic_acc_mm_s2'] <= 60.0
        assert stats['peak_tilt_deg'] <= 1.0
    rep = run_repeatability_20x()
    assert len(rep) == 5
    for row in rep:
        assert row['trials'] == 20
        assert row['center_err_p95_mm'] <= 5.0
        assert row['tilt_max_deg'] <= 1.0
        assert row['verdict'] == 'PASS'


def test_fault_matrix_v03():
    rows = run_fault_injection_matrix()
    assert len(rows) == 60
    assert all(r['verdict'] == 'PASS' for r in rows)
    assert all(r['auto_restart'] == 'False' for r in rows)
    assert all(r['residual_vel_mm_s'] == 0.0 for r in rows)
