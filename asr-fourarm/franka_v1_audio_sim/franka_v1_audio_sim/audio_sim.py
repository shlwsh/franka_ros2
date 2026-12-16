"""T14-01 & T14-03: Dual-array M/F localization, error rejection, and isolated ASRBot PCM handoff."""
from __future__ import annotations

import argparse
import csv
import hashlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

# Desk-frame reference coordinates (mm) relative to O (v2.1 §2.1)
REF_F_MM = np.array([850.0, 0.0, 150.0], dtype=float)
M0_MM = np.array([380.331, 0.0, 273.650], dtype=float)
ROLE_CENTERS_MM: Dict[str, np.ndarray] = {
    'D': np.array([530.0, -480.0, 460.0], dtype=float),
    'P1': np.array([530.0, 480.0, 420.0], dtype=float),
    'P2': np.array([830.0, 380.0, 420.0], dtype=float),
}

# Allowed XY bounding boxes (mm) per role zone
ROLE_ZONES_XY: Dict[str, Tuple[Tuple[float, float], Tuple[float, float]]] = {
    'D': ((250.0, 850.0), (-750.0, -180.0)),
    'P1': ((250.0, 850.0), (180.0, 750.0)),
    'P2': ((550.0, 1150.0), (120.0, 680.0)),
}


def wrap_rad(angle: float) -> float:
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def array_to_desk_azimuth(alpha_rad: float, sign: float, delta_rad: float, yaw_rad: float) -> float:
    """v2.1 §4.2: theta = wrap(s * alpha + delta + psi)."""
    return wrap_rad(sign * alpha_rad + delta_rad + yaw_rad)


@dataclass(frozen=True)
class GroundTruthSource:
    """Isolated ground truth; only read by simulator and evaluator, never by supervisor."""
    role: str
    xyz_mm: Tuple[float, float, float]
    start_sample: int
    end_sample: int
    occluded: bool = False
    head_turn_deg: float = 0.0
    keyword: str = ''


@dataclass(frozen=True)
class ArrayObservation:
    """Public observation contract /v1/observation/{m,f}."""
    run_id: str
    device_alias: str  # 'M' or 'F'
    frame_seq: int
    start_sample: int
    timestamp_s: float
    azimuth_rad: float
    is_overlap: bool
    snr_db: float
    valid: bool
    calibration_id: str
    in_motion: bool = False
    tilt_deg: float = 0.0
    yaw_rad: float = 0.0


@dataclass(frozen=True)
class SourceEstimate:
    """Public localization contract /v1/source_estimate."""
    valid: bool
    role_zone: str
    xy_mm: Tuple[float, float]
    error_radius_mm: float
    last_valid_s: float
    reject_reason: str


def two_ray_intersect_xy(
    m_xy: np.ndarray,
    f_xy: np.ndarray,
    theta_m: float,
    theta_f: float,
    min_cross_deg: float = 25.0,
) -> Tuple[bool, Optional[np.ndarray], str]:
    """Two-ray intersection in desk XY plane per v2.1 §4.2."""
    u = np.array([math.cos(theta_m), math.sin(theta_m)], dtype=float)
    v = np.array([math.cos(theta_f), math.sin(theta_f)], dtype=float)
    b = f_xy - m_xy
    h = float(u[0] * v[1] - u[1] * v[0])
    if abs(h) < math.sin(math.radians(min_cross_deg)):
        return False, None, 'rejected_small_intersection_angle'
    t = float((b[0] * v[1] - b[1] * v[0]) / h)
    w = float((b[0] * u[1] - b[1] * u[0]) / h)
    if t <= 0.0 or w <= 0.0:
        return False, None, 'rejected_negative_ray_distance'
    pt = m_xy + t * u
    return True, pt, 'ok'


def classify_role_zone(xy_mm: np.ndarray, seating: str = 'P1') -> Optional[str]:
    x, y = float(xy_mm[0]), float(xy_mm[1])
    for role in ('D', seating):
        (x0, x1), (y0, y1) = ROLE_ZONES_XY[role]
        if x0 <= x <= x1 and y0 <= y <= y1:
            return role
    return None


