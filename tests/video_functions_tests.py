import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from pymonta import (
    ChangeVolume,
    Locations,
    NewAudio,
    RemoveAudio,
    VideoAdjustments,
    VideoOverlay,
    digest_pillow,
    render_text,
)
from pymonta.video.filters import Pipe, _VideoCut
from pymonta.video.functions import build_pipelines, compose


class TestVideoFunctions(unittest.TestCase):
    def test_pipe_chaining(self):
        p1 = Pipe("0:v", VideoAdjustments(brightness=0.5))
        p2 = Pipe("vout")
        p2.join(p1)
        compiled = p1.compile_filter()
        self.assertIn("eq=brightness=0.5", compiled)
        self.assertEqual(p1.output, "vout")

    def test_build_pipelines_ordering(self):
        video_filters = (
            VideoAdjustments(brightness=1.0),
            _VideoCut(1, 5),
            _VideoCut(6, 10),
        )
        audio_filters = (RemoveAudio(), ChangeVolume(0.5))
        vout_p, aout_p = build_pipelines((*video_filters, *audio_filters))

        v_compiled = vout_p.compile_filter()
        self.assertIn("eq=brightness=1.0", v_compiled)
        self.assertIn("select='not(between(t,6,10))'", v_compiled)

        a_compiled = aout_p.compile_filter()
        self.assertIn("volume=0", a_compiled)
        self.assertIn("volume=0.5", a_compiled)

    def test_filter_opacity_validation(self):
        with self.assertRaises(RuntimeError):
            VideoOverlay("img.png", "1s", Locations.CENTER, opacity=1.5)
        with self.assertRaises(RuntimeError):
            VideoOverlay("img.png", "1s", Locations.CENTER, opacity=-0.1)

        vo = VideoOverlay("img.png", "1s", Locations.CENTER, opacity=0.8)
        vo.set_id(1)
        compiled = vo.apply().safe_substitute(input="0:v", output="vout")
        self.assertIn("colorchannelmixer=aa=0.8", compiled)

    @patch("pymonta.video.functions._is_ffmpeg_present")
    def test_compose_pipeline(self, mock_is_ff):
        filters = [
            VideoAdjustments(brightness=0.2),
            NewAudio("bg.mp3", 0.5),
        ]
        with tempfile.TemporaryDirectory() as td:
            out_file = str(Path(td) / "composed.mp4")
            ffmpeg_cmd = compose("in.mp4", out_file, filters)
            self.assertIsNotNone(ffmpeg_cmd)

    def test_render_text(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch("pathlib.Path.cwd", return_value=Path(td)),
        ):
            img_path = render_text("Test montage\nSecond line", font_size=24)
            self.assertTrue(Path(img_path).exists())

            # Caching hit check
            img_path_2 = render_text("Test montage\nSecond line", font_size=24)
            self.assertEqual(img_path, img_path_2)

    def test_digest_pillow(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch("pathlib.Path.cwd", return_value=Path(td)),
        ):
            img = Image.new("RGBA", (100, 100), (255, 0, 0, 255))
            saved_path = digest_pillow(img)
            self.assertTrue(Path(saved_path).exists())

            # Caching hit
            saved_path_2 = digest_pillow(img)
            self.assertEqual(saved_path, saved_path_2)


if __name__ == "__main__":
    unittest.main()
