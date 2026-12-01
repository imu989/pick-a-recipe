"""
Shared extraction pipeline used by the web UI and CLI.

Supports two source types:
  - video  : download via yt-dlp → Whisper transcription → Chef
  - webpage: HTTP fetch → Schema.org / HTML extraction → Chef
"""

from __future__ import annotations

import base64
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Optional, Protocol

from config import config
from image_extractor import extract_dish_image_candidates
from transcriber import Transcriber
from uploaders import (
    format_targets,
    get_enabled_targets,
    upload_recipe_to_targets,
)
from url_safety import UnsafeURLError, assert_public_http_url
from video_downloader import VideoDownloader
from web_recipe_fetcher import is_video_url, fetch_web_recipe, download_image
from processing_metrics import current_metrics, measure


def _analysis_task(stage, operation):
    """Keep worker metrics separate; reporters and SQLite stay on the job thread."""
    metrics = {}
    token = current_metrics.set(metrics)
    try:
        with measure(stage):
            try:
                result, error = operation(), None
            except Exception as exc:
                result, error = None, exc
        return result, error, metrics
    finally:
        current_metrics.reset(token)


def _analysis_result(future):
    result, error, metrics = future.result()
    collector = current_metrics.get()
    if collector is not None:
        for name, seconds in metrics.items():
            collector[name] = round(collector.get(name, 0) + seconds, 3)
    if error is not None:
        raise error
    return result


def _cached_audio(video_path, dish_dir, language, mode):
    # Off ignores even an existing transcription, without poisoning its cache.
    if mode == 'off':
        return ''
    path = os.path.join(dish_dir, f'transcription_{language}.txt')
    if os.path.exists(path):
        with open(path, encoding='utf-8') as cached:
            return cached.read()
    text = Transcriber(video_path).transcribe()
    with open(path, 'w', encoding='utf-8') as cached:
        cached.write(text)
    return text


def _video_comments(item):
    """Keep uploader and pinned comments ahead of other comments when trimming."""
    creator_ids = {str(item[key]).strip()
                   for key in ('uploader_id', 'channel_id') if item.get(key)}
    creator_handles = {value.casefold().lstrip('@') for value in creator_ids
                       if value.startswith('@')}
    if item.get('extractor_key') == 'Instagram' and item.get('channel'):
        creator_handles.add(str(item['channel']).strip().lstrip('@').casefold())
    comments = []
    for entry in item.get('comments') or []:
        if not isinstance(entry, dict) or not isinstance(entry.get('text'), str):
            continue
        body = entry['text'].strip()
        if not body:
            continue
        author_id = str(entry.get('author_id') or '').strip()
        author_handle = str(entry.get('author') or '').strip().lstrip('@').casefold()
        by_uploader = entry.get('author_is_uploader')
        if not isinstance(by_uploader, bool):
            by_uploader = author_id in creator_ids or author_handle in creator_handles
        comments.append({
            'text': body,
            'by_uploader': by_uploader,
            'pinned': entry.get('is_pinned') is True,
        })
    comments.sort(key=lambda comment: (comment['by_uploader'], comment['pinned']), reverse=True)
    selected = []
    remaining = 20000
    for comment in comments[:100]:
        if not remaining:
            break
        body = comment['text'][:remaining]
        selected.append({**comment, 'text': body})
        remaining -= len(body)
    return selected


def _cached_visual(video_path, dish_dir, language):
    path = os.path.join(dish_dir, f'visual_v2_{language}.txt')
    if os.path.exists(path):
        with open(path, encoding='utf-8') as cached:
            return cached.read()
    text = Transcriber(video_path).extract_visual_text()
    with open(path, 'w', encoding='utf-8') as cached:
        cached.write(text)
    return text


