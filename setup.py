"""Shim so `pip install -e .` also works with older pip/setuptools (no PEP 660)."""
from setuptools import find_packages, setup

setup(
    name="draft-eval",
    version="0.1.0",
    package_dir={"": "src"},
    packages=find_packages("src"),
    python_requires=">=3.9",
)
