"""Generate a refined Fortress clinic scene and URDF in an isolated, disposable directory."""
import argparse
import os
from math import radians
from pathlib import Path
import xml.etree.ElementTree as ET
from ament_index_python.packages import get_package_share_directory


def _pbr_mat(ambient: str, diffuse: str, specular: str = '0.35 0.35 0.35 1', emissive: str = '0 0 0 1') -> str:
    return (
        f'<material><ambient>{ambient}</ambient><diffuse>{diffuse}</diffuse>'
        f'<specular>{specular}</specular><emissive>{emissive}</emissive></material>'
    )


def _add_clinic_person(
    world: ET.Element,
    name: str,
    seat_xyz: str,
    yaw_rad: float,
    shirt_rgba: str,
    mouth_xyz: str,
    mouth_rgba: str,
    head_col_xyz: str,
    torso_col_xyz: str,
) -> None:
    """Add a clean stylized seated clinic person (visual) + exact keepout envelopes (collision only)."""
    # Invisible exact keepout collision envelopes (no debug visual box!)
    world.append(ET.fromstring(f"""
      <model name="{name}_keepout"><static>true</static>
        <link name="body">
          <collision name="head_col"><pose>{head_col_xyz} 0 0 0</pose>
            <geometry><cylinder><radius>0.11</radius><length>0.24</length></cylinder></geometry>
          </collision>
          <collision name="torso_col"><pose>{torso_col_xyz} 0 0 0</pose>
            <geometry><box><size>0.42 0.24 0.44</size></box></geometry>
          </collision>
        </link>
      </model>"""))

    # Stylized clinic chair + seated figure facing +X in local frame (rotated by yaw_rad)
    chair_mat = _pbr_mat('0.14 0.16 0.19 1', '0.18 0.20 0.24 1', '0.3 0.3 0.3 1')
    metal_mat = _pbr_mat('0.45 0.48 0.52 1', '0.55 0.58 0.62 1', '0.6 0.6 0.6 1')
    skin_mat = _pbr_mat('0.88 0.74 0.64 1', '0.92 0.78 0.68 1', '0.15 0.15 0.15 1')
    hair_mat = _pbr_mat('0.16 0.13 0.11 1', '0.20 0.16 0.13 1', '0.2 0.2 0.2 1')
    coat_mat = _pbr_mat(shirt_rgba, shirt_rgba, '0.15 0.15 0.15 1')
    pants_mat = _pbr_mat('0.18 0.22 0.28 1', '0.22 0.26 0.32 1', '0.1 0.1 0.1 1')

    world.append(ET.fromstring(f"""
      <model name="{name}_figure"><static>true</static>
        <pose>{seat_xyz} 0 0 {yaw_rad:.6f}</pose>
        <link name="body">
          <!-- Ergonomic clinic chair -->
          <visual name="chair_base"><pose>0 0 0.03 0 0 0</pose>
            <geometry><cylinder><radius>0.24</radius><length>0.04</length></cylinder></geometry>{metal_mat}</visual>
          <visual name="chair_post"><pose>0 0 0.23 0 0 0</pose>
            <geometry><cylinder><radius>0.03</radius><length>0.38</length></cylinder></geometry>{metal_mat}</visual>
          <visual name="chair_seat"><pose>0.02 0 0.44 0 0 0</pose>
            <geometry><box><size>0.42 0.44 0.06</size></box></geometry>{chair_mat}</visual>
          <visual name="chair_back"><pose>-0.19 0 0.74 0 -0.10 0</pose>
            <geometry><box><size>0.05 0.40 0.54</size></box></geometry>{chair_mat}</visual>

          <!-- Seated lower body -->
          <visual name="thigh_l"><pose>0.16 0.10 0.52 0 1.5708 0</pose>
            <geometry><cylinder><radius>0.068</radius><length>0.34</length></cylinder></geometry>{pants_mat}</visual>
          <visual name="thigh_r"><pose>0.16 -0.10 0.52 0 1.5708 0</pose>
            <geometry><cylinder><radius>0.068</radius><length>0.34</length></cylinder></geometry>{pants_mat}</visual>
          <visual name="shin_l"><pose>0.30 0.10 0.26 0 0 0</pose>
            <geometry><cylinder><radius>0.055</radius><length>0.46</length></cylinder></geometry>{pants_mat}</visual>
          <visual name="shin_r"><pose>0.30 -0.10 0.26 0 0 0</pose>
            <geometry><cylinder><radius>0.055</radius><length>0.46</length></cylinder></geometry>{pants_mat}</visual>

          <!-- Torso, shoulders & forearms -->
          <visual name="torso"><pose>-0.03 0 0.78 0 0.06 0</pose>
            <geometry><cylinder><radius>0.145</radius><length>0.46</length></cylinder></geometry>{coat_mat}</visual>
          <visual name="shoulders"><pose>-0.03 0 0.99 1.5708 0 0</pose>
            <geometry><cylinder><radius>0.075</radius><length>0.36</length></cylinder></geometry>{coat_mat}</visual>
          <visual name="upper_arm_l"><pose>0.02 0.20 0.85 0 -0.25 0</pose>
            <geometry><cylinder><radius>0.048</radius><length>0.28</length></cylinder></geometry>{coat_mat}</visual>
          <visual name="upper_arm_r"><pose>0.02 -0.20 0.85 0 -0.25 0</pose>
            <geometry><cylinder><radius>0.048</radius><length>0.28</length></cylinder></geometry>{coat_mat}</visual>
          <visual name="forearm_l"><pose>0.15 0.18 0.76 0 1.48 -0.2</pose>
            <geometry><cylinder><radius>0.040</radius><length>0.24</length></cylinder></geometry>{coat_mat}</visual>
          <visual name="forearm_r"><pose>0.15 -0.18 0.76 0 1.48 0.2</pose>
            <geometry><cylinder><radius>0.040</radius><length>0.24</length></cylinder></geometry>{coat_mat}</visual>

          <!-- Neck & head -->
          <visual name="neck"><pose>0.00 0 1.07 0 0 0</pose>
            <geometry><cylinder><radius>0.048</radius><length>0.09</length></cylinder></geometry>{skin_mat}</visual>
          <visual name="head"><pose>0.02 0 1.20 0 0 0</pose>
            <geometry><sphere><radius>0.105</radius></sphere></geometry>{skin_mat}</visual>
          <visual name="hair_cap"><pose>-0.005 0 1.235 0 0 0</pose>
            <geometry><sphere><radius>0.102</radius></sphere></geometry>{hair_mat}</visual>
        </link>
      </model>"""))

    # Subtle glowing acoustic mouth target marker
    world.append(ET.fromstring(f"""
      <model name="{name}"><static>true</static>
        <pose>{mouth_xyz} 0 0 0</pose>
        <link name="marker">
          <visual name="mouth">
            <geometry><sphere><radius>0.014</radius></sphere></geometry>
            {_pbr_mat(mouth_rgba, mouth_rgba, '0.4 0.4 0.4 1', mouth_rgba)}
          </visual>
        </link>
      </model>"""))


