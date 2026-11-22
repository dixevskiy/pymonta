from pymonta.tools import _time_converter
from pymonta.video.abstractions import _Clip
from pymonta.video.filters import (
    Locations,
    VideoOverlay,
    _AudioCut,
    _AudioTrim,
    _VideoCut,
    _VideoTrim,
)
from pymonta.video.functions import render_text


class TimelineError(ValueError):
    """Базовое исключение для ошибок таймлайна монтажа."""


class OutOfBoundsError(TimelineError):
    """Ошибка: выход таймкода за пределы длительности клипа."""


class InvalidRangeError(TimelineError):
    """Ошибка: некорректный интервал (например, конец раньше начала)."""


class SceneError(Exception):
    """Базовое исключение для ошибок сценария монтажа."""


class TransitionError(SceneError):
    """Ошибка в параметрах или расположении перехода между клипами."""


class EmptySceneError(SceneError):
    """Ошибка: попытка рендера пустой сцены."""


class TimelineOverflowError(SceneError):
    """Ошибка выхода за пределы общей длины сцены."""


class MontageClip(_Clip):
    """Клип с поддержкой семантического DSL и проверкой таймлайна."""

    def __init__(self, video_path: str) -> None:
        super().__init__(video_path)
        # Виртуальная длительность клипа с учётом уже примененных обрезок
        self.virtual_duration: float = float(self.video.duration)

    def trim(self, start: str | int, end: str | int) -> "MontageClip":
        """
        Оставляет только диапазон [start, end].
        Валидирует границы относительно текущей длительности клипа.
        """
        s = _time_converter(start)
        e = _time_converter(end)

        if s >= e:
            raise InvalidRangeError(
                f"Начало обрезки ({s}s) не может быть больше или равно концу ({e}s)."
            )

        if s >= self.virtual_duration:
            raise OutOfBoundsError(
                f"Невозможно обрезать видео с {s}s: "
                f"текущая длительность клипа составляет всего {self.virtual_duration}s."
            )

        if e > self.virtual_duration:
            raise OutOfBoundsError(
                f"Конечная точка {e}s выходит за пределы длительности клипа "
                f"({self.virtual_duration}s). Видео слишком короткое!"
            )

        # Добавляем фильтры
        self.filters.extend([_AudioTrim(s, e), _VideoTrim(s, e)])
        # Пересчитываем новую виртуальную длительность клипа
        self.virtual_duration = float(e - s)
        return self

    def cut_out(self, start: str | int, end: str | int) -> "MontageClip":
        """
        Вырезает (удаляет) фрагмент [start, end].
        """
        s = _time_converter(start)
        e = _time_converter(end)

        if s >= e:
            raise InvalidRangeError(f"Точка начала вырезки ({s}s) >= конца ({e}s).")

        if e > self.virtual_duration:
            raise OutOfBoundsError(
                f"Попытка вырезать интервал [{s}s - {e}s], "
                f"но длина клипа всего {self.virtual_duration}s."
            )

        self.filters.extend([_AudioCut(s, e), _VideoCut(s, e)])
        self.virtual_duration -= e - s
        return self

    def overlay_text(
        self,
        text: str,
        start_time: str | int,
        duration: float = 3.0,
        location: Locations = Locations.CENTER,
    ) -> "MontageClip":
        """
        Накладывает текст с проверкой, что он не выходит за пределы клипа.
        """
        s = _time_converter(start_time)
        e = s + duration

        if s >= self.virtual_duration:
            raise OutOfBoundsError(
                f"Невозможно показать текст '{text}' на {s}s: "
                f"длительность клипа всего {self.virtual_duration}s."
            )

        e = min(e, self.virtual_duration)

        img_path = render_text(text)
        self.filters.append(VideoOverlay(img_path, s, location, end_time=int(e)))
        return self


"""
pymonta DSL for Scenes with Timeline Validation.
"""

import shutil
from pathlib import Path

from pymonta.video.abstractions import ClipTransition, _Clip, _Scene
from pymonta.video.filters import (
    Filter,
    InsertAudio,
    Locations,
    NewAudio,
    TransitionMethod,
)
from pymonta.video.functions import bake_filters


