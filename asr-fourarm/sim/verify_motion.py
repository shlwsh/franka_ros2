"""Check the v2.1 station table against controller feedback and the ROS TF tree."""
import csv
import math
import time
import rclpy
from rclpy.action import ActionClient
from rclpy.qos import qos_profile_sensor_data
from action_msgs.msg import GoalStatus
from control_msgs.action import FollowJointTrajectory as Follow
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectoryPoint
from tf2_ros import Buffer, TransformListener

stations = {
    'M0': ([0,55,-75,20], [380.3,0,273.6]),
    'MP': ([12,55,-75,20], [372.0,79.1,273.6]),
    'MD': ([-12,55,-75,20], [372.0,-79.1,273.6]),
    'MH': ([0,60,-70,10], [372.3,0,314.3]),
    'MX': ([0,45,-60,15], [414.4,0,264.0]),
}
names = [f'v1_j{i}' for i in range(1,5)]
rclpy.init()
node = rclpy.create_node('verify_v1',cli_args=['--ros-args','-p','use_sim_time:=true'])
tf = Buffer()
listener = TransformListener(tf,node)
client = ActionClient(node, Follow, '/v1_arm_controller/follow_joint_trajectory')
samples = []

def read(msg):
    t = msg.header.stamp
    q = [math.degrees(msg.position[msg.name.index(n)]) for n in names]
    if not all(map(math.isfinite,q)):
        raise ValueError(q)
    samples.append((t.sec+t.nanosec*1e-9,q))

sub = node.create_subscription(JointState,'joint_states',read,qos_profile_sensor_data)

def wait_for(condition, timeout=45):
    deadline = time.monotonic()+timeout
    while not condition():
        if time.monotonic()>deadline:
            raise TimeoutError(str(samples[-1:]))
        rclpy.spin_once(node,timeout_sec=.1)

def trace_metrics(trace):
    # Compare the full feedback path with the v2.1 soft envelope.
    peak_speed = peak_tilt = 0
    for (t0, q0), (t1, q1) in zip(trace,trace[1:]):
        if t1 <= t0:
            raise ValueError('feedback clock did not advance')
        if any(not lo <= a <= hi for a,(lo,hi) in zip(q1,[(-20,20),(40,65),(-85,-50),(0,35)])):
            raise ValueError('position limit')
        peak_speed = max(peak_speed, max(abs(a-b) for a,b in zip(q1,q0))/(t1-t0))
        peak_tilt = max(peak_tilt, abs(sum(q1[1:])))
    return peak_speed, peak_tilt

def move(q, target, duration):
    goal = Follow.Goal()
    goal.trajectory.joint_names = names
    for pose, t in [(q,0),(target,duration)]:
        point = JointTrajectoryPoint()
        point.positions = list(map(math.radians,pose))
        point.velocities = point.accelerations = [0.]*4
        point.time_from_start = rclpy.duration.Duration(nanoseconds=round(t*1e9)).to_msg()
        goal.trajectory.points.append(point)
    request = client.send_goal_async(goal)
    wait_for(request.done)
    if not request.result().accepted:
        raise RuntimeError('rejected')
    result = request.result().get_result_async()
    wait_for(result.done)
    r = result.result()
    if r.status != GoalStatus.STATUS_SUCCEEDED or r.result.error_code != 0:
        raise RuntimeError(str(r.result))

if not client.wait_for_server(timeout_sec=10):
    raise TimeoutError('no trajectory controller')
wait_for(lambda: samples and node.get_clock().now().nanoseconds>0 and
         tf.can_transform('v1_base','v1_mic',rclpy.time.Time()))
with open('result.csv','w',newline='') as f:
    w = csv.writer(f,lineterminator='\n')
    w.writerow('station,command_s,sim_s,q1_deg,q2_deg,q3_deg,q4_deg,x_mm,y_mm,z_mm,error_mm,max_joint_error_deg,tilt_deg,peak_deg_s,peak_tilt_deg,samples'.split(','))
    previous = None
    for station in ['M0','MP','M0','MD','M0','MH','M0','MX','M0']:
        target, xyz = stations[station]
        duration = 0
        start = len(samples)
        if previous is not None:
            duration = 5.1 if {station,previous} & {'MP','MD'} else 5.
            move(samples[-1][1],target,duration)
        end = samples[-1][0]
        wait_for(lambda: samples[-1][0] >= end+1.2)
        stamp, q = samples[-1]
        pose = tf.lookup_transform('v1_base','v1_mic',rclpy.time.Time())
        p = pose.transform.translation
        actual = [a*1000 for a in (p.x,p.y,p.z)]
        err = math.dist(actual,xyz)
        angle = max(abs(a-b) for a,b in zip(q,target))
        tilt = abs(sum(q[1:]))
        age = stamp - (pose.header.stamp.sec+pose.header.stamp.nanosec*1e-9)
        print(station,stamp,q,actual,err,age)
        if not (abs(age)<.2 and err<.15 and angle<.02 and tilt<.02):
            raise ValueError(station)
        speed, peak_tilt = trace_metrics(samples[start-1:])
        if len(samples)-start < (duration+1.2)*900 or peak_tilt>1 or speed>6:
            raise ValueError((speed,peak_tilt))
        w.writerow([station,duration,*[round(n,6) for n in (stamp,*q,*actual,err,angle,tilt,speed,peak_tilt)],len(samples)-start])
        previous = station
node.destroy_node()
rclpy.shutdown()
