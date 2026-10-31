"""
FFmpeg filter and pipe abstractions for video/audio composition.

This module defines the building blocks for constructing complex FFmpeg filter
graphs in a Pythonic way. It provides:
- `Pipe`: a chainable representation of a stream with filters.
- `Filter`: interface for all filters (video/audio adjustments, overlays, etc.).
- `Media`: interface for filters that reference external files (images, audio).
- Concrete filter classes: `VideoOverlay`, `VideoAdjustments`, and more.
- Utility functions like `_time_converter` for human-readable time strings.
- Convenience factories (`Cut`, `Trim`) that return paired video/audio filters.

The classes are designed to work with the `compose` function from the main
module, building a filter_complex string via `Pipe.combine_filter()`.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from string import Template

from pymonta.tools import _time_converter, _time_difference


class Locations(Enum):
    """Predefined positions for image overlay (used by `VideoOverlay`).

    Each value is an FFmpeg `overlay` position expression.
    """

    CENTER = "x=(W-w)/2:y=(H-h)/2"
    BOTTOM_RIGHT = "x=(W-w)/2+(W-w)/2.5:y=(H-h)/2+(H-h)/3"
    BOTTOM_LEFT = "x=(W-w)/2-(W-w)/2.5:y=(H-h)/2+(H-h)/3"
    UPPER_RIGHT = "x=(W-w)/2+(W-w)/2.5:y=(H-h)/2-(H-h)/3"
    UPPER_LEFT = "x=(W-w)/2-(W-w)/2.5:y=(H-h)/2-(H-h)/3"
    HORIZONTAL_RIGHT = "x=(W-w)/2+(W-w)/3:y=(H-h)/2"
    HORIZONTAL_LEFT = "x=(W-w)/2-(W-w)/3:y=(H-h)/2"
    HORIZONTAL_UP = "x=(W-w)/2:y=(H-h)/2-(H-h)/3"
    HORIZONTAL_DOWN = "x=(W-w)/2:y=(H-h)/2+(H-h)/3"


from enum import Enum


class TransitionMethod(Enum):
    """
    Enum for all FFmpeg xfade transition names.
    """

    FADE = "fade"
    WIPELEFT = "wipeleft"
    WIPERIGHT = "wiperight"
    WIPEUP = "wipeup"
    WIPEDOWN = "wipedown"
    SLIDELEFT = "slideleft"
    SLIDERIGHT = "slideright"
    SLIDEUP = "slideup"
    SLIDEDOWN = "slidedown"
    CIRCLECROP = "circlecrop"
    RECTCROP = "rectcrop"
    DISTANCE = "distance"
    FADEBLACK = "fadeblack"
    FADEWHITE = "fadewhite"
    RADIAL = "radial"
    SMOOTHLEFT = "smoothleft"
    SMOOTHRIGHT = "smoothright"
    SMOOTHUP = "smoothup"
    SMOOTHDOWN = "smoothdown"
    CIRCLEOPEN = "circleopen"
    CIRCLECLOSE = "circleclose"
    VERTOPEN = "vertopen"
    VERTCLOSE = "vertclose"
    HORZOPEN = "horzopen"
    HORZCLOSE = "horzclose"
    DISSOLVE = "dissolve"
    PIXELIZE = "pixelize"
    DIAGTL = "diagtl"
    DIAGTR = "diagtr"
    DIAGBL = "diagbl"
    DIAGBR = "diagbr"
    HLSLICE = "hlslice"
    HRSLICE = "hrslice"
    VUSLICE = "vuslice"
    VDSLICE = "vdslice"
    HBLUR = "hblur"
    FADEGRAYS = "fadegrays"
    WIPETL = "wipetl"
    WIPETR = "wipetr"
    WIPEBL = "wipebl"
    WIPEBR = "wipebr"
    SQUEEZEH = "squeezeh"
    SQUEEZEV = "squeezev"
    ZOOMIN = "zoomin"
    FADEFAST = "fadefast"
    FADESLOW = "fadeslow"
    HLWIND = "hlwind"
    HRWIND = "hrwind"
    VUWIND = "vuwind"
    VDWIND = "vdwind"
    COVERLEFT = "coverleft"
    COVERRIGHT = "coverright"
    COVERUP = "coverup"
    COVERDOWN = "coverdown"
    REVEALLEFT = "revealleft"
    REVEALRIGHT = "revealright"
    REVEALUP = "revealup"
    REVEALDOWN = "revealdown"


class Pipe:
    """A node in a filter graph, representing a stream with optional filters.

    `Pipe` objects form a doubly-linked list: each pipe knows its input pipe
    and output pipe. The `combine_filter()` method recursively builds the
    complete filter string by chaining `.apply()` outputs.

    Attributes:
        pipe_name (str): The label for this pipe (e.g., `"vout"`).
        filter (Filter | None): The filter applied at this node.
        _input_pipe (Pipe | None): The preceding pipe in the chain.
        _output_pipe (Pipe | None): The following pipe in the chain.
    """

    def __init__(
        self,
        pipe_name: str,
        filter: Filter | None = None,
        input_pipe: Pipe | None = None,
        output_pipe: Pipe | None = None,
    ) -> None:
        """Initialize a pipe with an optional filter and neighbouring pipes.

        Args:
            stream_name: The label for this pipe (e.g., `"vout"`).
            filter: The filter to apply at this node (if any).
            input_pipe: The pipe that feeds into this one.
            output_pipe: The pipe that this one feeds into.

        Note:
            If `input_pipe` or `output_pipe` are provided, the bidirectional
            links are established automatically.
        """
        self.filter = filter
        self.stream_name = pipe_name
        self._input_pipe = input_pipe
        self._output_pipe = output_pipe

        if output_pipe is not None:
            output_pipe._input_pipe = self
        if input_pipe is not None:
            input_pipe._output_pipe = self

    @property
    def input(self) -> str:
        """Get the stream label for the input side of this pipe chain.

        Returns:
            The stream name of the input pipe, if present; otherwise,
            the pipe's own `stream_name`.
        """
        if self._input_pipe:
            return self._input_pipe.output
        return self.stream_name

    @property
    def output(self) -> str:
        """Get the stream label for the output side of this pipe chain.

        Returns:
            The stream name of the output pipe, if present; otherwise,
            the pipe's own `stream_name`.
        """
        if self._output_pipe:
            return self._output_pipe.output
        return self.stream_name

    def compile_filter(self) -> str:
        """Recursively build the filter string for this pipe and all subsequent pipes.

        Returns:
            A complete filter_complex string (e.g., `"[0:v]drawtext=...;[vout]"`).
        """
        res = ""
        if self.filter:
            placeholders = {
                "input": self.input,
                "output": self.output,
            }
            res = self.filter.apply().safe_substitute(**placeholders)
        if self._output_pipe:
            res += self._output_pipe.compile_filter()
        return res

    def join(self, pipe: Pipe) -> Pipe:
        """Link this pipe as the output of the given pipe.

        Args:
            pipe: The pipe that will feed into this one.

        Returns:
            The `pipe` argument (for chaining).
        """
        self._input_pipe = pipe
        pipe._output_pipe = self
        return pipe

    def get_all_media_paths(self) -> list[str]:
        """Collect all external media file paths referenced in this pipe chain.

        Returns:
            A list of paths (from `Media` filters) in the chain.
        """
        res = []
        if self.filter and isinstance(self.filter, Media):
            res = [self.filter.path]
        if self._output_pipe:
            res += self._output_pipe.get_all_media_paths()
        return res

    def get_all_filters(self) -> list[Filter | None] | list[Filter]:
        """Collects all filters in pipe chain.

        Returns:
            A list of filters in the chain
        """
        res = []
        if self.filter:
            res = [self.filter]
        if self._output_pipe:
            res += self._output_pipe.get_all_filters()
        return res


class Media(ABC):
    """Mixin for filters that reference an external media file (image, audio).

    Subclasses must implement `path` and `set_id()` to assign a unique stream ID.
    """

    @property
    @abstractmethod
    def path(self) -> str:
        """The filesystem path to the media file."""

    def set_id(self, id: int) -> None:
        self.media_id = id


def video_filter(cls):
    cls.stream_type = "video"
    return cls


def audio_filter(cls):
    cls.stream_type = "audio"
    return cls


class Filter(ABC):
    """Base class for all filter operations.

    Subclasses must implement `apply()` to return a `Template` with
    placeholders `$input` and `$output`, and `stream_type` to indicate
    whether the filter operates on video or audio.
    """

    stream_type = None

    @abstractmethod
    def apply(self) -> Template:
        """Return the filter string template.

        The template must contain `$input` and `$output` placeholders.
        """


@video_filter
class VideoOverlay(Filter, Media):
    """Filter to overlay a video stream on a base video stream.

    The input is scaled to a given size, and appears between `start_time`
    and `end_time`. It uses the `overlay` filter with premultiplied alpha.
    """

    def __init__(
        self,
        overlay_path: str,
        start_time: str,
        location: Locations | tuple[int, int],
        /,
        size: int = 320,
        opacity: float = 1.0,
        end_time: str | None = None,
    ) -> None:
        """Initialise a video overlay filter.

        Args:
            overlay_path: Path to the overlay.
            start_time: When the overlay appears (human-readable).
            location: Position on screen (from `Locations` or manual placement).
            size: Width in pixels; height is scaled to keep aspect ratio.
            end_time: When the image disappears (human-readable).
                If not given, defaults to start + 5 seconds.
        """
        self.o_path = overlay_path
        self.start_time = _time_converter(start_time)
        self.location = (
            f"x={location[0]}:y={location[1]}"
            if not isinstance(location, Locations)
            else location.value
        )
        self.size = size
        self.end_time = (
            self.start_time + 5 if end_time is None else _time_converter(end_time)
        )
        self.opacity = opacity
        if 0 > self.opacity > 1.0:
            raise RuntimeError("Opacity must be between 0 and 1.0")

    @property
    def path(self) -> str:
        return self.o_path

    # def apply(self) -> Template:
    #     if self.media_id is None:
    #         raise RuntimeError(f"Insertion ID for image {self.path} was not set.")
    #     return Template(
    #         f"[{self.media_id}:v]scale={self.size}:-2,format=rgba[img];[$input][img]overlay={self.location}:enable='between(t,{self.start_time},{self.end_time})':alpha=premultiplied[$output];"
    #     )
    def apply(self) -> Template:
        if self.media_id is None:
            raise RuntimeError(f"Insertion ID for image {self.path} was not set.")
        alpha = f",colorchannelmixer=aa={self.opacity:g}" if self.opacity < 1.0 else ""

        return Template(
            f"[{self.media_id}:v]scale={self.size}:-2:flags=lanczos,"
            f"format=rgba{alpha}[img];"
            f"[$input][img]overlay={self.location}"
            f":enable='between(t,{self.start_time},{self.end_time})'[$output];"
        )


@video_filter
class _VideoTrim(Filter):
    """Internal filter to trim a video stream (keep a segment)."""

    def __init__(self, start_time: int, end_time: int):
        self.start_time = start_time
        self.end_time = end_time

    def apply(self) -> Template:
        return Template(
            f"[$input]trim=start={self.start_time}:end={self.end_time},setpts=PTS-STARTPTS[$output];"
        )


@audio_filter
class _AudioTrim(Filter):
    """Internal filter to trim an audio stream (keep a segment)."""

    def __init__(self, start_time: int, end_time: int):
        self.start_time = start_time
        self.end_time = end_time

    def apply(self) -> Template:
        return Template(
            f"[$input]atrim=start={self.start_time}:end={self.end_time},asetpts=PTS-STARTPTS[$output];"
        )


@video_filter
class _VideoCut(Filter):
    """Internal filter to cut (remove) a segment from a video stream."""

    def __init__(self, start_time: int, end_time: int):
        self.start_time = start_time
        self.end_time = end_time

    def apply(self) -> Template:
        return Template(
            f"[$input]select='not(between(t,{self.start_time},{self.end_time}))',setpts=N/FRAME_RATE/TB[$output];"
        )


@audio_filter
class _AudioCut(Filter):
    """Internal filter to cut (remove) a segment from an audio stream."""

    def __init__(self, start_time: int, end_time: int):
        self.start_time = start_time
        self.end_time = end_time

    def apply(self) -> Template:
        return Template(
            f"[$input]aselect='not(between(t,{self.start_time},{self.end_time}))',asetpts=N/SR/TB[$output];"
        )


@audio_filter
class ChangeVolume(Filter):
    """Adjust the volume of an audio stream by a gain factor."""

    def __init__(self, volume: float):
        """Initialise a volume filter.

        Args:
            volume: Gain factor (e.g., 0.5 = half, 2 = double).
        """
        self.volume = volume

    def apply(self) -> Template:
        return Template(f"[$input]volume={self.volume}[$output];")


@video_filter
class VideoAdjustments(Filter):
    """Adjust brightness, contrast, gamma, and saturation of a video stream."""

    def __init__(
        self,
        brightness: float | None = None,
        gamma: float | None = None,
        contrast: float | None = None,
        saturation: float | None = None,
    ) -> None:
        """Initialise a video adjustment filter.

        Args:
            brightness: Adjust brightness (0.0–1.0, default 0).
            gamma: Adjust gamma (default 1.0).
            contrast: Adjust contrast (default 1.0).
            saturation: Adjust saturation (default 1.0).

        Note:
            All parameters are optional; omitted values stay at their defaults.
        """
        self.b = str(brightness) if brightness is not None else "0"
        self.g = str(gamma) if gamma is not None else "1"
        self.c = str(contrast) if contrast is not None else "1"
        self.s = str(saturation) if saturation is not None else "1"

    def apply(self) -> Template:
        return Template(
            f"[$input]eq=brightness={self.b}:contrast={self.c}:gamma={self.g}:saturation={self.s}[$output];"
        )


@audio_filter
class NewAudio(Media, Filter):
    """Add a new audio track mixed with the existing audio.

    This filter inserts a background track at full length, mixing with the
    original audio at a specified volume.
    """

    def __init__(self, audio_path: str, volume: float):
        """Initialise a new audio overlay.

        Args:
            audio_path: Path to the audio file.
            volume: Gain factor for the new track.

        Note:
            The stream ID must be set via `set_id()` before `apply()` if used manually.
        """
        self.audio_path = audio_path
        self.volume = volume

    @property
    def path(self) -> str:
        return self.audio_path

    def apply(self) -> Template:
        if self.media_id is None:
            raise RuntimeError(f"Insertion ID for audio {self.path} was not set.")
        return Template(
            f"[{self.media_id}:a]volume={self.volume}[{self.media_id}_edit];[$input][{self.media_id}_edit]amix=inputs=2:duration=first[$output];"
        )


@audio_filter
class InsertAudio(Filter, Media):
    """Insert an audio clip at a specific time range, mixed with the original.

    The clip is placed starting at `start_time` and lasts until `end_time`.
    """

    def __init__(
        self,
        audio_path: str,
        volume: float,
        start_time: str,
        end_time: str,
    ):
        """Initialise an inserted audio clip.

        Args:
            audio_path: Path to the audio file.
            volume: Gain factor for the inserted clip.
            start_time: When the clip starts (human readable).
            end_time: When the clip ends (human readable).

        Note:
            The stream ID must be set via `set_id()` before `apply()` if used manually.
        """
        self.audio_path = audio_path
        self.volume = volume
        self.start_time = _time_converter(start_time)
        self.duration = _time_difference(self.start_time, end_time)

    @property
    def path(self) -> str:
        return self.audio_path

    def apply(self) -> Template:
        if self.media_id is None:
            raise RuntimeError(f"Insertion ID for audio {self.path} was not set.")
        return Template(
            f"[{self.media_id}:a]atrim=0:{self.duration},adelay={self.start_time * 1000}:all=1,volume={self.volume}[{self.media_id}_inserted];[$input][{self.media_id}_inserted]amix=inputs=2:duration=first[$output];"
        )


@audio_filter
class RemoveAudio(Filter):
    """Completely remove the original audio track (mute it)."""

    def apply(self) -> Template:
        return Template("[$input]volume=0[$output];")


@audio_filter
class MuteRange(Filter):
    """Mute the audio during a specific time range."""

    def __init__(self, start_time: str, end_time: str) -> None:
        """Initialise a mute range filter.

        Args:
            start_time: Start of the mute period (human readable).
            end_time: End of the mute period (human readable).
        """
        self.start_time = _time_converter(start_time)
        self.end_time = _time_converter(end_time)

    def apply(self) -> Template:
        return Template(
            f"[$input]volume=enable='between(t,{self.start_time},{self.end_time})':volume=0[$output];"
        )


@video_filter
class HardSubtitles(Filter):
    """Burn subtitles into the video."""

    def __init__(self, subtitles_path: str) -> None:
        """Initialise a subtitles filter.

        Args:
            subtitles_path: Path to the subtitle file (e.g., `subs.srt`).
        """
        self.subtitles = subtitles_path

    def apply(self) -> Template:
        return Template(f"[$input]subtitles={self.subtitles}[$output];")


@video_filter
class _ChangeVideoSpeed(Filter):
    def __init__(self, desired_speed: float) -> None:
        self.speed = desired_speed**-1

    def apply(self) -> Template:
        return Template(f"[$input]setpts={self.speed}*PTS[$output];")


@audio_filter
class _ChangeAudioSpeed(Filter):
    def __init__(self, desired_speed: float) -> None:
        self.speed = desired_speed

    def apply(self) -> Template:
        return Template(f"[$input]atempo={self.speed}[$output];")


@video_filter
class _VideoConcat(Filter, Media):
    def __init__(self, joining_video: str) -> None:
        self.join_path = joining_video

    def apply(self) -> Template:
        return Template(f"[$input][{self.media_id}:v]concat=n=2:v=1:a=0[$output];")

    def _send_id(self):
        return self.media_id

    @property
    def path(self) -> str:
        return self.join_path


@audio_filter
class _AudioConcat(Filter):
    def __init__(self, id_hook: Callable[[], int]) -> None:
        self.get_id = id_hook

    def apply(self) -> Template:
        return Template(f"[$input][{self.get_id()}:a]concat=n=2:v=0:a=1[$output];")


@video_filter
class _VideoTransition(Filter, Media):
    def __init__(self, joining_video: str, meta: _TransitionMeta) -> None:
        self.join_path = joining_video
        self.meta = meta

    def apply(self) -> Template:
        return Template(
            f"[$input][{self.media_id}:v]xfade=transition={self.meta.method.value}:duration={self.meta.duration}:offset={self.meta.first_video_duration - self.meta.duration - 1}[$output];"
        )

    def _send_id(self):
        return self.media_id

    @property
    def path(self) -> str:
        return self.join_path


@audio_filter
class _AudioTransition(Filter):
    def __init__(self, id_hook: Callable[[], int], meta: _TransitionMeta) -> None:
        self.get_id = id_hook
        self.meta = meta

    def apply(self) -> Template:
        return Template(
            f"[$input][{self.get_id()}:a]acrossfade=d={self.meta.duration}[$output];"
        )


@dataclass
class _TransitionMeta:
    method: TransitionMethod
    duration: float
    first_video_duration: int


@video_filter
class _PatchVideoTimebase(Filter):
    def __init__(self, frame_rate: int | None = None, timebase: str = "AVTB") -> None:
        self.frame_rate = frame_rate
        self.timebase = timebase

    def apply(self) -> Template:
        fps = f"fps={self.frame_rate}," if self.frame_rate is not None else ""
        return Template(
            f"[$input]{fps}settb={self.timebase},setpts=PTS-STARTPTS[$output];"
        )


@audio_filter
class _PatchAudioTimebase(Filter):
    def __init__(self, timebase: str = "AVTB") -> None:
        self.timebase = timebase

    def apply(self) -> Template:
        return Template(
            f"[$input]asettb={self.timebase},asetpts=PTS-STARTPTS[$output];"
        )
