"""T14-02: Gain scoring, K1-K5 operator box state machine, F handoff gating, and post-move review."""
from __future__ import annotations

import argparse
import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from franka_v1_motion.motion_engine import APPROVED_EDGES, STATIONS, fk_mic_mm


@dataclass
class ControlBoxState:
    authorized: bool = True
    k1_started: bool = True
    k2_stop: bool = False
    k3_hard_mute: bool = False
    k4_auto_permit: bool = True
    k5_estop: bool = False


@dataclass
class CandidateScore:
    station: str
    pred_snr_d: float
    pred_snr_p: float
    min_gain_db: float
    loss_d_db: float
    loss_p_db: float
    duration_s: float
    eligible: bool
    reason: str


class ActiveAudioSupervisor:
    """Implements v2.1 §4.2-4.3 gain prediction, K1-K5 gating, handoff prep, and rollback."""

    def __init__(self, seating: str = 'P1') -> None:
        self.seating = seating
        self.current_station = 'M0'
        self.state = 'STANDBY'
        self.moves_in_session = 0
        self.last_move_time_s = -1e9
        self.weak_streak = 0
        self.control = ControlBoxState()
        self.d_mouth = np.array([530.0, -480.0, 460.0])
        self.p_mouth = np.array([530.0, 480.0, 420.0]) if seating == 'P1' else np.array([830.0, 380.0, 420.0])

    def _dist_mm(self, station: str, mouth: np.ndarray) -> float:
        return float(np.linalg.norm(fk_mic_mm(STATIONS[station]) - mouth))

    def score_candidate(
        self,
        candidate: str,
        cur_snr_d: float,
        cur_snr_p: float,
        base_b_d: float,
        base_b_p: float,
        residual_d_db: float = 0.0,
        residual_p_db: float = 0.0,
        uncertainty_u_db: float = 0.6,
        obstacle_blocked: bool = False,
    ) -> CandidateScore:
        edge = (self.current_station, candidate)
        if edge not in APPROVED_EDGES or obstacle_blocked:
            return CandidateScore(candidate, cur_snr_d, cur_snr_p, -99.0, 0.0, 0.0, 99.0, False, 'blocked_or_unregistered')

        d_cur_d = self._dist_mm(self.current_station, self.d_mouth)
        d_cand_d = self._dist_mm(candidate, self.d_mouth)
        d_cur_p = self._dist_mm(self.current_station, self.p_mouth)
        d_cand_p = self._dist_mm(candidate, self.p_mouth)

        pred_d = cur_snr_d + 20.0 * math.log10(d_cur_d / d_cand_d) + residual_d_db - uncertainty_u_db
        pred_p = cur_snr_p + 20.0 * math.log10(d_cur_p / d_cand_p) + residual_p_db - uncertainty_u_db
        min_gain = min(pred_d, pred_p) - min(base_b_d, base_b_p)
        loss_d = max(0.0, base_b_d - pred_d)
        loss_p = max(0.0, base_b_p - pred_p)
        dur = float(APPROVED_EDGES[edge]['duration_s'])

        if min_gain < 2.0:
            return CandidateScore(candidate, pred_d, pred_p, min_gain, loss_d, loss_p, dur, False, 'gain_below_2dB')
        if loss_d > 2.0 or loss_p > 2.0:
            return CandidateScore(candidate, pred_d, pred_p, min_gain, loss_d, loss_p, dur, False, 'other_role_loss_gt_2dB')
        return CandidateScore(candidate, pred_d, pred_p, min_gain, loss_d, loss_p, dur, True, 'eligible')

    def evaluate_decision(
        self,
        now_s: float,
        cur_snr_d: float,
        cur_snr_p: float,
        base_b_d: float,
        base_b_p: float,
        localization_valid: bool,
        f_handoff_confirmed: bool,
        silence_s: float,
        overlap_active: bool = False,
        residuals: Optional[Dict[str, Tuple[float, float]]] = None,
        uncertainty_u_db: float = 0.6,
        obstacle_stations: Optional[set] = None,
        require_streak: bool = False,
    ) -> Tuple[str, Optional[str], str]:
        """Return (action, target_station, reason): action in {'MOVE','HOLD','REJECT','STOP'}."""
        c = self.control
        if c.k5_estop or c.k3_hard_mute or c.k2_stop or not c.authorized or not c.k1_started:
            self.state = 'STOPPED'
            return 'STOP', None, 'control_box_or_auth_stop'
        if not c.k4_auto_permit:
            self.state = 'STANDBY'
            return 'REJECT', None, 'k4_auto_disabled'
        if not localization_valid:
            return 'REJECT', None, 'localization_unreliable'
        if overlap_active:
            return 'REJECT', None, 'overlap_speech_active'
        if min(base_b_d, base_b_p) >= 15.0:
            self.weak_streak = 0
            return 'HOLD', None, 'both_roles_ge_15dB'

        self.weak_streak += 1
        if require_streak and self.weak_streak < 3:
            return 'HOLD', None, 'waiting_3_weak_windows'
        if self.moves_in_session >= 2:
            return 'HOLD', None, 'session_move_cap_reached'
        if (now_s - self.last_move_time_s) < 30.0:
            return 'HOLD', None, 'cooldown_30s_active'

        residuals = residuals or {}
        obstacle_stations = obstacle_stations or set()
        candidates = [dst for (src, dst) in APPROVED_EDGES if src == self.current_station]
        scored = [
            self.score_candidate(
                cand,
                cur_snr_d,
                cur_snr_p,
                base_b_d,
                base_b_p,
                residual_d_db=residuals.get(cand, (0.0, 0.0))[0],
                residual_p_db=residuals.get(cand, (0.0, 0.0))[1],
                uncertainty_u_db=uncertainty_u_db,
                obstacle_blocked=(cand in obstacle_stations),
            )
            for cand in candidates
        ]
        eligible = [s for s in scored if s.eligible]
        if not eligible:
            best = max(scored, key=lambda s: s.min_gain_db)
            return 'HOLD', None, f'no_eligible_candidate:{best.reason}'

        # Tie-break within 0.3 dB prefers shorter duration
        best_gain = max(s.min_gain_db for s in eligible)
        near_best = [s for s in eligible if best_gain - s.min_gain_db <= 0.3]
        chosen = min(near_best, key=lambda s: (s.duration_s, -s.min_gain_db))

        if silence_s < 1.2:
            self.state = 'HANDOFF_PREP'
            return 'REJECT', None, 'silence_lt_1.2s_speech_interrupt'
        if not f_handoff_confirmed:
            self.state = 'HANDOFF_PREP'
            return 'REJECT', None, 'f_handoff_not_confirmed'

        self.state = 'MOVING'
        self.current_station = chosen.station
        self.moves_in_session += 1
        self.last_move_time_s = now_s
        return 'MOVE', chosen.station, f'approved_gain_{chosen.min_gain_db:.2f}dB'

    def review_post_move(
        self,
        delta_mf_weak_db: float,
        delta_mf_other_db: float,
        orig_path_safe: bool = True,
    ) -> Tuple[str, str]:
        """v2.1 §4.3 post-move gain review using M-F differential: weak >= 1.5 dB, other >= -2.0 dB."""
        if delta_mf_weak_db >= 1.5 and delta_mf_other_db >= -2.0:
            self.state = 'STANDBY'
            return 'KEEP', 'post_move_gain_verified'
        if orig_path_safe and self.control.k4_auto_permit and not self.control.k5_estop:
            self.state = 'ROLLBACK'
            self.current_station = 'M0'
            return 'ROLLBACK', 'insufficient_post_move_gain'
        self.state = 'FALLBACK'
        return 'FALLBACK_AUDIO', 'keep_reliable_audio_no_move'


