"""Compare both STEP references against an installed URDF. Run with CadQuery and SciPy."""
import csv
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import cadquery as cq
import numpy as np
from scipy.spatial.transform import Rotation

root = Path(__file__).resolve().parents[2]
assets = root / 'docs/assets'
robot = ET.parse(sys.argv[1])
joints = robot.findall('joint')
axes = [joint.get('name') for joint in joints if joint.get('type') == 'revolute']
if axes != ['v1_j1', 'v1_j2', 'v1_j3', 'v1_j4']:
    raise ValueError(axes)
with (root / 'sim/links.csv').open(encoding='utf-8') as stream:
    mapping = list(csv.DictReader(stream))
with (assets / 'v1-active-2.1/components.csv').open(encoding='utf-8-sig') as stream:
    parts = list(csv.DictReader(stream))
expected = {(r['构件编号'], r['STEP 实体名称']) for r in parts}
if (len(mapping) != 59 or len(parts) != 59 or len(expected) != 59
        or {(r['code'], r['solid']) for r in mapping} != expected):
    raise ValueError('Expected exactly 59 unique components')
counts = {name: sum(r['link'] == 'v1_' + name for r in mapping)
          for name in ['base', 'yaw', 'upper', 'fore', 'wrist']}
if counts != dict(base=22, yaw=9, upper=11, fore=11, wrist=6):
    raise ValueError(counts)

references = {}
frames = {}
for pose, angles in [('M0', [0, 55, -75, 20]), ('MP', [12, 55, -75, 20])]:
    src = assets / f'v1-active-2.0/active-{pose}.step'
    names = re.findall(r"PRODUCT\('([^']+)'", src.read_text())[1:]
    shapes = cq.importers.importStep(str(src)).solids().vals()
    if len(names) != 59 or len(shapes) != 59 or set(names) != {n for _, n in expected}:
        raise ValueError(f'{pose} STEP mapping mismatch')
    refs = references[pose] = dict(zip(names, shapes))
    q = dict(zip(axes, np.deg2rad(angles)))
    frames[pose] = {'v1_base': np.eye(4)}
    pending = [j for j in joints if j.find('parent').get('link') != 'world']
    while pending:
        ready = [j for j in pending if j.find('parent').get('link') in frames[pose]]
        if not ready:
            raise ValueError('Disconnected joint tree')
        for joint in ready:
            pending.remove(joint)
            transform = np.eye(4)
            origin = joint.find('origin')
            transform[:3, 3] = np.fromstring(origin.get('xyz'), sep=' ') * 1000
            rot = Rotation.from_euler('xyz', np.fromstring(origin.get('rpy', '0 0 0'), sep=' '))
            if joint.get('type') == 'revolute':
                axis = np.fromstring(joint.find('axis').get('xyz'), sep=' ')
                rot = rot * Rotation.from_rotvec(axis * q[joint.get('name')])
            transform[:3, :3] = rot.as_matrix()
            parent = frames[pose][joint.find('parent').get('link')]
            frames[pose][joint.find('child').get('link')] = parent @ transform
    # The microphone reference plane is the top of the envelope, not its centroid.
    for frame, component in [('v1_upper', 'J2_hub'), ('v1_fore', 'J3_hub'),
                             ('v1_wrist', 'J4_hub'), ('v1_mic', 'XVF3800_keepout'),
                             ('v1_ref', 'F_reference')]:
        target = np.array(refs[component].Center().toTuple())
        if frame in ('v1_mic', 'v1_ref'):
            target[2] = refs[component].BoundingBox().zmax
        error = np.linalg.norm(target - frames[pose][frame][:3, 3])
        if error > 0.001:
            raise ValueError((pose, component, error))

writer = csv.writer(sys.stdout, lineterminator='\n')
writer.writerow(['code', 'component', 'link', 'center_error_mm', 'volume_difference_mm3'])
for row in mapping:
    name, link = row['solid'], row['link']
    motion = frames['MP'][link] @ np.linalg.inv(frames['M0'][link])
    predicted = references['M0'][name]
    rotvec = Rotation.from_matrix(motion[:3, :3]).as_rotvec()
    angle = np.linalg.norm(rotvec)
    if angle > 1e-10:
        predicted = predicted.rotate((0, 0, 0), tuple(rotvec / angle), np.rad2deg(angle))
    predicted = predicted.translate(tuple(motion[:3, 3]))
    actual = references['MP'][name]
    delta = (predicted.Center() - actual.Center()).Length
    mismatch = predicted.cut(actual).Volume() + actual.cut(predicted).Volume()
    if delta > 0.001 or mismatch > 0.01:
        raise ValueError((name, delta, mismatch))
    writer.writerow([row['code'], name, link, f'{delta:.9g}', f'{mismatch:.9g}'])