def _cached_dish_images(video_path, dish_dir):
    image_cache = os.path.join(dish_dir, 'dish.jpg')
    frames_dir = os.path.join(dish_dir, 'dish_frames')
    if os.path.exists(frames_dir) and os.path.exists(image_cache):
        return {'best_image': image_cache, 'best_index': 0,
                'candidates': sorted(os.path.join(frames_dir, name) for name in os.listdir(frames_dir)
                                     if name.startswith('dish_candidate_') and name.endswith('.jpg'))}
    return extract_dish_image_candidates(video_path)


def needs_review(recipe):
    ingredients = recipe.get('recipeIngredients') or []
    return (not str(recipe.get('name') or '').strip()
            or not ingredients or not recipe.get('recipeInstructions')
            or any(not str(i.get('quantity') or '').strip() for i in ingredients))


class ProgressReporter(Protocol):
    def is_cancelled(self) -> bool: ...
    def update(self, stage: str, message: str, percent: int, video_title: str | None = None) -> None: ...


@dataclass
class PipelineResult:
    recipe_data: dict | None = None
    image_path: str | None = None
    output_target: str = ""
    llm_tokens_estimate: int = 0
    error: str | None = None
    awaiting_approval: bool = False


@dataclass
class PipelineStats:
    llm_tokens_estimate: int = 0

    def add_text(self, text: str) -> None:
        # Rough token estimate (~4 chars per token) for cost tracking
        self.llm_tokens_estimate += max(1, len(text) // 4)


@dataclass
class PreviewWaiter:
    """Slot-free approval handoff: persists the artifact via open_approval_fn
    and emits the preview; the worker thread returns immediately afterwards."""

    job_id: str
    target_label: str
    emit_preview: Callable[[dict], None]
    open_approval_fn: Callable[..., Optional[str]]
    is_cancelled: Callable[[], bool]


def _no_target_result(recipe_data, image_path, stats) -> PipelineResult:
    """Result for the 'nothing enabled in Settings' failure case."""
    return PipelineResult(
        error='No recipe manager is enabled — enable Mealie and/or Tandoor '
              'in Settings',
        recipe_data=recipe_data,
        image_path=image_path,
        llm_tokens_estimate=stats.llm_tokens_estimate,
    )


def run_extraction_pipeline(
    url: str,
    reporter: ProgressReporter,
    *,
    work_dir: str = "/tmp",
    stats: PipelineStats | None = None,
    preview: PreviewWaiter | None = None,
    skip_upload: bool = False,
) -> PipelineResult:
    """Run the full download → transcribe → recipe pipeline."""
    stats = stats or PipelineStats()

    try:
        assert_public_http_url(url)
        config.reload()

        if reporter.is_cancelled():
            return PipelineResult(error="cancelled")

        reporter.update("info", "投稿情報を取得しています…", 10)
        downloader = VideoDownloader(url)
        item = downloader._get_info()
        description = str(item.get("description") or '')
        comments = _video_comments(item)
        source_author = str(item.get('uploader') or item.get('channel') or item.get('uploader_id') or '')
        title = item.get("title", "Untitled")
        reporter.update("info", f"Video: {title}", 15, video_title=title)

        if reporter.is_cancelled():
            return PipelineResult(error="cancelled")

        reporter.update("download", "動画を取得しています…", 20)
        vid_id, video_path = downloader._download_video()
        if vid_id is None:
            return PipelineResult(error="Failed to download video")

        dish_dir = os.path.join(work_dir, vid_id)
        reporter.update("download", "動画を取得しました", 30)

        if reporter.is_cancelled():
            return PipelineResult(error="cancelled")

        lang = config.TARGET_LANGUAGE
        transcription_mode = config.TRANSCRIPTION_MODE
        reporter.update('visual', '音声・動画内の文字・料理写真を並行解析しています…', 35)
        with ThreadPoolExecutor(max_workers=3, thread_name_prefix='recipe-analysis') as executor:
            audio_future = executor.submit(_analysis_task, 'audio_analysis',
                lambda: _cached_audio(video_path, dish_dir, lang, transcription_mode))
            visual_future = executor.submit(_analysis_task, 'visual_analysis',
                lambda: _cached_visual(video_path, dish_dir, lang))
            image_future = executor.submit(_analysis_task, 'dish_image_selection',
                lambda: _cached_dish_images(video_path, dish_dir))
            transcription = _analysis_result(audio_future)
            stats.add_text(transcription)
            if reporter.is_cancelled():
                return PipelineResult(error='cancelled')
            try:
                visual_text = _analysis_result(visual_future)
            except Exception as exc:
                visual_text = ''
                reporter.update('visual', f'動画内の文字を抽出できませんでした: {exc}', 65)
            if visual_text:
                stats.add_text(visual_text)
            if reporter.is_cancelled():
                return PipelineResult(error='cancelled')

            reporter.update("evaluate", "AIでレシピを生成しています…", 85)
            from chef import Chef

            chef = Chef(
                source_url=url,
                description=description,
                transcription=transcription,
                visual_text=visual_text,
                source_author=source_author,
                comments=comments,
            )
            recipe_data = chef.create_recipe()
            if not recipe_data:
                return PipelineResult(error="Failed to create recipe", llm_tokens_estimate=stats.llm_tokens_estimate)

            recipe_data['sourceEvidence'] = {
                'caption_available': bool(item.get('description')),
                'comments_count': len(comments),
                'uploader_comments_count': sum(comment['by_uploader'] for comment in comments),
                'visual_text_available': bool(visual_text),
                'audio_available': bool(transcription),
            }

            reporter.update("evaluate", "レシピを生成しました", 90)

            if reporter.is_cancelled():
                return PipelineResult(error="cancelled")

            # Wait for the picture only after recipe generation, overlapping
            # both independent AI paths without removing either one.
            reporter.update('image', '料理写真の解析結果を確認しています…', 92)
            try:
                images = _analysis_result(image_future)
            except Exception as exc:
                images = {}
                reporter.update('image', f'料理画像を抽出できませんでした: {exc}', 92)
            image_path = images.get('best_image')
            image_candidates = images.get('candidates', [])
            best_image_index = images.get('best_index', 0)
            if reporter.is_cancelled():
                return PipelineResult(error='cancelled')

        standalone = getattr(config, 'STANDALONE_ENABLED', False)
        if preview is not None and (needs_review(recipe_data) if standalone else config.CONFIRM_BEFORE_UPLOAD):
            _open_preview_approval(preview, recipe_data, image_path,
                                   image_candidates, best_image_index, reporter)
            return PipelineResult(
                awaiting_approval=True,
                recipe_data=recipe_data,
                image_path=image_path,
                llm_tokens_estimate=stats.llm_tokens_estimate,
            )

        if standalone:
            reporter.update('complete', 'レシピを保存しています', 98)
            return PipelineResult(recipe_data=recipe_data, image_path=image_path,
                                  output_target='Pick-a-Recipe', llm_tokens_estimate=stats.llm_tokens_estimate)

        upload_targets = get_enabled_targets()
        if not upload_targets:
            return _no_target_result(recipe_data, image_path, stats)

        reporter.update('upload',
                        f'Uploading to {format_targets(upload_targets)}...', 95)

        if reporter.is_cancelled():
            return PipelineResult(error="cancelled", recipe_data=recipe_data, image_path=image_path,
                                  llm_tokens_estimate=stats.llm_tokens_estimate)

        if skip_upload:
            reporter.update("complete", "Recipe created (upload skipped)", 100)
            return PipelineResult(
                recipe_data=recipe_data,
                image_path=image_path,
                output_target="none",
                llm_tokens_estimate=stats.llm_tokens_estimate,
            )

        final_target, failures = upload_recipe_to_targets(recipe_data, image_path)
        if failures and len(failures) == len(upload_targets):
            msgs = "; ".join(f"{t}: {msg}" for t, msg in failures)
            return PipelineResult(error=f"All uploads failed: {msgs}", recipe_data=recipe_data,
                                  image_path=image_path, llm_tokens_estimate=stats.llm_tokens_estimate)

        if failures:
            failed_msgs = "; ".join(f"{t}: {msg}" for t, msg in failures)
            reporter.update(
                "complete",
                f"Uploaded to {final_target}. Failed: {failed_msgs}",
                100,
            )
        else:
            reporter.update("complete", f"Recipe uploaded successfully to {final_target}!", 100)
        return PipelineResult(
            recipe_data=recipe_data,
            image_path=image_path,
            output_target=final_target,
            llm_tokens_estimate=stats.llm_tokens_estimate,
        )

    except Exception as exc:
        return PipelineResult(error=f"Error: {exc}", llm_tokens_estimate=stats.llm_tokens_estimate)


def run_web_recipe_pipeline(
    url: str,
    reporter: ProgressReporter,
    *,
    work_dir: str = "/tmp",
    stats: PipelineStats | None = None,
    preview: PreviewWaiter | None = None,
    skip_upload: bool = False,
) -> PipelineResult:
    """Run the fetch → parse → normalise → upload pipeline for a recipe web page."""
    stats = stats or PipelineStats()

    try:
        assert_public_http_url(url)
        config.reload()

        if reporter.is_cancelled():
            return PipelineResult(error="cancelled")

        reporter.update("info", "レシピページを取得しています…", 10)
        web_data = fetch_web_recipe(url)
        title = web_data["title"]
        reporter.update("info", f"Page: {title}", 20, video_title=title)

        if reporter.is_cancelled():
            return PipelineResult(error="cancelled")

        reporter.update("visual", "Extracting recipe content...", 35)
        page_text = web_data.get("page_text", "")
        structured = web_data.get("structured")
        stats.add_text(page_text)
        reporter.update("visual", "Recipe content extracted", 50)

        if reporter.is_cancelled():
            return PipelineResult(error="cancelled")

        reporter.update("image", "料理画像を取得しています…", 60)
        image_path: str | None = None
        image_url = web_data.get("image_url")
        if image_url:
            import hashlib
            url_hash = hashlib.md5(url.encode()).hexdigest()[:16]
            img_dir = os.path.join(work_dir, f"web_{url_hash}")
            image_path = download_image(image_url, img_dir)
        reporter.update("image", "Image ready" if image_path else "No image found", 65)

        if reporter.is_cancelled():
            return PipelineResult(error="cancelled")

        reporter.update("evaluate", "Normalising recipe with AI...", 70)
        from chef import Chef

        chef = Chef(
            source_url=url,
            description=web_data.get("description", ""),
            transcription="",
        )
        recipe_data = chef.create_recipe_from_web_content(
            page_text=page_text,
            structured_data=structured,
            source_url=url,
        )
        if not recipe_data:
            return PipelineResult(
                error="Failed to normalise recipe",
                llm_tokens_estimate=stats.llm_tokens_estimate,
            )

        reporter.update("evaluate", "Recipe normalised successfully", 85)

        if reporter.is_cancelled():
            return PipelineResult(error="cancelled")

        # Reuse the same preview / upload logic from the video pipeline
        standalone = getattr(config, 'STANDALONE_ENABLED', False)
        if preview is not None and (needs_review(recipe_data) if standalone else config.CONFIRM_BEFORE_UPLOAD):
            _open_preview_approval(
                preview, recipe_data, image_path, [], 0, reporter
            )
            return PipelineResult(
                awaiting_approval=True,
                recipe_data=recipe_data,
                image_path=image_path,
                llm_tokens_estimate=stats.llm_tokens_estimate,
            )

        if standalone:
            reporter.update('complete', 'レシピを保存しています', 98)
            return PipelineResult(recipe_data=recipe_data, image_path=image_path,
                                  output_target='Pick-a-Recipe', llm_tokens_estimate=stats.llm_tokens_estimate)

        upload_targets = get_enabled_targets()
        if not upload_targets:
            return _no_target_result(recipe_data, image_path, stats)

        reporter.update("upload",
                        f"Uploading to {format_targets(upload_targets)}...", 92)

        if reporter.is_cancelled():
            return PipelineResult(
                error="cancelled",
                recipe_data=recipe_data,
                image_path=image_path,
                llm_tokens_estimate=stats.llm_tokens_estimate,
            )

        if skip_upload:
            reporter.update("complete", "Recipe created (upload skipped)", 100)
            return PipelineResult(
                recipe_data=recipe_data,
                image_path=image_path,
                output_target="none",
                llm_tokens_estimate=stats.llm_tokens_estimate,
            )

        final_target, failures = upload_recipe_to_targets(recipe_data, image_path)
        if failures and len(failures) == len(upload_targets):
            msgs = "; ".join(f"{t}: {msg}" for t, msg in failures)
            return PipelineResult(
                error=f"All uploads failed: {msgs}",
                recipe_data=recipe_data,
                image_path=image_path,
                llm_tokens_estimate=stats.llm_tokens_estimate,
            )

        if failures:
            failed_msgs = "; ".join(f"{t}: {msg}" for t, msg in failures)
            reporter.update(
                "complete",
                f"Uploaded to {final_target}. Failed: {failed_msgs}",
                100,
            )
        else:
            reporter.update(
                "complete", f"Recipe uploaded successfully to {final_target}!", 100
            )

        return PipelineResult(
            recipe_data=recipe_data,
            image_path=image_path,
            output_target=final_target,
            llm_tokens_estimate=stats.llm_tokens_estimate,
        )

    except Exception as exc:
        return PipelineResult(
            error=f"Error: {exc}", llm_tokens_estimate=stats.llm_tokens_estimate
        )


def run_url_pipeline(
    url: str,
    reporter: ProgressReporter,
    *,
    work_dir: str = "/tmp",
    stats: PipelineStats | None = None,
    preview: PreviewWaiter | None = None,
    skip_upload: bool = False,
) -> PipelineResult:
    """Auto-detect URL type and route to the appropriate pipeline."""
    try:
        assert_public_http_url(url)
    except UnsafeURLError as exc:
        return PipelineResult(error=f"Error: {exc}")
    if is_video_url(url):
        return run_extraction_pipeline(
            url,
            reporter,
            work_dir=work_dir,
            stats=stats,
            preview=preview,
            skip_upload=skip_upload,
        )
    return run_web_recipe_pipeline(
        url,
        reporter,
        work_dir=work_dir,
        stats=stats,
        preview=preview,
        skip_upload=skip_upload,
    )


def _open_preview_approval(
    preview: PreviewWaiter,
    recipe_data: dict,
    image_path: str | None,
    image_candidates: list,
    best_image_index: int,
    reporter: ProgressReporter,
) -> str:
    """Park the job for human approval and emit the preview payload.

    Non-blocking by design: the artifact is persisted (JobManager.open_approval)
    and the preview emitted; the worker thread returns right after. The
    upload itself happens later in a fresh 'upload'-phase worker once the
    user approves.
    """
    reporter.update("preview", "内容の確認を待っています…", 90)

    image_data = None
    if image_path and os.path.exists(image_path):
        with open(image_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

    candidate_images_data = []
    for idx, candidate_path in enumerate(image_candidates):
        if os.path.exists(candidate_path):
            with open(candidate_path, "rb") as f:
                candidate_images_data.append({
                    "index": idx,
                    "data": base64.b64encode(f.read()).decode("utf-8"),
                    "path": candidate_path,
                    "is_best": idx == best_image_index,
                })

    display_target = preview.target_label

    upload_id = preview.open_approval_fn(
        job_id=preview.job_id,
        recipe_data=recipe_data,
        image_path=image_path,
        image_candidates=image_candidates,
        output_target=display_target,
        best_image_index=best_image_index,
    )

    preview.emit_preview({
        "job_id": preview.job_id,
        "upload_id": upload_id,
        "recipe": recipe_data,
        "image_data": image_data,
        "candidate_images": candidate_images_data,
        "best_image_index": best_image_index,
        "output_target": display_target,
    })
    return upload_id
