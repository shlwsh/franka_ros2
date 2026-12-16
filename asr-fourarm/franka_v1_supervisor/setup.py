from setuptools import find_packages, setup

package_name = 'franka_v1_supervisor'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='franka_ros2',
    maintainer_email='maintainer@example.com',
    description='V1 active audio supervisor, K1-K5 state machine, and gain review',
    license='Apache-2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'run_t14_supervisor = franka_v1_supervisor.supervisor:main',
        ],
    },
)
