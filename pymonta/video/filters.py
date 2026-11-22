"""
FFmpeg filter and pipe abstractions for video/audio composition.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from string import Template

from pymonta.tools import _time_converter, _time_difference


class Locations(Enum):
    """Predefined positions for image overlay (used by `VideoOverlay`)."""

    CENTER = "x=(W-w)/2:y=(H-h)/2"
    BOTTOM_RIGHT = "x=(W-w)/2+(W-w)/2.5:y=(H-h)/2+(H-h)/3"
    BOTTOM_LEFT = "x=(W-w)/2-(W-w)/2.5:y=(H-h)/2+(H-h)/3"
    UPPER_RIGHT = "x=(W-w)/2+(W-w)/2.5:y=(H-h)/2-(H-h)/3"
    UPPER_LEFT = "x=(W-w)/2-(W-w)/2.5:y=(H-h)/2-(H-h)/3"
    HORIZONTAL_RIGHT = "x=(W-w)/2+(W-w)/3:y=(H-h)/2"
    HORIZONTAL_LEFT = "x=(W-w)/2-(W-w)/3:y=(H-h)/2"
    HORIZONTAL_UP = "x=(W-w)/2:y=(H-h)/2-(H-h)/3"
    HORIZONTAL_DOWN = "x=(W-w)/2:y=(H-h)/2+(H-h)/3"


class TransitionMethod(Enum):
    """Enum for all FFmpeg xfade transition names."""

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
    """A node in a filter graph, representing a stream with optional filters."""

    def __init__(
        self,
        pipe_name: str,
        filter: "Filter | None" = None,
        input_pipe: "Pipe | None" = None,
        output_pipe: "Pipe | None" = None,
    ) -> None:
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
        if self._input_pipe:
            return self._input_pipe.output
        return self.stream_name

    @property
    def output(self) -> str:
        if self._output_pipe:
            return self._output_pipe.output
        return self.stream_name

    def compile_filter(self) -> str:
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

    def join(self, pipe: "Pipe") -> "Pipe":
        self._input_pipe = pipe
        pipe._output_pipe = self
        return pipe

    def get_all_media_paths(self) -> list[str]:
        res = []
        if self.filter and isinstance(self.filter, Media):
            res = [self.filter.path]
        if self._output_pipe:
            res += self._output_pipe.get_all_media_paths()
        return res

    def get_all_filters(self) -> list["Filter"]:
        res = []
        if self.filter:
            res = [self.filter]
        if self._output_pipe:
            res += self._output_pipe.get_all_filters()
        return res


class Media(ABC):
    """Mixin for filters that reference an external media file."""

    media_id: int | None = None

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
    stream_type: str | None = None

    @abstractmethod
    def apply(self) -> Template:
        """Return the filter string template with $input and $output placeholders."""


@video_filter
class VideoOverlay(Filter, Media):
    """Filter to overlay a video/image stream on a base video stream."""

    def __init__(
        self,
        overlay_path: str,
        start_time: str | int,
        location: Locations | tuple[int, int],
        /,
        size: int | None = None,
        opacity: float = 1.0,
        end_time: str | int | None = None,
    ) -> None:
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
        self.opacity = float(opacity)
        if not (0.0 <= self.opacity <= 1.0):
            raise RuntimeError("Opacity must be between 0 and 1.0")

    @property
    def path(self) -> str:
        return self.o_path

    def apply(self) -> Template:
        if self.media_id is None:
            raise RuntimeError(f"Insertion ID for image {self.path} was not set.")

        scale_filter = (
            f"scale={self.size}:-2:flags=lanczos," if self.size is not None else ""
        )
        alpha = f",colorchannelmixer=aa={self.opacity:g}" if self.opacity < 1.0 else ""

        return Template(
            f"[{self.media_id}:v]{scale_filter}"
            f"format=rgba{alpha}[img];"
            f"[$input][img]overlay={self.location}"
            f":format=auto"
            f":enable='between(t,{self.start_time},{self.end_time})'[$output];"
        )


@video_filter
class _VideoTrim(Filter):
    def __init__(self, start_time: int, end_time: int):
        self.start_time = start_time
        self.end_time = end_time

    def apply(self) -> Template:
        return Template(
            f"[$input]trim=start={self.start_time}:end={self.end_time},setpts=PTS-STARTPTS[$output];"
        )


@audio_filter
class _AudioTrim(Filter):
    def __init__(self, start_time: int, end_time: int):
        self.start_time = start_time
        self.end_time = end_time

    def apply(self) -> Template:
        return Template(
            f"[$input]atrim=start={self.start_time}:end={self.end_time},asetpts=PTS-STARTPTS[$output];"
        )


@video_filter
class _VideoCut(Filter):
    def __init__(self, start_time: int, end_time: int):
        self.start_time = start_time
        self.end_time = end_time

    def apply(self) -> Template:
        return Template(
            f"[$input]select='not(between(t,{self.start_time},{self.end_time}))',setpts=N/FRAME_RATE/TB[$output];"
        )


@audio_filter
class _AudioCut(Filter):
    def __init__(self, start_time: int, end_time: int):
        self.start_time = start_time
        self.end_time = end_time

    def apply(self) -> Template:
        return Template(
            f"[$input]aselect='not(between(t,{self.start_time},{self.end_time}))',asetpts=N/SR/TB[$output];"
        )


@audio_filter
class ChangeVolume(Filter):
    def __init__(self, volume: float):
        self.volume = volume

    def apply(self) -> Template:
        return Template(f"[$input]volume={self.volume}[$output];")


@video_filter
class VideoAdjustments(Filter):
    def __init__(
        self,
        brightness: float | None = None,
        gamma: float | None = None,
        contrast: float | None = None,
        saturation: float | None = None,
    ) -> None:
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
    def __init__(self, audio_path: str, volume: float):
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
    def __init__(
        self,
        audio_path: str,
        volume: float,
        start_time: str | int,
        end_time: str | int,
    ):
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
    def apply(self) -> Template:
        return Template("[$input]volume=0[$output];")


@audio_filter
class MuteRange(Filter):
    def __init__(self, start_time: str | int, end_time: str | int) -> None:
        self.start_time = _time_converter(start_time)
        self.end_time = _time_converter(end_time)

    def apply(self) -> Template:
        return Template(
            f"[$input]volume=enable='between(t,{self.start_time},{self.end_time})':volume=0[$output];"
        )


@video_filter
class HardSubtitles(Filter):
    def __init__(self, subtitles_path: str) -> None:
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
        if self.media_id:
            return self.media_id
        raise RuntimeError(f"media_id not set for {self.__class__}")

    @property
    def path(self) -> str:
        return self.join_path


@audio_filter
class _AudioConcat(Filter):
    def __init__(self, id_hook: Callable[[], int]) -> None:
        self.get_id = id_hook

    def apply(self) -> Template:
        return Template(f"[$input][{self.get_id()}:a]concat=n=2:v=0:a=1[$output];")


@dataclass
class _TransitionMeta:
    method: TransitionMethod
    duration: float
    first_video_duration: int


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
        if self.media_id:
            return self.media_id
        raise RuntimeError(f"media_id not set for {self.__class__}")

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


@video_filter
class _PatchVideoTimebase(Filter):
    def __init__(self, frame_rate: int | None = None, timebase: str = "AVTB") -> None:
        self.frame_rate = frame_rate
        self.timebase = timebase

    def apply(self) -> Template:
        fps_expr = f"fps={self.frame_rate}," if self.frame_rate is not None else ""
        return Template(
            f"[$input]{fps_expr}settb={self.timebase},setpts=PTS-STARTPTS[$output];"
        )


@audio_filter
class _PatchAudioTimebase(Filter):
    def __init__(self, timebase: str = "AVTB") -> None:
        self.timebase = timebase

    def apply(self) -> Template:
        return Template(
            f"[$input]asettb={self.timebase},asetpts=PTS-STARTPTS[$output];"
        )
