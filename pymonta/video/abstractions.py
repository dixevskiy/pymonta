"""
Core video editing abstractions (Clip, Scene, Trim, Cut, Transitions).
"""

import shutil
from collections.abc import Sequence
from pathlib import Path

from pymonta.tools import fps, needs_timebase_patch
from pymonta.video.filters import (
    Filter,
    TransitionMethod,
    _AudioConcat,
    _AudioCut,
    _AudioTransition,
    _AudioTrim,
    _ChangeAudioSpeed,
    _ChangeVideoSpeed,
    _PatchAudioTimebase,
    _PatchVideoTimebase,
    _time_converter,
    _TransitionMeta,
    _VideoConcat,
    _VideoCut,
    _VideoTransition,
    _VideoTrim,
)
from pymonta.video.functions import bake_filters, get_duration


class ClipTransition:
    def __init__(self, method: TransitionMethod, duration: float = 0.5) -> None:
        self.method = method
        self.duration = duration

    def use(
        self, joining_video: str, meta: _TransitionMeta
    ) -> tuple[_VideoTransition, _AudioTransition]:
        vt = _VideoTransition(joining_video, meta)
        at = _AudioTransition(vt._send_id, meta)
        return (vt, at)


class ClipConcat:
    def use(self, joining_video: str) -> tuple[_VideoConcat, _AudioConcat]:
        vc = _VideoConcat(joining_video)
        ac = _AudioConcat(vc._send_id)
        return (vc, ac)


class ClipSpeed:
    def __new__(
        cls, desired_speed: float
    ) -> tuple[_ChangeAudioSpeed, _ChangeVideoSpeed]:
        return (
            _ChangeAudioSpeed(desired_speed),
            _ChangeVideoSpeed(desired_speed),
        )


class Trim:
    def __new__(
        cls, start_time: str | int, end_time: str | int
    ) -> tuple[_AudioTrim, _VideoTrim]:
        s, e = _time_converter(start_time), _time_converter(end_time)
        return (_AudioTrim(s, e), _VideoTrim(s, e))


class Cut:
    def __new__(
        cls, start_time: str | int, end_time: str | int
    ) -> tuple[_AudioCut, _VideoCut]:
        s, e = _time_converter(start_time), _time_converter(end_time)
        return (_AudioCut(s, e), _VideoCut(s, e))


class Video:
    def __init__(self, path: str) -> None:
        self.path = path
        self.duration = get_duration(path)


class _Clip:
    def __init__(self, video_path: str) -> None:
        self.video = Video(video_path)
        self.filters: list[Filter] = []
        self._is_baked = False

    def add_filters(
        self, filters: Sequence[Filter], /, dont_bake: bool = False
    ) -> None:
        self.filters = list(filters)
        if not dont_bake:
            self._bake()

    def _bake(self) -> None:
        if not self.filters:
            return
        baked_path = bake_filters(self.video.path, self.filters)
        self.video = Video(baked_path)
        self.filters = []
        self._is_baked = True


class _Scene:
    def __init__(self, root_clip: _Clip) -> None:
        self.root = root_clip
        self._clip_stack = [self.root]
        self._head: _Clip | None = None

    def add_clip(
        self, clip: _Clip, concat_method: ClipTransition | ClipConcat | None = None
    ) -> None:
        if not concat_method:
            concat_method = ClipConcat()
        self._clip_stack.append(clip)
        current_root = self.root if not self._head else self._head
        if isinstance(concat_method, ClipTransition):
            if needs_timebase_patch(clip.video.path, current_root.video.path):
                clip.add_filters(
                    [
                        _PatchVideoTimebase(int(fps(current_root.video.path))),
                        _PatchAudioTimebase(),
                    ]
                )
                current_root.add_filters(
                    [
                        _PatchVideoTimebase(int(fps(clip.video.path))),
                        _PatchAudioTimebase(),
                    ]
                )

            glue_filters = [
                *concat_method.use(
                    clip.video.path,
                    _TransitionMeta(
                        concat_method.method,
                        concat_method.duration,
                        current_root.video.duration,
                    ),
                )
            ]
        else:
            glue_filters = [*concat_method.use(clip.video.path)]

        self._head = _Clip(bake_filters(current_root.video.path, glue_filters))
        self._head._is_baked = True
        self._head.add_filters([])

    def show_timeline(self) -> str:
        res_str = []
        for clip in self._clip_stack:
            res_str.append(f"{clip.video.path} ({clip.video.duration} seconds) -> ")
        res_str.append("END")
        res_str.append(
            f"\nTotal duration: {sum(x.video.duration for x in self._clip_stack)} seconds"
        )
        return "".join(res_str)

    def render(self, output_path: str) -> str:
        current_root = self.root if not self._head else self._head
        out_p = Path(output_path)
        if out_p.exists():
            raise RuntimeError("Output file exists. Please handle it manually.")

        out_p.parent.mkdir(parents=True, exist_ok=True)

        # Bake any pending filters
        if current_root.filters:
            current_root._bake()

        # If it's a baked cache file, move it; if it's the original video, copy to preserve it
        if getattr(current_root, "_is_baked", False):
            shutil.move(current_root.video.path, output_path)
        else:
            shutil.copy2(current_root.video.path, output_path)

        return output_path