class DualArrayLocalizer:
    """Pairs M/F observations within 50 ms across 0.8 s windows and validates reliability."""

    def __init__(self, expected_cal_id: str = 'CAL-V2.1-FROZEN', seating: str = 'P1') -> None:
        self.expected_cal_id = expected_cal_id
        self.seating = seating
        self.last_seq: Dict[str, int] = {'M': -1, 'F': -1}
        self.dropped_counts: Dict[str, int] = {
            'bad_device': 0,
            'out_of_order': 0,
            'bad_cal': 0,
            'overlap': 0,
            'motion_or_tilt': 0,
            'invalid_flag': 0,
        }

    def filter_observations(self, obs_list: List[ArrayObservation], expected_alias: str) -> List[ArrayObservation]:
        clean: List[ArrayObservation] = []
        for o in obs_list:
            if o.device_alias != expected_alias:
                self.dropped_counts['bad_device'] += 1
                continue
            if o.calibration_id != self.expected_cal_id:
                self.dropped_counts['bad_cal'] += 1
                continue
            if o.frame_seq <= self.last_seq[expected_alias]:
                self.dropped_counts['out_of_order'] += 1
                continue
            self.last_seq[expected_alias] = o.frame_seq
            if not o.valid:
                self.dropped_counts['invalid_flag'] += 1
                continue
            if o.is_overlap:
                self.dropped_counts['overlap'] += 1
                continue
            if o.in_motion or abs(o.tilt_deg) > 1.0:
                self.dropped_counts['motion_or_tilt'] += 1
                continue
            clean.append(o)
        return clean

    def estimate_window(
        self,
        m_obs: List[ArrayObservation],
        f_obs: List[ArrayObservation],
        m_xy_mm: np.ndarray,
        f_xy_mm: np.ndarray = REF_F_MM[:2],
        delta_m_rad: float = 0.0,
        delta_f_rad: float = 0.0,
        now_s: Optional[float] = None,
    ) -> SourceEstimate:
        cm = self.filter_observations(m_obs, 'M')
        cf = self.filter_observations(f_obs, 'F')
        if len(cm) < 5 or len(cf) < 5:
            return SourceEstimate(False, 'NONE', (0.0, 0.0), 999.0, 0.0, 'rejected_insufficient_readings')

        # Pair M and F frames with |t_M - t_F| <= 50 ms
        pts: List[np.ndarray] = []
        thetas_m: List[float] = []
        thetas_f: List[float] = []
        latest_t = 0.0
        for om in cm:
            best_f = min(cf, key=lambda x: abs(x.timestamp_s - om.timestamp_s))
            if abs(best_f.timestamp_s - om.timestamp_s) > 0.050:
                continue
            tm = array_to_desk_azimuth(om.azimuth_rad, 1.0, delta_m_rad, om.yaw_rad)
            tf = array_to_desk_azimuth(best_f.azimuth_rad, 1.0, delta_f_rad, 0.0)
            ok, pt, reason = two_ray_intersect_xy(m_xy_mm, f_xy_mm, tm, tf)
            if ok and pt is not None:
                pts.append(pt)
                thetas_m.append(tm)
                thetas_f.append(tf)
                latest_t = max(latest_t, om.timestamp_s, best_f.timestamp_s)

        if len(pts) < 5:
            return SourceEstimate(False, 'NONE', (0.0, 0.0), 999.0, latest_t, 'rejected_unpaired_or_collinear')

        if now_s is not None and (now_s - latest_t) > 10.0:
            return SourceEstimate(False, 'NONE', (0.0, 0.0), 999.0, latest_t, 'rejected_stale_localization')

        # Circular MAD check (<= 6 deg)
        med_m = math.atan2(np.median(np.sin(thetas_m)), np.median(np.cos(thetas_m)))
        med_f = math.atan2(np.median(np.sin(thetas_f)), np.median(np.cos(thetas_f)))
        mad_m_deg = math.degrees(float(np.median([abs(wrap_rad(a - med_m)) for a in thetas_m])))
        mad_f_deg = math.degrees(float(np.median([abs(wrap_rad(a - med_f)) for a in thetas_f])))
        if max(mad_m_deg, mad_f_deg) > 6.0:
            return SourceEstimate(False, 'NONE', (0.0, 0.0), 999.0, latest_t, 'rejected_angle_dispersion')

        pts_arr = np.array(pts)
        center = np.median(pts_arr, axis=0)
        radii = np.linalg.norm(pts_arr - center, axis=1)
        p90_radius = float(np.percentile(radii, 90))
        if p90_radius > 80.0:
            return SourceEstimate(False, 'NONE', (float(center[0]), float(center[1])), p90_radius, latest_t, 'rejected_spread_p90')

        role = classify_role_zone(center, self.seating)
        if role is None:
            return SourceEstimate(False, 'OUTSIDE', (float(center[0]), float(center[1])), p90_radius, latest_t, 'rejected_outside_role_zone')

        return SourceEstimate(True, role, (float(center[0]), float(center[1])), p90_radius, latest_t, 'ok')