class MontageScene:
    """Декларативный билдер сцены с контролем целостности таймлайна."""

    def __init__(self, name: str = "main_scene") -> None:
        self.name = name
        self._clips: list[MontageClip] = []
        self._transitions: list[ClipTransition | None] = []  # Переход к i-му клипу
        self._scene_filters: list[Filter] = []  # Сквозные фильтры сцены (BGM, логотипы)
        self._virtual_duration: float = 0.0

    @property
    def duration(self) -> float:
        """Текущая суммарная длительность сцены с учётом перекрытий переходов."""
        return self._virtual_duration

    def add_clip(self, clip: MontageClip) -> "MontageScene":
        """Добавляет клип обычной прямой склейкой (Hard Cut)."""
        clip_dur = float(getattr(clip, "virtual_duration", clip.video.duration))

        if clip_dur <= 0:
            raise SceneError(
                f"Клип '{clip.video.path}' имеет нулевую или отрицательную длительность."
            )

        self._clips.append(clip)
        self._transitions.append(None)
        self._virtual_duration += clip_dur
        return self

    def transition_to(
        self,
        clip: MontageClip,
        method: TransitionMethod = TransitionMethod.FADE,
        duration: float = 1.0,
    ) -> "MontageScene":
        """
        Добавляет клип с переходом от предыдущего (xfade / acrossfade).
        Автоматически проверяет, чтобы переход помещался в оба клипа.
        """
        if not self._clips:
            raise TransitionError("Нельзя применить переход к первому клипу сцены.")

        prev_clip = self._clips[-1]
        prev_dur = float(
            getattr(prev_clip, "virtual_duration", prev_clip.video.duration)
        )
        next_dur = float(getattr(clip, "virtual_duration", clip.video.duration))

        # Валидация 1: переход не может быть длиннее предшествующего клипа
        if duration >= prev_dur:
            raise TransitionError(
                f"Длительность перехода ({duration}s) не может превышать "
                f"длительность предыдущего клипа ({prev_dur}s)."
            )

        # Валидация 2: переход не может быть длиннее присоединяемого клипа
        if duration >= next_dur:
            raise TransitionError(
                f"Длительность перехода ({duration}s) не может превышать "
                f"длительность присоединяемого клипа ({next_dur}s)."
            )

        # Валидация 3: минимальный порог
        if duration <= 0:
            raise TransitionError(
                "Длительность перехода должна быть положительным числом."
            )

        transition = ClipTransition(method=method, duration=duration)
        self._clips.append(clip)
        self._transitions.append(transition)

        # При переходе xfade клипы перекрываются, вычитаем время нахлёста
        self._virtual_duration += next_dur - duration
        return self

    def with_bgm(self, audio_path: str, volume: float = 0.3) -> "MontageScene":
        """Добавляет фоновую музыку на всю длину сцены."""
        if not Path(audio_path).exists():
            raise FileNotFoundError(f"Файл фоновой музыки не найден: {audio_path}")
        self._scene_filters.append(NewAudio(audio_path, volume=volume))
        return self

    def add_sound_effect(
        self,
        audio_path: str,
        start_time: str | int,
        end_time: str | int | None = None,
        volume: float = 1.0,
    ) -> "MontageScene":
        """Вставляет аудио-эффект в заданный момент таймлайна сцены."""
        s = _time_converter(start_time)
        if s >= self._virtual_duration:
            raise TimelineOverflowError(
                f"Невозможно вставить звук на {s}s: "
                f"общая длительность сцены всего {self._virtual_duration}s."
            )

        # Если конец не указан, пусть звучит до конца сцены или сколько длится аудио
        e = _time_converter(end_time) if end_time else int(self._virtual_duration)
        if e > self._virtual_duration:
            raise TimelineOverflowError(
                f"Конец звукового фрагмента ({e}s) превышает длительность сцены ({self._virtual_duration}s)."
            )

        self._scene_filters.append(InsertAudio(audio_path, volume, str(s), str(e)))
        return self

    def add_watermark(
        self,
        image_path: str,
        location: Locations = Locations.UPPER_RIGHT,
        opacity: float = 0.8,
        size: int = 150,
    ) -> "MontageScene":
        """Накладывает водяной знак на всю длительность сцены."""
        if not Path(image_path).exists():
            raise FileNotFoundError(
                f"Изображение водяного знака не найдено: {image_path}"
            )

        self._scene_filters.append(
            VideoOverlay(
                image_path,
                0,
                location,
                size=size,
                opacity=opacity,
                end_time=int(self._virtual_duration),
            )
        )
        return self

    def __add__(self, other: "MontageClip | MontageScene") -> "MontageScene":
        """Синтаксический сахар: оператор `+` для склейки клипов (scene + clip)."""
        if isinstance(other, MontageClip):
            return self.add_clip(other)
        elif isinstance(other, MontageScene):
            for clip, trans in zip(other._clips, other._transitions):
                if trans is None:
                    self.add_clip(clip)
                else:
                    self.transition_to(
                        clip, method=trans.method, duration=trans.duration
                    )
            return self

    def render(self, output_path: str) -> str:
        """Сборка всей сцены через движок pymonta с предварительной проверкой."""
        if not self._clips:
            raise EmptySceneError(
                "Невозможно отрендерить пустую сцену! Добавьте хотя бы один клип."
            )

        print(f"[DSL] Запуск компиляции сцены '{self.name}':")
        print(f"- Клипов: {len(self._clips)}")
        print(f"- Итоговая длина сцены: {self._virtual_duration:.2f} сек.")

        # 1. Сборка видеоряда последовательно через Scene из pymonta
        compiled_scene = _Scene(self._clips[0])
        for i in range(1, len(self._clips)):
            clip = self._clips[i]
            trans = self._transitions[i]
            compiled_scene.add_clip(clip, concat_method=trans)

        # 2. Если есть сквозные фильтры сцены (фоновая музыка, логотипы)
        if self._scene_filters:
            current_head = (
                compiled_scene.root
                if not compiled_scene._head
                else compiled_scene._head
            )
            baked_with_scene_filters = bake_filters(
                current_head.video.path, self._scene_filters
            )
            shutil.copy2(baked_with_scene_filters, output_path)
            return output_path

        # 3. Финальный рендер
        return compiled_scene.render(output_path)
