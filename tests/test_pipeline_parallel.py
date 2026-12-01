"""Verify overlap with synchronization, rather than fragile elapsed-time limits."""
import os
from pathlib import Path
import sys
import tempfile
from threading import Barrier, Event, get_ident
import unittest
from unittest.mock import Mock, patch
from contextlib import ExitStack
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('DATA_DIR', tempfile.mkdtemp())


class ParallelPipelineTests(unittest.TestCase):
    def test_analysis_overlaps_and_recipe_does_not_wait_for_photo(self):
        from pipeline import run_extraction_pipeline
        from processing_metrics import current_metrics
        barrier = Barrier(3)
        recipe_started = Event()
        main_thread = get_ident()
        recipe = {'name': '炒め物', 'recipeIngredients': [{'food': '醤油', 'quantity': '1'}],
                  'recipeInstructions': [{'text': '炒める'}]}
        reporter = Mock()
        reporter.is_cancelled.return_value = False
        reporter.update.side_effect = lambda *a, **k: self.assertEqual(get_ident(), main_thread)

        def audio(*args):
            barrier.wait(timeout=5)
            return '音声の材料'

        def visual(*args):
            barrier.wait(timeout=5)
            return '動画の分量'

        def image(*args):
            barrier.wait(timeout=5)
            if not recipe_started.wait(5):
                raise AssertionError('Photo selection blocked recipe generation')
            return {'best_image': 'selected.jpg', 'best_index': 1, 'candidates': ['a.jpg', 'selected.jpg']}

        def generate():
            recipe_started.set()
            return recipe

        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            config = SimpleNamespace(reload=lambda: None, TARGET_LANGUAGE='ja',
                                     TRANSCRIPTION_MODE='local', STANDALONE_ENABLED=True)
            stack.enter_context(patch('pipeline.config', config))
            stack.enter_context(patch('pipeline.assert_public_http_url'))
            downloader = stack.enter_context(patch('pipeline.VideoDownloader')).return_value
            downloader._get_info.return_value = {'description': '投稿文'}
            downloader._download_video.return_value = ('video', 'unused.mp4')
            stack.enter_context(patch('pipeline._cached_audio', audio))
            stack.enter_context(patch('pipeline._cached_visual', visual))
            stack.enter_context(patch('pipeline._cached_dish_images', image))
            chef = stack.enter_context(patch('chef.Chef'))
            chef.return_value.create_recipe.side_effect = generate
            metrics = {}
            token = current_metrics.set(metrics)
            try:
                result = run_extraction_pipeline('https://example.com/video', reporter, work_dir=directory)
            finally:
                current_metrics.reset(token)
            self.assertIsNone(result.error)
            self.assertEqual(result.image_path, 'selected.jpg')
            self.assertEqual(chef.call_args.kwargs['transcription'], '音声の材料')
            self.assertEqual(chef.call_args.kwargs['visual_text'], '動画の分量')
            self.assertTrue({'audio_analysis', 'visual_analysis', 'dish_image_selection'} <= metrics.keys())

    def test_off_ignores_audio_cache_and_cached_visual_skips_provider(self):
        from pipeline import _cached_audio, _cached_visual
        with tempfile.TemporaryDirectory() as directory, patch('pipeline.Transcriber') as transcriber:
            Path(directory, 'transcription_ja.txt').write_text('古い音声', encoding='utf-8')
            Path(directory, 'visual_v2_ja.txt').write_text('保存済みの文字', encoding='utf-8')
            self.assertEqual(_cached_audio('video.mp4', directory, 'ja', 'off'), '')
            self.assertEqual(Path(directory, 'transcription_ja.txt').read_text(encoding='utf-8'), '古い音声')
            self.assertEqual(_cached_visual('video.mp4', directory, 'ja'), '保存済みの文字')
            transcriber.assert_not_called()

    def test_old_sparse_visual_cache_is_reanalyzed(self):
        from pipeline import _cached_visual
        with tempfile.TemporaryDirectory() as directory, patch('pipeline.Transcriber') as transcriber:
            Path(directory, 'visual_ja.txt').write_text('古い8枚の結果', encoding='utf-8')
            transcriber.return_value.extract_visual_text.return_value = '塩 小さじ1'
            self.assertEqual(_cached_visual('video.mp4', directory, 'ja'), '塩 小さじ1')
            self.assertEqual(_cached_visual('video.mp4', directory, 'ja'), '塩 小さじ1')
            transcriber.return_value.extract_visual_text.assert_called_once()

    def test_worker_error_preserves_context_and_is_reported_on_main_thread(self):
        from pipeline import _analysis_task, _analysis_result
        from processing_metrics import current_metrics
        def fail():
            raise RuntimeError('analysis failed')
        outer = {}
        token = current_metrics.set(outer)
        try:
            result = _analysis_task('audio_analysis', fail)
            self.assertIs(current_metrics.get(), outer)
            future = Mock()
            future.result.return_value = result
            with self.assertRaisesRegex(RuntimeError, 'analysis failed'):
                _analysis_result(future)
            self.assertIn('audio_analysis', outer)
        finally:
            current_metrics.reset(token)
