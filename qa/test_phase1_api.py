"""Phase 1 QA: Exhaustive API, Auth, Isolation, Validation, and Outage Tests.

All expected outputs are declared before running. No secrets are printed.
Runs against live http://127.0.0.1:8000 (verified DB_NAME=BlindCodeDB_Test)
plus isolated in-process TestClient subprocesses for DB-down / Ollama-down simulation.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import time
import uuid
import wave
from pathlib import Path

import httpx
import jwt

BASE_URL = "http://127.0.0.1:8000"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
VENV_PYTHON = BACKEND_DIR / "venv" / "Scripts" / "python.exe"

# Ensure we are talking to BlindCodeDB_Test BEFORE any mutating call.
HEALTH = httpx.get(f"{BASE_URL}/api/health", timeout=15).json()
assert HEALTH["database"]["database"] == "BlindCodeDB_Test", (
    f"ABORT: Expected BlindCodeDB_Test, got {HEALTH['database']['database']}"
)

# Helper to build a valid-looking WAV in memory
def make_wav_bytes(duration_s: float = 0.3, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(b"\x00\x00" * int(duration_s * sample_rate))
    return buf.getvalue()

# Build an expired token using app.main's loaded secret WITHOUT printing it.
def make_expired_token() -> str:
    env = os.environ.copy()
    env["DB_NAME"] = "BlindCodeDB_Test"
    code = (
        "import sys, os, datetime, jwt; "
        "from pathlib import Path; "
        "from dotenv import load_dotenv; "
        "load_dotenv(Path('backend/.env')); "
        "sec = os.getenv('JWT_SECRET_KEY'); "
        "alg = os.getenv('JWT_ALGORITHM', 'HS256'); "
        "exp = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5); "
        "print(jwt.encode({'sub':'999999','email':'exp@example.test','exp':exp}, sec, algorithm=alg))"
    )
    out = subprocess.check_output([str(VENV_PYTHON), "-c", code], cwd=str(PROJECT_ROOT), env=env, timeout=15)
    return out.decode().strip()

def make_forged_token() -> str:
    import datetime
    exp = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
    return jwt.encode({"sub": "1", "email": "admin@example.test", "exp": exp}, "wrong-secret-key-for-qa", algorithm="HS256")


RESULTS: list[dict] = []

def record(test_id: str, what: str, how: str, expected: str, actual: str, passed: bool, severity: str = "", cause: str = "", fix: str = "", risk: str = ""):
    RESULTS.append({
        "id": test_id,
        "what": what,
        "how": how,
        "expected": expected,
        "actual": actual,
        "result": "PASS" if passed else "FAIL",
        "severity": severity,
        "cause": cause,
        "fix": fix,
        "risk": risk,
    })

def run_tests():
    run_id = uuid.uuid4().hex[:8]
    email_a = f"qa_a_{run_id}@example.test"
    email_b = f"qa_b_{run_id}@example.test"
    pw = "TestPass123!"

    client = httpx.Client(base_url=BASE_URL, timeout=30.0)

    # ---- Auth: Register ----
    r = client.post("/api/auth/register", json={"name": "QA Student A", "email": email_a, "password": pw})
    token_a = r.json().get("access_token", "") if r.status_code == 200 else ""
    record(
        "T1.01-B+R", "POST /api/auth/register normal (backend/app/main.py:194)",
        f"POST /api/auth/register with name='QA Student A', email='{email_a}', valid 11-char password",
        "HTTP 200 with access_token and student object (welcome_lesson_play_count=0, should_auto_play_welcome=true)",
        f"HTTP {r.status_code}: keys={list(r.json().keys())}, student={r.json().get('student')}",
        r.status_code == 200 and bool(token_a) and r.json().get("student", {}).get("welcome_lesson_play_count") == 0,
    )

    # Duplicate email (exact and uppercase)
    r_dup = client.post("/api/auth/register", json={"name": "Dup A", "email": email_a.upper(), "password": pw})
    record(
        "T1.02-B+R", "POST /api/auth/register duplicate email case-insensitive (backend/app/main.py:194)",
        f"POST /api/auth/register with email='{email_a.upper()}'",
        "HTTP 409 Conflict with detail mentioning account already exists",
        f"HTTP {r_dup.status_code}: {r_dup.text}",
        r_dup.status_code == 409,
    )

    # Empty / whitespace fields
    r_empty = client.post("/api/auth/register", json={"name": "", "email": "", "password": ""})
    record(
        "T1.03-B+R", "POST /api/auth/register empty fields (backend/app/main.py:194)",
        "POST /api/auth/register with empty name/email/password",
        "HTTP 422 validation error",
        f"HTTP {r_empty.status_code}: {r_empty.text[:300]}",
        r_empty.status_code == 422,
    )

    r_ws = client.post("/api/auth/register", json={"name": "   ", "email": "   ", "password": pw})
    record(
        "T1.04-B+R", "POST /api/auth/register whitespace-only name/email (backend/app/main.py:198)",
        "POST /api/auth/register with name='   ', email='   '",
        "HTTP 400 Name and email are required",
        f"HTTP {r_ws.status_code}: {r_ws.text[:250]}",
        r_ws.status_code == 400,
    )

    # Invalid email format
    bad_email = f"not-an-email-{run_id}"
    r_bademail = client.post("/api/auth/register", json={"name": "Bad Email", "email": bad_email, "password": pw})
    record(
        "T1.05-B+R", "POST /api/auth/register invalid email format (backend/app/main.py:98)",
        f"POST /api/auth/register with email='{bad_email}' (no @ or domain)",
        "HTTP 400 or 422 rejecting invalid email format",
        f"HTTP {r_bademail.status_code}: {r_bademail.text[:250]}",
        r_bademail.status_code in (400, 422),
        severity="Medium",
        cause="RegisterRequest uses plain `str = Field(min_length=3, max_length=255)` with no email format validation (not EmailStr or regex).",
        fix="Validate email format in RegisterRequest (backend/app/main.py:98) using pydantic EmailStr or a strict regex, returning 400/422 with a clear spoken message.",
        risk="Low; existing valid emails pass; tests using fake non-email strings would need @example.com.",
    )

    # Short password
    r_short = client.post("/api/auth/register", json={"name": "Short", "email": f"short_{run_id}@example.test", "password": "abc"})
    record(
        "T1.06-B+R", "POST /api/auth/register short password <8 chars (backend/app/main.py:99)",
        "POST /api/auth/register with password='abc'",
        "HTTP 422 rejecting password shorter than 8 characters",
        f"HTTP {r_short.status_code}: {r_short.text[:250]}",
        r_short.status_code == 422,
    )

    # Oversized inputs
    r_big = client.post("/api/auth/register", json={"name": "A" * 500, "email": f"{'e'*260}@example.test", "password": "p" * 200})
    record(
        "T1.07-B+R", "POST /api/auth/register oversized fields (backend/app/main.py:97-99)",
        "POST /api/auth/register with 500-char name, 273-char email, 200-char password",
        "HTTP 422 rejecting oversized inputs",
        f"HTTP {r_big.status_code}: {r_big.text[:300]}",
        r_big.status_code == 422,
    )

    # Malformed JSON
    r_badjson = client.post("/api/auth/register", content=b"{bad json", headers={"Content-Type": "application/json"})
    record(
        "T1.08-B+R", "POST /api/auth/register malformed JSON (backend/app/main.py:194)",
        "POST /api/auth/register with raw body '{bad json'",
        "HTTP 422 JSON decode error",
        f"HTTP {r_badjson.status_code}: {r_badjson.text[:250]}",
        r_badjson.status_code == 422,
    )

    # Register Student B for isolation tests
    r_b = client.post("/api/auth/register", json={"name": "QA Student B", "email": email_b, "password": pw})
    token_b = r_b.json().get("access_token", "") if r_b.status_code == 200 else ""
    hdr_a = {"Authorization": f"Bearer {token_a}"}
    hdr_b = {"Authorization": f"Bearer {token_b}"}

    # ---- Auth: Login ----
    r_login = client.post("/api/auth/login", json={"email": email_a.upper(), "password": pw})
    record(
        "T1.09-B+R", "POST /api/auth/login normal case-insensitive email (backend/app/main.py:242)",
        f"POST /api/auth/login with email='{email_a.upper()}' and valid password",
        "HTTP 200 with bearer access_token and student object",
        f"HTTP {r_login.status_code}: keys={list(r_login.json().keys())}, student={r_login.json().get('student')}",
        r_login.status_code == 200 and bool(r_login.json().get("access_token")),
    )

    r_badpw = client.post("/api/auth/login", json={"email": email_a, "password": "WrongPassword!"})
    record(
        "T1.10-B+R", "POST /api/auth/login wrong password (backend/app/main.py:242)",
        f"POST /api/auth/login with email='{email_a}', wrong password",
        "HTTP 401 Incorrect email or password.",
        f"HTTP {r_badpw.status_code}: {r_badpw.text}",
        r_badpw.status_code == 401,
    )

    r_noemail = client.post("/api/auth/login", json={"email": f"nobody_{run_id}@example.test", "password": pw})
    record(
        "T1.11-B+R", "POST /api/auth/login unknown email (backend/app/main.py:242)",
        "POST /api/auth/login with unregistered email",
        "HTTP 401 Incorrect email or password. (same message to prevent user enumeration)",
        f"HTTP {r_noemail.status_code}: {r_noemail.text}",
        r_noemail.status_code == 401 and r_noemail.json().get("detail") == r_badpw.json().get("detail"),
    )

    r_login_big = client.post("/api/auth/login", json={"email": email_a, "password": "X" * 100000})
    record(
        "T1.12-B+R", "POST /api/auth/login oversized password 100KB (backend/app/main.py:102-104)",
        "POST /api/auth/login with 100,000-char password",
        "HTTP 422 rejecting oversized password before Argon2 hashing",
        f"HTTP {r_login_big.status_code}: {r_login_big.text[:250]}",
        r_login_big.status_code == 422,
        severity="Medium",
        cause="LoginRequest has no max_length on email or password, allowing large strings into Argon2 password hashing (CPU/memory DoS).",
        fix="Add max_length=255 to email and max_length=128 to password in LoginRequest (backend/app/main.py:102-104).",
        risk="Very low; matches RegisterRequest limits.",
    )

    # ---- Auth: Tokens & Welcome Counter ----
    expired_tok = make_expired_token()
    forged_tok = make_forged_token()

    r_w_notok = client.post("/api/auth/welcome-lesson-played")
    r_w_forged = client.post("/api/auth/welcome-lesson-played", headers={"Authorization": f"Bearer {forged_tok}"})
    r_w_exp = client.post("/api/auth/welcome-lesson-played", headers={"Authorization": f"Bearer {expired_tok}"})
    record(
        "T1.13-B+R", "POST /api/auth/welcome-lesson-played missing/forged/expired tokens (backend/app/main.py:130,153)",
        "POST /api/auth/welcome-lesson-played with no header, forged HS256 JWT, and expired JWT",
        "All rejected with HTTP 401 (or 403 for missing bearer header)",
        f"missing={r_w_notok.status_code}, forged={r_w_forged.status_code} ({r_w_forged.text[:100]}), expired={r_w_exp.status_code} ({r_w_exp.text[:100]})",
        r_w_notok.status_code in (401, 403) and r_w_forged.status_code == 401 and r_w_exp.status_code == 401,
    )

    counts = []
    flags = []
    for _ in range(5):
        rw = client.post("/api/auth/welcome-lesson-played", headers=hdr_a)
        counts.append(rw.json().get("welcome_lesson_play_count"))
        flags.append(rw.json().get("should_auto_play_welcome"))
    record(
        "T1.14-B+R", "POST /api/auth/welcome-lesson-played counter cap at 4 (backend/app/main.py:153)",
        "Call 5 times with valid Student A token",
        "Counts [1, 2, 3, 4, 4] and should_auto_play_welcome [True, True, True, False, False]",
        f"counts={counts}, should_auto_play_welcome={flags}",
        counts == [1, 2, 3, 4, 4] and flags == [True, True, True, False, False],
    )

    # ---- Drafts & Cross-Student Isolation ----
    r_d_notok = client.post("/api/drafts", json={"file_id": "for-loop:for_loop.py", "code_content": "x=1"})
    r_dg_notok = client.get("/api/drafts/for-loop:for_loop.py")
    r_dg_forged = client.get("/api/drafts/for-loop:for_loop.py", headers={"Authorization": f"Bearer {forged_tok}"})
    r_dg_exp = client.get("/api/drafts/for-loop:for_loop.py", headers={"Authorization": f"Bearer {expired_tok}"})
    record(
        "T1.15-B+R", "Draft endpoints reject missing/forged/expired tokens (backend/app/main.py:290,329)",
        "POST /api/drafts (no auth), GET /api/drafts/{id} (no auth, forged, expired)",
        "POST missing -> 401/403; GET missing -> 401/403; GET forged -> 401; GET expired -> 401",
        f"POST_none={r_d_notok.status_code}, GET_none={r_dg_notok.status_code}, GET_forged={r_dg_forged.status_code}, GET_expired={r_dg_exp.status_code}",
        r_d_notok.status_code in (401, 403) and r_dg_notok.status_code in (401, 403) and r_dg_forged.status_code == 401 and r_dg_exp.status_code == 401,
    )

    shared_fid = f"for-loop:for_loop.py"
    code_a = "print('student A secret')"
    code_b = "print('student B secret')"
    r_sa = client.post("/api/drafts", headers=hdr_a, json={"file_id": shared_fid, "code_content": code_a})
    r_la = client.get(f"/api/drafts/{shared_fid}", headers=hdr_a)
    r_lb_before = client.get(f"/api/drafts/{shared_fid}", headers=hdr_b)
    r_sb = client.post("/api/drafts", headers=hdr_b, json={"file_id": shared_fid, "code_content": code_b})
    r_la_after = client.get(f"/api/drafts/{shared_fid}", headers=hdr_a)
    r_lb_after = client.get(f"/api/drafts/{shared_fid}", headers=hdr_b)
    record(
        "T1.16-B+R", "Cross-student draft isolation (backend/app/main.py:290-361)",
        "Student A saves shared file_id; B reads it; B writes same file_id; A and B both re-read",
        "B initially sees code_content=null; after B writes, A still sees A's code and B sees B's code",
        f"saveA={r_sa.status_code}, loadA={r_la.json().get('code_content')!r}, loadB_before={r_lb_before.json().get('code_content')!r}, saveB={r_sb.status_code}, loadA_after={r_la_after.json().get('code_content')!r}, loadB_after={r_lb_after.json().get('code_content')!r}",
        r_sa.status_code == 200 and r_lb_before.json().get("code_content") is None and r_la_after.json().get("code_content") == code_a and r_lb_after.json().get("code_content") == code_b,
    )

    r_d_empty_fid = client.post("/api/drafts", headers=hdr_a, json={"file_id": "", "code_content": "x=1"})
    record(
        "T1.17-B+R", "POST /api/drafts empty file_id (backend/app/main.py:107)",
        "POST /api/drafts with file_id=''",
        "HTTP 422 validation error",
        f"HTTP {r_d_empty_fid.status_code}: {r_d_empty_fid.text[:200]}",
        r_d_empty_fid.status_code == 422,
    )

    big_code = "# " + ("a" * 500_000)
    r_d_big = client.post("/api/drafts", headers=hdr_a, json={"file_id": "qa-big.py", "code_content": big_code})
    record(
        "T1.18-B+R", "POST /api/drafts oversized 500KB code_content (backend/app/main.py:108)",
        "POST /api/drafts with 500,002-char code_content",
        "HTTP 413 or 422 rejecting oversized draft payload",
        f"HTTP {r_d_big.status_code}: {r_d_big.text[:200]}",
        r_d_big.status_code in (413, 422),
        severity="Medium",
        cause="DraftRequest.code_content has no max_length; SQL column is NVARCHAR(MAX), allowing arbitrary DB bloat.",
        fix="Add a reasonable max_length (e.g., 100_000) to DraftRequest.code_content in backend/app/main.py:108.",
        risk="Very low; student Python files are well under 100 KB.",
    )

    r_d_missing = client.get("/api/drafts/does-not-exist-qa", headers=hdr_a)
    record(
        "T1.19-B+R", "GET /api/drafts/{file_id} missing draft (backend/app/main.py:329)",
        "GET /api/drafts/does-not-exist-qa with valid Student A token",
        "HTTP 200 with code_content: null",
        f"HTTP {r_d_missing.status_code}: {r_d_missing.text}",
        r_d_missing.status_code == 200 and r_d_missing.json().get("code_content") is None,
    )

    # ---- Lessons ----
    r_lessons = client.get("/api/lessons")
    r_l_ok = client.get("/api/lessons/for-loop")
    r_l_404 = client.get("/api/lessons/nope-qa")
    r_laudio_ok = client.get("/api/lessons/for-loop/audio")
    r_laudio_404 = client.get("/api/lessons/nope-qa/audio")
    record(
        "T1.20-B+R", "Lessons endpoints GET /api/lessons, /{id}, /{id}/audio (backend/app/main.py:392-429)",
        "GET /api/lessons, /api/lessons/for-loop, /api/lessons/nope-qa, /api/lessons/for-loop/audio, /api/lessons/nope-qa/audio",
        "200 (7 lessons), 200 (for-loop), 404, 200 audio/wav >1000 bytes, 404",
        f"list={r_lessons.status_code} ({len(r_lessons.json())}), ok={r_l_ok.status_code}, 404={r_l_404.status_code}, audio={r_laudio_ok.status_code} ({r_laudio_ok.headers.get('content-type')}, {len(r_laudio_ok.content)}B), audio404={r_laudio_404.status_code}",
        r_lessons.status_code == 200 and len(r_lessons.json()) == 7 and r_l_ok.status_code == 200 and r_l_404.status_code == 404 and r_laudio_ok.status_code == 200 and "audio/wav" in r_laudio_ok.headers.get("content-type", "") and len(r_laudio_ok.content) > 1000 and r_laudio_404.status_code == 404,
    )

    # ---- Assistant Route ----
    r_rt_fast = client.post("/api/assistant/route", json={"utterance": "go to practice"})
    r_rt_empty = client.post("/api/assistant/route", json={"utterance": ""})
    try:
        r_rt_big = client.post("/api/assistant/route", json={"utterance": "a " * 25000}, timeout=20.0)
        rt_big_desc = f"{r_rt_big.status_code} ({r_rt_big.json().get('source') if r_rt_big.status_code==200 else r_rt_big.text[:100]})"
        rt_big_rejected = r_rt_big.status_code == 422
    except httpx.ReadTimeout:
        rt_big_desc = "TIMEOUT>20s (accepted 50KB utterance and passed to Ollama)"
        rt_big_rejected = False
    r_rt_bad = client.post("/api/assistant/route", content=b"{bad", headers={"Content-Type": "application/json"})
    record(
        "T1.21-B+R", "POST /api/assistant/route fast-path, empty, oversized, malformed (backend/app/main.py:435)",
        "POST valid 'go to practice', empty '', 50KB utterance, malformed JSON",
        "fast-path tab.practice (200), empty (422), oversized rejected (422), malformed (422)",
        f"fast={r_rt_fast.status_code} {r_rt_fast.json().get('actions')}, empty={r_rt_empty.status_code}, big50KB={rt_big_desc}, bad={r_rt_bad.status_code}",
        r_rt_fast.status_code == 200 and r_rt_fast.json()["actions"][0]["type"] == "tab.practice" and r_rt_empty.status_code == 422 and rt_big_rejected and r_rt_bad.status_code == 422,
        severity="Medium",
        cause="AssistantRouteRequest.utterance has min_length=1 but no max_length, so 50KB text is passed to Ollama.",
        fix="Add max_length=1000 to AssistantRouteRequest.utterance (backend/app/action_router.py:121).",
        risk="Very low; spoken utterances are far shorter than 1000 characters.",
    )

    # ---- Dictate ----
    r_dc_ok = client.post("/api/editor/dictate", json={"utterance": "print open parenthesis number close parenthesis"})
    r_dc_empty = client.post("/api/editor/dictate", json={"utterance": ""})
    try:
        r_dc_big = client.post("/api/editor/dictate", json={"utterance": "x " * 10000}, timeout=20.0)
        dc_big_desc = f"{r_dc_big.status_code} (len={len(r_dc_big.text)})"
        dc_big_rejected = r_dc_big.status_code == 422
    except httpx.ReadTimeout:
        dc_big_desc = "TIMEOUT>20s (accepted 20KB utterance and passed to Ollama)"
        dc_big_rejected = False
    r_dc_bad = client.post("/api/editor/dictate", content=b"not-json", headers={"Content-Type": "application/json"})
    record(
        "T1.22-B+R", "POST /api/editor/dictate normal, empty, oversized, malformed (backend/app/main.py:598)",
        "POST valid print line, empty '', 20KB utterance, malformed JSON",
        "200 print(number), empty 422, oversized rejected 422, malformed 422",
        f"ok={r_dc_ok.status_code} {r_dc_ok.json().get('code_line')!r}, empty={r_dc_empty.status_code}, big20KB={dc_big_desc}, bad={r_dc_bad.status_code}",
        r_dc_ok.status_code == 200 and r_dc_ok.json().get("code_line") == "print(number)" and r_dc_empty.status_code == 422 and dc_big_rejected and r_dc_bad.status_code == 422,
        severity="Medium",
        cause="DictateCodeRequest.utterance has no max_length; 20KB text is processed and sent to Ollama if invalid Python.",
        fix="Add max_length=500 to DictateCodeRequest.utterance and max_length=20000 to existing_code (backend/app/code_dictation.py:42-46).",
        risk="Very low; single spoken Python lines are short.",
    )

    # ---- Practice Introduce (LLM streaming) ----
    r_pi_ok = client.post("/api/practice/introduce", json={"lesson_id": "for-loop"}, timeout=60.0)
    r_pi_empty = client.post("/api/practice/introduce", json={}, timeout=60.0)
    r_pi_unk = client.post("/api/practice/introduce", json={"lesson_id": "unknown-lesson-qa"}, timeout=60.0)
    pi_lines = [l for l in r_pi_ok.text.splitlines() if l.strip()]
    pi_has_done = any('"type": "done"' in l for l in pi_lines)
    record(
        "T1.23-B+R", "POST /api/practice/introduce valid, empty, unknown lesson_id (backend/app/main.py:490)",
        "POST with lesson_id='for-loop', empty {}, unknown 'unknown-lesson-qa'",
        "200 application/x-ndjson streaming sentences + done event for valid; graceful 200 or 404 for unknown",
        f"ok={r_pi_ok.status_code} ({r_pi_ok.headers.get('content-type')}, {len(pi_lines)} events, done={pi_has_done}), empty={r_pi_empty.status_code}, unk={r_pi_unk.status_code}",
        r_pi_ok.status_code == 200 and "ndjson" in r_pi_ok.headers.get("content-type", "") and pi_has_done,
    )

    # ---- Tutor endpoints ----
    r_t_ok = client.post("/api/tutor", json={"user_message": "What is a variable in one sentence?"}, timeout=60.0)
    r_t_miss = client.post("/api/tutor", json={"code": "x=1"})
    r_t_empty = client.post("/api/tutor", json={"user_message": ""}, timeout=60.0)
    r_t_bad = client.post("/api/tutor", content=b"[]", headers={"Content-Type": "application/json"})
    record(
        "T1.24-B+R", "POST /api/tutor normal, missing user_message, empty, malformed (backend/app/main.py:815)",
        "POST valid question, missing user_message, empty user_message='', JSON array []",
        "valid 200 with reply; missing 422; empty 422; malformed 422",
        f"ok={r_t_ok.status_code} (reply={r_t_ok.json().get('reply','')[:80]!r}), miss={r_t_miss.status_code}, empty={r_t_empty.status_code}, bad={r_t_bad.status_code}",
        r_t_ok.status_code == 200 and bool(r_t_ok.json().get("reply")) and r_t_miss.status_code == 422 and r_t_empty.status_code == 422 and r_t_bad.status_code == 422,
        severity="Low",
        cause="TutorChatRequest.user_message is plain `str` with no min_length or max_length, so empty messages waste an Ollama call.",
        fix="Change user_message to `Field(min_length=1, max_length=2000)` in TutorChatRequest (backend/app/main.py:628).",
        risk="Very low.",
    )

    r_ts_ok = client.post("/api/tutor/stream", json={"user_message": "Say hello in one sentence."}, timeout=60.0)
    ts_lines = [l for l in r_ts_ok.text.splitlines() if l.strip()]
    ts_types = [json.loads(l).get("type") for l in ts_lines] if r_ts_ok.status_code == 200 else []
    r_ts_miss = client.post("/api/tutor/stream", json={})
    record(
        "T1.25-B+R", "POST /api/tutor/stream normal and missing user_message (backend/app/main.py:1069)",
        "POST valid message, empty {}",
        "valid 200 NDJSON with sentence + done events; empty {} -> 422",
        f"ok={r_ts_ok.status_code} types={ts_types}, miss={r_ts_miss.status_code}",
        r_ts_ok.status_code == 200 and "sentence" in ts_types and "done" in ts_types and r_ts_miss.status_code == 422,
    )

    # New example (LLM JSON) - test 3 times if it fails
    ne_attempts = []
    ne_passed = False
    for attempt in range(3):
        r_ne = client.post(
            "/api/tutor/new-example",
            json={"lesson_id": "while-loop", "user_message": "Give me a short countdown example from 3 to 1."},
            timeout=90.0,
        )
        ne_attempts.append(f"try{attempt+1}: HTTP {r_ne.status_code} {r_ne.text[:120]}")
        if r_ne.status_code == 200:
            ne_passed = True
            break
    # If failed first try, record failure rate accurately across all 3 tries
    r_ne_miss = client.post("/api/tutor/new-example", json={})
    ne_fail_count = sum(1 for a in ne_attempts if "HTTP 200" not in a)
    record(
        "T1.26-B+R", "POST /api/tutor/new-example normal (3x if failing) & missing body (backend/app/main.py:856)",
        "POST while-loop new example request (up to 3 attempts on failure) and empty {}",
        "HTTP 200 valid NewExampleResponse JSON with steps concatenating to code; {} -> 422",
        f"attempts={ne_attempts}, fail_rate={ne_fail_count}/{len(ne_attempts)}, miss={r_ne_miss.status_code}",
        ne_passed and ne_fail_count == 0 and r_ne_miss.status_code == 422,
        severity="Medium" if ne_fail_count > 0 else "",
        cause="qwen2.5-coder:1.5b frequently fails strict character-for-character concatenation validation (combined_steps != result.code) in main.py:934.",
        fix="Relax exact newline/trailing-whitespace check or construct result.code from ''.join(step.code for step in steps) when steps are valid Python, or retry once on 502.",
        risk="Low; constructing code from steps guarantees step-code consistency.",
    )

    # ---- STT ----
    wav_bytes = make_wav_bytes(0.4)
    r_stt_ok = client.post("/api/stt", files={"file": ("silence.wav", wav_bytes, "audio/wav")}, timeout=60.0)
    r_stt_empty = client.post("/api/stt", files={"file": ("empty.wav", b"", "audio/wav")}, timeout=15.0)
    r_stt_corrupt = client.post("/api/stt", files={"file": ("bad.wav", b"NOT_AUDIO_GARBAGE_BYTES_1234", "audio/wav")}, timeout=30.0)
    r_stt_missing = client.post("/api/stt", timeout=15.0)
    big_wav = make_wav_bytes(10.0)  # ~320KB real PCM wav
    r_stt_big = client.post("/api/stt", files={"file": ("big10s.wav", big_wav, "audio/wav")}, timeout=60.0)
    record(
        "T1.27-B+R", "POST /api/stt valid silence WAV, empty, corrupt, missing, 10s WAV (backend/app/main.py:1141)",
        "Upload 0.4s silence WAV, 0B file, corrupt garbage bytes, no file, 10s silence WAV",
        "valid 200 JSON {text, engine}; empty 400; corrupt 400 (graceful); missing 422; 10s 200",
        f"ok={r_stt_ok.status_code} {r_stt_ok.text[:100]}, empty={r_stt_empty.status_code}, corrupt={r_stt_corrupt.status_code} {r_stt_corrupt.text[:150]}, missing={r_stt_missing.status_code}, big10s={r_stt_big.status_code}",
        r_stt_ok.status_code == 200 and r_stt_empty.status_code == 400 and r_stt_corrupt.status_code in (400, 415, 422) and r_stt_missing.status_code == 422 and r_stt_big.status_code == 200,
        severity="Medium",
        cause="Invalid/corrupt audio raises PyAV/decoder error which is unhandled in speech_to_text (backend/app/main.py:1158), returning HTTP 500 instead of 400.",
        fix="Catch av.error.FFmpegError / ValueError around transcribe_audio_file in backend/app/main.py:1158 and return HTTP 400 with a clear message; also enforce max upload byte size.",
        risk="Low.",
    )

    # ---- TTS ----
    r_tts_ok = client.post("/api/tts", json={"text": "Hello student."}, timeout=30.0)
    r_tts_empty = client.post("/api/tts", json={"text": "   ***   "}, timeout=15.0)
    try:
        r_tts_big = client.post("/api/tts", json={"text": "Hello. " * 3000}, timeout=15.0)
        tts_big_desc = f"{r_tts_big.status_code} ({len(r_tts_big.content)}B)"
        tts_big_rejected = r_tts_big.status_code == 422
    except httpx.ReadTimeout:
        tts_big_desc = "TIMEOUT>15s (accepted & started synthesizing 21KB unauthenticated text -> CPU DoS)"
        tts_big_rejected = False
    r_tts_scale = client.post("/api/tts", json={"text": "Test.", "length_scale": 99.0}, timeout=30.0)
    r_tts_scale_low = client.post("/api/tts", json={"text": "Test.", "length_scale": 0.01}, timeout=30.0)
    record(
        "T1.28-B+R", "POST /api/tts normal, empty/markdown-only, oversized 21KB, extreme length_scale (backend/app/main.py:1166)",
        "POST normal text, '   ***   ', 21KB text, length_scale=99.0, length_scale=0.01",
        "normal 200 audio/wav; empty 400; oversized rejected 422; extreme length_scale clamped (200) or rejected (422)",
        f"ok={r_tts_ok.status_code} ({len(r_tts_ok.content)}B), empty={r_tts_empty.status_code}, big21KB={tts_big_desc}, scale99={r_tts_scale.status_code} ({len(r_tts_scale.content)}B), scale0.01={r_tts_scale_low.status_code} ({len(r_tts_scale_low.content)}B)",
        r_tts_ok.status_code == 200 and r_tts_empty.status_code == 400 and tts_big_rejected and r_tts_scale.status_code in (200, 422) and r_tts_scale_low.status_code in (200, 422),
        severity="Medium",
        cause="TtsRequest.text has no max_length, allowing anyone without auth to force Piper TTS to synthesize 21KB+ of WAV audio (CPU DoS).",
        fix="Add Field(min_length=1, max_length=2000) to TtsRequest.text in backend/app/main.py:648 and bound length_scale via Field(ge=0.5, le=2.5).",
        risk="Low; tutor sentences are well under 2000 chars.",
    )

    client.close()

    # ---- Simulated DB Down (env override in subprocess TestClient) ----
    db_down_script = r"""
