import os
import signal
import subprocess as sp
import sys
import time
from pathlib import Path

jobs = []
def start(name, *args):
    with open(name+'.log','w') as f:
        proc = sp.Popen(args, start_new_session=True, stdout=f, stderr=sp.STDOUT)
    jobs.append(proc)
    return proc

def run(name, *args, timeout=45):
    p = start(name,*args)
    if p.wait(timeout=timeout):
        raise RuntimeError(name+' failed')

try:
    start('state','ros2','run','robot_state_publisher','robot_state_publisher',
          str(Path('model.urdf').absolute()),'--ros-args','-p','use_sim_time:=true')
    start('clock','ros2','run','ros_gz_bridge','parameter_bridge',
          '/clock@rosgraph_msgs/msg/Clock[ignition.msgs.Clock')
    start('gz','ign','gazebo','-s','-r','-v','3','world.sdf')
    time.sleep(2)
    run('spawn','ros2','run','ros_gz_sim','create','-world','consultation_world',
        '-name','v1','-file',str(Path('model.urdf').absolute()))
    for c in ['joint_state_broadcaster','v1_arm_controller']:
        run(c,'ros2','run','controller_manager','spawner',c,'--controller-manager-timeout','25')
    run('test','python3','-u','verify_motion.py',timeout=300)
    sys.stdout.write(Path('result.csv').read_text())
except Exception:
    for log in sorted(Path.cwd().glob('*.log')):
        print(log.name,log.read_text()[-2400:],file=sys.stderr)
    raise
finally:
    for sig in [signal.SIGINT,signal.SIGTERM,signal.SIGKILL]:
        for p in reversed(jobs):
            if p.poll() is None:
                try:
                    os.killpg(p.pid,sig)
                except ProcessLookupError:
                    pass
        time.sleep(.5)