def run_t14_supervisor_suite(out_dir: Path) -> List[Dict[str, str | float]]:
    """Run all T14-02 required branches including v2.1 §4.2 control cases, K1-K5, and rollback."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, str | float]] = []

    def record(name: str, expected: str, actual: str, target: Optional[str], reason: str):
        rows.append({
            'case': name,
            'expected': expected,
            'actual': actual,
            'target': target or '-',
            'reason': reason,
            'verdict': 'PASS' if actual == expected else 'FAIL',
        })

    # 1. v2.1 §4.2 distance-only MP (~0.6 dB gain) -> HOLD
    sup = ActiveAudioSupervisor('P1')
    act, tgt, rsn = sup.evaluate_decision(10.0, 22.0, 12.0, 22.0, 12.0, True, True, 1.5, uncertainty_u_db=0.6)
    record('v21_distance_only_hold', 'HOLD', act, tgt, rsn)

    # 2. v2.1 §4.2 with +2.6 dB occlusion gain (~3.2 dB) -> MOVE to MP
    sup2 = ActiveAudioSupervisor('P1')
    act, tgt, rsn = sup2.evaluate_decision(
        10.0, 22.0, 12.0, 22.0, 12.0, True, True, 1.5, residuals={'MP': (0.0, 2.6)}, uncertainty_u_db=0.6
    )
    record('v21_occlusion_gain_move', 'MOVE', act, tgt, rsn)

    # 3. Same input with K4 disabled -> REJECT
    sup3 = ActiveAudioSupervisor('P1')
    sup3.control.k4_auto_permit = False
    act, tgt, rsn = sup3.evaluate_decision(
        10.0, 22.0, 12.0, 22.0, 12.0, True, True, 1.5, residuals={'MP': (0.0, 2.6)}, uncertainty_u_db=0.6
    )
    record('v21_k4_disabled_reject', 'REJECT', act, tgt, rsn)

    # 4. Same input without F confirmation -> REJECT
    sup4 = ActiveAudioSupervisor('P1')
    act, tgt, rsn = sup4.evaluate_decision(
        10.0, 22.0, 12.0, 22.0, 12.0, True, False, 1.5, residuals={'MP': (0.0, 2.6)}, uncertainty_u_db=0.6
    )
    record('v21_f_unconfirmed_reject', 'REJECT', act, tgt, rsn)

    # 5. Same input with overlap / barge-in -> REJECT
    sup5 = ActiveAudioSupervisor('P1')
    act, tgt, rsn = sup5.evaluate_decision(
        10.0, 22.0, 12.0, 22.0, 12.0, True, True, 1.5, overlap_active=True, residuals={'MP': (0.0, 2.6)}
    )
    record('v21_overlap_reject', 'REJECT', act, tgt, rsn)

    # 6. Same input with obstacle on MP -> HOLD
    sup6 = ActiveAudioSupervisor('P1')
    act, tgt, rsn = sup6.evaluate_decision(
        10.0, 22.0, 12.0, 22.0, 12.0, True, True, 1.5, residuals={'MP': (0.0, 2.6)}, obstacle_stations={'MP'}
    )
    record('v21_obstacle_hold', 'HOLD', act, tgt, rsn)

    # 7. Unreliable localization -> REJECT
    sup7 = ActiveAudioSupervisor('P1')
    act, tgt, rsn = sup7.evaluate_decision(
        10.0, 22.0, 12.0, 22.0, 12.0, False, True, 1.5, residuals={'MP': (0.0, 2.6)}
    )
    record('unreliable_loc_reject', 'REJECT', act, tgt, rsn)

    # 8. K5 Estop / K3 hard mute / K2 stop -> STOP
    for key_name, attr in [('k2_stop', 'k2_stop'), ('k3_hard_mute', 'k3_hard_mute'), ('k5_estop', 'k5_estop')]:
        s = ActiveAudioSupervisor('P1')
        setattr(s.control, attr, True)
        act, tgt, rsn = s.evaluate_decision(10.0, 22.0, 12.0, 22.0, 12.0, True, True, 1.5, residuals={'MP': (0.0, 2.6)})
        record(f'control_{key_name}', 'STOP', act, tgt, rsn)

    # 9. Post-move review: verified keep vs rollback
    keep_act, keep_rsn = sup2.review_post_move(delta_mf_weak_db=2.4, delta_mf_other_db=-0.5)
    record('post_move_gain_keep', 'KEEP', keep_act, sup2.current_station, keep_rsn)
    rb_act, rb_rsn = sup2.review_post_move(delta_mf_weak_db=0.4, delta_mf_other_db=-0.2)
    record('post_move_insufficient_rollback', 'ROLLBACK', rb_act, sup2.current_station, rb_rsn)

    out_path = out_dir / 't14-supervisor-cases.csv'
    with out_path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description='Run T14-02 supervisor decision & K1-K5 suite.')
    parser.add_argument('--out-dir', type=Path, default=Path('asr-fourarm/docs/validation'))
    args = parser.parse_args()
    rows = run_t14_supervisor_suite(args.out_dir)
    print(f'T14 supervisor report written: {len(rows)} cases, all pass={all(r["verdict"] == "PASS" for r in rows)}')


if __name__ == '__main__':
    main()
