import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from pymonta.cli import main as cli_main
from pymonta.proj_funcs import generate_project
from pymonta.speech import (
    _format_srt_time,
    find_keywords,
    generate_srt,
    transcribe_file,
)


class TestSpeechAndCLI(unittest.TestCase):
    def test_format_srt_time(self):
        self.assertEqual(_format_srt_time(0.0), "00:00:00,000")
        self.assertEqual(_format_srt_time(83.456), "00:01:23,456")
        self.assertEqual(_format_srt_time(3600.0), "01:00:00,000")
        self.assertEqual(_format_srt_time(59.9999), "00:01:00,000")

    def test_generate_srt(self):
        segments = [
            {"start": 0.0, "end": 2.5, "text": " Hello world! "},
            {"start": 3.0, "end": 5.0, "text": " Pymonta montage. "},
        ]
        srt = generate_srt(segments)
        self.assertIn("1\n00:00:00,000 --> 00:00:02,500\nHello world!", srt)
        self.assertIn("2\n00:00:03,000 --> 00:00:05,000\nPymonta montage.", srt)

    def test_find_keywords(self):
        segments = [
            {"start": 1.0, "end": 4.0, "text": "we are doing montage today"},
            {"start": 5.0, "end": 8.0, "text": "nothing here"},
        ]
        hits = find_keywords(segments, "montage")
        self.assertEqual(hits, [(1.0, 4.0)])

        no_hits = find_keywords(segments, "missing")
        self.assertIsNone(no_hits)

    def test_transcribe_file_without_whisper(self):
        with (
            patch("pymonta.speech._is_whisper_installed", return_value=False),
            self.assertRaises(ModuleNotFoundError),
        ):
            transcribe_file("fake.mp3", language="en")

    @patch("pymonta.proj_funcs._is_ffmpeg_present")
    def test_generate_project(self, mock_ff):
        with tempfile.TemporaryDirectory() as td:
            proj_dir = Path(td) / "my_project"
            generate_project(str(proj_dir))

            self.assertTrue((proj_dir / "texts").is_dir())
            self.assertTrue((proj_dir / "pimgs").is_dir())
            self.assertTrue((proj_dir / "baked").is_dir())
            self.assertTrue((proj_dir / "video_script.py").is_file())

    @patch("pymonta.proj_funcs._is_ffmpeg_present")
    def test_cli_commands(self, mock_ff):
        with (
            tempfile.TemporaryDirectory() as td,
            patch("sys.argv", ["pymonta", "-p", td, "init"]),
        ):
            cli_main()
            self.assertTrue((Path(td) / "video_script.py").exists())

        with (
            patch("sys.argv", ["pymonta", "help"]),
            patch("sys.stdout", new_callable=StringIO) as mock_out,
        ):
            cli_main()
            self.assertIn("video editing with Python", mock_out.getvalue())


if __name__ == "__main__":
    unittest.main()