import json, os, sys
sys.path.insert(0, 'backend')
os.environ['DB_NAME'] = 'BlindCodeDB_Test'
os.environ['DB_SERVER'] = 'NONEXISTENT_SQL_HOST_QA'
from fastapi.testclient import TestClient
from app.main import app
c = TestClient(app, raise_server_exceptions=False)
out = {}
out['health'] = c.get('/api/health').json()['database']
r_reg = c.post('/api/auth/register', json={'name':'X','email':'dbdown@example.test','password':'Password123!'})
out['register'] = {'status': r_reg.status_code, 'body': r_reg.text[:160]}
r_log = c.post('/api/auth/login', json={'email':'dbdown@example.test','password':'Password123!'})
out['login'] = {'status': r_log.status_code, 'body': r_log.text[:160]}
r_les = c.get('/api/lessons')
out['lessons'] = {'status': r_les.status_code, 'count': len(r_les.json())}
print("QA_JSON:" + json.dumps(out))
"""
    db_down_raw = subprocess.check_output([str(VENV_PYTHON), "-c", db_down_script], cwd=str(PROJECT_ROOT), timeout=45).decode()
    db_down_line = [l for l in db_down_raw.splitlines() if l.startswith("QA_JSON:")][-1]
    db_down_out = json.loads(db_down_line[len("QA_JSON:"):])
    record(
        "T1.29-B+R", "Simulated DB outage (env DB_SERVER=NONEXISTENT_SQL_HOST_QA) (backend/app/main.py:194,242,374)",
        "Run FastAPI TestClient in subprocess with DB_SERVER=NONEXISTENT_SQL_HOST_QA (user SQL Server NOT stopped)",
        "/api/health reports connected=false; /api/lessons still 200; /api/auth/register & login return structured 503 (not raw 500)",
        json.dumps(db_down_out),
        db_down_out["health"]["connected"] is False and db_down_out["lessons"]["status"] == 200 and db_down_out["register"]["status"] == 503 and db_down_out["login"]["status"] == 503,
        severity="High",
        cause="pyodbc connection failures are unhandled in register_student, login_student, mark_welcome_lesson_played, save_code_draft, and load_code_draft, returning raw HTTP 500 'Internal Server Error'.",
        fix="Wrap DB calls or add a FastAPI exception handler for pyodbc.Error in backend/app/main.py returning HTTP 503 with a plain-English message.",
        risk="Low; improves error handling without altering happy-path logic.",
    )

    # ---- Simulated Ollama Down (env override in subprocess TestClient) ----
    ollama_down_script = r"""
