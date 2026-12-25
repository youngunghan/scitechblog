---
title: "ModuleNotFoundError in a Python src Layout? Three Fixes Compared"
date: 2024-11-15 00:00:00 +0900
categories: [Python, Development]
tags: [python, import, pythonpath, module, project-structure]
description: "Resolving ModuleNotFoundError in a src-layout Python project using PYTHONPATH, python -m, and editable installs."
author: seoultech
image:
  path: assets/img/posts/python-import/path_problem.png
  alt: Python Import Path Problem
---

## Introduction

Running the training script of a `src`-layout project directly can fail with `ModuleNotFoundError: No module named 'vision_utils'`. This post shows why Python does not find the package and compares three fixes: `PYTHONPATH`, `python -m`, and an editable install.

> **Update (2026-12).** Method 3 did not show the packaging file it depends on: with a bare `find_packages()` and no `package_dir`, the install succeeds and the same error remains. The relative import in the "Avoid" example had one dot too many. The list under Recommended Solution also said that this method matches production installation behavior; an editable install can differ from a regular one. The module search order and the point about the run directory were also too simple.
{: .prompt-info }

## The Problem

The project layout:

```text
vision-ml-project/
├── src/
│   └── vision_utils/
│       ├── __init__.py
│       ├── preprocessing/
│       │   ├── __init__.py
│       │   ├── augmentation.py
│       │   └── transforms.py
│       ├── models/
│       │   ├── __init__.py
│       │   └── network.py
│       └── train.py
├── tests/
├── setup.py          # or pyproject.toml (one of the two is enough)
└── README.md
```

When trying to run the training script directly:

```bash
python /path/to/vision-ml-project/src/vision_utils/train.py --data-dir /path/to/dataset
```

- **Expected:** `train.py` starts and imports `vision_utils`.
- **Actual:** the import on line 3 raises `ModuleNotFoundError`.
- **Reproduction:** run the command above.
- **Environment:** Python 3.13.12 on Linux prints the same `ModuleNotFoundError` line for this command.

We encounter this error:
```text
Traceback (most recent call last):
  File "/path/to/vision-ml-project/src/vision_utils/train.py", line 3, in <module>
    from vision_utils.preprocessing import transforms
ModuleNotFoundError: No module named 'vision_utils'
```

## Root Cause Analysis

**Python's Module Search Behavior** (simplified, after the [Python tutorial](https://docs.python.org/3/tutorial/modules.html#the-module-search-path)):
- After the built-in modules, Python looks in the directory containing the executed script
- Then it searches the directories in `PYTHONPATH`
- Finally it checks the default folders of the installation: the standard library and installed packages

When running the script directly, Python cannot find the `vision_utils` package because the `src` directory is not in its search path.

## The Solution

### Method 1: Using PYTHONPATH
```bash
export PYTHONPATH="/path/to/vision-ml-project/src:$PYTHONPATH"
python src/vision_utils/train.py --data-dir /path/to/dataset
```

### Method 2: Module-style Execution
```bash
python -m vision_utils.train --data-dir /path/to/dataset
```

By default, `python -m` puts the [current directory](https://docs.python.org/3/library/sys.html#sys.path) first on the search path, where `python file.py` puts the file's directory.

> **Caveat:** `-m` only works when `src/` is on the path. Since the package lives under `src/`, running this from the project root raises the same `ModuleNotFoundError`. Run it from inside `src/`, or—better—after `pip install -e .` (see Method 3), so that `vision_utils` is importable from anywhere.
{: .prompt-warning }

### Method 3: Development Installation

`pip install -e .` needs a packaging file in the project root. The two files below tell setuptools that the packages are under `src/`. For a new project, the [packaging guide](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) uses `pyproject.toml`:

```toml
[build-system]
requires = ["setuptools >= 64"]
build-backend = "setuptools.build_meta"

[project]
name = "vision-ml-project"
version = "0.1.0"

[tool.setuptools.packages.find]
where = ["src"]
```

With `setup.py`, the [setuptools equivalent](https://setuptools.pypa.io/en/latest/userguide/package_discovery.html) is:

```python
from setuptools import setup, find_packages

setup(
    name="vision-ml-project",
    version="0.1.0",
    package_dir={"": "src"},
    packages=find_packages("src"),
)
```

> A bare `find_packages()` searches the project root, not `src/`, so it finds no package here. Without the `package_dir` line, `pip install -e .` still finishes without an error, but the same `ModuleNotFoundError` stays. With that line but still a bare `find_packages()`, the editable install works, but after a normal `pip install .` the import fails.
{: .prompt-warning }

Both files were tested, one at a time, with Python 3.13, pip 26.3.1, and setuptools 84.2.1. Then install:

```bash
# From project root
pip install -e .
```

### Recommended Solution

For most projects, **Method 3 (Development Installation)** is the best approach:

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install in editable mode
pip install -e .

# Now you can run from anywhere
python -m vision_utils.train
```

Even cleaner: declare a console script entry point. In `pyproject.toml`, add:

```toml
[project.scripts]
vision-train = "vision_utils.train:main"
```

In `setup.py`, pass `entry_points={"console_scripts": ["vision-train = vision_utils.train:main"]}` to `setup()`. `train.py` needs a `main()` function. Run `pip install -e .` again, and you can run `vision-train` directly from any directory while the virtual environment is active.

This method:
-  Works from any directory
-  Doesn't require environment variable manipulation
-  Uses the project's packaging configuration during development
-  Simplifies testing and development

Before and after, for the command in The Problem:

```bash
# Before: the package is not installed
python /path/to/vision-ml-project/src/vision_utils/train.py --data-dir /path/to/dataset

# After: editable install from the project root, then module-style execution
pip install -e .
python -m vision_utils.train --data-dir /path/to/dataset
```

**Lesson:** With a `src` layout, Python has to be able to find `src/`; an editable install does that without an environment variable.

## Best Practices

1. **Project Structure**
   - Keep all source code under `src/`, which [helps prevent accidental use of the in-development copy](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/) of the code
   - Use meaningful package names
   - Include `__init__.py` files

2. **Import Style**
   ```python
   # Preferred
   from vision_utils.preprocessing import transforms
   
   # Avoid in train.py
   from .preprocessing import transforms
   ```

   The relative form works with `python -m vision_utils.train`, but running `train.py` directly as a script fails with `ImportError: attempted relative import with no known parent package`. For modules intended as the main module of an application, the [Python tutorial](https://docs.python.org/3/tutorial/modules.html#intra-package-references) says to always use absolute imports.

3. **Development Setup**
   - Use virtual environments, so that projects with [conflicting requirements](https://docs.python.org/3/tutorial/venv.html#introduction) each get their own packages
   - Install package in editable mode
   - Document dependencies properly

## Conclusion

**Key Takeaways:**

1. By default, how you start Python decides the first entry of the [search path](https://docs.python.org/3/library/sys.html#sys.path): `python file.py` puts the file's directory there, and `python -m` the current directory. The directories in `PYTHONPATH` come after it.
2. With a `src` layout, `python -m` alone works only when `src/` is on the path.
3. `pip install -e .` needs a packaging file that points at `src/`; after it, the package imports from any directory in that environment.
4. In `train.py`, use absolute imports: a relative import fails when the file is run as a script.
