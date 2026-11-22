"""
Video composition and silence detection utilities built on FFmpeg.
"""

import asyncio
import hashlib
import logging
import os
import subprocess
from collections.abc import Sequence
from itertools import count
from pathlib import Path

from ffmpeg.asyncio import FFmpeg
from ffmpeg.progress import Progress
from PIL import Image, ImageDraw, ImageFont

from pymonta.tools import _is_ffmpeg_present, parse_silence_metadata
from pymonta.video.filters import (
    Filter,
    Media,
    Pipe,
    _AudioCut,
    _VideoCut,
)

LOGGER = logging.getLogger(__name__)


async def detect_silence_fragments(
    video_path: str,
    silence_threshold: int = -40,
    min_duration: int = 5,
) -> list[tuple[float, float]]:
    """Detect silent intervals in a video file using FFmpeg's silencedetect filter."""
    metadata_file = "silence_metadata.txt"
    ffmpeg = (
        FFmpeg()
        .input(video_path)
        .output(
            "-",
            af=f"silencedetect=noise={silence_threshold}dB:d={min_duration},ametadata=mode=print:file={metadata_file}",
            f="null",
            vn=None,
        )
    )
    await ffmpeg.execute()
    return parse_silence_metadata(metadata_file)


def get_duration(video_path: str) -> int:
    """Retrieve the duration of a video in whole seconds using FFprobe."""
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        check=True,
        capture_output=True,
    )
    return round(float(res.stdout.decode("utf-8").strip()))


def build_pipelines(filters: Sequence[Filter]) -> tuple[Pipe, Pipe]:
    vout = Pipe("vout")
    aout = Pipe("aout")

    filters_list = list(filters)

    cut_indices = [
        i for i, f in enumerate(filters_list) if isinstance(f, (_VideoCut, _AudioCut))
    ]
    sorted_cuts = sorted(
        (filters_list[i] for i in cut_indices),
        key=lambda f: getattr(f, "start_time", 0),
        reverse=True,
    )
    for idx, cut in zip(cut_indices, sorted_cuts):
        filters_list[idx] = cut

    LOGGER.debug(f"Received filters: {[type(f).__name__ for f in filters_list]}")
    for f in reversed(filters_list):
        if f.stream_type == "audio":
            aout = aout.join(Pipe("0:a", f))
            continue
        if f.stream_type == "video":
            vout = vout.join(Pipe("0:v", f))
            continue
        LOGGER.warning(
            f"Undefined filter type: {f}, {f.stream_type}. Please use correct decorators!"
        )
    return (vout, aout)


def compose(
    video_path: str, output_path: str, filters: Sequence[Filter], **ffmpeg_output_flags
) -> FFmpeg:
    """Compose a video with custom audio/video filters and output to a new file."""
    _is_ffmpeg_present()
    _ids = count(1)

    if Path(output_path).exists():
        raise RuntimeError(
            "Output file already exists! Handle it manually. Halting video composing."
        )
    LOGGER.info(f"Starting composition process for {video_path}.")
    ffmpeg = FFmpeg().input(video_path)

    for f in filters:
        if isinstance(f, Media):
            ffmpeg.input(f.path)
            LOGGER.debug(f"Input file: {f.path}")
            f.set_id(next(_ids))

    vout, aout = build_pipelines(filters)

    audio_changed = len(aout.get_all_filters()) > 0
    video_changed = len(vout.get_all_filters()) > 0

    acodec = "aac" if audio_changed else "copy"
    astream = "[aout]" if audio_changed else "0:a"
    vstream = "[vout]" if video_changed else "0:v"

    filter_complex = f"{vout.compile_filter()}{aout.compile_filter()}"

    ffmpeg = ffmpeg.output(
        output_path,
        acodec=acodec,
        filter_complex=filter_complex,
        map=[vstream, astream],
        **ffmpeg_output_flags,
    )

    @ffmpeg.on("progress")
    def on_progress(progress: Progress):
        LOGGER.info(
            f"Working on {progress.frame} frame, current fps = {progress.fps}, output size: ~{progress.size / 1024 / 1024:.2f}MB"
        )

    return ffmpeg


