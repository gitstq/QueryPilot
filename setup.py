"""Setup configuration for QueryPilot."""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as f:
    long_description = f.read()

with open("requirements.txt", "r", encoding="utf-8") as f:
    requirements = f.read().strip().split("\n")

setup(
    name="querypilot",
    version="0.1.0",
    description="A lightweight terminal multi-database intelligent query engine",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="QueryPilot",
    python_requires=">=3.9",
    packages=find_packages(),
    install_requires=requirements,
    extras_require={
        "mysql": ["pymysql>=1.0.0"],
        "postgresql": ["psycopg[binary]>=3.0.0"],
        "all": ["pymysql>=1.0.0", "psycopg[binary]>=3.0.0"],
    },
    entry_points={
        "console_scripts": [
            "querypilot=querypilot.cli:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Database",
        "Topic :: Utilities",
    ],
)