def build_scene_and_urdf(
    seating: str = 'P1',
    step_size: float = 0.0001,
    wrist_iy_iz: float = 0.0002,
    upper_mass: float = 0.51,
    fore_mass: float = 0.34,
    wrist_mass: float = 0.15,
    joint_damping: float = 0.05,
    joint_friction: float = 0.02,
) -> None:
    seating = seating.upper()
    if seating not in ('P1', 'P2'):
        raise ValueError(f'Unsupported seating: {seating}')

    root = Path.cwd()
    scene = Path(get_package_share_directory('franka_gazebo_bringup')) / 'worlds/consultation_world.sdf'
    sdf = ET.parse(scene)
    world = sdf.find('world')
    world.find('physics/max_step_size').text = f'{step_size:g}'
    assert world.get('name') == 'consultation_world'
    for plugin in world.findall('plugin'):
        plugin.set('filename', plugin.get('filename').replace('gz-sim-', 'ignition-gazebo-'))
        plugin.set('name', plugin.get('name').replace('gz::sim::', 'ignition::gazebo::'))
    for model in list(world.findall('model')):
        if model.get('name') not in ('table', 'ground_plane'):
            world.remove(model)

    # Refined studio/clinic lighting & soft background
    for old_scene in list(world.findall('scene')):
        world.remove(old_scene)
    world.append(ET.fromstring("""
      <scene>
        <ambient>0.58 0.60 0.64 1.0</ambient>
        <background>0.89 0.92 0.95 1.0</background>
        <shadows>true</shadows>
        <grid>false</grid>
      </scene>"""))

    world.append(ET.fromstring("""
      <light type="directional" name="clinic_fill_light">
        <cast_shadows>false</cast_shadows>
        <pose>-2 -2 4 0 0 0</pose>
        <diffuse>0.48 0.52 0.58 1</diffuse>
        <specular>0.18 0.18 0.20 1</specular>
        <direction>0.6 0.5 -0.7</direction>
      </light>"""))

    # Refined matte clinic floor
    gp = world.find("model[@name='ground_plane']")
    gp_vis = gp.find('link/visual')
    if gp_vis is not None:
        old_m = gp_vis.find('material')
        if old_m is not None:
            gp_vis.remove(old_m)
        gp_vis.append(ET.fromstring(_pbr_mat('0.76 0.79 0.82 1', '0.82 0.85 0.88 1', '0.08 0.08 0.08 1')))

    # Desk plate: 1200 x 700 x 25 mm, top at z = 0.750 m, center at (0.550, 0, 0.7375) m
    desk = world.find("model[@name='table']")
    desk.find('pose').text = '.55 0 .7375 0 0 0'
    for size in desk.findall('.//box/size'):
        size.text = '1.2 .7 .025'
    desk_link = desk.find('link')
    for leg in list(desk_link.findall('visual')):
        if leg.get('name', '').startswith('leg'):
            desk_link.remove(leg)
    # Warm natural oak tabletop material
    top_vis = desk_link.find("visual[@name='visual']")
    if top_vis is not None:
        old_m = top_vis.find('material')
        if old_m is not None:
            top_vis.remove(old_m)
        top_vis.append(ET.fromstring(_pbr_mat('0.74 0.60 0.44 1', '0.80 0.66 0.49 1', '0.18 0.15 0.12 1')))
    # Dark brushed-steel desk frame & legs
    leg_mat = _pbr_mat('0.18 0.20 0.24 1', '0.22 0.25 0.29 1', '0.45 0.45 0.48 1')
    for idx, (lx, ly) in enumerate([(-0.55, -0.30), (-0.55, 0.30), (0.55, -0.30), (0.55, 0.30)], 1):
        desk_link.append(ET.fromstring(f"""
          <collision name="leg_{idx}_col">
            <pose>{lx} {ly} -0.375 0 0 0</pose>
            <geometry><box><size>0.05 0.05 0.725</size></box></geometry>
          </collision>"""))
        desk_link.append(ET.fromstring(f"""
          <visual name="leg_{idx}_vis">
            <pose>{lx} {ly} -0.375 0 0 0</pose>
            <geometry><box><size>0.045 0.045 0.725</size></box></geometry>{leg_mat}
          </visual>"""))
    # Subtle dark desk mat on doctor side
    desk_link.append(ET.fromstring(f"""
      <visual name="desk_mat">
        <pose>0.05 -0.22 0.0135 0 0 0</pose>
        <geometry><box><size>0.58 0.24 0.002</size></box></geometry>
        {_pbr_mat('0.16 0.18 0.21 1', '0.20 0.22 0.26 1', '0.08 0.08 0.08 1')}
      </visual>"""))

    # Collision-only envelopes for F stand and control box (real high-detail CAD visuals are already in base.stl!)
    world.append(ET.fromstring("""
      <model name="f_reference_envelope"><static>true</static>
        <pose>0.85 0.0 0.8275 0 0 0</pose>
        <link name="body">
          <collision name="col"><geometry><cylinder><radius>0.055</radius><length>0.155</length></cylinder></geometry></collision>
        </link>
      </model>"""))
    world.append(ET.fromstring("""
      <model name="control_box_envelope"><static>true</static>
        <pose>0.22 -0.24 0.785 0 0 0</pose>
        <link name="body">
          <collision name="col"><geometry><box><size>0.16 0.12 0.07</size></box></geometry></collision>
        </link>
      </model>"""))

    # Refined slim clinical LCD monitor (with exact keepout collision box)
    bezel_mat = _pbr_mat('0.10 0.12 0.15 1', '0.14 0.16 0.20 1', '0.4 0.4 0.45 1')
    screen_mat = _pbr_mat('0.14 0.34 0.56 1', '0.18 0.42 0.68 1', '0.6 0.6 0.7 1', '0.06 0.18 0.32 1')
    world.append(ET.fromstring(f"""
      <model name="monitor_envelope"><static>true</static>
        <pose>0.92 -0.22 0.750 0 0 0.25</pose>
        <link name="body">
          <collision name="col"><pose>0 0 0.17 0 0 0</pose><geometry><box><size>0.18 0.42 0.34</size></box></geometry></collision>
          <visual name="stand_base"><pose>0 0 0.006 0 0 0</pose>
            <geometry><box><size>0.14 0.20 0.012</size></box></geometry>{bezel_mat}</visual>
          <visual name="stand_neck"><pose>0.03 0 0.11 0 -0.12 0</pose>
            <geometry><box><size>0.025 0.055 0.20</size></box></geometry>{bezel_mat}</visual>
          <visual name="bezel"><pose>-0.01 0 0.22 0 0 0</pose>
            <geometry><box><size>0.022 0.42 0.25</size></box></geometry>{bezel_mat}</visual>
          <visual name="screen"><pose>-0.022 0 0.22 0 0 0</pose>
            <geometry><box><size>0.004 0.39 0.225</size></box></geometry>{screen_mat}</visual>
        </link>
      </model>"""))

    # Refined low-profile keyboard & mouse
    kb_mat = _pbr_mat('0.14 0.16 0.19 1', '0.18 0.20 0.24 1', '0.25 0.25 0.28 1')
    world.append(ET.fromstring(f"""
      <model name="keyboard_envelope"><static>true</static>
        <pose>0.58 -0.24 0.750 0 0 0</pose>
        <link name="body">
          <collision name="col"><pose>0 0 0.015 0 0 0</pose><geometry><box><size>0.16 0.36 0.03</size></box></geometry></collision>
          <visual name="kb_body"><pose>0 0 0.008 0.06 0 0</pose>
            <geometry><box><size>0.34 0.125 0.014</size></box></geometry>{kb_mat}</visual>
          <visual name="mouse"><pose>0.23 0.01 0.014 0 0 0</pose>
            <geometry><box><size>0.058 0.098 0.024</size></box></geometry>{kb_mat}</visual>
        </link>
      </model>"""))

    # Doctor (D) in crisp medical white coat facing +Y toward table/patient
    _add_clinic_person(
        world,
        name='D',
        seat_xyz='0.53 -0.64 0',
        yaw_rad=1.570796,
        shirt_rgba='0.93 0.96 0.99 1',
        mouth_xyz='0.53 -0.48 1.21',
        mouth_rgba='0.12 0.68 0.42 1',
        head_col_xyz='0.53 -0.58 1.23',
        torso_col_xyz='0.53 -0.62 0.90',
    )

    # Patient (P1 face-to-face or P2 angled) in soft slate-blue shirt
    if seating == 'P1':
        _add_clinic_person(
            world,
            name='P1',
            seat_xyz='0.53 0.64 0',
            yaw_rad=-1.570796,
            shirt_rgba='0.34 0.48 0.64 1',
            mouth_xyz='0.53 0.48 1.17',
            mouth_rgba='0.95 0.56 0.16 1',
            head_col_xyz='0.53 0.58 1.19',
            torso_col_xyz='0.53 0.62 0.87',
        )
    else:
        _add_clinic_person(
            world,
            name='P2',
            seat_xyz='0.95 0.52 0',
            yaw_rad=-2.356194,
            shirt_rgba='0.34 0.48 0.64 1',
            mouth_xyz='0.83 0.38 1.17',
            mouth_rgba='0.95 0.56 0.16 1',
            head_col_xyz='0.91 0.46 1.19',
            torso_col_xyz='0.94 0.50 0.87',
        )

    sdf.write('world.sdf')

    robot = ET.Element('robot', name='v1')
    ET.SubElement(robot, 'link', name='world')
    control = ET.SubElement(robot, 'ros2_control', name='V1', type='system')
    ET.SubElement(ET.SubElement(control, 'hardware'), 'plugin').text = 'gz_ros2_control/GazeboSimSystem'

    def fixed(parent, child, origin):
        robot.append(ET.fromstring(f"""<joint name="{child}_mount" type="fixed">
        <parent link="{parent}"/><child link="{child}"/><origin xyz="{origin}"/></joint>"""))

    link_collisions = {
        'base': [
            '<collision name="clamp_col"><origin xyz="0.002 0 0.032"/><geometry><box size="0.128 0.132 0.056"/></geometry></collision>',
        ],
        'yaw': [
            '<collision name="yaw_pedestal_col"><origin xyz="0 0 0.098"/><geometry><cylinder radius="0.038" length="0.096"/></geometry></collision>',
            '<collision name="j2_drive_col"><origin xyz="0 -0.026 0.120" rpy="1.5707963 0 0"/><geometry><cylinder radius="0.034" length="0.112"/></geometry></collision>',
            '<collision name="harness_j1_col"><origin xyz="-0.038 0.020 0.085"/><geometry><box size="0.024 0.030 0.065"/></geometry></collision>',
        ],
        'upper': [
            '<collision name="l1_beam_col"><origin xyz="0.110 0 0"/><geometry><box size="0.180 0.036 0.036"/></geometry></collision>',
            '<collision name="j3_drive_col"><origin xyz="0.220 -0.024 0" rpy="1.5707963 0 0"/><geometry><cylinder radius="0.029" length="0.092"/></geometry></collision>',
            '<collision name="harness_l1_col"><origin xyz="0.110 0.024 0.018"/><geometry><box size="0.160 0.018 0.020"/></geometry></collision>',
        ],
        'fore': [
            '<collision name="l2_beam_col"><origin xyz="0.090 0 0"/><geometry><box size="0.145 0.032 0.032"/></geometry></collision>',
            '<collision name="j4_drive_col"><origin xyz="0.180 -0.018 0" rpy="1.5707963 0 0"/><geometry><cylinder radius="0.024" length="0.078"/></geometry></collision>',
            '<collision name="harness_l2_col"><origin xyz="0.090 0.020 0.016"/><geometry><box size="0.130 0.016 0.018"/></geometry></collision>',
        ],
        'wrist': [
            '<collision name="wrist_bridge_col"><origin xyz="0.042 0 0.005"/><geometry><box size="0.085 0.044 0.024"/></geometry></collision>',
            '<collision name="mic_tray_col"><origin xyz="0.085 0 0.018"/><geometry><cylinder radius="0.056" length="0.036"/></geometry></collision>',
            '<collision name="harness_wrist_col"><origin xyz="0.030 0.028 -0.008"/><geometry><box size="0.050 0.020 0.022"/></geometry></collision>',
        ],
    }

    # Medical-grade robot PBR color palette
    link_colors = {
        'base': ('0.20 0.23 0.27 1', '0.26 0.30 0.35 1', '0.50 0.52 0.55 1'),
        'yaw': ('0.52 0.56 0.62 1', '0.62 0.67 0.73 1', '0.65 0.68 0.72 1'),
        'upper': ('0.88 0.91 0.94 1', '0.94 0.96 0.98 1', '0.40 0.42 0.45 1'),
        'fore': ('0.85 0.89 0.93 1', '0.91 0.94 0.97 1', '0.40 0.42 0.45 1'),
        'wrist': ('0.18 0.22 0.28 1', '0.24 0.29 0.36 1', '0.55 0.58 0.62 1'),
    }

    for name, mass, com, inertia in [
        ('base', 2.0, '0 0 0', (0.05, 0.1, 0.1)),
        ('yaw', 0.6, '0 0 .08', (0.002, 0.002, 0.001)),
        ('upper', upper_mass, '.188 0 0', (0.0003, 0.002, 0.002)),
        ('fore', fore_mass, '.143 0 0', (0.0002, 0.0012, 0.0012)),
        ('wrist', wrist_mass, '.075 0 .02', (0.00015, wrist_iy_iz, wrist_iy_iz)),
    ]:
        ix, iy, iz = inertia
        cols = '\n      '.join(link_collisions[name])
        amb, diff, spec = link_colors[name]
        robot.append(ET.fromstring(f"""<link name="v1_{name}">
          <inertial><origin xyz="{com}"/><mass value="{mass}"/>
          <inertia ixx="{ix}" iyy="{iy}" izz="{iz}" ixy="0" ixz="0" iyz="0"/></inertial>
          <visual>
            <geometry><mesh filename="{(root / (name + '.stl')).as_uri()}" scale=".001 .001 .001"/></geometry>
            <material name="v1_{name}_mat"><color rgba="{diff}"/></material>
          </visual>
          {cols}
          </link>"""))
        robot.append(ET.fromstring(f"""<gazebo reference="v1_{name}">
          <visual><material><ambient>{amb}</ambient><diffuse>{diff}</diffuse><specular>{spec}</specular></material></visual>
        </gazebo>"""))

    fixed('world', 'v1_base', '0 0 .75')

    # Glowing active LED ring on随动主阵列 M and固定参考阵列 F for clear live motion visibility
    robot.append(ET.fromstring("""<link name="v1_mic">
      <visual name="m_led_ring">
        <origin xyz="0 0 0.003"/>
        <geometry><cylinder radius="0.044" length="0.005"/></geometry>
        <material name="m_cyan"><color rgba="0.05 0.82 0.92 1"/></material>
      </visual>
    </link>"""))
    robot.append(ET.fromstring("""<gazebo reference="v1_mic">
      <visual><material>
        <ambient>0.05 0.78 0.90 1</ambient><diffuse>0.08 0.88 0.98 1</diffuse>
        <emissive>0.04 0.55 0.68 1</emissive>
      </material></visual>
    </gazebo>"""))

    robot.append(ET.fromstring("""<link name="v1_ref">
      <visual name="f_led_ring">
        <origin xyz="0 0 0.003"/>
        <geometry><cylinder radius="0.042" length="0.005"/></geometry>
        <material name="f_blue"><color rgba="0.18 0.52 0.96 1"/></material>
      </visual>
    </link>"""))
    robot.append(ET.fromstring("""<gazebo reference="v1_ref">
      <visual><material>
        <ambient>0.15 0.45 0.92 1</ambient><diffuse>0.20 0.55 0.98 1</diffuse>
        <emissive>0.08 0.30 0.65 1</emissive>
      </material></visual>
    </gazebo>"""))

    fixed('v1_wrist', 'v1_mic', '.085 0 .035')
    fixed('v1_base', 'v1_ref', '.85 0 .15')

    links = ['base', 'yaw', 'upper', 'fore', 'wrist']
    for i, (xyz, lo, hi, q, torque) in enumerate([
        ('0 0 0', -20, 20, 0, 1.0),
        ('0 0 .12', 40, 65, 55, 5.0),
        ('.22 0 0', -85, -50, -75, 2.0),
        ('.18 0 0', 0, 35, 20, 0.5),
    ], 1):
        axis = '0 0 1' if i == 1 else '0 -1 0'
        robot.append(ET.fromstring(f"""<joint name="v1_j{i}" type="revolute">
        <parent link="v1_{links[i - 1]}"/><child link="v1_{links[i]}"/>
        <origin xyz="{xyz}"/><axis xyz="{axis}"/>
        <dynamics damping="{joint_damping}" friction="{joint_friction}"/>
        <limit lower="{radians(lo)}" upper="{radians(hi)}" effort="{torque}" velocity="{radians(6)}"/></joint>"""))
        control.append(ET.fromstring(f"""<joint name="v1_j{i}"><command_interface name="position"/>
        <state_interface name="position"><param name="initial_value">{radians(q)}</param></state_interface>
        <state_interface name="velocity"/></joint>"""))

    robot.append(ET.fromstring(f"""<gazebo><plugin filename="libgz_ros2_control-system.so"
     name="gz_ros2_control::GazeboSimROS2ControlPlugin"><parameters>{root}/controllers.yaml</parameters></plugin></gazebo>"""))
    ET.indent(robot)
    ET.ElementTree(robot).write('model.urdf')


def main():
    parser = argparse.ArgumentParser(description='Generate V1 four-arm Fortress world and URDF.')
    parser.add_argument('--seating', default=os.environ.get('V1_SEATING', 'P1'), choices=['P1', 'P2', 'p1', 'p2'])
    parser.add_argument('--step-size', type=float, default=float(os.environ.get('V1_STEP_SIZE', '0.0001')))
    parser.add_argument('--wrist-inertia', type=float, default=float(os.environ.get('V1_WRIST_INERTIA', '0.0002')))
    args = parser.parse_args()
    build_scene_and_urdf(seating=args.seating, step_size=args.step_size, wrist_iy_iz=args.wrist_inertia)


if __name__ == '__main__':
    main()