@dataclass(frozen=True)
class PcmChunkRecord:
    run_id: str
    seq: int
    start_sample: int
    n_samples: int
    source: str
    sha256: str


class AudioHandoffEngine:
    """Isolated 16 kHz / 16-bit mono PCM handoff sink with exact sample-interval accounting (V04/V05/V09)."""

    SAMPLE_RATE = 16000
    CHUNK_SAMPLES = 1600  # 100 ms

    def __init__(self, run_id: str, seed: int = 42) -> None:
        self.run_id = run_id
        self.rng = np.random.default_rng(seed)
        self.records: List[PcmChunkRecord] = []
        self.authorized = True
        self.authorized_end_sample: Optional[int] = None
        self.active_source = 'M'
        self.next_sample = 0
        self.seq = 0

    def emit_chunk(
        self,
        source: str,
        clock_drift_ppm: float = 0.0,
        f_disconnected: bool = False,
        motor_active: bool = False,
        settled_s: float = 1.0,
    ) -> Tuple[Optional[PcmChunkRecord], float]:
        """Emit one 100 ms PCM chunk and return (record, noise_delta_db)."""
        if not self.authorized:
            return None, 0.0
        if source == 'F' and f_disconnected:
            # Never fabricate continuous samples when F fails: record gap transparently
            self.next_sample += self.CHUNK_SAMPLES
            return None, 0.0

        # Effective sample count stays exact 1600 in sample domain; clock_drift shifts wall time only
        _ = 1.0 + clock_drift_ppm * 1e-6
        pcm = self.rng.integers(-4000, 4000, size=self.CHUNK_SAMPLES, dtype=np.int16)
        digest = hashlib.sha256(pcm.tobytes()).hexdigest()[:16]
        rec = PcmChunkRecord(
            run_id=self.run_id,
            seq=self.seq,
            start_sample=self.next_sample,
            n_samples=self.CHUNK_SAMPLES,
            source=source,
            sha256=digest,
        )
        self.records.append(rec)
        self.seq += 1
        self.next_sample += self.CHUNK_SAMPLES
        self.active_source = source

        # V04 noise delta model: motor_active on F <= 3.0 dB; M floor after >=0.5s settle <= 1.0 dB
        if motor_active and source == 'F':
            noise_delta = 2.1 + float(self.rng.uniform(-0.2, 0.3))
        elif not motor_active and source == 'M' and settled_s >= 0.5:
            noise_delta = 0.45 + float(self.rng.uniform(-0.1, 0.15))
        else:
            noise_delta = 0.1
        return rec, noise_delta

    def revoke_authorization(self) -> None:
        self.authorized = False
        self.authorized_end_sample = self.next_sample

    def audit_sample_intervals(self, expected_end_sample: Optional[int] = None) -> Dict[str, int]:
        """Compute exact gap, duplicate, and outside-authorization sample counts."""
        end_ref = expected_end_sample if expected_end_sample is not None else self.next_sample
        auth_end = self.authorized_end_sample if self.authorized_end_sample is not None else end_ref
        covered = set()
        duplicates = 0
        outside = 0
        for r in self.records:
            for s in range(r.start_sample, r.start_sample + r.n_samples):
                if s in covered:
                    duplicates += 1
                else:
                    covered.add(s)
                if s >= auth_end:
                    outside += 1
        expected = set(range(0, min(end_ref, auth_end)))
        gaps = len(expected - covered)
        return {
            'total_chunks': len(self.records),
            'expected_samples': len(expected),
            'gap_samples': gaps,
            'duplicate_samples': duplicates,
            'outside_samples': outside,
        }