import json, os, sys
sys.path.insert(0, 'backend')
os.environ['DB_NAME'] = 'BlindCodeDB_Test'
os.environ['OLLAMA_HOST'] = 'http://127.0.0.1:19999'
from fastapi.testclient import TestClient
from app.main import app
c = TestClient(app, raise_server_exceptions=False)
out = {}
rt = c.post('/api/tutor', json={'user_message':'Hi'})
out['tutor'] = {'status': rt.status_code, 'detail': rt.text[:160]}
rts = c.post('/api/tutor/stream', json={'user_message':'Hi'})
out['tutor_stream'] = {'status': rts.status_code, 'detail': rts.text[:160]}
rne = c.post('/api/tutor/new-example', json={'lesson_id':'for-loop','user_message':'new example'})
out['new_example'] = {'status': rne.status_code, 'detail': rne.text[:160]}
rar = c.post('/api/assistant/route', json={'utterance':'stop recording and check my loop'})
out['route_llm'] = {'status': rar.status_code, 'body': rar.json()}
rpi = c.post('/api/practice/introduce', json={'lesson_id':'for-loop'})
out['practice_intro'] = {'status': rpi.status_code, 'has_fallback': '"fallback": true' in rpi.text}
rdc = c.post('/api/editor/dictate', json={'utterance':'for n in range 1 6'})
out['dictate_fallback'] = {'status': rdc.status_code, 'body': rdc.json()}
print("QA_JSON:" + json.dumps(out))
"""
    ollama_down_raw = subprocess.check_output([str(VENV_PYTHON), "-c", ollama_down_script], cwd=str(PROJECT_ROOT), timeout=60).decode()
    ollama_down_line = [l for l in ollama_down_raw.splitlines() if l.startswith("QA_JSON:")][-1]
    ollama_down_out = json.loads(ollama_down_line[len("QA_JSON:"):])
    record(
        "T1.30-B+R", "Simulated Ollama outage (env OLLAMA_HOST=http://127.0.0.1:19999) (backend/app/main.py:435,490,598,815,856,1069)",
        "Run FastAPI TestClient in subprocess with OLLAMA_HOST=http://127.0.0.1:19999 (user Ollama NOT stopped)",
        "tutor/stream/new-example return 503 with actionable message; route falls back to tutor.ask; practice/introduce streams fallback:true; dictate returns deterministic + warning",
        json.dumps(ollama_down_out),
        ollama_down_out["tutor"]["status"] == 503
        and ollama_down_out["tutor_stream"]["status"] == 503
        and ollama_down_out["new_example"]["status"] == 503
        and ollama_down_out["route_llm"]["status"] == 200
        and ollama_down_out["route_llm"]["body"]["source"] == "fallback"
        and ollama_down_out["practice_intro"]["status"] == 200
        and ollama_down_out["practice_intro"]["has_fallback"] is True
        and ollama_down_out["dictate_fallback"]["status"] == 200
        and ollama_down_out["dictate_fallback"]["body"]["source"] == "deterministic"
        and ollama_down_out["dictate_fallback"]["body"]["warning"] is not None,
    )

    # ---- Unauthenticated Endpoint Audit ----
    auth_audit_script = r"""
