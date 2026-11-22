"""
Project initialisation for `pymonta`.
"""

from pathlib import Path

from pymonta.tools import _is_ffmpeg_present

DEFAULT_SCRIPT = """
# This is a python script! Yes, you can edit videos with Python now!
import logging
import sys

from pymonta import Clip, Locations, Scene, Trim, VideoOverlay, render_text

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
"""


def generate_project(proj_dir: str) -> None:
    """Create a new `pymonta` project directory with a default editing script."""
    _is_ffmpeg_present()

    proj_path = Path(proj_dir)
    proj_path.mkdir(exist_ok=True, parents=True)

    for subdir in ("texts", "pimgs", "baked"):
        (proj_path / subdir).mkdir(exist_ok=True)

    with open(proj_path / "video_script.py", "w", encoding="utf-8") as f:
        f.write(DEFAULT_SCRIPT.strip() + "\n")
