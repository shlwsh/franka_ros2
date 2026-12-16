"""Optional offline rebuild of the visual meshes from the project's MP assembly."""
import csv
import math
import re
from pathlib import Path
import cadquery as cq

assets = Path(__file__).resolve().parents[1] / 'docs/assets'
src = assets / 'v1-active-2.0/active-MP.step'
names = re.findall(r"PRODUCT\('([^']+)'", src.read_text())[1:]
solids = cq.importers.importStep(str(src)).solids().vals()
with (assets / 'v1-active-2.1/components.csv').open(encoding='utf-8-sig') as f:
    codes = {r['STEP 实体名称']: r['构件编号'] for r in csv.DictReader(f)}
assert set(names) == codes.keys() and len(names) == len(solids) == 59
elbow = (220*math.cos(math.radians(55)), 120+220*math.sin(math.radians(55)))
wrist = (elbow[0]+180*math.cos(math.radians(-20)), elbow[1]+180*math.sin(math.radians(-20)))
origins = dict(yaw=(0,0,0), upper=(0,120,55), fore=(*elbow,-20), wrist=(*wrist,0))
groups = {}
rows = []
for n, part in zip(names, solids):
    code = codes[n]
    group = int(code[:2])
    link = {1:'base',2:'yaw',3:'yaw',4:'yaw',5:'upper',6:'upper',7:'fore',8:'fore',
            9:'wrist',10:'wrist',11:'wrist',12:'base',13:'base',14:'base'}[group]
    link = {'02a':'base','04e':'upper','06e':'fore','08e':'wrist'}.get(code, link)
    if link in origins:
        x, z, angle = origins[link]
        part = part.rotate((0,0,0),(0,0,1),-12).translate((-x,0,-z)).rotate((0,0,0),(0,1,0),angle)
    groups.setdefault(link, []).append(part)
    rows.append([code, n, 'v1_'+link])
with open('links.csv','w',newline='') as f:
    csv.writer(f,lineterminator='\n').writerows([['code','solid','link'],*sorted(rows)])
for name, shapes in groups.items():
    cq.Compound.makeCompound(shapes).exportStl(name+'.stl', angularTolerance=0.2)
