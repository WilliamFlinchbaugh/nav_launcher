from glob import glob
import os

from setuptools import find_packages, setup

package_name = 'nav_launcher'

setup(
    name=package_name,
    version='0.0.1',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'scripts'),
            glob(os.path.join('scripts', '*'))),
        (os.path.join('share', package_name, 'launch'),
            glob(os.path.join('launch', '*launch.[pxy][yma]*'))),
        (os.path.join('share', package_name, 'config'),
            glob(os.path.join('config', '*'))),
        (os.path.join('share', package_name, 'rviz'),
            glob(os.path.join('rviz', '*'))),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='William Flinchbaugh',
    maintainer_email='williamflinchbaugh@gmail.com',
    description=(
        'Launches a Nav2-based Autonomy Stack to view navigation '
        'with an Ouster LiDAR sensor'
    ),
    license='TODO',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'detected_objects_markers = '
            'nav_launcher.node.detected_objects_markers:main',
            'pointcloud_xyzirc_converter = '
            'nav_launcher.node.pointcloud_xyzirc_converter:main',
        ],
    },
)
