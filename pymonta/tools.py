"""
Utility functions and system checks for ffmpeg/ffprobe.
"""

import json
import re
import subprocess
from pathlib import Path
from string import Template


def _is_ffmpeg_present() -> None:
    """
    Check current environment for ffmpeg and ffprobe.

    Raises RuntimeError if ffmpeg or ffprobe is not installed or not in PATH.
    """
    err_templt = Template(
        "$bin is not installed on the system or not accessible via PATH.\n"
        "Please check, that you can run `$bin --help` in console, if you can file a bug report."
    )
    try:
        subprocess.run(["ffmpeg", "--help"], check=True, capture_output=True)
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        raise RuntimeError(err_templt.safe_substitute(bin="ffmpeg"))

    try:
        subprocess.run(["ffprobe", "--help"], check=True, capture_output=True)
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        raise RuntimeError(err_templt.safe_substitute(bin="ffprobe"))


def _time_converter(human_time: str | int) -> int:
    """Convert a human readable time string to seconds (integer).

    Supported formats:
        - `"1m20s"` → 80 seconds
        - `"1h2m3s"` → 3723 seconds
        - `"80s"` → 80 seconds
        - `"80"` → 80 seconds
        - `80` (int) → 80 seconds

    Args:
        human_time: The time string or integer.

    Returns:
        Total seconds as an integer.

    Raises:
        ValueError: If the format is unrecognised or empty.
    """
    if isinstance(human_time, int):
        if human_time < 0:
            raise ValueError("Time cannot be negative.")
        return human_time

    if not isinstance(human_time, str) or not human_time.strip():
        raise ValueError(f"Invalid time format: {human_time!r}")

    time_str = human_time.strip()

    # Plain integer string
    if time_str.isdigit():
        return int(time_str)

    pattern = r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$"
    match = re.match(pattern, time_str)
    if not match or not any(match.groups()):
        raise ValueError(f"Unrecognized time format: {human_time!r}")

    hours = int(match.group(1)) if match.group(1) else 0
    mins = int(match.group(2)) if match.group(2) else 0
    secs = int(match.group(3)) if match.group(3) else 0

    return hours * 3600 + mins * 60 + secs


def _time_difference(start_time: str | int, end_time: str | int) -> int:
    """Calculate difference between two timestamps in seconds."""
    s, e = _time_converter(start_time), _time_converter(end_time)
    res = e - s
    if res < 0:
        raise RuntimeError("Time difference can't be negative.")
    return res


def _probe_video_stream(path: str | Path, stream: str = "v:0") -> dict:
    """Return the ffprobe dict for a single stream, or {} if probing fails."""
    _is_ffmpeg_present()
    try:
        out = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                stream,
                "-show_entries",
                "stream=time_base,r_frame_rate,avg_frame_rate,codec_type",
                "-of",
                "json",
                str(path),
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return {}

    try:
        streams = json.loads(out).get("streams") or []
        return streams[0] if streams else {}
    except (json.JSONDecodeError, IndexError):
        return {}


def _extract_fps(stream: dict) -> float | None:
    """Parse 'num/den' fps string into a float, preferring avg_frame_rate."""
    for key in ("avg_frame_rate", "r_frame_rate"):
        val = stream.get(key)
        if not val or val in ("0/0", "N/A"):
            continue
        try:
            num, den = val.split("/")
            num, den = int(num), int(den)
            if den and num:
                return num / den
        except (ValueError, ZeroDivisionError):
            continue
    return None


def fps(input_video: str | Path) -> float:
    v_stream = _probe_video_stream(input_video)
    fps_val = _extract_fps(v_stream)
    if not fps_val:
        raise RuntimeError(f"FFprobe can't calculate fps of {input_video}")
    return fps_val


def needs_timebase_patch(input_a: str | Path, input_b: str | Path) -> bool:
    a = _probe_video_stream(input_a)
    b = _probe_video_stream(input_b)
    if not a or not b:
        return True

    tb_a, tb_b = a.get("time_base"), b.get("time_base")
    if not tb_a or not tb_b or tb_a != tb_b:
        return True

    fps_a, fps_b = _extract_fps(a), _extract_fps(b)
    if fps_a is None or fps_b is None:
        return True
    return fps_a != fps_b


def parse_silence_metadata(filepath: str) -> list[tuple[float, float]]:
    """Parse FFmpeg's ametadata output to extract silence intervals."""
    with open(filepath, "r", encoding="utf-8") as f:
        lines = f.readlines()

    silences: list[tuple[float, float]] = []
    current_start: float | None = None

    for line in lines:
        start_match = re.search(r"silence_start=([\d.]+)", line)
        if start_match:
            current_start = float(start_match.group(1))
        end_match = re.search(r"silence_end=([\d.]+)", line)
        if end_match and current_start is not None:
            end = float(end_match.group(1))
            silences.append((current_start, end))
            current_start = None

    return silences
