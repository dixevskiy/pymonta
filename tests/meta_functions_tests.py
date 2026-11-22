import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pymonta.jsons import deserialize, serialize
from pymonta.tools import (
    _extract_fps,
    _is_ffmpeg_present,
    _time_converter,
    _time_difference,
    fps,
    needs_timebase_patch,
    parse_silence_metadata,
)


class TestTimeConverter(unittest.TestCase):
    def test_time_converter_valid_formats(self):
        self.assertEqual(_time_converter(80), 80)
        self.assertEqual(_time_converter("80"), 80)
        self.assertEqual(_time_converter("80s"), 80)
        self.assertEqual(_time_converter("1m20s"), 80)
        self.assertEqual(_time_converter("2m"), 120)
        self.assertEqual(_time_converter("1h"), 3600)
        self.assertEqual(_time_converter("1h2m3s"), 3723)
        self.assertEqual(_time_converter("1h30s"), 3630)

    def test_time_converter_invalid_formats(self):
        with self.assertRaises(ValueError):
            _time_converter("")
        with self.assertRaises(ValueError):
            _time_converter("invalid_time")
        with self.assertRaises(ValueError):
            _time_converter(-10)

    def test_time_difference(self):
        self.assertEqual(_time_difference("10s", "30s"), 20)
        self.assertEqual(_time_difference(0, "1m"), 60)
        with self.assertRaises(RuntimeError):
            _time_difference("30s", "10s")


class TestToolsFFmpegProbing(unittest.TestCase):
    @patch("subprocess.run")
    def test_is_ffmpeg_present_success(self, mock_run):
        mock_run.return_value.returncode = 0
        try:
            _is_ffmpeg_present()
        except RuntimeError:
            self.fail("_is_ffmpeg_present raised RuntimeError unexpectedly!")

    @patch("subprocess.run", side_effect=FileNotFoundError)
    def test_is_ffmpeg_present_failure(self, mock_run):
        with self.assertRaises(RuntimeError):
            _is_ffmpeg_present()

    def test_extract_fps(self):
        self.assertEqual(_extract_fps({"avg_frame_rate": "30/1"}), 30.0)
        self.assertEqual(_extract_fps({"avg_frame_rate": "60000/1001"}), 60000 / 1001)
        self.assertIsNone(_extract_fps({"avg_frame_rate": "0/0"}))
        self.assertIsNone(_extract_fps({}))

    @patch("pymonta.tools._probe_video_stream")
    def test_fps_calculation(self, mock_probe):
        mock_probe.return_value = {"avg_frame_rate": "24/1"}
        self.assertEqual(fps("dummy.mp4"), 24.0)

        mock_probe.return_value = {}
        with self.assertRaises(RuntimeError):
            fps("dummy.mp4")

    @patch("pymonta.tools._probe_video_stream")
    def test_needs_timebase_patch(self, mock_probe):
        mock_probe.side_effect = [
            {"time_base": "1/1000", "avg_frame_rate": "30/1"},
            {"time_base": "1/1000", "avg_frame_rate": "30/1"},
        ]
        self.assertFalse(needs_timebase_patch("a.mp4", "b.mp4"))

        mock_probe.side_effect = [
            {"time_base": "1/1000", "avg_frame_rate": "30/1"},
            {"time_base": "1/500", "avg_frame_rate": "30/1"},
        ]
        self.assertTrue(needs_timebase_patch("a.mp4", "b.mp4"))

    def test_parse_silence_metadata(self):
        with tempfile.NamedTemporaryFile("w+", delete=False) as tf:
            tf.write("silence_start=1.23\n")
            tf.write("silence_end=4.56\n")
            tf.write("silence_start=10.0\n")
            tf.write("silence_end=15.5\n")
            tf_path = tf.name

        try:
            silences = parse_silence_metadata(tf_path)
            self.assertEqual(len(silences), 2)
            self.assertEqual(silences[0], (1.23, 4.56))
            self.assertEqual(silences[1], (10.0, 15.5))
        finally:
            Path(tf_path).unlink(missing_ok=True)


class TestJsonSerialization(unittest.TestCase):
    def test_serialize_and_deserialize(self):
        with tempfile.TemporaryDirectory() as td:
            target_path = Path(td) / "nested" / "data.json"
            sample_data = {"name": "pymonta", "version": 2, "filters": ["trim", "cut"]}

            serialize(sample_data, str(target_path))
            self.assertTrue(target_path.exists())

            loaded = deserialize(str(target_path))
            self.assertEqual(loaded, sample_data)


if __name__ == "__main__":
    unittest.main()
