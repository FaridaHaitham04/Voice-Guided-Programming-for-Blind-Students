"""
BlindCode – FastAPI backend entry point.

Exposes:
  GET  /api/health               → liveness check + active model + STT/TTS capability status
  GET  /api/lessons              → structured blind-accessible Python lessons
  GET  /api/lessons/{lesson_id}  → single lesson detail + walkthrough
  POST /api/tutor                → single-turn tutor response (speech-cleaned)
  POST /api/tutor/stream         → NDJSON sentence-by-sentence streaming tutor response
  POST /api/stt                  → Speech-to-Text via faster-whisper (501 if unavailable)
  POST /api/tts                  → Text-to-Speech WAV synthesis via Piper TTS (501 if unavailable)
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Iterator

import ollama
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
import jwt
import pyodbc

from datetime import datetime, timedelta, timezone
from pwdlib import PasswordHash
from fastapi import Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from database import check_db_health, get_connection
from app.action_router import (
    AssistantRouteRequest,
    AssistantRouteResponse,
    route_utterance,
)
from app.code_dictation import (
    DictateCodeRequest,
    DictateCodeResponse,
    dictate_code_line,
)
from app.lessons_data import get_all_lessons, get_lesson_audio_path, get_lesson_by_id
from app.tutor_context import build_messages, clean_for_speech, pop_complete_sentences
from app.voice import (
    get_voice_capabilities,
    synthesize_speech_bytes,
    transcribe_audio_file,
)

# Load environment variables from backend/.env (falls back gracefully if
# the file is absent, e.g. in CI where vars are injected another way).
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")

if not JWT_SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY is missing from .env")

JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))

password_hash = PasswordHash.recommended()
security = HTTPBearer()

DEFAULT_TUTOR_MODEL = "qwen2.5-coder:1.5b"
_force_cpu_mode: bool = False

NEW_EXAMPLE_PROMPT_PATH = (
    Path(__file__).resolve().parent / "prompts" / "new_example_system.md"
)
PRACTICE_INTRO_PROMPT_PATH = (
    Path(__file__).resolve().parent / "prompts" / "practice_intro_system.md"
)


def _load_new_example_prompt() -> str:
    return NEW_EXAMPLE_PROMPT_PATH.read_text(encoding="utf-8").strip()


def _load_practice_intro_prompt() -> str:
    return PRACTICE_INTRO_PROMPT_PATH.read_text(encoding="utf-8").strip()


app = FastAPI(
    title="BlindCode Tutor API",
    version="0.2.0",
    description="Voice-guided Python tutoring backend powered by Ollama, Whisper, and Piper TTS.",
)

# --- Authentication and Code Drafts ---------------------------------------

class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class DraftRequest(BaseModel):
    file_id: str = Field(min_length=1, max_length=100)
    code_content: str


def create_access_token(student_id: int, email: str) -> str:
    expires = datetime.now(timezone.utc) + timedelta(
        minutes=JWT_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(student_id),
        "email": email,
        "exp": expires,
    }

    return jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM
    )


def get_current_student(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )

        return {
            "student_id": int(payload["sub"]),
            "email": payload["email"],
        }

    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired login token."
        )


@app.post("/api/auth/welcome-lesson-played", tags=["authentication"])
def mark_welcome_lesson_played(
    current_student: dict = Depends(get_current_student),
):
    student_id = current_student["student_id"]

    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE Students
            SET WelcomeLessonPlayCount =
                CASE
                    WHEN WelcomeLessonPlayCount < 4
                    THEN WelcomeLessonPlayCount + 1
                    ELSE 4
                END
            OUTPUT INSERTED.WelcomeLessonPlayCount
            WHERE StudentID = ?
            """,
            student_id,
        )

        result = cursor.fetchone()
        conn.commit()

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Student not found."
        )

    return {
        "message": "Welcome lesson playback recorded.",
        "welcome_lesson_play_count": result[0],
        "should_auto_play_welcome": result[0] < 4,
    }