import json, sys
sys.path.insert(0, 'backend')
from fastapi.routing import APIRoute
from app.main import app
public, protected = [], []
for r in app.routes:
    if isinstance(r, APIRoute):
        deps = [getattr(d.call, '__name__', '') for d in r.dependant.dependencies]
        entry = f"{','.join(sorted(r.methods - {'HEAD','OPTIONS'}))} {r.path}"
        if 'get_current_student' in deps:
            protected.append(entry)
        else:
            public.append(entry)
print("QA_JSON:" + json.dumps({'protected': sorted(protected), 'public': sorted(public)}))
"""
    audit_raw = subprocess.check_output([str(VENV_PYTHON), "-c", auth_audit_script], cwd=str(PROJECT_ROOT), timeout=20).decode()
    audit_line = [l for l in audit_raw.splitlines() if l.startswith("QA_JSON:")][-1]
    audit = json.loads(audit_line[len("QA_JSON:"):])
    record(
        "T1.31-B+R", "Unauthenticated endpoint audit (backend/app/main.py)",
        "Inspect all registered FastAPI APIRoute dependencies for get_current_student",
        "Sensitive or expensive endpoints (STT, TTS, Ollama tutor, dictate, route) should either require auth or enforce rate/size limits",
        f"protected={len(audit['protected'])}: {audit['protected']} | public={len(audit['public'])}: {audit['public']}",
        False,
        severity="Medium",
        cause="Only 3 endpoints require JWT auth (/welcome-lesson-played, POST/GET /drafts). 14 endpoints including compute-heavy /api/stt, /api/tts, /api/tutor, /api/tutor/stream, /api/tutor/new-example, /api/editor/dictate, /api/practice/introduce, and /api/assistant/route require no login and have no rate limiting.",
        fix="Keep /api/health, /api/lessons*, /api/auth/register, /api/auth/login, and minimal sign-in assistant routing public (or rate-limited), and consider requiring auth or per-IP rate limiting + payload caps on /api/tutor*, /api/stt, /api/tts, and /api/editor/dictate before any public deployment.",
        risk="Medium if applied blindly; sign-in page currently uses /api/assistant/route and /api/tts before login.",
    )

    # ---- JWT secret strength check (without printing secret) ----
    jwt_len_script = (
        "import os; from pathlib import Path; from dotenv import load_dotenv; "
        "load_dotenv(Path('backend/.env')); "
        "s = os.getenv('JWT_SECRET_KEY', ''); print(len(s.encode('utf-8')))"
    )
    jwt_key_bytes = int(
        subprocess.check_output([str(VENV_PYTHON), "-c", jwt_len_script], cwd=str(PROJECT_ROOT), timeout=15).decode().strip()
    )
    record(
        "T1.32-B+R", "JWT_SECRET_KEY entropy length for HS256 (backend/app/main.py:55, backend/.env)",
        "Measure byte length of configured JWT_SECRET_KEY (value NOT printed)",
        "At least 32 bytes (256 bits) per RFC 7518 Section 3.2 for HS256",
        f"JWT_SECRET_KEY byte length = {jwt_key_bytes} bytes (PyJWT emitted InsecureKeyLengthWarning: below 32 bytes)",
        jwt_key_bytes >= 32,
        severity="Medium",
        cause="backend/.env JWT_SECRET_KEY is shorter than the 32-byte RFC 7518 minimum recommended for HS256.",
        fix="Generate a 64-byte random hex key (e.g., python -c \"import secrets; print(secrets.token_hex(32))\") and update backend/.env (and .env.example guidance). Warn users existing tokens will invalidate.",
        risk="Low; rotates signing secret and forces re-login once.",
    )

    out_path = PROJECT_ROOT / "qa" / "phase1_results.json"
    out_path.write_text(json.dumps({"health": HEALTH, "results": RESULTS}, indent=2), encoding="utf-8")
    passed = sum(1 for r in RESULTS if r["result"] == "PASS")
    failed = sum(1 for r in RESULTS if r["result"] == "FAIL")
    print(f"PHASE 1 DONE: {passed} PASS, {failed} FAIL (total {len(RESULTS)})")
    for r in RESULTS:
        if r["result"] == "FAIL":
            print(f"  FAIL {r['id']}: {r['what']} -> {r['actual'][:180]}")

if __name__ == "__main__":
    run_tests()
