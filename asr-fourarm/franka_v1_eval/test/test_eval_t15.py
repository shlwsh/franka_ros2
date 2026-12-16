"""Pytest verification for franka_v1_eval (T15-01/02/03)."""
from pathlib import Path

from franka_v1_eval.paired_eval import run_paired_evaluation

PILOT_CSV = Path('/ros2_ws/src/asr-fourarm/docs/assets/v1-active-2.0/paired-pilot.csv')


def test_t15_single_block_deterministic_replay(tmp_path: Path):
    rows, _, summary = run_paired_evaluation(PILOT_CSV, tmp_path, replay_block='K01')
    assert len(rows) == 4
    assert summary['replay_deterministic'] == 1.0


def test_t15_full_256_runs_and_s1_s4_recompute(tmp_path: Path):
    before_bytes = PILOT_CSV.read_bytes()
    results, s1_s4, summary = run_paired_evaluation(PILOT_CSV, tmp_path)
    # Never overwrite original empty pilot table
    assert PILOT_CSV.read_bytes() == before_bytes
    assert len(results) == 256
    assert len(s1_s4) == 32
    assert summary['s0_med_snr_d'] >= 15.0
    assert summary['s0_med_snr_p'] >= 15.0
    assert summary['s0_med_cer_d'] <= 0.10
    assert summary['s0_med_cer_p'] <= 0.10
    assert summary['s0_med_role_err'] <= 0.05
    assert summary['v07_med_delta_min_snr_dB'] >= 2.0
    assert summary['v07_max_cer_worsen'] <= 0.02
    assert summary['v07_key_err_increase_blocks'] == 0.0
    assert summary['v08_s5_s6_moves'] == 0.0
    assert summary['total_gap_samples'] == 0.0
    assert summary['total_duplicate_samples'] == 0.0
    assert summary['total_outside_samples'] == 0.0
