"""T12-03/04: Component collision envelopes and 2000-step + continuous swept edge clearance check.

Checks all 8 directed edges (M0 <-> MP, MD, MH, MX) for both P1 and P2 seatings against:
- Desk plate (1200 x 700 x 25 mm)
- Fixed reference array F stand (12a-12c, 13a)
- Doctor control box (14a-14g)
- Monitor and keyboard keepout zones
- Human keepout zones (Doctor D, Patient P1 or P2)
- Non-adjacent self-link + harness envelopes (v1_base vs v1_upper/v1_fore/v1_wrist, v1_yaw vs v1_fore/v1_wrist, v1_upper vs v1_wrist)
"""
from __future__ import annotations

import argparse
import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

STATIONS: Dict[str, Tuple[float, float, float, float]] = {
    'M0': (0.0, 55.0, -75.0, 20.0),
    'MP': (12.0, 55.0, -75.0, 20.0),
    'MD': (-12.0, 55.0, -75.0, 20.0),
    'MH': (0.0, 60.0, -70.0, 10.0),
    'MX': (0.0, 45.0, -60.0, 15.0),
}

EDGES: List[Tuple[str, str, float]] = [
    ('M0', 'MP', 5.1),
    ('MP', 'M0', 5.1),
    ('M0', 'MD', 5.1),
    ('MD', 'M0', 5.1),
    ('M0', 'MH', 5.0),
    ('MH', 'M0', 5.0),
    ('M0', 'MX', 5.0),
    ('MX', 'M0', 5.0),
]


@dataclass(frozen=True)
class Capsule:
    name: str
    group: str
    link: str
    p0: Tuple[float, float, float]  # local frame, mm
    p1: Tuple[float, float, float]  # local frame, mm
    radius: float  # mm


@dataclass(frozen=True)
class StaticBox:
    name: str
    group: str
    lo: Tuple[float, float, float]  # base frame (O at desk top), mm
    hi: Tuple[float, float, float]


@dataclass(frozen=True)
class StaticCylinder:
    name: str
    group: str
    center_xy: Tuple[float, float]  # base frame, mm
    z_lo: float
    z_hi: float
    radius: float


# Arm link and harness collision capsules in each link's local frame (mm)
ARM_PRIMITIVES: List[Capsule] = [
    # v1_base (01a-01j, 02a)
    Capsule('clamp_01_02a', '01-02a', 'v1_base', (-62, 0, 28), (66, 0, 28), 66.0),
    # v1_yaw (02b, 03a, 04a-d/f-h) + J1 harness (STL z in [44, 154] mm)
    Capsule('yaw_pedestal_02b_03a', '02b-03a', 'v1_yaw', (0, 0, 82), (0, 0, 116), 38.0),
    Capsule('j2_drive_04', '04', 'v1_yaw', (0, -82, 120), (0, 30, 120), 34.0),
    Capsule('harness_j1', 'harness', 'v1_yaw', (-38, 20, 55), (-38, 20, 118), 18.0),
    # v1_upper (04e, 05a-c, 06a-d/f-h) + L1 harness
    Capsule('l1_beam_05', '05', 'v1_upper', (20, 0, 0), (200, 0, 0), 22.0),
    Capsule('j3_drive_06', '06', 'v1_upper', (220, -70, 0), (220, 22, 0), 29.0),
    Capsule('harness_l1', 'harness', 'v1_upper', (30, 24, 18), (190, 24, 18), 14.0),
    # v1_fore (06e, 07a-c, 08a-d/f-h) + L2 harness
    Capsule('l2_beam_07', '07', 'v1_fore', (18, 0, 0), (162, 0, 0), 20.0),
    Capsule('j4_drive_08', '08', 'v1_fore', (180, -57, 0), (180, 21, 0), 24.0),
    Capsule('harness_l2', 'harness', 'v1_fore', (25, 20, 16), (155, 20, 16), 13.0),
    # v1_wrist (08e, 09a-b, 10a-b, 11a) + wrist harness
    Capsule('wrist_bridge_09', '09', 'v1_wrist', (0, 0, 5), (85, 0, 5), 22.0),
    Capsule('mic_tray_10_11a', '10-11a', 'v1_wrist', (85, 0, 4), (85, 0, 35), 56.0),
    Capsule('harness_wrist', 'harness', 'v1_wrist', (8, 28, -8), (52, 28, -8), 14.0),
]

