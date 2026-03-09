#!/usr/bin/env python3
"""
Setup script for EnvSync
"""

from setuptools import setup, find_packages
from pathlib import Path

# Read README for long description
readme_file = Path(__file__).parent / "README.md"
if readme_file.exists():
    long_description = readme_file.read_text(encoding='utf-8')
else:
    long_description = "EnvSync - Environment File Management Tool"

setup(
    name="envsync",
    version="1.0.0",
    author="ATLAS (Team Brain)",
    author_email="logan@metaphy.dev",
    description="Zero-dependency Python CLI tool for syncing, comparing, and managing .env files across environments",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/DonkRonk17/EnvSync",
    py_modules=["envsync"],
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Intended Audience :: Developers",
        "Topic :: Software Development :: Build Tools",
        "Topic :: System :: Systems Administration",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Operating System :: OS Independent",
        "Environment :: Console",
    ],
    python_requires='>=3.8',
    entry_points={
        'console_scripts': [
            'envsync=envsync:main',
        ],
    },
    keywords='environment config dotenv env files sync compare validate devops',
    project_urls={
        'Bug Reports': 'https://github.com/DonkRonk17/EnvSync/issues',
        'Source': 'https://github.com/DonkRonk17/EnvSync',
        'Documentation': 'https://github.com/DonkRonk17/EnvSync/blob/main/README.md',
    },
)