def _find_system_font() -> str | None:
    """Find a readable TrueType font available in common system paths."""
    candidates = [
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
        # macOS
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        # Windows
        "C:\\Windows\\Fonts\\arial.ttf",
        "C:\\Windows\\Fonts\\calibri.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def render_text(
    text: str,
    font_path: str | None = None,
    font_size: int = 48,
    color: str = "white",
    bg_color: tuple[int, int, int, int] = (0, 0, 0, 0),
    align: str = "center",
    wraplength: int = 32,
) -> str:
    """Render text to a PNG image with high clarity, proper font lookup, and caching."""
    resolved_font_path = font_path or _find_system_font()

    m = hashlib.sha1()
    unique_text_desc = (
        f"{text}{font_size}{bg_color}{color}{align}{resolved_font_path}{wraplength}"
    )
    m.update(unique_text_desc.encode("utf-8"))
    img_hash = m.hexdigest()
    proj_path = Path.cwd()
    output_path = proj_path / "texts" / f"{img_hash}.png"
    output_path.parent.mkdir(exist_ok=True, parents=True)

    if output_path.exists():
        LOGGER.debug(f"Cache hit of text image: {output_path}")
        return str(output_path)

    if resolved_font_path:
        font = ImageFont.truetype(resolved_font_path, font_size)
    else:
        LOGGER.warning(
            "No system TTF font found. Falling back to default bitmap font, quality may be low."
        )
        try:
            font = ImageFont.load_default(size=font_size)
        except TypeError:
            font = ImageFont.load_default()

    # Wrap long lines
    if len(text) > wraplength:
        text = text.replace("\n", "@@ ")
        words = text.split()
        wrapped_lines = []
        line_sum = 0
        for word in words:
            if "@@" in word:
                word = word.replace("@@", "")
                wrapped_lines.append(f"{word}\n")
                line_sum = 0
                continue
            if len(word) + line_sum >= wraplength:
                wrapped_lines.append("\n")
                line_sum = 0
            line_sum += len(word)
            wrapped_lines.append(word)
        text = " ".join(wrapped_lines)

    dummy_img = Image.new("RGBA", (1, 1))
    draw = ImageDraw.Draw(dummy_img)

    bbox = draw.textbbox((0, 0), text, font=font, align=align)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]

    # Добавляем достаточные отступы, чтобы глифы не срезались
    padding_x = int(font_size * 0.5)
    padding_y = int(font_size * 0.4)
    img_width = max(1, text_width + padding_x * 2)
    img_height = max(1, text_height + padding_y * 2)

    size = (int(img_width), int(img_height))
    img = Image.new("RGBA", size, bg_color)
    draw = ImageDraw.Draw(img)

    # Отрисовываем по центру сглаженный текст
    draw.text(
        (size[0] // 2, size[1] // 2),
        text,
        fill=color,
        font=font,
        align=align,
        anchor="mm",
    )
    img.save(output_path, format="PNG")
    return str(output_path)


def digest_pillow(pillow_image: Image.Image) -> str:
    """Cache and save Pillow image for use with VideoOverlay."""
    project_path = Path.cwd()
    cache_dir = project_path / "pimgs"
    cache_dir.mkdir(parents=True, exist_ok=True)

    thumb = pillow_image.copy()
    thumb.thumbnail((64, 64), Image.Resampling.LANCZOS)
    if thumb.mode not in ("RGBA", "RGB"):
        thumb = thumb.convert("RGBA")
    img_hash = hashlib.sha1(thumb.tobytes()).hexdigest()

    output_path = cache_dir / f"{img_hash}.png"
    if output_path.exists():
        LOGGER.debug(f"Cache hit: {output_path}")
        return str(output_path)

    pillow_image.save(output_path)
    LOGGER.info(f"Cached image: {output_path}")
    return str(output_path)


def bake_filters(input_file: str, filters: Sequence[Filter]) -> str:
    """Apply filters to input_file and save baked result with caching."""
    unique_desc = f"{input_file}{[type(f).__name__ for f in filters]}"
    input_ext = Path(input_file).suffix
    baked_hash = hashlib.sha1(unique_desc.encode("utf-8")).hexdigest()
    save_path = Path.cwd() / "baked" / f"{baked_hash}{input_ext}"

    if save_path.exists():
        LOGGER.debug(f"Cache hit: {save_path}")
        return str(save_path)

    LOGGER.info(
        f"Starting baking process for {input_file}.\n"
        f"-extension: {input_ext}\n"
        f"-unique_hash: {baked_hash}\n"
        f"-save_path: {save_path}"
    )
    save_path.parent.mkdir(parents=True, exist_ok=True)
    bake = compose(input_file, str(save_path), filters)
    asyncio.run(bake.execute())
    return str(save_path)
