"""
lessons_data.py – Constant, blind-accessible Python curriculum for BlindCode.

Loads persisted lesson content, scripts, audio metadata, line-by-line spoken
walkthroughs, starter code, expected default outputs, and practice prompts from
``src/data/lessonsData.json`` (when present) or ``backend/app/lessons_data.json``
so backend and frontend always stay identical across reloads and sessions.
"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _APP_DIR.parents[1]
_FRONTEND_LESSONS_JSON_PATH = _PROJECT_ROOT / "src" / "data" / "lessonsData.json"
_BACKEND_LESSONS_JSON_PATH = _APP_DIR / "lessons_data.json"
_LESSONS_AUDIO_DIR = _PROJECT_ROOT / "public" / "audio" / "lessons"


def _load_lessons_data() -> list[dict]:
    print("Project root:", _PROJECT_ROOT)
    print("Frontend JSON:", _FRONTEND_LESSONS_JSON_PATH)
    print("Frontend JSON exists:", _FRONTEND_LESSONS_JSON_PATH.is_file())

    source = (
        _FRONTEND_LESSONS_JSON_PATH
        if _FRONTEND_LESSONS_JSON_PATH.is_file()
        else _BACKEND_LESSONS_JSON_PATH
    )

    print("Loading lessons from:", source)

    data = json.loads(source.read_text(encoding="utf-8"))

    print("Loaded lesson IDs:", [lesson["id"] for lesson in data])

    return data

LESSONS_DATA: list[dict] = _load_lessons_data()


def get_all_lessons() -> list[dict]:
    """Return a copy of all structured Python lessons."""
    return deepcopy(LESSONS_DATA)


def get_lesson_by_id(lesson_id: str) -> dict | None:
    """Return a single structured lesson by ID, or None if not found."""
    for lesson in LESSONS_DATA:
        if lesson["id"] == lesson_id:
            return deepcopy(lesson)
    return None


def get_lesson_audio_path(lesson_id: str) -> Path | None:
    """Return the pre-generated WAV path for a lesson if it exists on disk."""
    lesson = get_lesson_by_id(lesson_id)
    if lesson is None:
        return None
    candidate = _LESSONS_AUDIO_DIR / f"{lesson_id}.wav"
    if candidate.is_file():
        return candidate
    return None
