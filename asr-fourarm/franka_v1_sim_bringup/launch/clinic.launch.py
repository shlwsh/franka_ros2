"""Launch V1 four-arm clinic simulation for seating P1/P2 and evaluation mode B0-B3."""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition, UnlessCondition
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    seating_arg = DeclareLaunchArgument(
        'seating', default_value='P1', description='Clinic seating layout: P1 or P2'
    )
    mode_arg = DeclareLaunchArgument(
        'mode', default_value='B3', description='Operating mode: B0, B1, B2, or B3'
    )
    gui_arg = DeclareLaunchArgument(
        'gui', default_value='true', description='Launch Gazebo GUI (true for interactive, false for headless batch)'
    )

    live_runner = ExecuteProcess(
        cmd=[
            'ros2',
            'run',
            'franka_v1_sim_bringup',
            'start_clinic_sim',
            LaunchConfiguration('seating'),
            'true',
        ],
        additional_env={
            'V1_SEATING': LaunchConfiguration('seating'),
            'V1_MODE': LaunchConfiguration('mode'),
            'V1_GUI': 'true',
        },
        condition=IfCondition(LaunchConfiguration('gui')),
        output='screen',
    )

    batch_runner = ExecuteProcess(
        cmd=[
            'ros2',
            'run',
            'franka_v1_sim_bringup',
            'verify_stations',
            LaunchConfiguration('seating'),
        ],
        additional_env={
            'V1_SEATING': LaunchConfiguration('seating'),
            'V1_MODE': LaunchConfiguration('mode'),
            'V1_GUI': 'false',
        },
        condition=UnlessCondition(LaunchConfiguration('gui')),
        output='screen',
    )

    return LaunchDescription([seating_arg, mode_arg, gui_arg, live_runner, batch_runner])
