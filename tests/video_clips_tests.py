import unittest
from unittest.mock import patch

from pymonta import (
    ClipConcat,
    ClipSpeed,
    ClipTransition,
    Cut,
    Locations,
    MontageClip,
    Trim,
    VideoOverlay,
    _Scene,
)
from pymonta.video.filters import TransitionMethod


class TestVideoClips(unittest.TestCase):
    @patch("pymonta.video.abstractions.get_duration", return_value=30)
    def test_clip_creation(self, mock_dur):
        vf = [
            *Trim("1", "5"),
            VideoOverlay("dummy.png", "1", Locations.CENTER),
        ]
        clip = MontageClip("fake_input.mp4")
        clip.add_filters(vf, dont_bake=True)

        self.assertEqual(clip.video.duration, 30)
        self.assertEqual(clip.video.path, "fake_input.mp4")
        self.assertEqual(clip.filters, vf)

    @patch("pymonta.video.abstractions.get_duration", return_value=30)
    def test_scene_creation_and_timeline(self, mock_dur):
        clip1 = MontageClip("fake1.mp4")
        clip2 = MontageClip("fake2.mp4")
        scene = _Scene(clip1)
        self.assertEqual(scene.root, clip1)

        with patch(
            "pymonta.video.abstractions.bake_filters", return_value="fake_baked.mp4"
        ):
            scene.add_clip(clip2, ClipConcat())

        self.assertEqual(len(scene._clip_stack), 2)
        timeline = scene.show_timeline()
        self.assertIn("fake1.mp4 (30 seconds)", timeline)
        self.assertIn("Total duration: 60 seconds", timeline)

    def test_factories(self):
        a_trim, v_trim = Trim("10s", "20s")
        self.assertEqual(a_trim.start_time, 10)
        self.assertEqual(v_trim.end_time, 20)

        a_cut, v_cut = Cut("5s", "10s")
        self.assertEqual(a_cut.start_time, 5)
        self.assertEqual(v_cut.end_time, 10)

        a_spd, v_spd = ClipSpeed(2.0)
        self.assertEqual(a_spd.speed, 2.0)
        self.assertEqual(v_spd.speed, 0.5)

        ct = ClipTransition(TransitionMethod.FADE, duration=1.0)
        self.assertEqual(ct.duration, 1.0)


if __name__ == "__main__":
    unittest.main()