@app.post("/api/auth/register", tags=["authentication"])
def register_student(request: RegisterRequest):
    name = request.name.strip()
    email = request.email.strip().lower()

    if not name or not email:
        raise HTTPException(status_code=400, detail="Name and email are required.")

    hashed_password = password_hash.hash(request.password)

    try:
        with get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute(
                """
                INSERT INTO Students (Name, Email, PasswordHash)
                OUTPUT INSERTED.StudentID
                VALUES (?, ?, ?)
                """,
                name,
                email,
                hashed_password,
            )

            student_id = cursor.fetchone()[0]
            conn.commit()

    except pyodbc.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists."
        )

    token = create_access_token(student_id, email)

    return {
        "message": "Account created successfully.",
        "access_token": token,
        "token_type": "bearer",
        "student": {
            "student_id": student_id,
            "name": name,
            "email": email,
            "welcome_lesson_play_count": 0,
            "should_auto_play_welcome": True,
        },
    }



@app.post("/api/auth/login", tags=["authentication"])
def login_student(request: LoginRequest):
    email = request.email.strip().lower()

    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT
                StudentID,
                Name,
                Email,
                PasswordHash,
                WelcomeLessonPlayCount
            FROM Students
            WHERE Email = ?
            """,
            email,
        )

        student = cursor.fetchone()

    if not student or not password_hash.verify(
        request.password, student.PasswordHash
    ):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password."
        )

    token = create_access_token(student.StudentID, student.Email)

    return {
        "message": "Login successful.",
        "access_token": token,
        "token_type": "bearer",
        "student": {
            "student_id": student.StudentID,
            "name": student.Name,
            "email": student.Email,
            "welcome_lesson_play_count": student.WelcomeLessonPlayCount,
            "should_auto_play_welcome": student.WelcomeLessonPlayCount < 4,
        },
    }

@app.post("/api/drafts", tags=["drafts"])
def save_code_draft(
    request: DraftRequest,
    student: dict = Depends(get_current_student),
):
    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE CodeDrafts
            SET CodeContent = ?, UpdatedAt = SYSDATETIME()
            WHERE StudentID = ? AND FileID = ?
            """,
            request.code_content,
            student["student_id"],
            request.file_id,
        )

        if cursor.rowcount == 0:
            cursor.execute(
                """
                INSERT INTO CodeDrafts
                    (StudentID, FileID, CodeContent)
                VALUES (?, ?, ?)
                """,
                student["student_id"],
                request.file_id,
                request.code_content,
            )

        conn.commit()

    return {"message": "Draft saved successfully."}


