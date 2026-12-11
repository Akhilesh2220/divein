"""
Setup script for DiveIn
"""
from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="divein",
    version="1.0.9",
    author="Akhilesh S",
    author_email="akhileshs222000@gmail.com",
    description="A simple, secure, and modern SSH connection manager",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/Akhilesh2220/divein",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: POSIX",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
    ],
    python_requires=">=3.9",
    install_requires=[
        "typer>=0.12",
        "rich>=15",
        "cryptography>=51.0.1",
        "pexpect>=4.9",
        "prompt-toolkit>=3.0.48",
    ],
    extras_require={"test": ["pytest>=7"]},
    entry_points={
        "console_scripts": [
            "divein=divein.__main__:main",
        ],
    },
)