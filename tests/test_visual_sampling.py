import unittest
from unittest.mock import Mock, patch

from transcriber import Transcriber, visual_timestamps


class VisualSamplingTests(unittest.TestCase):
    def test_short_caption_between_old_sample_times_is_covered(self):
        times = visual_timestamps(60)
        self.assertTrue(any(3 <= timestamp <= 3.6 for timestamp in times))
        self.assertLessEqual(max(b - a for a, b in zip(times, times[1:])), 0.5)
        self.assertLess(times[0], 0.1)
        self.assertGreater(times[-1], 59.9)

    def test_long_clip_covers_end_with_bounded_images(self):
        times = visual_timestamps(3600)
        self.assertEqual(len(times), 240)
        self.assertGreater(times[-1], 3599.9)

    def test_short_and_invalid_durations(self):
        self.assertTrue(all(0 < t < 0.02 for t in visual_timestamps(0.02)))
        for duration in (0, -1, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                visual_timestamps(duration)

    def test_all_batches_contribute_and_different_quantities_survive(self):
        session = Mock(supports_video_upload=False)
        session.complete_json_with_images.side_effect = ['塩 小さじ1\n水 100cc', '塩 小さじ1\n水 200cc', '醤油 大さじ1']
        frames = [str(i) for i in range(17)]
        transcriber = Transcriber('unused.mp4')
        with patch('transcriber.AiSession', return_value=session), patch.object(transcriber, '_extract_frames', return_value=frames):
            text = transcriber.extract_visual_text()
        self.assertEqual(text, '塩 小さじ1\n水 100cc\n水 200cc\n醤油 大さじ1')
        self.assertEqual([call.args[1] for call in session.complete_json_with_images.call_args_list], [frames[:8], frames[8:16], frames[16:]])

    def test_video_provider_keeps_direct_upload(self):
        session = Mock(supports_video_upload=True)
        session.complete_json_with_video.return_value = '塩 小さじ1'
        with patch('transcriber.AiSession', return_value=session):
            self.assertEqual(Transcriber('unused.mp4').extract_visual_text(), '塩 小さじ1')
        session.complete_json_with_images.assert_not_called()