@app.get("/api/drafts/{file_id}", tags=["drafts"])
def load_code_draft(
    file_id: str,
    student: dict = Depends(get_current_student),
):
    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT CodeContent, UpdatedAt
            FROM CodeDrafts
            WHERE StudentID = ? AND FileID = ?
            """,
            student["student_id"],
            file_id,
        )

        draft = cursor.fetchone()

    if not draft:
        return {
            "file_id": file_id,
            "code_content": None,
        }

    return {
        "file_id": file_id,
        "code_content": draft.CodeContent,
        "updated_at": draft.UpdatedAt.isoformat(),
    }

# --- CORS ------------------------------------------------------------------ #
_raw_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173")
ALLOWED_ORIGINS = [o.strip() for o in _raw_origins.split(",")]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# --------------------------------------------------------------------------- #


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    """
    Liveness check.

    Returns status, configured tutor model, open-source STT/TTS readiness,
    and SQL Server database connectivity status.
    """
    return {
        "status": "ok",
        "tutor_model": os.getenv("TUTOR_MODEL", DEFAULT_TUTOR_MODEL),
        "voice": get_voice_capabilities(),
        "database": check_db_health(),
    }


# --- Lessons Endpoints ----------------------------------------------------- #


@app.get("/api/lessons", tags=["lessons"])
def list_lessons() -> list[dict]:
    """Return all structured Python lessons with walkthroughs and starter code."""
    return get_all_lessons()


@app.get("/api/lessons/{lesson_id}", tags=["lessons"])
def get_lesson(lesson_id: str) -> dict:
    """Return a single structured lesson by ID, or 404 if not found."""
    lesson = get_lesson_by_id(lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail=f"Lesson '{lesson_id}' not found.")
    return lesson


@app.get("/api/lessons/{lesson_id}/audio", tags=["lessons"])
def get_lesson_audio(lesson_id: str):
    """
    Serve the constant pre-recorded WAV audio for a lesson.
    Falls back to synthesizing via Piper TTS if missing on disk.
    """
    lesson = get_lesson_by_id(lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail=f"Lesson '{lesson_id}' not found.")

    audio_path = get_lesson_audio_path(lesson_id)
    if audio_path is not None:
        return FileResponse(path=str(audio_path), media_type="audio/wav", filename=f"{lesson_id}.wav")

    script_parts = lesson.get("script")
    script_text = "\n\n".join(script_parts) if isinstance(script_parts, list) else lesson.get("concept_explanation", "")
    cleaned = clean_for_speech(script_text)
    if not cleaned:
        raise HTTPException(status_code=400, detail="Lesson script is empty.")

    try:
        wav_bytes = synthesize_speech_bytes(cleaned, length_scale=1.22)
    except RuntimeError as e:
        raise HTTPException(status_code=501, detail=str(e)) from e

    return Response(content=wav_bytes, media_type="audio/wav")


# --- App-Wide Assistant Action Router ------------------------------------- #


@app.post("/api/assistant/route", response_model=AssistantRouteResponse, tags=["assistant"])
def route_assistant_command(request: AssistantRouteRequest) -> AssistantRouteResponse:
    """
    Route a student's spoken utterance (from "Hey, Vision" or manual voice)
    into one or more structured app actions or a tutor Q&A turn.
    """
    selected_model = os.getenv("TUTOR_MODEL", DEFAULT_TUTOR_MODEL)
    raw_num_gpu = os.getenv("OLLAMA_NUM_GPU", "").strip()
    num_gpu = 0 if _force_cpu_mode else (int(raw_num_gpu) if raw_num_gpu != "" else None)
    return route_utterance(
        request,
        client_factory=get_ollama_client,
        model=selected_model,
        chat_fn=_chat_sync_with_fallback,
        is_qwen3_fn=is_qwen3,
        keep_alive=os.getenv("OLLAMA_KEEP_ALIVE", "30m"),
        num_gpu=num_gpu,
    )


# --- Practice Intro & Voice Code Dictation Endpoints ---------------------- #


class PracticeIntroduceRequest(BaseModel):
    lesson_id: str | None = None
    lesson_title: str = ""
    practice_prompt: str = ""
    objectives: list[str] = Field(default_factory=list)


def _build_practice_intro_fallback(
    lesson_title: str,
    practice_prompt: str,
    objectives: list[str],
) -> list[str]:
    """Build deterministic spoken sentences if Ollama is unavailable."""
    title = (lesson_title or "this lesson").strip()
    sentences = [f"Welcome to the practice task for {title}."]
    if practice_prompt and practice_prompt.strip():
        sentences.append(clean_for_speech(f"Here is your task: {practice_prompt.strip()}"))
    if objectives:
        cleaned_goals = [clean_for_speech(g.strip()) for g in objectives if g and g.strip()]
        if cleaned_goals:
            sentences.append("Your goals for this practice are: " + " ".join(cleaned_goals))
    sentences.append(
        "Your code editor is empty and ready for line 1. "
        "Start working by dictating your answer line by line in the same syntax style you learned in the example, "
        "such as saying indent four spaces, open parenthesis, close parenthesis, double quote, and colon. "
        "Press Alt+D or say start dictating to begin, and say stop dictating or press Escape anytime."
    )
    return [s for s in sentences if s]


@app.post("/api/practice/introduce", tags=["tutor"])
def introduce_practice(request: PracticeIntroduceRequest) -> StreamingResponse:
    """
    Stream NDJSON sentences reading the full practice section aloud and
    instructing the student to dictate their answer line by line into the
    empty code editor. Falls back deterministically if Ollama is offline.
    """
    selected_model = os.getenv("TUTOR_MODEL", DEFAULT_TUTOR_MODEL)
    lesson_title = request.lesson_title.strip()
    practice_prompt = request.practice_prompt.strip()
    objectives = list(request.objectives)

    if request.lesson_id:
        lesson = get_lesson_by_id(request.lesson_id)
        if lesson:
            if not lesson_title:
                lesson_title = lesson.get("title", "")
            if not practice_prompt:
                practice_prompt = lesson.get("practice_prompt", "")
            if not objectives:
                objectives = list(lesson.get("objectives") or [])

    fallback_sentences = _build_practice_intro_fallback(
        lesson_title, practice_prompt, objectives
    )

    def _fallback_stream() -> Iterator[str]:
        for sent in fallback_sentences:
            yield json.dumps({"type": "sentence", "text": sent}) + "\n"
        yield (
            json.dumps(
                {
                    "type": "done",
                    "reply": " ".join(fallback_sentences),
                    "fallback": True,
                    "model": selected_model,
                }
            )
            + "\n"
        )

    context_block = json.dumps(
        {
            "lesson_title": lesson_title,
            "practice_prompt": practice_prompt,
            "objectives": objectives,
            "editor_state": "empty",
        },
        ensure_ascii=False,
    )
    messages = [
        {"role": "system", "content": _load_practice_intro_prompt()},
        {"role": "user", "content": context_block},
    ]

    options: dict = {"temperature": 0.3, "num_predict": 380}
    raw_num_gpu = os.getenv("OLLAMA_NUM_GPU", "").strip()
    if _force_cpu_mode:
        options["num_gpu"] = 0
    elif raw_num_gpu != "":
        options["num_gpu"] = int(raw_num_gpu)

    chat_kwargs: dict = {
        "options": options,
        "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "30m"),
    }
    if is_qwen3(selected_model):
        chat_kwargs["think"] = False

    try:
        client = get_ollama_client()
        try:
            stream_iter = client.chat(
                model=selected_model,
                messages=messages,
                stream=True,
                **chat_kwargs,
            )
        except Exception as e:
            fallback = _build_fallback_kwargs(e, chat_kwargs)
            if fallback is not None:
                chat_kwargs = fallback
                stream_iter = client.chat(
                    model=selected_model,
                    messages=messages,
                    stream=True,
                    **chat_kwargs,
                )
            else:
                raise
    except Exception:
        return StreamingResponse(_fallback_stream(), media_type="application/x-ndjson")

    retry_fn = lambda kw: client.chat(
        model=selected_model,
        messages=messages,
        stream=True,
        **kw,
    )
    return StreamingResponse(
        _ndjson_tutor_stream(
            stream_iter,
            selected_model,
            chat_kwargs=chat_kwargs,
            retry_fn=retry_fn,
        ),
        media_type="application/x-ndjson",
    )


@app.post("/api/editor/dictate", response_model=DictateCodeResponse, tags=["editor"])
def dictate_editor_line(request: DictateCodeRequest) -> DictateCodeResponse:
    """
    Convert a student's spoken Python line into exact indented Python code
    with word-by-word spoken syntax feedback and optional syntax warnings.
    """
    selected_model = os.getenv("TUTOR_MODEL", DEFAULT_TUTOR_MODEL)
    raw_num_gpu = os.getenv("OLLAMA_NUM_GPU", "").strip()
    num_gpu = 0 if _force_cpu_mode else (int(raw_num_gpu) if raw_num_gpu != "" else None)
    return dictate_code_line(
        request,
        client_factory=get_ollama_client,
        model=selected_model,
        chat_fn=_chat_sync_with_fallback,
        is_qwen3_fn=is_qwen3,
        keep_alive=os.getenv("OLLAMA_KEEP_ALIVE", "30m"),
        num_gpu=num_gpu,
    )


# --- Tutor Endpoints ------------------------------------------------------- #


class TutorChatRequest(BaseModel):
    lesson_id: str | None = None
    lesson_title: str = ""
    file_name: str = "main.py"
    code: str = ""
    cursor_line: int = 1
    output: list[str] = Field(default_factory=list)
    history: list[dict[str, str]] = Field(default_factory=list)
    user_message: str
    max_tokens: int | None = None
    temperature: float | None = None

class NewExampleRequest(BaseModel):
    lesson_id: str | None = None
    lesson_title: str = ""
    file_name: str = "main.py"
    code: str = ""
    user_message: str

class NewExampleStep(BaseModel):
    speech: str
    code: str


class NewExampleResponse(BaseModel):
    introduction: str
    steps: list[NewExampleStep]
    code: str
    model: str

class TutorChatResponse(BaseModel):
    reply: str
    raw_reply: str
    model: str


class TtsRequest(BaseModel):
    text: str
    length_scale: float | None = None


def is_qwen3(model_name: str) -> bool:
    """Return True if the model is Qwen3, requiring thinking tokens disabled."""
    return model_name.lower().startswith("qwen3")


def get_ollama_host() -> str:
    """Return the configured Ollama host URL."""
    return os.getenv("OLLAMA_HOST", "http://localhost:11434")


def get_ollama_client() -> ollama.Client:
    """Instantiate the Ollama client configured via OLLAMA_HOST."""
    return ollama.Client(host=get_ollama_host())


def _is_cuda_error(exc: Exception) -> bool:
    """Return True if Ollama crashed due to an incompatible CUDA/GPU kernel."""
    msg = str(exc).lower()
    return "cuda" in msg or "kernel image" in msg or "0xc0000409" in msg


def _build_fallback_kwargs(exc: Exception, chat_kwargs: dict) -> dict | None:
    """
    Build fallback kwargs when Ollama rejects `think` or crashes on CUDA.
    Returns None if no fallback applies.
    """
    global _force_cpu_mode
    options = dict(chat_kwargs.get("options") or {})

    if _is_cuda_error(exc) and options.get("num_gpu") != 0:
        _force_cpu_mode = True
        options["num_gpu"] = 0
        print("[Ollama] CUDA kernel error detected; falling back to CPU (num_gpu=0)", flush=True)
        return {**chat_kwargs, "options": options}

    if "think" in chat_kwargs and "think" in str(exc).lower():
        return {k: v for k, v in chat_kwargs.items() if k != "think"}

    return None


def _format_ollama_error(exc: Exception, model: str) -> str:
    """Log Ollama error details and return an actionable user-facing message."""
    host = get_ollama_host()
    print(f"[Ollama Error] model={model} host={host} -> {type(exc).__name__}: {exc}", flush=True)
    msg = str(exc)
    lower = msg.lower()
    if getattr(exc, "status_code", None) == 404 or ("model" in lower and "not found" in lower):
        return (
            f"Failed to communicate with Ollama: Model '{model}' is not installed in Ollama. "
            f"Run: ollama pull {model}"
        )
    return (
        f"Failed to communicate with Ollama at {host}: {type(exc).__name__}: {msg}. "
        f"Make sure Ollama is running (ollama serve)."
    )


def _prepare_tutor_call(request: TutorChatRequest) -> tuple[str, list[dict[str, str]], dict]:
    """Resolve model, context messages, and Ollama latency/tone options."""
    selected_model = os.getenv("TUTOR_MODEL", DEFAULT_TUTOR_MODEL)

    lesson_title = request.lesson_title
    if not lesson_title and request.lesson_id:
        lesson = get_lesson_by_id(request.lesson_id)
        if lesson:
            lesson_title = lesson["title"]

    messages = build_messages(
        lesson_title=lesson_title,
        file_name=request.file_name,
        code=request.code,
        cursor_line=request.cursor_line,
        output=request.output,
        history=request.history,
        user_message=request.user_message,
    )

    temperature = (
        request.temperature
        if request.temperature is not None
        else float(os.getenv("TUTOR_TEMPERATURE", "0.6"))
    )
    num_predict = request.max_tokens or int(os.getenv("TUTOR_MAX_TOKENS", "512"))

    options: dict = {
        "temperature": temperature,
        "num_predict": num_predict,
    }
    raw_num_gpu = os.getenv("OLLAMA_NUM_GPU", "").strip()
    if _force_cpu_mode:
        options["num_gpu"] = 0
    elif raw_num_gpu != "":
        options["num_gpu"] = int(raw_num_gpu)

    chat_kwargs: dict = {
        "options": options,
        "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "30m"),
    }
    if is_qwen3(selected_model):
        chat_kwargs["think"] = False

    return selected_model, messages, chat_kwargs


_CONTINUATION_PROMPT = (
    "Please finish the rest of your explanation in 1 to 2 sentences "
    "and end by offering one helpful next step for the student."
)


def _looks_truncated(text: str, done_reason: object) -> bool:
    """Return True if generation hit `num_predict` or ended mid-sentence."""
    if done_reason == "length":
        return True
    stripped = (text or "").rstrip()
    if not stripped:
        return False
    return stripped[-1] not in ".!?\"'"


def _chat_sync_with_fallback(
    client: ollama.Client,
    model: str,
    messages: list[dict[str, str]],
    chat_kwargs: dict,
):
    """Execute synchronous client.chat with CUDA-to-CPU and `think` fallbacks."""
    current_kwargs = chat_kwargs
    for _ in range(3):
        try:
            response = client.chat(
                model=model,
                messages=messages,
                stream=False,
                **current_kwargs,
            )
            return response, current_kwargs
        except Exception as e:
            fallback = _build_fallback_kwargs(e, current_kwargs)
            if fallback is not None:
                current_kwargs = fallback
                continue
            raise HTTPException(
                status_code=503,
                detail=_format_ollama_error(e, model),
            ) from e
    raise HTTPException(status_code=503, detail=f"Failed to communicate with Ollama for model '{model}'.")


@app.post("/api/tutor", response_model=TutorChatResponse, tags=["tutor"])
def chat_with_tutor(request: TutorChatRequest) -> TutorChatResponse:
    """
    Handle a voice or text interaction turn with the BlindCode AI Tutor.

    Builds the context-aware prompt using `build_messages()`, queries Ollama,
    automatically continues if the explanation stopped mid-thought, and returns
    both the raw response and a clean, speech-friendly version.
    """
    selected_model, messages, chat_kwargs = _prepare_tutor_call(request)
    client = get_ollama_client()

    response, active_kwargs = _chat_sync_with_fallback(
        client, selected_model, messages, chat_kwargs
    )

    raw_reply = response.message.content or ""
    done_reason = getattr(response, "done_reason", None)
    if _looks_truncated(raw_reply, done_reason):
        cont_messages = [
            *messages,
            {"role": "assistant", "content": raw_reply},
            {"role": "user", "content": _CONTINUATION_PROMPT},
        ]
        try:
            cont_resp, _ = _chat_sync_with_fallback(
                client, selected_model, cont_messages, active_kwargs
            )
            cont_text = (cont_resp.message.content or "").strip()
            if cont_text:
                raw_reply = f"{raw_reply.rstrip()} {cont_text}".strip()
        except HTTPException:
            pass

    speech_reply = clean_for_speech(raw_reply)

    return TutorChatResponse(
        reply=speech_reply,
        raw_reply=raw_reply,
        model=selected_model,
    )


@app.post(
    "/api/tutor/new-example",
    response_model=NewExampleResponse,
    tags=["tutor"],
)
def generate_new_example(
    request: NewExampleRequest,
) -> NewExampleResponse:
    """Generate a new, structured Python example for voice-guided teaching."""

    selected_model = os.getenv("TUTOR_MODEL", DEFAULT_TUTOR_MODEL)
    lesson_title = request.lesson_title

    if not lesson_title and request.lesson_id:
        lesson = get_lesson_by_id(request.lesson_id)
        if lesson:
            lesson_title = lesson["title"]

    system_prompt = _load_new_example_prompt()

    user_context = {
        "lesson_title": lesson_title,
        "file_name": request.file_name,
        "existing_editor_code_for_avoiding_duplication_only": request.code,
        "student_request": request.user_message,
    }

    messages = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": json.dumps(user_context, ensure_ascii=False),
        },
    ]

    chat_kwargs = {
        "format": "json",
        "options": {
            "temperature": 0.2,
            "num_predict": 1200,
        },
        "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "30m"),
    }

    client = get_ollama_client()

    response, _ = _chat_sync_with_fallback(
        client,
        selected_model,
        messages,
        chat_kwargs,
    )

    raw_reply = response.message.content or ""

    try:
        result_data = json.loads(raw_reply)
        result = NewExampleResponse(
            **result_data,
            model=selected_model,
        )
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=502,
            detail="The AI returned an invalid new-example response. Please try again.",
        ) from exc

    if not result.introduction.strip() or not result.steps:
        raise HTTPException(
            status_code=502,
            detail="The AI returned an incomplete new example.",
        )

    if not result.code.strip() or any(
        not step.speech.strip() or not step.code
        for step in result.steps
    ):
        raise HTTPException(
            status_code=502,
            detail="The AI returned an incomplete coding step.",
        )

    combined_steps = "".join(step.code for step in result.steps)

    if combined_steps != result.code:
        print("=== NEW EXAMPLE VALIDATION DEBUG ===", flush=True)
        print("COMBINED STEPS:", repr(combined_steps), flush=True)
        print("COMPLETE CODE:", repr(result.code), flush=True)
        raise HTTPException(
            status_code=502,
            detail="The AI returned inconsistent coding steps. Please try again.",
        )

    result.introduction = clean_for_speech(result.introduction)
    for step in result.steps:
        step.speech = clean_for_speech(step.speech)

    return result


def _has_unclosed_think(text: str) -> bool:
    """Return True if an opening <think> tag has appeared without its closing tag yet."""
    lower = text.lower()
    open_idx = lower.rfind("<think>")
    if open_idx == -1:
        return False
    close_idx = lower.rfind("</think>")
    return close_idx < open_idx


def _ndjson_tutor_stream(
    stream_iter,
    selected_model: str,
    chat_kwargs: dict | None = None,
    retry_fn=None,
    continue_fn=None,
) -> Iterator[str]:
    """Yield NDJSON sentence events followed by a final done event."""
    raw_chunks: list[str] = []
    sentence_buffer = ""
    last_done_reason = None
    continuation_attempted = False

    def _consume(iterator):
        nonlocal sentence_buffer, last_done_reason
        for chunk in iterator:
            chunk_done_reason = (
                chunk.get("done_reason")
                if isinstance(chunk, dict)
                else getattr(chunk, "done_reason", None)
            )
            if chunk_done_reason is not None:
                last_done_reason = chunk_done_reason

            msg = getattr(chunk, "message", None)
            if msg is not None:
                token = getattr(msg, "content", "") or ""
            elif isinstance(chunk, dict):
                token = chunk.get("message", {}).get("content", "") or ""
            else:
                token = ""

            if not token:
                continue

            raw_chunks.append(token)
            sentence_buffer += token

            # Wait for </think> before flushing if a reasoning block is in progress.
            if _has_unclosed_think(sentence_buffer):
                continue

            ready_sentences, sentence_buffer = pop_complete_sentences(sentence_buffer)
            for sentence in ready_sentences:
                cleaned = clean_for_speech(sentence)
                if cleaned:
                    yield json.dumps({"type": "sentence", "text": cleaned}) + "\n"

    try:
        current_iter = stream_iter
        current_kwargs = chat_kwargs or {}
        for _ in range(3):
            try:
                yield from _consume(current_iter)
                break
            except Exception as exc:
                fallback = (
                    _build_fallback_kwargs(exc, current_kwargs)
                    if not raw_chunks and retry_fn is not None
                    else None
                )
                if fallback is not None:
                    current_kwargs = fallback
                    current_iter = retry_fn(fallback)
                    continue
                if raw_chunks and continue_fn is not None and not continuation_attempted:
                    continuation_attempted = True
                    partial = "".join(raw_chunks).rstrip()
                    current_iter = continue_fn(f"{partial} ", current_kwargs)
                    continue
                raise

        full_so_far = "".join(raw_chunks)
        if continue_fn is not None and _looks_truncated(full_so_far, last_done_reason):
            if raw_chunks and not raw_chunks[-1].endswith((" ", "\n")):
                raw_chunks.append(" ")
            if sentence_buffer and not sentence_buffer.endswith((" ", "\n")):
                sentence_buffer += " "
            yield from _consume(continue_fn(full_so_far, current_kwargs))

        if sentence_buffer.strip():
            cleaned_tail = clean_for_speech(sentence_buffer)
            if cleaned_tail:
                yield json.dumps({"type": "sentence", "text": cleaned_tail}) + "\n"

        full_raw = "".join(raw_chunks)
        full_reply = clean_for_speech(full_raw)
        yield (
            json.dumps(
                {
                    "type": "done",
                    "reply": full_reply,
                    "raw_reply": full_raw,
                    "model": selected_model,
                }
            )
            + "\n"
        )
    except Exception as e:
        yield (
            json.dumps(
                {
                    "type": "error",
                    "detail": _format_ollama_error(e, selected_model),
                }
            )
            + "\n"
        )


@app.post("/api/tutor/stream", tags=["tutor"])
def stream_chat_with_tutor(request: TutorChatRequest) -> StreamingResponse:
    """
    Stream tutor sentences as NDJSON so the frontend starts speaking immediately
    after the first complete sentence rather than waiting for the whole answer.
    """
    selected_model, messages, chat_kwargs = _prepare_tutor_call(request)
    client = get_ollama_client()

    try:
        stream_iter = client.chat(
            model=selected_model,
            messages=messages,
            stream=True,
            **chat_kwargs,
        )
    except Exception as e:
        fallback = _build_fallback_kwargs(e, chat_kwargs)
        if fallback is not None:
            chat_kwargs = fallback
            try:
                stream_iter = client.chat(
                    model=selected_model,
                    messages=messages,
                    stream=True,
                    **chat_kwargs,
                )
            except Exception as retry_err:
                raise HTTPException(
                    status_code=503,
                    detail=_format_ollama_error(retry_err, selected_model),
                ) from retry_err
        else:
            raise HTTPException(
                status_code=503,
                detail=_format_ollama_error(e, selected_model),
            ) from e

    retry_fn = lambda kw: client.chat(
        model=selected_model,
        messages=messages,
        stream=True,
        **kw,
    )
    continue_fn = lambda partial, kw: client.chat(
        model=selected_model,
        messages=[
            *messages,
            {"role": "assistant", "content": partial},
            {"role": "user", "content": _CONTINUATION_PROMPT},
        ],
        stream=True,
        **kw,
    )

    return StreamingResponse(
        _ndjson_tutor_stream(
            stream_iter,
            selected_model,
            chat_kwargs=chat_kwargs,
            retry_fn=retry_fn,
            continue_fn=continue_fn,
        ),
        media_type="application/x-ndjson",
    )


# --- Voice STT / TTS Endpoints --------------------------------------------- #


@app.post("/api/stt", tags=["voice"])
async def speech_to_text(file: UploadFile = File(...)) -> dict:
    """
    Transcribe uploaded microphone audio using faster-whisper.
    Returns 501 when faster-whisper is not installed locally.
    """
    suffix = Path(file.filename or "recording.webm").suffix or ".webm"
    temp_path: str | None = None

    try:
        audio_bytes = await file.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")

        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(audio_bytes)
            temp_path = tmp.name

        text = transcribe_audio_file(temp_path)
        return {"text": text, "engine": "faster-whisper"}
    except RuntimeError as e:
        raise HTTPException(status_code=501, detail=str(e)) from e
    finally:
        if temp_path and Path(temp_path).exists():
            Path(temp_path).unlink()


@app.post("/api/tts", tags=["voice"])
def text_to_speech(request: TtsRequest) -> Response:
    """
    Convert speech-ready text into WAV audio via Piper TTS.
    Returns 501 when Piper TTS or PIPER_MODEL_PATH is unavailable.
    """
    cleaned = clean_for_speech(request.text)
    if not cleaned:
        raise HTTPException(status_code=400, detail="Text is empty after speech cleaning.")

    try:
        wav_bytes = synthesize_speech_bytes(cleaned, length_scale=request.length_scale)
    except RuntimeError as e:
        raise HTTPException(status_code=501, detail=str(e)) from e

    return Response(content=wav_bytes, media_type="audio/wav")
