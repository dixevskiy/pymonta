"""
Speech-to-text transcription and keyword search using Whisper.
"""

import importlib.util
import logging
from collections.abc import Sequence
from fnmatch import fnmatch
from typing import Any

LOGGER = logging.getLogger(__name__)


def _is_whisper_installed() -> bool:
    return importlib.util.find_spec("whisper_timestamped") is not None


def transcribe_file(
    file_path: str,
    language: str,
    model_size: str = "small",
) -> list[dict[str, Any]]:
    """Transcribe an audio/video file using Whisper with timestamped segments."""
    if not _is_whisper_installed():
        raise ModuleNotFoundError(
            "Whisper is an optional dependency. You can install it with pip install pymonta[speech]"
        )

    import whisper_timestamped as whisper  # lazy import

    LOGGER.info("Starting video transcribing process... This can take a while.")
    model = whisper.load_model(model_size)
    result = model.transcribe(file_path, language=language)
    LOGGER.info("Transcribing process finished!")
    return result["segments"]


def _format_srt_time(total_seconds: float) -> str:
    """Convert a time in seconds to SRT timestamp format (HH:MM:SS,mmm)."""
    if total_seconds < 0:
        total_seconds = 0.0

    hours = int(total_seconds // 3600)
    remaining = total_seconds % 3600
    minutes = int(remaining // 60)
    seconds = remaining % 60

    secs_int = int(seconds)
    millis = round((seconds - secs_int) * 1000)

    if millis >= 1000:
        millis = 0
        secs_int += 1
        if secs_int >= 60:
            secs_int = 0
            minutes += 1
            if minutes >= 60:
                minutes = 0
                hours += 1

    return f"{hours:02d}:{minutes:02d}:{secs_int:02d},{millis:03d}"


def generate_srt(transcription: Sequence[dict[str, Any]]) -> str:
    """Generate an SRT subtitle file content from a Whisper transcription."""
    preprocess = []
    for idx, segment in enumerate(transcription, start=1):
        text = segment["text"].strip()
        srt_start = _format_srt_time(float(segment["start"]))
        srt_end = _format_srt_time(float(segment["end"]))
        preprocess.append(f"{idx}\n{srt_start} --> {srt_end}\n{text}\n")
    return "\n".join(preprocess)


def find_keywords(
    transcription: Sequence[dict[str, Any]],
    keyword: str,
) -> list[tuple[float, float]] | None:
    """Find all occurrences of a keyword in the transcription and return timestamps."""
    result: list[tuple[float, float]] = []
    for segment in transcription:
        text = segment["text"]
        if fnmatch(text, f"*{keyword}*"):
            result.append((float(segment["start"]), float(segment["end"])))
    return result if result else None
