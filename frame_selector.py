"""Pick the frame that best represents the finished dish.

One implementation for every provider: the vision call goes through
ai_providers, so this module only has to say what makes a good frame and read
the answer back.
"""

from __future__ import annotations

import re
import math
import os
import subprocess
import tempfile
from contextlib import contextmanager

from ai_providers import AiSession
from helpers import setup_logger
from recipe_schema import FRAME_JSON_SCHEMA, FrameSelection, parse_frame_selection

logger = setup_logger(__name__)


@contextmanager
def selection_images(frame_paths):
    """One small contact sheet for photo selection; OCR keeps original frames."""
    if len(frame_paths) < 2:
        yield frame_paths, ''
        return
    columns = min(3, len(frame_paths))
    with tempfile.TemporaryDirectory(prefix='recipe-photo-sheet-') as directory:
        output = os.path.join(directory, 'candidates.jpg')
        command = ['ffmpeg', '-v', 'error', '-y', '-filter_complex_threads', '1']
        for path in frame_paths:
            command.extend(['-i', path])
        filters = [f'[{i}:v]scale=256:192:force_original_aspect_ratio=decrease,'
                   f'pad=256:192:(ow-iw)/2:(oh-ih)/2:color=white,setsar=1[v{i}]'
                   for i in range(len(frame_paths))]
        layout = '|'.join(f'{(i % columns) * 256}_{(i // columns) * 192}' for i in range(len(frame_paths)))
        filters.append(''.join(f'[v{i}]' for i in range(len(frame_paths))) +
                       f'xstack=inputs={len(frame_paths)}:layout={layout}:fill=white[out]')
        command.extend(['-filter_complex', ';'.join(filters), '-map', '[out]',
                        '-frames:v', '1', '-threads', '1', '-q:v', '3', output])
        try:
            subprocess.run(command, capture_output=True, check=True, timeout=30)
            ready = os.path.exists(output)
        except (OSError, subprocess.SubprocessError):
            ready = False
        if ready:
            note = (f'\nThe attached image is a contact sheet with {columns} columns and '
                    f'{math.ceil(len(frame_paths) / columns)} rows. '
                    f'Tiles are indexed 0 through {len(frame_paths) - 1}, left-to-right, '
                    'then top-to-bottom. Return the TILE index, not the attached image index. '
                    'Ignore blank cells. Borders are padding, not part of the original photo.')
            yield [output], note
        else:
            # Missing ffmpeg or an unsupported input must preserve the old path.
            yield frame_paths, ''


def selection_prompt(num_frames: int) -> str:
    return f"""You are analyzing {num_frames} frames from a cooking video to find the BEST image that describes and represents the dish being made.

Select the frame that best:
1. DESCRIBES THE DISH - Shows what the dish actually is (ingredients, style, cuisine type are visible/recognizable)
2. REPRESENTS THE FINAL RESULT - Shows the completed/finished dish, not preparation steps
3. IDENTIFIES THE FOOD - A viewer can clearly understand what dish this is just by looking at the image
4. Shows appetizing presentation with good lighting and the food as the main subject
5. Has clear focus and attractive plating where the dish's key characteristics are visible

PRIORITY: Choose the image that someone could look at and immediately understand "this is [dish name]". The image should capture the essence and identity of the dish.

Return JSON {{"index": N}} where N is the 0-based frame number (0-{num_frames - 1}).
If none show a finished dish, pick the frame that best describes what food is being made."""


def parse_selection(response: str, max_idx: int) -> int | None:
    """Frame index out of the model's answer, or None if it did not give one."""
    structured = parse_frame_selection(response, max_idx)
    if structured is not None:
        return structured
    # Some models answer a schema request with prose anyway; the first integer
    # in range is better than discarding a usable answer.
    match = re.search(r"\d+", (response or "").strip())
    if match:
        index = int(match.group())
        if 0 <= index < max_idx:
            return index
    return None


def select_best_frame(frame_paths: list[str]) -> int | None:
    """Index of the best frame, or None when selection fails."""
    if not frame_paths:
        return None
    try:
        with selection_images(frame_paths) as (images, note):
            raw = AiSession().complete_json_with_images(
                selection_prompt(len(frame_paths)) + note,
                images,
                schema_name="frame_selection",
                json_schema=FRAME_JSON_SCHEMA,
                schema_model=FrameSelection,
                detail="low",
                label_images=not bool(note),
            )
    except Exception as exc:
        logger.error("[Frames] Selection failed: %s", exc)
        return None
    return parse_selection(raw, len(frame_paths))