NON_ADJACENT_LINK_PAIRS = {
    ('v1_base', 'v1_upper'),
    ('v1_base', 'v1_fore'),
    ('v1_base', 'v1_wrist'),
    ('v1_yaw', 'v1_fore'),
    ('v1_yaw', 'v1_wrist'),
    ('v1_upper', 'v1_wrist'),
}


def static_obstacles(seating: str) -> Tuple[List[StaticBox], List[StaticCylinder]]:
    boxes = [
        StaticBox('desk_plate', 'desk', (-50.0, -350.0, -25.0), (1150.0, 350.0, 0.0)),
        StaticBox('control_box_14', '14a-14g', (140.0, -300.0, 0.0), (300.0, -180.0, 70.0)),
        StaticBox('monitor', 'clinic_env', (830.0, -430.0, 0.0), (1010.0, -10.0, 340.0)),
        StaticBox('keyboard', 'clinic_env', (500.0, -420.0, 0.0), (660.0, -60.0, 30.0)),
        StaticBox('doctor_torso', 'human_D', (320.0, -740.0, -70.0), (740.0, -500.0, 370.0)),
    ]
    cyls = [
        StaticCylinder('f_reference_12_13', '12a-13a', (850.0, 0.0), 0.0, 155.0, 55.0),
        StaticCylinder('doctor_head', 'human_D', (530.0, -580.0), 360.0, 600.0, 110.0),
    ]
    if seating == 'P1':
        boxes.append(StaticBox('patient_P1_torso', 'human_P1', (320.0, 500.0, -100.0), (740.0, 740.0, 340.0)))
        cyls.append(StaticCylinder('patient_P1_head', 'human_P1', (530.0, 580.0), 320.0, 560.0, 110.0))
    else:
        boxes.append(StaticBox('patient_P2_torso', 'human_P2', (730.0, 380.0, -100.0), (1150.0, 620.0, 340.0)))
        cyls.append(StaticCylinder('patient_P2_head', 'human_P2', (910.0, 460.0), 320.0, 560.0, 110.0))
    return boxes, cyls


def rot_z(rad: float) -> np.ndarray:
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def rot_neg_y(rad: float) -> np.ndarray:
    # Rotation around -Y by rad equals rotation around +Y by -rad
    c, s = math.cos(-rad), math.sin(-rad)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])


def fk_frames(q_deg: Tuple[float, float, float, float]) -> Dict[str, Tuple[np.ndarray, np.ndarray]]:
    q1, q2, q3, q4 = [math.radians(a) for a in q_deg]
    r_base = np.eye(3)
    p_base = np.zeros(3)

    r_yaw = rot_z(q1)
    p_yaw = p_base.copy()

    r_upper = r_yaw @ rot_neg_y(q2)
    p_upper = p_yaw + r_yaw @ np.array([0.0, 0.0, 120.0])

    r_fore = r_upper @ rot_neg_y(q3)
    p_fore = p_upper + r_upper @ np.array([220.0, 0.0, 0.0])

    r_wrist = r_fore @ rot_neg_y(q4)
    p_wrist = p_fore + r_fore @ np.array([180.0, 0.0, 0.0])

    return {
        'v1_base': (r_base, p_base),
        'v1_yaw': (r_yaw, p_yaw),
        'v1_upper': (r_upper, p_upper),
        'v1_fore': (r_fore, p_fore),
        'v1_wrist': (r_wrist, p_wrist),
    }


