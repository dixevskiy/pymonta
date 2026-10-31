"""
Project initialisation for `pymonta`.

This module provides the `generate_project` function, which creates a new
project directory and populates it with a default Python script (`video_script.py`).
The script contains a basic example that demonstrates how to use `pymonta` to
edit a video.

The default script includes:
- Imports for all core `pymonta` modules.
- Logging configuration.
- A sample video edit (trimming the first 10 seconds).
- An `edit()` coroutine that calls `compose()` and executes the FFmpeg pipeline.
"""

from pathlib import Path

from pymonta.tools import _is_ffmpeg_present

DEFAULT_SCRIPT = """
# This is a python script! Yes, you can edit videos with Python now!
# Moreover, you can modify and interfere with the mere lib you using to edit videos.
# Let me create some basic stuff for you...

import logging
import sys

from pymonta import Clip, Locations, Scene, Trim, VideoOverlay, render_text

# For information use docstrings from the lib.
# help(pymonta)

logging.basicConfig(
    level=logging.INFO,
    format="%(name)s - %(levelname)s - %(message)s",
    stream=sys.stderr,
)

video_filters = [
    *Trim("5s", "20s"),
    VideoOverlay(render_text("Hello world!"), "10s", Locations.CENTER),
]

clip1 = Clip("input.mp4")
clip1.add_filters(video_filters)

scene = Scene(clip1)

scene.render("output.mp4")

# If you want to share your editing workflow with others you should zip all files, including video_script.py
"""


def generate_project(proj_dir: str) -> None:
    """Create a new `pymonta` project directory with a default editing script.

    The function creates the specified directory (and any missing parent
    directories) and writes a `video_script.py` file containing a ready-to-run
    example that trims the first 10 seconds of `input.mp4` to `output.mp4`.

    Args:
        proj_dir: Path to the project root directory (will be created if it
            does not exist).

    Raises:
        OSError: If the directory cannot be created or the script file cannot
            be written.
    """
    # crash program if there's no ffmpeg/ffprobe in system
    _is_ffmpeg_present()

    proj_path = Path(proj_dir)
    proj_path.mkdir(exist_ok=True, parents=True)
    paths = proj_path / "texts"
    paths.mkdir(exist_ok=True)
    paths = proj_path / "pimgs"
    paths.mkdir(exist_ok=True)
    paths = proj_path / "texts"
    paths.mkdir(exist_ok=True)
    paths = proj_path / "baked"
    paths.mkdir(exist_ok=True)
    with open(proj_path / "video_script.py", "w+") as f:
        f.write(DEFAULT_SCRIPT)
