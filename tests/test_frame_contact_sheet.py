import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from frame_selector import selection_images, select_best_frame


class ContactSheetTests(unittest.TestCase):
    def test_missing_ffmpeg_preserves_original_candidates(self):
        frames = ['one.jpg', 'two.jpg']
        with patch('frame_selector.subprocess.run', side_effect=FileNotFoundError):
            with selection_images(frames) as (images, note):
                self.assertEqual(images, frames)
                self.assertEqual(note, '')

    def test_single_frame_does_not_need_a_sheet(self):
        with patch('frame_selector.subprocess.run') as run:
            with selection_images(['one.jpg']) as (images, note):
                self.assertEqual(images, ['one.jpg'])
            run.assert_not_called()

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'requires ffmpeg')
    def test_all_twelve_candidates_become_one_image_and_original_index_is_retained(self):
        with tempfile.TemporaryDirectory() as directory:
            frames = []
            for i in range(12):
                path = Path(directory) / f'frame-{i}.ppm'
                path.write_bytes(b'P6\n32 24\n255\n' + bytes([i * 20, 100, 200]) * (32 * 24))
                frames.append(str(path))
            output_path = None
            with selection_images(frames) as (images, note):
                self.assertEqual(len(images), 1)
                self.assertIn('0 through 11', note)
                output_path = images[0]
                dimensions = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                    '-show_entries', 'stream=width,height', '-of', 'json', output_path],
                    capture_output=True, text=True, check=True)
                self.assertEqual(json.loads(dimensions.stdout)['streams'][0], {'width': 768, 'height': 768})
            self.assertFalse(Path(output_path).exists())
            with patch('frame_selector.AiSession') as session:
                def choose(prompt, images, **kwargs):
                    self.assertEqual(len(images), 1)
                    self.assertTrue(Path(images[0]).exists())
                    return '{"index":11}'
                session.return_value.complete_json_with_images.side_effect = choose
                self.assertEqual(select_best_frame(frames), 11)
            self.assertTrue(all(Path(frame).exists() for frame in frames))