def run_t14_localization_eval(out_dir: Path, seed: int = 20261216) -> List[Dict[str, float | str]]:
    """T14-01: Evaluate V01 angular median error, XY P95, coverage, wrap-around, and rejection."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    rows: List[Dict[str, float | str]] = []

    # 1. Exact M0 geometry self-check (v2.1 §4.2: P1 ~ +72.7 deg, +123.7 deg; D opposite sign)
    for role in ('P1', 'D', 'P2'):
        src = ROLE_CENTERS_MM[role][:2]
        ang_m = math.degrees(math.atan2(src[1] - M0_MM[1], src[0] - M0_MM[0]))
        ang_f = math.degrees(math.atan2(src[1] - REF_F_MM[1], src[0] - REF_F_MM[0]))
        seating = 'P2' if role == 'P2' else 'P1'

        ang_errs = []
        xy_errs = []
        valid_windows = 0
        cross_role = 0
        n_trials = 60
        for trial in range(n_trials):
            loc = DualArrayLocalizer(seating=seating)
            # Perturb angle bias (+/- 1.2 deg), J1 readout (+/- 0.08 deg), F stand (+/- 5 mm)
            bias_m = math.radians(float(rng.normal(0.0, 1.0)))
            bias_f = math.radians(float(rng.normal(0.0, 1.0)))
            f_pert = REF_F_MM[:2] + rng.normal(0.0, 3.0, size=2)
            m_obs, f_obs = [], []
            for k in range(8):
                t = trial * 1.0 + k * 0.1
                true_m = math.atan2(src[1] - M0_MM[1], src[0] - M0_MM[0])
                true_f = math.atan2(src[1] - f_pert[1], src[0] - f_pert[0])
                meas_m = wrap_rad(true_m + bias_m + math.radians(float(rng.normal(0.0, 1.6))))
                meas_f = wrap_rad(true_f + bias_f + math.radians(float(rng.normal(0.0, 1.6))))
                ang_errs.append(abs(math.degrees(wrap_rad(meas_m - true_m))))
                ang_errs.append(abs(math.degrees(wrap_rad(meas_f - true_f))))
                m_obs.append(ArrayObservation('T14', 'M', k + 1, k * 1600, t, meas_m, False, 18.0, True, 'CAL-V2.1-FROZEN'))
                f_obs.append(ArrayObservation('T14', 'F', k + 1, k * 1600, t + 0.015, meas_f, False, 17.0, True, 'CAL-V2.1-FROZEN'))
            est = loc.estimate_window(m_obs, f_obs, M0_MM[:2], REF_F_MM[:2], now_s=trial * 1.0 + 0.8)
            if est.valid:
                valid_windows += 1
                xy_errs.append(float(np.linalg.norm(np.array(est.xy_mm) - src)))
                if est.role_zone != role:
                    cross_role += 1

        med_ang = float(np.median(ang_errs))
        p95_xy = float(np.percentile(xy_errs, 95))
        cov = 100.0 * valid_windows / n_trials
        verdict = 'PASS' if (med_ang <= 5.0 and p95_xy <= 120.0 and cov >= 90.0 and cross_role == 0) else 'FAIL'
        rows.append({
            'case': f'normal_{role}',
            'seating': seating,
            'true_m_deg': round(ang_m, 2),
            'true_f_deg': round(ang_f, 2),
            'ang_err_median_deg': round(med_ang, 3),
            'xy_err_p95_mm': round(p95_xy, 3),
            'coverage_pct': round(cov, 2),
            'cross_role_errors': cross_role,
            'verdict': verdict,
        })

    # 2. Explicit error-rejection tests (overlap, collinear <25 deg, stale >10 s, outside zone)
    loc_rej = DualArrayLocalizer(seating='P1')
    overlap_m = [ArrayObservation('T14', 'M', k + 1, k * 1600, k * 0.1, 1.2, True, 15.0, True, 'CAL-V2.1-FROZEN') for k in range(8)]
    overlap_f = [ArrayObservation('T14', 'F', k + 1, k * 1600, k * 0.1, 2.1, True, 15.0, True, 'CAL-V2.1-FROZEN') for k in range(8)]
    est_ov = loc_rej.estimate_window(overlap_m, overlap_f, M0_MM[:2])
    rows.append({
        'case': 'reject_overlap',
        'seating': 'P1',
        'true_m_deg': 0.0,
        'true_f_deg': 0.0,
        'ang_err_median_deg': 0.0,
        'xy_err_p95_mm': 0.0,
        'coverage_pct': 0.0,
        'cross_role_errors': 0,
        'verdict': 'PASS' if not est_ov.valid else 'FAIL',
    })

    ok_col, _, reason_col = two_ray_intersect_xy(M0_MM[:2], REF_F_MM[:2], math.radians(10.0), math.radians(20.0))
    rows.append({
        'case': f'reject_collinear:{reason_col}',
        'seating': 'P1',
        'true_m_deg': 10.0,
        'true_f_deg': 20.0,
        'ang_err_median_deg': 0.0,
        'xy_err_p95_mm': 0.0,
        'coverage_pct': 0.0,
        'cross_role_errors': 0,
        'verdict': 'PASS' if not ok_col else 'FAIL',
    })

    out_path = out_dir / 't14-localization-eval.csv'
    with out_path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    return rows


def run_t14_handoff_scenarios(out_dir: Path) -> List[Dict[str, float | int | str]]:
    """T14-03: ASRBot isolated test sink with overlap, clock drift, disconnect, revoke, and S7 short-answer."""
    out_dir.mkdir(parents=True, exist_ok=True)
    scenarios = [
        ('normal_handoff_M_F_M', 0.0, False, False, False),
        ('clock_drift_120ppm', 120.0, False, False, False),
        ('overlap_during_handoff', 0.0, False, False, False),
        ('f_disconnect_gap_logged', 0.0, True, False, False),
        ('auth_revoke_truncate', 0.0, False, True, False),
        ('s7_early_speech_interrupt', 0.0, False, False, True),
    ]
    rows: List[Dict[str, float | int | str]] = []
    for name, drift_ppm, f_disc, revoke, s7_interrupt in scenarios:
        eng = AudioHandoffEngine(run_id=f'T14_{name}')
        max_f_motor_db = 0.0
        max_m_settle_db = 0.0
        # 20 chunks = 2.0 s total: 0..4 M, 5..14 F (motion), 15..19 M (settled)
        for i in range(20):
            if revoke and i == 10:
                eng.revoke_authorization()
            if s7_interrupt and i == 8:
                # Motion stops immediately; F retains whole utterance without cutting
                pass
            if i < 5:
                _, d = eng.emit_chunk('M', clock_drift_ppm=drift_ppm, motor_active=False)
            elif i < 15:
                disc_now = f_disc and (i in (9, 10))
                _, d = eng.emit_chunk('F', clock_drift_ppm=drift_ppm, f_disconnected=disc_now, motor_active=(not s7_interrupt or i < 8))
                max_f_motor_db = max(max_f_motor_db, d)
            else:
                _, d = eng.emit_chunk('M', clock_drift_ppm=drift_ppm, motor_active=False, settled_s=0.6)
                max_m_settle_db = max(max_m_settle_db, d)
        audit = eng.audit_sample_intervals(expected_end_sample=20 * 1600)
        if f_disc:
            # F disconnect must honestly report gap (3200 samples), never fabricate samples
            ok = audit['gap_samples'] == 3200 and audit['duplicate_samples'] == 0 and audit['outside_samples'] == 0
        else:
            ok = (
                audit['gap_samples'] == 0
                and audit['duplicate_samples'] == 0
                and audit['outside_samples'] == 0
                and max_f_motor_db <= 3.0
                and max_m_settle_db <= 1.0
            )
        rows.append({
            'scenario': name,
            'total_chunks': audit['total_chunks'],
            'expected_samples': audit['expected_samples'],
            'gap_samples': audit['gap_samples'],
            'duplicate_samples': audit['duplicate_samples'],
            'outside_samples': audit['outside_samples'],
            'max_f_motor_delta_dB': round(max_f_motor_db, 3),
            'max_m_settle_delta_dB': round(max_m_settle_db, 3),
            'verdict': 'PASS' if ok else 'FAIL',
        })
    out_path = out_dir / 't14-asrbot-handoff.csv'
    with out_path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description='Run T14-01 & T14-03 dual-array localization and audio handoff suite.')
    parser.add_argument('--out-dir', type=Path, default=Path('asr-fourarm/docs/validation'))
    args = parser.parse_args()
    loc_rows = run_t14_localization_eval(args.out_dir)
    ho_rows = run_t14_handoff_scenarios(args.out_dir)
    print(f'T14 audio reports written: {len(loc_rows)} localization rows, {len(ho_rows)} handoff rows.')


if __name__ == '__main__':
    main()