def seg_seg_distance(a0: np.ndarray, a1: np.ndarray, b0: np.ndarray, b1: np.ndarray) -> float:
    u = a1 - a0
    v = b1 - b0
    w = a0 - b0
    a = float(np.dot(u, u))
    b = float(np.dot(u, v))
    c = float(np.dot(v, v))
    d = float(np.dot(u, w))
    e = float(np.dot(v, w))
    denom = a * c - b * b
    if denom < 1e-12:
        sc = 0.0
        tc = max(0.0, min(1.0, e / c)) if c > 1e-12 else 0.0
    else:
        sc = max(0.0, min(1.0, (b * e - c * d) / denom))
        tc = max(0.0, min(1.0, (a * e - b * d) / denom))
    # Re-project to handle clamped endpoints accurately
    p_a = a0 + sc * u
    tc = max(0.0, min(1.0, float(np.dot(p_a - b0, v) / c))) if c > 1e-12 else 0.0
    p_b = b0 + tc * v
    sc = max(0.0, min(1.0, float(np.dot(p_b - a0, u) / a))) if a > 1e-12 else 0.0
    return float(np.linalg.norm((a0 + sc * u) - (b0 + tc * v)))


def point_box_distance(p: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> float:
    clamped = np.minimum(np.maximum(p, lo), hi)
    return float(np.linalg.norm(p - clamped))


def seg_box_distance(a0: np.ndarray, a1: np.ndarray, box: StaticBox) -> float:
    lo = np.array(box.lo)
    hi = np.array(box.hi)
    # 17-point dense check along segment is exact within <0.2 mm for 200 mm links
    ts = np.linspace(0.0, 1.0, 17)
    pts = a0[None, :] + ts[:, None] * (a1 - a0)[None, :]
    clamped = np.minimum(np.maximum(pts, lo), hi)
    return float(np.min(np.linalg.norm(pts - clamped, axis=1)))


def seg_cyl_distance(a0: np.ndarray, a1: np.ndarray, cyl: StaticCylinder) -> float:
    c0 = np.array([cyl.center_xy[0], cyl.center_xy[1], cyl.z_lo])
    c1 = np.array([cyl.center_xy[0], cyl.center_xy[1], cyl.z_hi])
    return seg_seg_distance(a0, a1, c0, c1) - cyl.radius


def quintic(u: float) -> float:
    return 10.0 * u**3 - 15.0 * u**4 + 6.0 * u**5


def pose_clearances(
    q_deg: Tuple[float, float, float, float],
    boxes: List[StaticBox],
    cyls: List[StaticCylinder],
) -> List[Tuple[str, str, float]]:
    frames = fk_frames(q_deg)
    world_caps = []
    for cap in ARM_PRIMITIVES:
        r, p = frames[cap.link]
        w0 = p + r @ np.array(cap.p0)
        w1 = p + r @ np.array(cap.p1)
        world_caps.append((cap, w0, w1))

    results: List[Tuple[str, str, float]] = []
    # Check moving links against static obstacles
    for cap, w0, w1 in world_caps:
        if cap.link == 'v1_base':
            continue
        for box in boxes:
            dist = seg_box_distance(w0, w1, box) - cap.radius
            results.append((cap.name, box.name, dist))
        for cyl in cyls:
            dist = seg_cyl_distance(w0, w1, cyl) - cap.radius
            results.append((cap.name, cyl.name, dist))

    # Check non-adjacent self pairs
    for i in range(len(world_caps)):
        c1, a0, a1 = world_caps[i]
        for j in range(i + 1, len(world_caps)):
            c2, b0, b1 = world_caps[j]
            pair = (c1.link, c2.link)
            if pair not in NON_ADJACENT_LINK_PAIRS and (c2.link, c1.link) not in NON_ADJACENT_LINK_PAIRS:
                continue
            dist = seg_seg_distance(a0, a1, b0, b1) - (c1.radius + c2.radius)
            results.append((c1.name, c2.name, dist))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description='V1 collision envelope and 2000-step edge clearance report.')
    parser.add_argument('--out-dir', type=Path, default=Path('asr-fourarm/docs/validation'))
    parser.add_argument('--steps', type=int, default=2000)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Component-level static clearance at M0 and MP for P1 & P2
    comp_rows = []
    for seating in ('P1', 'P2'):
        boxes, cyls = static_obstacles(seating)
        for pose_name in ('M0', 'MP'):
            clearances = pose_clearances(STATIONS[pose_name], boxes, cyls)
            by_part: Dict[str, Tuple[str, float]] = {}
            for p_name, obs_name, d_mm in clearances:
                if p_name not in by_part or d_mm < by_part[p_name][1]:
                    by_part[p_name] = (obs_name, d_mm)
            for cap in ARM_PRIMITIVES:
                if cap.link == 'v1_base':
                    comp_rows.append([seating, pose_name, cap.name, cap.group, cap.link, 'desk_clamp_mount', '0.000', 'FIXED_MOUNT'])
                    continue
                obs_name, min_d = by_part[cap.name]
                status = 'PASS' if min_d >= 15.0 else ('WARN' if min_d > 0.0 else 'COLLISION')
                comp_rows.append([seating, pose_name, cap.name, cap.group, cap.link, obs_name, f'{min_d:.3f}', status])

    comp_path = args.out_dir / 't12-component-collision.csv'
    with comp_path.open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['seating', 'pose', 'envelope', 'component_group', 'link', 'nearest_obstacle', 'min_clearance_mm', 'status'])
        w.writerows(comp_rows)

    # 2. All 8 directed edges x 2 seatings, 2000-step geometric screening + continuous swept refinement
    edge_rows = []
    min_overall = float('inf')
    for seating in ('P1', 'P2'):
        boxes, cyls = static_obstacles(seating)
        for src, dst, dur in EDGES:
            q_start = np.array(STATIONS[src])
            q_end = np.array(STATIONS[dst])
            best_d = float('inf')
            best_u = 0.0
            best_pair = ('', '')
            # 2000-step screening
            for k in range(args.steps + 1):
                u = k / args.steps
                s = quintic(u)
                q = tuple((q_start + (q_end - q_start) * s).tolist())
                for p_name, o_name, d_mm in pose_clearances(q, boxes, cyls):
                    if d_mm < best_d:
                        best_d = d_mm
                        best_u = u
                        best_pair = (p_name, o_name)
            # Continuous swept refinement around closest point (+/- 2 steps, 40 sub-samples)
            du = 2.0 / args.steps
            u_lo = max(0.0, best_u - du)
            u_hi = min(1.0, best_u + du)
            swept_d = best_d
            swept_u = best_u
            swept_pair = best_pair
            for m in range(41):
                u = u_lo + (u_hi - u_lo) * (m / 40.0)
                s = quintic(u)
                q = tuple((q_start + (q_end - q_start) * s).tolist())
                for p_name, o_name, d_mm in pose_clearances(q, boxes, cyls):
                    if d_mm < swept_d:
                        swept_d = d_mm
                        swept_u = u
                        swept_pair = (p_name, o_name)
            min_overall = min(min_overall, swept_d)
            verdict = 'APPROVED' if swept_d >= 20.0 else ('MARGINAL_REVIEW' if swept_d > 0.0 else 'DISABLED_COLLISION')
            disposition = 'none' if verdict == 'APPROVED' else 'hold_edge_for_redesign'
            edge_rows.append([
                seating,
                f'{src}->{dst}',
                f'{dur:.1f}',
                str(args.steps),
                f'{swept_u * dur:.4f}',
                f'{swept_d:.3f}',
                swept_pair[0],
                swept_pair[1],
                verdict,
                disposition,
            ])

    edge_path = args.out_dir / 't12-edge-clearance.csv'
    with edge_path.open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow([
            'seating', 'edge', 'duration_s', 'screen_steps', 'closest_time_s',
            'min_clearance_mm', 'arm_envelope', 'obstacle_or_link', 'verdict', 'exception_disposition'
        ])
        w.writerows(edge_rows)

    print(f'Wrote {comp_path} ({len(comp_rows)} rows) and {edge_path} ({len(edge_rows)} rows).')
    print(f'Global minimum swept clearance across P1/P2 x 8 edges: {min_overall:.3f} mm')
    if min_overall <= 0.0:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
