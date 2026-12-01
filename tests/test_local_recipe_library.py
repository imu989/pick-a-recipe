"""Local persistence and access boundaries, using an isolated SQLite database."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ui'))
from recipe_library import initialize, register_routes, save_from_history


class LibraryTests(unittest.TestCase):
    def setUp(self):
        from flask import Flask
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'test.db'
        self.scope = ('alice', False)

        @contextmanager
        def get_db():
            conn = sqlite3.connect(self.path)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
            finally:
                conn.close()
        self.get_db = get_db
        self.recipe = {'name': 'しょうゆ炒め', 'recipeIngredients': [
            {'food': '☆醤油', 'quantity': '', 'unit': '', 'notes': '', 'raw': '☆醤油'},
            {'food': '☆みりん', 'quantity': '1', 'unit': '大さじ', 'notes': '', 'raw': '☆みりん 大さじ1'}
        ], 'recipeInstructions': [{'text': '炒める'}]}
        with get_db() as conn:
            conn.executescript('''CREATE TABLE recipe_jobs (id TEXT,user_id TEXT);
                CREATE TABLE recipe_history (id INTEGER PRIMARY KEY,job_id TEXT,url TEXT,
                status TEXT,recipe_data TEXT,thumbnail_data TEXT,created_at TEXT,recipe_name TEXT);
                INSERT INTO recipe_jobs VALUES ('a','alice'),('b','bob');''')
            conn.execute('INSERT INTO recipe_history (id,job_id,url,status,recipe_data,thumbnail_data,created_at) VALUES (1,?,?,?,?,?,?)',
                         ('a', 'https://example.com/a', 'success', json.dumps(self.recipe), None, '2026-11-02 00:00:00'))
            initialize(conn)
            save_from_history(conn, 2, 'b', 'https://example.com/b', self.recipe, None)
            conn.commit()
        app = Flask(__name__)
        register_routes(app, lambda f: f, lambda: self.scope, get_db)
        self.client = app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def test_migration_idempotent_and_delete_not_resurrected(self):
        with self.get_db() as conn:
            initialize(conn)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM saved_recipes').fetchone()[0], 2)
        self.assertEqual(self.client.delete('/api/library/1').status_code, 200)
        with self.get_db() as conn:
            initialize(conn)
        self.assertEqual(self.client.get('/api/library').json['total'], 0)

    def test_ownership_and_search(self):
        self.assertEqual(self.client.get('/api/library?search=みりん').json['total'], 1)
        for method in ('get', 'patch', 'delete'):
            self.assertEqual(getattr(self.client, method)('/api/library/2').status_code, 404)
        self.scope = ('root', True)
        self.assertEqual(self.client.get('/api/library').json['total'], 2)

    def test_edit_preserves_unknown_amount_and_group_and_survives_history_cleanup(self):
        response = self.client.patch('/api/library/1', json={'name': '編集したレシピ'})
        self.assertEqual(response.status_code, 200)
        ingredients = response.json['recipe_data']['recipeIngredients']
        self.assertEqual(ingredients[0]['quantity'], '')
        self.assertEqual([i['group'] for i in ingredients], ['☆', '☆'])
        with self.get_db() as conn:
            conn.execute('DELETE FROM recipe_history')
            conn.execute('DELETE FROM recipe_jobs')
            conn.commit()
        self.assertEqual(self.client.get('/api/library/1').json['name'], '編集したレシピ')
        self.assertEqual(self.client.patch('/api/library/1', json={'name': ''}).status_code, 400)

    def test_review_policy_and_timing_isolation(self):
        from pipeline import needs_review
        self.assertTrue(needs_review(self.recipe))
        self.recipe['recipeIngredients'][0]['quantity'] = '1'
        self.assertFalse(needs_review(self.recipe))
        from processing_metrics import current_metrics, measure
        metrics = {}
        token = current_metrics.set(metrics)
        try:
            with measure('video_upload'):
                pass
        finally:
            current_metrics.reset(token)
        self.assertIn('video_upload', metrics)
        self.assertIsNone(current_metrics.get())

    def test_comment_regeneration_returns_unsaved_draft(self):
        from unittest.mock import patch
        endpoint = '/api/recipes/regenerate-from-comment'
        self.assertEqual(self.client.post(endpoint, json={'recipe': self.recipe, 'comment': ' '}).status_code, 400)
        corrected = {**self.recipe, 'name': 'コメントで訂正'}
        with patch('recipe_library.logging'), patch('chef.Chef.regenerate_from_comment', return_value=corrected), \
                patch('chef.AiSession'), patch('config.config.reload'):
            response = self.client.post(endpoint, json={'recipe': self.recipe, 'comment': '醤油 大さじ1'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['recipe'], corrected)
        self.assertEqual(self.client.get('/api/library/1').json['name'], self.recipe['name'])

    def test_history_draft_can_only_be_saved_by_owner_or_admin(self):
        self.scope = ('bob', False)
        self.assertEqual(self.client.patch('/api/history/1', json={'name': '訂正'}).status_code, 404)
        self.scope = ('alice', False)
        response = self.client.patch('/api/history/1', json={'name': '訂正'})
        self.assertEqual(response.status_code, 200)
        with self.get_db() as conn:
            self.assertEqual(conn.execute('SELECT recipe_name FROM recipe_history WHERE id=1').fetchone()[0], '訂正')

    def test_video_pipeline_auto_saves_or_parks_and_passes_comments(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from pipeline import run_extraction_pipeline, PreviewWaiter
        reporter = Mock()
        reporter.is_cancelled.return_value = False
        config = SimpleNamespace(reload=lambda: None, TARGET_LANGUAGE='ja',
                                 TRANSCRIPTION_MODE='off', STANDALONE_ENABLED=True)
        preview = PreviewWaiter('a', 'Pick-a-Recipe', Mock(), Mock(return_value='pending'), lambda: False)
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'video').mkdir()
            with patch('pipeline.config', config), patch('pipeline.assert_public_http_url'), \
                 patch('pipeline.VideoDownloader') as downloader, patch('pipeline.Transcriber') as transcriber, \
                 patch('pipeline.extract_dish_image_candidates', return_value={}), \
                 patch('chef.Chef') as chef, patch('pipeline.upload_recipe_to_targets') as upload:
                downloader.return_value._get_info.return_value = {
                    'description': '投稿文', 'uploader': '投稿者', 'uploader_id': '123',
                    'comments': [{'text': '補足コメント', 'author_id': '456'},
                                 {'text': '醤油 大さじ1。混ぜて炒める。', 'author_id': '123'}]}
                downloader.return_value._download_video.return_value = ('video', 'unused.mp4')
                transcriber.return_value.extract_visual_text.return_value = '☆醤油 大さじ1'
                self.recipe['recipeIngredients'][0]['quantity'] = '1'
                chef.return_value.create_recipe.return_value = self.recipe
                result = run_extraction_pipeline('https://www.instagram.com/reel/example', reporter,
                                                 work_dir=directory, preview=preview)
                self.assertIsNone(result.error)
                self.assertFalse(result.awaiting_approval)
                self.assertEqual(result.output_target, 'Pick-a-Recipe')
                self.assertEqual(chef.call_args.kwargs['description'], '投稿文')
                self.assertEqual(chef.call_args.kwargs['source_author'], '投稿者')
                self.assertEqual(chef.call_args.kwargs['comments'], [
                    {'text': '醤油 大さじ1。混ぜて炒める。', 'by_uploader': True, 'pinned': False},
                    {'text': '補足コメント', 'by_uploader': False, 'pinned': False},
                ])
                upload.assert_not_called()
                self.recipe['recipeIngredients'][0]['quantity'] = ''
                result = run_extraction_pipeline('https://www.instagram.com/reel/example', reporter,
                                                 work_dir=directory, preview=preview)
                self.assertTrue(result.awaiting_approval)
                preview.open_approval_fn.assert_called_once()
