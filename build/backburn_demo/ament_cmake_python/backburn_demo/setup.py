from setuptools import find_packages
from setuptools import setup

setup(
    name='backburn_demo',
    version='0.0.1',
    packages=find_packages(
        include=('backburn_demo', 'backburn_demo.*')),
)
