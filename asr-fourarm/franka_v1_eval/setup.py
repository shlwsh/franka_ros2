from setuptools import find_packages, setup

package_name = 'franka_v1_eval'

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
    description='V1 64-block paired evaluation and B3-vs-B1 recomputation',
    license='Apache-2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'run_t15_eval = franka_v1_eval.paired_eval:main',
        ],
    },
)
