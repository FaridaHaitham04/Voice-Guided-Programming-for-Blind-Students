# BlindCode Full QA Report (ITCS-GP26-51)

- **Branch:** `Testing` (created from `main` at commit `7895563a9a1b70fe21840d5652faf86dfe61f6d4`)
- **Database used:** `BlindCodeDB_Test` on `.\SQLEXPRESS01` (production `BlindCodeDB` untouched)
- **LLM runtime:** Ollama `qwen2.5-coder:1.5b` ran on **100% CPU** (`OLLAMA_NUM_GPU=0`, `1.2 GB`, `4096` context) across every LLM phase
- **Voice engines:** `faster-whisper base.en` (CPU/int8) & `Piper en_US-lessac-medium` (`length_scale=1.28`)
- **Browsers:** Google Chrome `159.0.8154.108` & Microsoft Edge `159.0.4402.78` (fresh temporary profiles, no relaxed autoplay/permissions except synthetic fake-mic in `T6.02`)
- **Application code changes made:** **None** (all QA artifacts are strictly under `qa/`)

---

## 1. Five-Line Verdicts — Can a Beginner Finish Lesson 1 Alone Today?

### Blind Student (`B` — keyboard & voice only, no screen reader)
1. **No — a blind beginner cannot finish Lesson 1 alone today.**
2. Sign-in and sign-up pages are completely silent (`0` spoken feedback), password typing leaks clear-text chars onto the screen while speaking nothing, and switching lessons or clicking `Run` produces **zero spoken output** (`aria-live` only).
3. Spoken code dictation drops to **67.1%** exact accuracy (and **0/9** inside quoted strings), while the LLM fallback silently fixes missing quotes/parens without warning and adds bogus 4-space indents (`3/3` runs).
4. Whisper misheard `"stop"` as `"Top."` and the router played audio instead (`3/3` runs), `Escape` fails to cancel in-flight `/api/assistant/route` and `/api/stt`, and the AI Tutor passed only **1/20** responses on manual Python/pedagogy review.
5. Lesson 1's audio/script also cite shifted line numbers (`line 2`/`3` vs `1`/`2`) and tell the student to edit starter code in an empty editor.

### Regular User (`R` — mouse, keyboard & screen)
1. **Partially — a sighted beginner can finish Lesson 1 by typing if they stay inside Lesson 1, but will hit serious friction.**
2. Opening all 7 lessons overflows the tab bar behind the AI Tutor sidebar at `1366×768`, completely hiding the **`Run` button** under the speed dropdown (`5R-03`, Chrome & Edge), and reloading the page logs them out (`5R-04`).
3. At `800×600` and `200%` zoom, `min-width: 1020px` clips the AI Tutor panel, audio restart icon, and editor area (`5R-09`, `5R-10`).
4. The code runner silently produces **wrong output on 17/60 programs** (e.g., `if`/`else` runs both branches, `1 == "1"` is true, missing colons/undefined names give no error), and `Check Answer` accepts **7/7** hardcoded wrong answers.
5. The AI Tutor hallucinates wrong Python fixes (`Q06`, `Q07`, `Q08`, `Q14`, `Q18`) and hands out full solutions when asked (`Q11`, `Q12`), while lesson scripts contradict the empty editor and `loop-control` contradicts itself (`break` vs `continue`).

---

## 2. Master Summary Table

| Test ID | Feature | Result (B) | Result (R) | Severity |
|---|---|---|---|---|
| `T0.01-B+R` | Git, versions, `ollama ps` & non-secret config | PASS | PASS | - |
| `T0.02-B+R` | `GET /api/health` (`BlindCodeDB_Test`) | PASS | PASS | - |
| `T0.03-B+R` | Baseline `pytest` (97/97) | PASS | PASS | - |
| `T0.04-B+R` | Baseline `npm run build` | PASS | PASS | - |
| `T1.01`–`T1.04`, `T1.06`–`T1.11`, `T1.13`–`T1.17`, `T1.19`–`T1.20`, `T1.23`, `T1.25`, `T1.32` | Core auth, token checks, welcome cap=4, cross-student isolation, lessons, streaming, 64B JWT key | PASS (20) | PASS (20) | - |
| `T1.05-B+R` | Register accepts invalid email format (`200`) | FAIL | FAIL | Medium |
| `T1.12-B+R` | Login accepts 100 KB password into Argon2 | FAIL | FAIL | Medium |
| `T1.18-B+R` | Drafts accepts 500 KB `code_content` (`200`) | FAIL | FAIL | Medium |
| `T1.21-B+R` | `/api/assistant/route` accepts 50 KB utterance (`200`) | FAIL | FAIL | Medium |
| `T1.22-B+R` | `/api/editor/dictate` 20 KB crashes `500 MemoryError` | FAIL | FAIL | Medium |
| `T1.24-B+R` | `/api/tutor` accepts empty `user_message=""` (`200`) | FAIL | FAIL | Low |
| `T1.26-B+R` | `/api/tutor/new-example` fails `2/3` (`502 inconsistent steps`) | FAIL | FAIL | Medium |
| `T1.27-B+R` | `/api/stt` corrupt WAV crashes `500 InvalidDataError` | FAIL | FAIL | Medium |
| `T1.28-B+R` | `/api/tts` 21 KB unauthenticated text DoS (`>15s` timeout) | FAIL | FAIL | Medium |
| `T1.29-B+R` | Simulated DB outage returns raw `500` on register/login | FAIL | FAIL | High |
| `T1.30-B+R` | Simulated Ollama outage: lazy stream breaks `503` & `fallback:true` | FAIL | FAIL | High |
| `T1.31-B+R` | 14/17 endpoints unauthenticated, no rate limiting | FAIL | FAIL | Medium |
| `T2.01-B+R` | Dictation accuracy: det **60.5%**, API **67.1%**, strings **0/9** | FAIL | FAIL | **Critical** |
| `T2.02-B+R` | Command routing (`undo`, `start over`, `C02` corrupted param) | FAIL | FAIL | High |
| `T2.03-B` | LLM dictation silently fixes mistakes (`3/3`) & bogus indent (`3/3`) | FAIL | N/A | High |
| `T3.01-B+R` | `runPython.js` vs CPython: **17 silent wrong**, **16 missing error** | FAIL | FAIL | **Critical** |
| `T3.02-B+R` | `Check Answer` accepted **7/7** hardcoded/wrong solutions | FAIL | FAIL | High |
| `T4.01-B+R` | Frontend/backend `lessonsData.json` parity | PASS | PASS | - |
| `T4.02` | 7 lessons script/audio/example/practice consistency | FAIL (0/7) | FAIL (0/7) | High |
| `5B-01` | Sign-in landing speaks nothing (`0 spoken`) | FAIL | N/A | **Critical** |
| `5B-02` | Password typing silent + visible clear-text DOM banner leak | FAIL | FAIL (privacy) | High |
| `5B-03`, `5B-05` | Auth & validation errors `aria-live` only (`0 spoken`) | FAIL | N/A | High |
| `5B-04` | Sign In -> Sign Up drops focus to `BODY` (`0 spoken`) | FAIL | N/A | High |
| `5B-06`, `5B-16` | Welcome lesson audio auto-played after submit gesture | PASS | N/A | - |
| `5B-07` | All 7 lessons reachable by keyboard, `0 spoken` on switch | FAIL | N/A | High |
| `5B-08`, `5B-09`, `5B-10`, `5B-13`, `5B-14` | Way 2 syntax, Escape silence, Practice intro, Check Answer, Space in input | PASS | N/A | - |
| `5B-11` | `Tab` trapped inside code editor (no escape hatch/hint) | FAIL | N/A | High |
| `5B-12` | `Run` button produces `0 spoken` output (`aria-live` only) | FAIL | N/A | **Critical** |
| `5B-15` | Sign out silent + Chrome leaked stale practice speech onto Sign In | FAIL | N/A | High |
| `5R-01`, `5R-02`, `5R-05`, `5R-06`, `5R-07`, `5R-08`, `5R-11` | Click lessons, audio player, draft restore, speed/outline, sign out, 1366px overflow, WCAG AA contrast | N/A | PASS | - |
| `5R-03` | Opening all 7 lessons hides `Run` button behind Tutor dropdown | N/A | FAIL | High |
| `5R-04` | Browser reload logs user out (JWT in React state only) | N/A | FAIL | Medium |
| `5R-09`, `5R-10` | Horizontal/vertical clipping at `800×600` and `200%` zoom | N/A | FAIL | Medium |
| `T6.01-B+R` | Piper->Whisper->Route/Dictate->Piper: cmds **9/10**, dict **6/10**, `V03` `"stop"`->`audio.play` (`3/3`) | FAIL | FAIL | **Critical** |
| `T6.02-B+R` | Browser synthetic fake-mic (`V01` PASS Chrome & Edge; 3 harness-limited) | PASS (V01) | PASS (V01) | - |
| `T6.03-B`, `T6.04-B` | Real microphone, Egyptian accent, Web Speech wake word | NOT VERIFIED | NOT VERIFIED | - |
| `T7.01-B+R` | `Escape` did not cancel in-flight `/api/assistant/route` | FAIL | FAIL | High |
| `T7.02-B+R` | `variables.py` not overwritten by delayed dictate mock | PASS | PASS | - |
| `T7.03-B+R` | `Escape` aborted in-flight `/api/tutor/stream` | PASS | PASS | - |
| `T7.04-B+R` | Edit + file switch within 200 ms lost unsaved draft | FAIL | FAIL | High |
| `T7.05-B+R` | Sign out during route spoke Sign In `tutor.ask` unexpectedly | FAIL | FAIL | High |
| `T7.06-B+R` | Slower first command overwrote faster second command | FAIL | FAIL | Medium |
| `T7.07-B` | Wake-word pauses during speech & drops inline command | FAIL | N/A | High |
| `T7.08-B+R` | `/api/stt` has no `AbortController` or post-fetch cancel check | FAIL | FAIL | High |
| `T7.09-B+R` | `/api/editor/dictate` has no `AbortController` | FAIL | FAIL | Medium |
| `T8.01` | Tutor quality (20 Qs): auto **6/20**, manual **1/20** | FAIL | FAIL | **Critical** |
| `T9.01-B+R` | Privacy audit (Web Speech cloud audio, password banner, unauth endpoints) | FAIL | FAIL | High |

---

## 3. Detailed Test Results (Phases 0–9)

## Phase 0 — Baseline (`B+R`)

### T0.01-B+R
- **ID and view:** `T0.01-B+R` (Backend & environment baseline)
- **What is tested:** Git state, runtime versions, Ollama status, and non-secret config keys (`backend/.env` key values excluding secrets).
- **How:** `git rev-parse HEAD; git status --short; python --version; node --version; npm --version; ollama --version; ollama ps`; Chrome/Edge ProductVersion check; read non-secret keys from `backend/.env`.
- **Expected output:** Clean repo on `Testing` branched from `main` at `7895563`; Python 3.13, Node 22, Ollama running, Chrome and Edge present.
- **Actual output:**
```text
Commit: 7895563a9a1b70fe21840d5652faf86dfe61f6d4
git status --short: (empty - clean)
Python: 3.13.5 (system & backend/venv)
Node: v22.17.1 | npm: 10.9.2
Ollama: 0.40.25 | ollama ps: (empty, no model loaded yet)
Chrome: 159.0.8154.108 | Edge: 159.0.4402.78
Non-secret config (backend/.env):
  TUTOR_MODEL=qwen2.5-coder:1.5b
  OLLAMA_NUM_GPU=0  (CPU mode forced to avoid CUDA kernel error)
  WHISPER_MODEL=base.en
  WHISPER_DEVICE=cpu
  WHISPER_COMPUTE_TYPE=int8
  PIPER_MODEL_PATH=./voices/en_US-lessac-medium.onnx
  PIPER_LENGTH_SCALE=1.28
  ALLOWED_ORIGINS=http://localhost:5173
  DB_NAME=BlindCodeDB  (overridden to BlindCodeDB_Test for all QA runs)
```
- **Result:** PASS

### T0.02-B+R
- **ID and view:** `T0.02-B+R`
- **What is tested:** `GET /api/health` (`backend/app/main.py:374`) against live FastAPI started with `DB_NAME=BlindCodeDB_Test`.
- **How:** `Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 15`
- **Expected output:** HTTP 200, `status: "ok"`, `database.database: "BlindCodeDB_Test"`, `database.connected: true`, `voice.faster_whisper_available: true`, `voice.piper_available: true`.
- **Actual output:**
```json
{
  "status": "ok",
  "tutor_model": "qwen2.5-coder:1.5b",
  "voice": {
    "stt_engine": "faster-whisper",
    "tts_engine": "piper-tts",
    "faster_whisper_available": true,
    "piper_available": true
  },
  "database": {
    "connected": true,
    "server": ".\\SQLEXPRESS01",
    "database": "BlindCodeDB_Test",
    "error": null
  }
}
```
- **Result:** PASS

### T0.03-B+R
- **ID and view:** `T0.03-B+R`
- **What is tested:** Baseline unit test suite (`backend/tests/`).
- **How:** `$env:DB_NAME="BlindCodeDB_Test"; Set-Location backend; .\venv\Scripts\pytest.exe tests/ -v --tb=short`
- **Expected output:** 97/97 pytest tests pass.
- **Actual output:** `97 passed in 1.39s`
- **Result:** PASS

### T0.04-B+R
- **ID and view:** `T0.04-B+R`
- **What is tested:** Baseline frontend production build (`package.json`).
- **How:** `npm run build`
- **Expected output:** Vite build exits with code 0 and produces `dist/`.
- **Actual output:** `vite v7.3.6 ... built in 1.36s` (`dist/index.html 0.48 kB`, `dist/assets/index-CECXWCwM.css 21.17 kB`, `dist/assets/index-CSdCgiTM.js 324.13 kB`). Exit code 0.
- **Result:** PASS

**Phase 0 Totals:** B+R: 4 PASS, 0 FAIL, 0 NOT VERIFIED. (B: N/A, R: N/A)

---

## Phase 1 — API & Security (`B+R`)

> GPU vs CPU: `ollama ps` confirmed `qwen2.5-coder:1.5b` ran on **100% CPU** (1.2 GB, 4096 context) because `OLLAMA_NUM_GPU=0` in `backend/.env`.
> Impact note: Backend API failures affect **both B and R**, with worse impact on **B** when voice/audio endpoints fail or return raw 500 errors without spoken explanation.

### T1.01-B+R
- **ID and view:** `T1.01-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/register normal (backend/app/main.py:194)
- **How:** POST /api/auth/register with name='QA Student A', email='qa_a_2df4b2b8@example.test', valid 11-char password
- **Expected output:** HTTP 200 with access_token and student object (welcome_lesson_play_count=0, should_auto_play_welcome=true)
- **Actual output:** `HTTP 200: keys=['message', 'access_token', 'token_type', 'student'], student={'student_id': 9, 'name': 'QA Student A', 'email': 'qa_a_2df4b2b8@example.test', 'welcome_lesson_play_count': 0, 'should_auto_play_welcome': True}`
- **Result:** PASS

### T1.02-B+R
- **ID and view:** `T1.02-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/register duplicate email case-insensitive (backend/app/main.py:194)
- **How:** POST /api/auth/register with email='QA_A_2DF4B2B8@EXAMPLE.TEST'
- **Expected output:** HTTP 409 Conflict with detail mentioning account already exists
- **Actual output:** `HTTP 409: {"detail":"An account with this email already exists."}`
- **Result:** PASS

### T1.03-B+R
- **ID and view:** `T1.03-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/register empty fields (backend/app/main.py:194)
- **How:** POST /api/auth/register with empty name/email/password
- **Expected output:** HTTP 422 validation error
- **Actual output:** `HTTP 422: {"detail":[{"type":"string_too_short","loc":["body","name"],"msg":"String should have at least 1 character","input":"","ctx":{"min_length":1}},{"type":"string_too_short","loc":["body","email"],"msg":"String should have at least 3 characters","input":"","ctx":{"min_length":3}},{"type":"string_too_sho`
- **Result:** PASS

### T1.04-B+R
- **ID and view:** `T1.04-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/register whitespace-only name/email (backend/app/main.py:198)
- **How:** POST /api/auth/register with name='   ', email='   '
- **Expected output:** HTTP 400 Name and email are required
- **Actual output:** `HTTP 400: {"detail":"Name and email are required."}`
- **Result:** PASS

### T1.05-B+R
- **ID and view:** `T1.05-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/register invalid email format (backend/app/main.py:98)
- **How:** POST /api/auth/register with email='not-an-email-2df4b2b8' (no @ or domain)
- **Expected output:** HTTP 400 or 422 rejecting invalid email format
- **Actual output:** `HTTP 200: {"message":"Account created successfully.","access_token":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMSIsImVtYWlsIjoibm90LWFuLWVtYWlsLTJkZjRiMmI4IiwiZXhwIjoxNzk4MjQ0MTk5fQ.jPTrOHx6UA1bwycAXXIuMDnAKzXrRl94e9DTq8e6e7A","token_type":"bearer","stu`
- **Result:** FAIL
- **Severity:** Medium
- **Likely cause:** RegisterRequest uses plain `str = Field(min_length=3, max_length=255)` with no email format validation (not EmailStr or regex).
- **Suggested solution:** Validate email format in RegisterRequest (backend/app/main.py:98) using pydantic EmailStr or a strict regex, returning 400/422 with a clear spoken message.
- **Risk:** Low; existing valid emails pass; tests using fake non-email strings would need @example.com.

### T1.06-B+R
- **ID and view:** `T1.06-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/register short password <8 chars (backend/app/main.py:99)
- **How:** POST /api/auth/register with password='abc'
- **Expected output:** HTTP 422 rejecting password shorter than 8 characters
- **Actual output:** `HTTP 422: {"detail":[{"type":"string_too_short","loc":["body","password"],"msg":"String should have at least 8 characters","input":"abc","ctx":{"min_length":8}}]}`
- **Result:** PASS

### T1.07-B+R
- **ID and view:** `T1.07-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/register oversized fields (backend/app/main.py:97-99)
- **How:** POST /api/auth/register with 500-char name, 273-char email, 200-char password
- **Expected output:** HTTP 422 rejecting oversized inputs
- **Actual output:** `HTTP 422: {"detail":[{"type":"string_too_long","loc":["body","name"],"msg":"String should have at most 100 characters","input":"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA`
- **Result:** PASS

### T1.08-B+R
- **ID and view:** `T1.08-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/register malformed JSON (backend/app/main.py:194)
- **How:** POST /api/auth/register with raw body '{bad json'
- **Expected output:** HTTP 422 JSON decode error
- **Actual output:** `HTTP 422: {"detail":[{"type":"json_invalid","loc":["body",1],"msg":"JSON decode error","input":{},"ctx":{"error":"Expecting property name enclosed in double quotes"}}]}`
- **Result:** PASS

### T1.09-B+R
- **ID and view:** `T1.09-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/login normal case-insensitive email (backend/app/main.py:242)
- **How:** POST /api/auth/login with email='QA_A_2DF4B2B8@EXAMPLE.TEST' and valid password
- **Expected output:** HTTP 200 with bearer access_token and student object
- **Actual output:** `HTTP 200: keys=['message', 'access_token', 'token_type', 'student'], student={'student_id': 9, 'name': 'QA Student A', 'email': 'qa_a_2df4b2b8@example.test', 'welcome_lesson_play_count': 0, 'should_auto_play_welcome': True}`
- **Result:** PASS

### T1.10-B+R
- **ID and view:** `T1.10-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/login wrong password (backend/app/main.py:242)
- **How:** POST /api/auth/login with email='qa_a_2df4b2b8@example.test', wrong password
- **Expected output:** HTTP 401 Incorrect email or password.
- **Actual output:** `HTTP 401: {"detail":"Incorrect email or password."}`
- **Result:** PASS

### T1.11-B+R
- **ID and view:** `T1.11-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/login unknown email (backend/app/main.py:242)
- **How:** POST /api/auth/login with unregistered email
- **Expected output:** HTTP 401 Incorrect email or password. (same message to prevent user enumeration)
- **Actual output:** `HTTP 401: {"detail":"Incorrect email or password."}`
- **Result:** PASS

### T1.12-B+R
- **ID and view:** `T1.12-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/login oversized password 100KB (backend/app/main.py:102-104)
- **How:** POST /api/auth/login with 100,000-char password
- **Expected output:** HTTP 422 rejecting oversized password before Argon2 hashing
- **Actual output:** `HTTP 401: {"detail":"Incorrect email or password."}`
- **Result:** FAIL
- **Severity:** Medium
- **Likely cause:** LoginRequest has no max_length on email or password, allowing large strings into Argon2 password hashing (CPU/memory DoS).
- **Suggested solution:** Add max_length=255 to email and max_length=128 to password in LoginRequest (backend/app/main.py:102-104).
- **Risk:** Very low; matches RegisterRequest limits.

### T1.13-B+R
- **ID and view:** `T1.13-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/welcome-lesson-played missing/forged/expired tokens (backend/app/main.py:130,153)
- **How:** POST /api/auth/welcome-lesson-played with no header, forged HS256 JWT, and expired JWT
- **Expected output:** All rejected with HTTP 401 (or 403 for missing bearer header)
- **Actual output:** `missing=403, forged=401 ({"detail":"Invalid or expired login token."}), expired=401 ({"detail":"Invalid or expired login token."})`
- **Result:** PASS

### T1.14-B+R
- **ID and view:** `T1.14-B+R` (B+R: backend API)
- **What is tested:** POST /api/auth/welcome-lesson-played counter cap at 4 (backend/app/main.py:153)
- **How:** Call 5 times with valid Student A token
- **Expected output:** Counts [1, 2, 3, 4, 4] and should_auto_play_welcome [True, True, True, False, False]
- **Actual output:** `counts=[1, 2, 3, 4, 4], should_auto_play_welcome=[True, True, True, False, False]`
- **Result:** PASS

### T1.15-B+R
- **ID and view:** `T1.15-B+R` (B+R: backend API)
- **What is tested:** Draft endpoints reject missing/forged/expired tokens (backend/app/main.py:290,329)
- **How:** POST /api/drafts (no auth), GET /api/drafts/{id} (no auth, forged, expired)
- **Expected output:** POST missing -> 401/403; GET missing -> 401/403; GET forged -> 401; GET expired -> 401
- **Actual output:** `POST_none=403, GET_none=403, GET_forged=401, GET_expired=401`
- **Result:** PASS

### T1.16-B+R
- **ID and view:** `T1.16-B+R` (B+R: backend API)
- **What is tested:** Cross-student draft isolation (backend/app/main.py:290-361)
- **How:** Student A saves shared file_id; B reads it; B writes same file_id; A and B both re-read
- **Expected output:** B initially sees code_content=null; after B writes, A still sees A's code and B sees B's code
- **Actual output:** `saveA=200, loadA="print('student A secret')", loadB_before=None, saveB=200, loadA_after="print('student A secret')", loadB_after="print('student B secret')"`
- **Result:** PASS

### T1.17-B+R
- **ID and view:** `T1.17-B+R` (B+R: backend API)
- **What is tested:** POST /api/drafts empty file_id (backend/app/main.py:107)
- **How:** POST /api/drafts with file_id=''
- **Expected output:** HTTP 422 validation error
- **Actual output:** `HTTP 422: {"detail":[{"type":"string_too_short","loc":["body","file_id"],"msg":"String should have at least 1 character","input":"","ctx":{"min_length":1}}]}`
- **Result:** PASS

### T1.18-B+R
- **ID and view:** `T1.18-B+R` (B+R: backend API)
- **What is tested:** POST /api/drafts oversized 500KB code_content (backend/app/main.py:108)
- **How:** POST /api/drafts with 500,002-char code_content
- **Expected output:** HTTP 413 or 422 rejecting oversized draft payload
- **Actual output:** `HTTP 200: {"message":"Draft saved successfully."}`
- **Result:** FAIL
- **Severity:** Medium
- **Likely cause:** DraftRequest.code_content has no max_length; SQL column is NVARCHAR(MAX), allowing arbitrary DB bloat.
- **Suggested solution:** Add a reasonable max_length (e.g., 100_000) to DraftRequest.code_content in backend/app/main.py:108.
- **Risk:** Very low; student Python files are well under 100 KB.

### T1.19-B+R
- **ID and view:** `T1.19-B+R` (B+R: backend API)
- **What is tested:** GET /api/drafts/{file_id} missing draft (backend/app/main.py:329)
- **How:** GET /api/drafts/does-not-exist-qa with valid Student A token
- **Expected output:** HTTP 200 with code_content: null
- **Actual output:** `HTTP 200: {"file_id":"does-not-exist-qa","code_content":null}`
- **Result:** PASS

### T1.20-B+R
- **ID and view:** `T1.20-B+R` (B+R: backend API)
- **What is tested:** Lessons endpoints GET /api/lessons, /{id}, /{id}/audio (backend/app/main.py:392-429)
- **How:** GET /api/lessons, /api/lessons/for-loop, /api/lessons/nope-qa, /api/lessons/for-loop/audio, /api/lessons/nope-qa/audio
- **Expected output:** 200 (7 lessons), 200 (for-loop), 404, 200 audio/wav >1000 bytes, 404
- **Actual output:** `list=200 (7), ok=200, 404=404, audio=200 (audio/wav, 4300256B), audio404=404`
- **Result:** PASS

### T1.21-B+R
- **ID and view:** `T1.21-B+R` (B+R: backend API)
- **What is tested:** POST /api/assistant/route fast-path, empty, oversized, malformed (backend/app/main.py:435)
- **How:** POST valid 'go to practice', empty '', 50KB utterance, malformed JSON
- **Expected output:** fast-path tab.practice (200), empty (422), oversized rejected (422), malformed (422)
- **Actual output:** `fast=200 [{'type': 'tab.practice', 'params': {}}], empty=422, big50KB=200 (llm), bad=422`
- **Result:** FAIL
- **Severity:** Medium
- **Likely cause:** AssistantRouteRequest.utterance has min_length=1 but no max_length, so 50KB text is passed to Ollama.
- **Suggested solution:** Add max_length=1000 to AssistantRouteRequest.utterance (backend/app/action_router.py:121).
- **Risk:** Very low; spoken utterances are far shorter than 1000 characters.

### T1.22-B+R
- **ID and view:** `T1.22-B+R` (B+R: backend API)
- **What is tested:** POST /api/editor/dictate normal, empty, oversized, malformed (backend/app/main.py:598)
- **How:** POST valid print line, empty '', 20KB utterance, malformed JSON
- **Expected output:** 200 print(number), empty 422, oversized rejected 422, malformed 422
- **Actual output:** `ok=200 'print(number)', empty=422, big20KB=500 (len=21), bad=422 | Backend log: MemoryError: Parser stack overflowed - Python source too complex to parse`
- **Result:** FAIL
- **Severity:** Medium
- **Likely cause:** DictateCodeRequest.utterance has no max_length; 20KB text is processed and sent to Ollama if invalid Python.
- **Suggested solution:** Add max_length=500 to DictateCodeRequest.utterance and max_length=20000 to existing_code (backend/app/code_dictation.py:42-46).
- **Risk:** Very low; single spoken Python lines are short.

### T1.23-B+R
- **ID and view:** `T1.23-B+R` (B+R: backend API)
- **What is tested:** POST /api/practice/introduce valid, empty, unknown lesson_id (backend/app/main.py:490)
- **How:** POST with lesson_id='for-loop', empty {}, unknown 'unknown-lesson-qa'
- **Expected output:** 200 application/x-ndjson streaming sentences + done event for valid; graceful 200 or 404 for unknown
- **Actual output:** `ok=200 (application/x-ndjson, 13 events, done=True), empty=200, unk=200`
- **Result:** PASS

### T1.24-B+R
- **ID and view:** `T1.24-B+R` (B+R: backend API)
- **What is tested:** POST /api/tutor normal, missing user_message, empty, malformed (backend/app/main.py:815)
- **How:** POST valid question, missing user_message, empty user_message='', JSON array []
- **Expected output:** valid 200 with reply; missing 422; empty 422; malformed 422
- **Actual output:** `ok=200 (reply='A variable is like a labeled jar where you can store a word or a number to use l'), miss=422, empty=200, bad=422`
- **Result:** FAIL
- **Severity:** Low
- **Likely cause:** TutorChatRequest.user_message is plain `str` with no min_length or max_length, so empty messages waste an Ollama call.
- **Suggested solution:** Change user_message to `Field(min_length=1, max_length=2000)` in TutorChatRequest (backend/app/main.py:628).
- **Risk:** Very low.

### T1.25-B+R
- **ID and view:** `T1.25-B+R` (B+R: backend API)
- **What is tested:** POST /api/tutor/stream normal and missing user_message (backend/app/main.py:1069)
- **How:** POST valid message, empty {}
- **Expected output:** valid 200 NDJSON with sentence + done events; empty {} -> 422
- **Actual output:** `ok=200 types=['sentence', 'done'], miss=422`
- **Result:** PASS

### T1.26-B+R
- **ID and view:** `T1.26-B+R` (B+R: backend API)
- **What is tested:** POST /api/tutor/new-example normal (3x if failing) & missing body (backend/app/main.py:856)
- **How:** POST while-loop new example request (up to 3 attempts on failure) and empty {}
- **Expected output:** HTTP 200 valid NewExampleResponse JSON with steps concatenating to code; {} -> 422
- **Actual output:** `attempts=['try1: HTTP 502 {"detail":"The AI returned inconsistent coding steps. Please try again."}', 'try2: HTTP 200 {"introduction":"In this example, we will create a countdown from 3 to 1 using a while loop.","steps":[{"speech":"Write '], fail_rate=1/2, miss=422 | try3: HTTP 502 {"detail":"The AI returned inconsistent coding steps. Please try again."} => FINAL fail_rate=2/3`
- **Result:** FAIL
- **Severity:** Medium
- **Likely cause:** qwen2.5-coder:1.5b frequently fails strict character-for-character concatenation validation (combined_steps != result.code) in main.py:934.
- **Suggested solution:** Relax exact newline/trailing-whitespace check or construct result.code from ''.join(step.code for step in steps) when steps are valid Python, or retry once on 502.
- **Risk:** Low; constructing code from steps guarantees step-code consistency.

### T1.27-B+R
- **ID and view:** `T1.27-B+R` (B+R: backend API)
- **What is tested:** POST /api/stt valid silence WAV, empty, corrupt, missing, 10s WAV (backend/app/main.py:1141)
- **How:** Upload 0.4s silence WAV, 0B file, corrupt garbage bytes, no file, 10s silence WAV
- **Expected output:** valid 200 JSON {text, engine}; empty 400; corrupt 400 (graceful); missing 422; 10s 200
- **Actual output:** `ok=200 {"text":"","engine":"faster-whisper"}, empty=400, corrupt=500 Internal Server Error, missing=422, big10s=200 | Backend log: av.error.InvalidDataError: [Errno 1094995529] Invalid data found when processing input`
- **Result:** FAIL
- **Severity:** Medium
- **Likely cause:** Invalid/corrupt audio raises PyAV/decoder error which is unhandled in speech_to_text (backend/app/main.py:1158), returning HTTP 500 instead of 400.
- **Suggested solution:** Catch av.error.FFmpegError / ValueError around transcribe_audio_file in backend/app/main.py:1158 and return HTTP 400 with a clear message; also enforce max upload byte size.
- **Risk:** Low.

### T1.28-B+R
- **ID and view:** `T1.28-B+R` (B+R: backend API)
- **What is tested:** POST /api/tts normal, empty/markdown-only, oversized 21KB, extreme length_scale (backend/app/main.py:1166)
- **How:** POST normal text, '   ***   ', 21KB text, length_scale=99.0, length_scale=0.01
- **Expected output:** normal 200 audio/wav; empty 400; oversized rejected 422; extreme length_scale clamped (200) or rejected (422)
- **Actual output:** `ok=200 (56962B), empty=400, big21KB=TIMEOUT>15s (accepted & started synthesizing 21KB unauthenticated text -> CPU DoS), scale99=200 (73346B), scale0.01=200 (21122B)`
- **Result:** FAIL
- **Severity:** Medium
- **Likely cause:** TtsRequest.text has no max_length, allowing anyone without auth to force Piper TTS to synthesize 21KB+ of WAV audio (CPU DoS).
- **Suggested solution:** Add Field(min_length=1, max_length=2000) to TtsRequest.text in backend/app/main.py:648 and bound length_scale via Field(ge=0.5, le=2.5).
- **Risk:** Low; tutor sentences are well under 2000 chars.

### T1.29-B+R
- **ID and view:** `T1.29-B+R` (B+R: backend API)
- **What is tested:** Simulated DB outage (env DB_SERVER=NONEXISTENT_SQL_HOST_QA) (backend/app/main.py:194,242,374)
- **How:** Run FastAPI TestClient in subprocess with DB_SERVER=NONEXISTENT_SQL_HOST_QA (user SQL Server NOT stopped)
- **Expected output:** /api/health reports connected=false; /api/lessons still 200; /api/auth/register & login return structured 503 (not raw 500)
- **Actual output:** `{"health": {"connected": false, "server": "NONEXISTENT_SQL_HOST_QA", "database": "BlindCodeDB_Test", "error": "('08001', '[08001] [Microsoft][ODBC Driver 18 for SQL Server]Named Pipes Provider: Could not open a connection to SQL Server [53].  (53) (SQLDriverConnect); [08001] [Microsoft][ODBC Driver 18 for SQL Server]Login timeout expired (0); [08001] [Microsoft][ODBC Driver 18 for SQL Server]A network-related or instance-specific error has occurred while establishing a connection to NONEXISTENT_SQL_HOST_QA. Server is not found or not accessible. Check if instance name is correct and if SQL Server is configured to allow remote connections. For more information see SQL Server Books Online. (53)')"}, "register": {"status": 500, "body": "Internal Server Error"}, "login": {"status": 500, "body": "Internal Server Error"}, "lessons": {"status": 200, "count": 7}}`
- **Result:** FAIL
- **Severity:** High
- **Likely cause:** pyodbc connection failures are unhandled in register_student, login_student, mark_welcome_lesson_played, save_code_draft, and load_code_draft, returning raw HTTP 500 'Internal Server Error'.
- **Suggested solution:** Wrap DB calls or add a FastAPI exception handler for pyodbc.Error in backend/app/main.py returning HTTP 503 with a plain-English message.
- **Risk:** Low; improves error handling without altering happy-path logic.

### T1.30-B+R
- **ID and view:** `T1.30-B+R` (B+R: backend API)
- **What is tested:** Simulated Ollama outage (env OLLAMA_HOST=http://127.0.0.1:19999) (backend/app/main.py:435,490,598,815,856,1069)
- **How:** Run FastAPI TestClient in subprocess with OLLAMA_HOST=http://127.0.0.1:19999 (user Ollama NOT stopped)
- **Expected output:** tutor/stream/new-example return 503 with actionable message; route falls back to tutor.ask; practice/introduce streams fallback:true; dictate returns deterministic + warning
- **Actual output:** `{"tutor": {"status": 503, "detail": "{\"detail\":\"Failed to communicate with Ollama at http://127.0.0.1:19999: ConnectionError: Failed to connect to Ollama. Please check that Ollama is downloaded, ru"}, "tutor_stream": {"status": 200, "detail": "{\"type\": \"error\", \"detail\": \"Failed to communicate with Ollama at http://127.0.0.1:19999: ConnectError: [WinError 10061] No connection could be made because the"}, "new_example": {"status": 503, "detail": "{\"detail\":\"Failed to communicate with Ollama at http://127.0.0.1:19999: ConnectionError: Failed to connect to Ollama. Please check that Ollama is downloaded, ru"}, "route_llm": {"status": 200, "body": {"actions": [{"type": "tutor.ask", "params": {"question": "stop recording and check my loop"}}], "spoken_response": "", "source": "fallback", "model": "qwen2.5-coder:1.5b"}}, "practice_intro": {"status": 200, "has_fallback": false}, "dictate_fallback": {"status": 200, "body": {"code_line": "for n in range 1 6", "indent_spaces": 0, "spoken_syntax": "for, n, in, range, 1, 6", "spoken_confirmation": "for, n, in, range, 1, 6. Remember to end this line with a colon.", "warning": "Remember to end this line with a colon.", "source": "deterministic"}}}`
- **Result:** FAIL
- **Severity:** High
- **Likely cause:** In ollama-python, client.chat(..., stream=True) returns a lazy generator that does not connect until iterated inside _ndjson_tutor_stream. Therefore /api/tutor/stream returns HTTP 200 (NDJSON error line) instead of 503, and /api/practice/introduce enters _ndjson_tutor_stream instead of _fallback_stream() (has_fallback=false).
- **Suggested solution:** Eagerly advance the first chunk (first_chunk = next(stream_iter)) inside the try/except block of stream_chat_with_tutor (backend/app/main.py:1079) and introduce_practice (backend/app/main.py:553), then chain first_chunk back onto stream_iter.
- **Risk:** Low; preserves streaming behavior while guaranteeing real offline fallback.

### T1.31-B+R
- **ID and view:** `T1.31-B+R` (B+R: backend API)
- **What is tested:** Unauthenticated endpoint audit (backend/app/main.py)
- **How:** Inspect all registered FastAPI APIRoute dependencies for get_current_student
- **Expected output:** Sensitive or expensive endpoints (STT, TTS, Ollama tutor, dictate, route) should either require auth or enforce rate/size limits
- **Actual output:** `protected=3: ['GET /api/drafts/{file_id}', 'POST /api/auth/welcome-lesson-played', 'POST /api/drafts'] | public=14: ['GET /api/health', 'GET /api/lessons', 'GET /api/lessons/{lesson_id}', 'GET /api/lessons/{lesson_id}/audio', 'POST /api/assistant/route', 'POST /api/auth/login', 'POST /api/auth/register', 'POST /api/editor/dictate', 'POST /api/practice/introduce', 'POST /api/stt', 'POST /api/tts', 'POST /api/tutor', 'POST /api/tutor/new-example', 'POST /api/tutor/stream']`
- **Result:** FAIL
- **Severity:** Medium
- **Likely cause:** Only 3 endpoints require JWT auth (/welcome-lesson-played, POST/GET /drafts). 14 endpoints including compute-heavy /api/stt, /api/tts, /api/tutor, /api/tutor/stream, /api/tutor/new-example, /api/editor/dictate, /api/practice/introduce, and /api/assistant/route require no login and have no rate limiting.
- **Suggested solution:** Keep /api/health, /api/lessons*, /api/auth/register, /api/auth/login, and minimal sign-in assistant routing public (or rate-limited), and consider requiring auth or per-IP rate limiting + payload caps on /api/tutor*, /api/stt, /api/tts, and /api/editor/dictate before any public deployment.
- **Risk:** Medium if applied blindly; sign-in page currently uses /api/assistant/route and /api/tts before login.

### T1.32-B+R
- **ID and view:** `T1.32-B+R` (B+R: backend API)
- **What is tested:** JWT_SECRET_KEY entropy length for HS256 (backend/app/main.py:55, backend/.env)
- **How:** Measure byte length of configured JWT_SECRET_KEY (value NOT printed)
- **Expected output:** At least 32 bytes (256 bits) per RFC 7518 Section 3.2 for HS256
- **Actual output:** `JWT_SECRET_KEY byte length = 64 bytes (PASS; the InsecureKeyLengthWarning came from the QA forged-token helper key 'wrong-secret-key-for-qa' which is 23 bytes, NOT backend/.env).`
- **Result:** PASS

**Phase 1 Totals:** B+R: 20 PASS, 12 FAIL, 0 NOT VERIFIED. (B: N/A, R: N/A)

---

## Phase 2 — Spoken Code Dictation (`B`, `R`, `B+R`)

> GPU vs CPU: `ollama ps` confirmed `qwen2.5-coder:1.5b` ran on **100% CPU** (1.2 GB, 4096 context).
> **Accuracy Summary:** `deterministic_spoken_to_python`: **46/76 (60.5%)** | Live `POST /api/editor/dictate` (hybrid): **51/76 (67.1%)** (16 LLM fallbacks) | Commands: **6/8**.

### T2.01-B+R — Dictation Engine Accuracy Table (76 Utterances)
- **ID and view:** `T2.01-B+R` (engine accuracy affects both **B** and **R**; critically blocks **B** who cannot see/retype misconverted lines).
- **What is tested:** `deterministic_spoken_to_python` (`backend/app/code_dictation.py:284`) and `POST /api/editor/dictate` (`backend/app/main.py:598`).
- **How:** Execute `qa/test_phase2_dictation.py` against live FastAPI backend with 76 pre-declared utterances and exact expected Python lines.
- **Expected output:** Exact Python line matching the `Expected` column for all 76 utterances.
- **Actual output (every case):**

| ID | Category | Utterance | Expected | Deterministic | API (Source) | Warning | Det | API |
|---|---|---|---|---|---|---|---|---|
| D01 | lesson-example | `for number in range open parenthesis one comma six close parenthesis colon` | `for number in range(1, 6):` | `for number in range(1, 6):` | `for number in range(1, 6):` (deterministic) |  | PASS | PASS |
| D02 | lesson-example | `indent four spaces print open parenthesis number close parenthesis` | `    print(number)` | `    print(number)` | `    print(number)` (deterministic) |  | PASS | PASS |
| D03 | lesson-example | `fruits equals open square bracket double quote apple double quote comma double quote banana double quote comma double quote cherry double quote close square bracket` | `fruits = ["apple", "banana", "cherry"]` | `fruits = ["apple", "banana", "cherry"]` | `fruits = ["apple", "banana", "cherry"]` (deterministic) |  | PASS | PASS |
| D04 | lesson-example | `for fruit in fruits colon` | `for fruit in fruits:` | `for fruit in fruits:` | `for fruit in fruits:` (deterministic) |  | PASS | PASS |
| D05 | lesson-example | `indent four spaces print open parenthesis fruit close parenthesis` | `    print(fruit)` | `    print(fruit)` | `    print(fruit)` (deterministic) |  | PASS | PASS |
| D06 | lesson-example | `count equals three` | `count = 3` | `count = 3` | `count = 3` (deterministic) |  | PASS | PASS |
| D07 | lesson-example | `while count greater than zero colon` | `while count > 0:` | `while count > 0:` | `while count > 0:` (deterministic) |  | PASS | PASS |
| D08 | lesson-example | `indent four spaces print open parenthesis count close parenthesis` | `    print(count)` | `    print(count)` | `    print(count)` (deterministic) |  | PASS | PASS |
| D09 | lesson-example | `indent four spaces count equals count minus one` | `    count = count - 1` | `    count = count - 1` | `    count = count - 1` (deterministic) |  | PASS | PASS |
| D10 | lesson-example | `for outer in range open parenthesis one comma three close parenthesis colon` | `for outer in range(1, 3):` | `for outer in range(1, 3):` | `for outer in range(1, 3):` (deterministic) |  | PASS | PASS |
| D11 | lesson-example | `indent four spaces for inner in range open parenthesis one comma four close parenthesis colon` | `    for inner in range(1, 4):` | `    for inner in range(1, 4):` | `    for inner in range(1, 4):` (deterministic) |  | PASS | PASS |
| D12 | lesson-example | `indent eight spaces print open parenthesis outer comma inner close parenthesis` | `        print(outer, inner)` | `        print(outer, inner)` | `        print(outer, inner)` (deterministic) |  | PASS | PASS |
| D13 | lesson-example | `for n in range open parenthesis one comma six close parenthesis colon` | `for n in range(1, 6):` | `for n in range(1, 6):` | `for n in range(1, 6):` (deterministic) |  | PASS | PASS |
| D14 | lesson-example | `indent four spaces if n equals equals three colon` | `    if n == 3:` | `    if n == 3:` | `    if n == 3:` (deterministic) |  | PASS | PASS |
| D15 | lesson-example | `indent eight spaces continue` | `        continue` | `        continue` | `        continue` (deterministic) |  | PASS | PASS |
| D16 | lesson-example | `indent four spaces print open parenthesis n close parenthesis` | `    print(n)` | `    print(n)` | `    print(n)` (deterministic) |  | PASS | PASS |
| D17 | lesson-example | `name equals double quote Ada double quote` | `name = "Ada"` | `name = "Ada"` | `name = "Ada"` (deterministic) |  | PASS | PASS |
| D18 | lesson-example | `print open parenthesis name close parenthesis` | `print(name)` | `print(name)` | `print(name)` (deterministic) |  | PASS | PASS |
| D19 | lesson-syntax-verbatim | `for, number, in, range, open parenthesis, 1, comma, 6, close parenthesis, colon.` | `for number in range(1, 6):` | `for number in range(1, 6):` | `for number in range(1, 6):` (deterministic) |  | PASS | PASS |
| D20 | lesson-syntax-verbatim | `indent four spaces, print, open parenthesis, number, close parenthesis.` | `    print(number)` | `    print(number)` | `    print(number)` (deterministic) |  | PASS | PASS |
| D21 | lesson-syntax-verbatim | `fruits, equals, open square bracket, double quote, apple, double quote, comma, double quote, banana, double quote, comma, double quote, cherry, double quote, close square bracket.` | `fruits = ["apple", "banana", "cherry"]` | `fruits = ["apple", "banana", "cherry"]` | `fruits = ["apple", "banana", "cherry"]` (deterministic) |  | PASS | PASS |
| D22 | lesson-syntax-verbatim | `indent four spaces, if, n, equals equals, 3, colon.` | `    if n == 3:` | `    if n == 3:` | `    if n == 3:` (deterministic) |  | PASS | PASS |
| D23 | lesson-syntax-verbatim | `name, equals, double quote, Ada, double quote.` | `name = "Ada"` | `name = "Ada"` | `name = "Ada"` (deterministic) |  | PASS | PASS |
| D24 | lesson-syntax-verbatim | `indent eight spaces, print, open parenthesis, outer, comma, inner, close parenthesis.` | `        print(outer, inner)` | `        print(outer, inner)` | `        print(outer, inner)` (deterministic) |  | PASS | PASS |
| D25 | whisper-style | `For number in range, open parenthesis, 1, 6, close parenthesis, colon.` | `for number in range(1, 6):` | `for number in range(1 6):` | `    for number in range(1, 6):` (llm) |  | FAIL | FAIL |
| D26 | whisper-style | `Four number in ranged open paren one comma six close paren colon.` | `for number in range(1, 6):` | `for number in range(1, 6):` | `for number in range(1, 6):` (deterministic) |  | PASS | PASS |
| D27 | whisper-style | `Prince open parenthesis number close parenthesis.` | `print(number)` | `print(number)` | `print(number)` (deterministic) | Note: the previous line ended with a colon, so this line may need four spaces of indentation. | PASS | PASS |
| D28 | whisper-style | `While count is greater than 0, colon.` | `while count > 0:` | `while count is > 0:` | `    while count > 0:` (llm) |  | FAIL | FAIL |
| D29 | whisper-style | `Indent 4 spaces, print, open parenthesis, double quote, Hello world, double quote, close parenthesis.` | `    print("Hello world")` | `    print("Hello world")` | `    print("Hello world")` (deterministic) |  | PASS | PASS |
| D30 | whisper-style | `For loop i in range open parenthesis 5 close parenthesis colon.` | `for i in range(5):` | `for i in range(5):` | `for i in range(5):` (deterministic) |  | PASS | PASS |
| D31 | whisper-style | `Indent four spaces. Break.` | `    break` | `    . break` | `    . break` (llm) | This line has a Python syntax issue. Please check the words and symbols. | FAIL | FAIL |
| D32 | whisper-style | `X equals 10.` | `x = 10` | `X = 10` | `X = 10` (deterministic) |  | FAIL | FAIL |
| D33 | whisper-style | `If x is equal to 5, colon.` | `if x == 5:` | `if x == 5:` | `if x == 5:` (deterministic) |  | PASS | PASS |
| D34 | whisper-style | `Elif x not equal to 3 colon.` | `elif x != 3:` | `elif x != 3:` | `    elif x != 3:` (llm) | This line has a Python syntax issue. Please check the words and symbols. | PASS | FAIL |
| D35 | inside-string | `print open parenthesis double quote one plus one double quote close parenthesis` | `print("one plus one")` | `print("one  +  one")` | `print("one  +  one")` (deterministic) |  | FAIL | FAIL |
| D36 | inside-string | `print open parenthesis double quote hello, world double quote close parenthesis` | `print("hello, world")` | `print("hello  world")` | `print("hello  world")` (deterministic) |  | FAIL | FAIL |
| D37 | inside-string | `print open parenthesis double quote a times b equals c double quote close parenthesis` | `print("a times b equals c")` | `print("a  *  b  =  c")` | `print("a  *  b  =  c")` (deterministic) |  | FAIL | FAIL |
| D38 | inside-string | `print open parenthesis double quote press tab here double quote close parenthesis` | `print("press tab here")` | `    print("press here")` | `    print("press here")` (deterministic) |  | FAIL | FAIL |
| D39 | inside-string | `print open parenthesis double quote colon and comma double quote close parenthesis` | `print("colon and comma")` | `print(":  and, ")` | `print(":  and, ")` (deterministic) |  | FAIL | FAIL |
| D40 | inside-string | `msg equals double quote use a quote mark double quote` | `msg = "use a quote mark"` | `msg = "use a" mark "` | `msg = "use a" mark ""` (llm) | This line has a Python syntax issue. Please check the words and symbols. | FAIL | FAIL |
| D41 | inside-string | `label equals double quote indent four spaces double quote` | `label = "indent four spaces"` | `    label = ""` | `    label = ""` (deterministic) |  | FAIL | FAIL |
| D42 | inside-string | `text equals double quote for loop example double quote` | `text = "for loop example"` | `text = "for example"` | `text = "for example"` (deterministic) |  | FAIL | FAIL |
| D43 | inside-string | `print open parenthesis single quote minus five single quote close parenthesis` | `print('minus five')` | `print('-  five')` | `print('-  five')` (deterministic) |  | FAIL | FAIL |
| D44 | indent | `no indent print open parenthesis x close parenthesis` | `print(x)` | `    no print(x)` | `    no print(x)` (llm) | This line has a Python syntax issue. Please check the words and symbols. | FAIL | FAIL |
| D45 | indent | `one tab print open parenthesis x close parenthesis` | `    print(x)` | `    print(x)` | `    print(x)` (deterministic) |  | PASS | PASS |
| D46 | indent | `double indent print open parenthesis x close parenthesis` | `        print(x)` | `        print(x)` | `        print(x)` (deterministic) |  | PASS | PASS |
| D47 | indent | `two tabs break` | `        break` | `        break` | `        break` (deterministic) |  | PASS | PASS |
| D48 | indent | `indent twelve spaces print open parenthesis x close parenthesis` | `            print(x)` | `    12 spaces print(x)` | `            12 spaces print(x)` (llm) | This line has a Python syntax issue. Please check the words and symbols. | FAIL | FAIL |
| D49 | indent | `indent 12 spaces continue` | `            continue` | `    12 spaces continue` | `            12 spaces continue` (llm) | This line has a Python syntax issue. Please check the words and symbols. | FAIL | FAIL |
| D50 | indent | `three tabs print open parenthesis x close parenthesis` | `            print(x)` | `3 tabs print(x)` | `   for a in range(2):` (llm) |  | FAIL | FAIL |
| D51 | indent | `unindent x equals zero` | `x = 0` | `x = 0` | `x = 0` (deterministic) |  | PASS | PASS |
| D52 | numbers-ops | `age equals twenty one` | `age = 21` | `age = 20 1` | `age = 20` (llm) |  | FAIL | FAIL |
| D53 | numbers-ops | `score equals thirty five` | `score = 35` | `score = thirty 5` | `score = 35` (llm) |  | FAIL | PASS |
| D54 | numbers-ops | `total equals one hundred` | `total = 100` | `total = 1 hundred` | `total = 100` (llm) |  | FAIL | PASS |
| D55 | numbers-ops | `temp equals minus five` | `temp = -5` | `temp = - 5` | `temp = - 5` (deterministic) |  | FAIL | FAIL |
| D56 | numbers-ops | `temp equals negative 12` | `temp = -12` | `temp = negative 12` | `temp = -12` (llm) |  | FAIL | PASS |
| D57 | numbers-ops | `result equals two to the power of three` | `result = 2 ** 3` | `result = 2 to the power of 3` | `result = 2 ** 3` (llm) |  | FAIL | PASS |
| D58 | numbers-ops | `half equals seven floor divided by two` | `half = 7 // 2` | `half = 7 floor / 2` | `half = 7 // 2` (llm) |  | FAIL | PASS |
| D59 | numbers-ops | `pi equals three point one four` | `pi = 3.14` | `pi = 3 point 1 4` | `pi = 3.14` (llm) |  | FAIL | PASS |
| D60 | numbers-ops | `is_ready equals true` | `is_ready = True` | `is_ready = true` | `is_ready = true` (deterministic) |  | FAIL | FAIL |
| D61 | numbers-ops | `found equals false` | `found = False` | `found = false` | `found = false` (deterministic) |  | FAIL | FAIL |
| D62 | numbers-ops | `empty equals none` | `empty = None` | `empty = none` | `empty = none` (deterministic) |  | FAIL | FAIL |
| D63 | numbers-ops | `my underscore var underscore name equals 42` | `my_var_name = 42` | `my_var_name = 42` | `my_var_name = 42` (deterministic) |  | PASS | PASS |
| D64 | numbers-ops | `student underscore score underscore one plus equals ten` | `student_score_1 += 10` | `student_score_1 += 10` | `student_score_1 += 10` (deterministic) |  | PASS | PASS |
| D65 | numbers-ops | `count minus equals two` | `count -= 2` | `count -= 2` | `count -= 2` (deterministic) |  | PASS | PASS |
| D66 | numbers-ops | `value times equals three` | `value *= 3` | `value *= 3` | `value *= 3` (deterministic) |  | PASS | PASS |
| D67 | numbers-ops | `remainder equals ten modulo three` | `remainder = 10 % 3` | `remainder = 10 % 3` | `remainder = 10 % 3` (deterministic) |  | PASS | PASS |
| D68 | numbers-ops | `ratio equals ten divided by two` | `ratio = 10 / 2` | `ratio = 10 / 2` | `ratio = 10 / 2` (deterministic) |  | PASS | PASS |
| D69 | numbers-ops | `if score greater than or equal to fifty colon` | `if score >= 50:` | `if score >= fifty:` | `if score >= fifty:` (deterministic) |  | FAIL | FAIL |
| D70 | numbers-ops | `if score less than or equal to ten colon` | `if score <= 10:` | `if score <= 10:` | `if score <= 10:` (deterministic) |  | PASS | PASS |
| D71 | command-as-code | `stop equals five` | `stop = 5` | `stop = 5` | `stop = 5` (deterministic) |  | PASS | PASS |
| D72 | command-as-code | `run equals ten` | `run = 10` | `run = 10` | `run = 10` (deterministic) |  | PASS | PASS |
| D73 | command-as-code | `print open parenthesis double quote start over double quote close parenthesis` | `print("start over")` | `print("start over")` | `print("start over")` (deterministic) |  | PASS | PASS |
| D74 | command-as-code | `done equals true` | `done = True` | `done = true` | `done = true` (deterministic) |  | FAIL | FAIL |
| D75 | command-as-code | `indent four spaces continue` | `    continue` | `    continue` | `    continue` (deterministic) |  | PASS | PASS |
| D76 | command-as-code | `indent four spaces break` | `    break` | `    break` | `    break` (deterministic) |  | PASS | PASS |

- **Result:** FAIL (`deterministic`: 46/76 PASS, 30 FAIL; `API`: 51/76 PASS, 25 FAIL).
- **Severity:** Critical
- **Likely cause:** (1) `deterministic_spoken_to_python` converts symbol words, commas, homophones (`for loop`), and indent words (`tab`, `indent four spaces`) *inside* quoted strings before identifying string boundaries (`code_dictation.py:306-322`); (2) `_INDENT_PATTERNS` only recognizes 0/4/8 spaces (missing 12 / three tabs) and lacks `no indent`/`unindent` regex accuracy (`code_dictation.py:224-228`); (3) `_NUMBER_WORDS` stops at `twenty`, missing compounds (`twenty one`), `negative`, `**`, `//`, floats, `True`/`False`/`None`; (4) LLM fallback (`qwen2.5-coder:1.5b`) adds spurious 4-space indentation (`D25`, `D28`, `D34`), drops digits (`D52`), and hallucinated existing code (`D50`: `'   for a in range(2):'`).
- **Suggested solution:** Parse string-literal spans (`double quote ... double quote`, `single quote ... single quote`) *before* applying indent, homophone, comma-stripping, and symbol replacements in `backend/app/code_dictation.py`; support 12 spaces / `three tabs` and `no indent`; expand number parser (tens+ones, hundreds, `negative`, `point`), add `**`, `//`, and capitalize `True`/`False`/`None`; guard LLM fallback against adding indentation when `existing_code` does not end with `:` or copying lines from `existing_code`.
- **Risk:** Medium; requires thorough unit tests (all 76 QA cases) to avoid regressions on valid unquoted expressions.

### T2.02-B+R — Editing & Control Command Routing (8 Utterances)
- **ID and view:** `T2.02-B+R` (affects **B** heavily as voice editing relies on these commands; **R** also affected when using voice).
- **What is tested:** `POST /api/assistant/route` (`backend/app/main.py:435`, `backend/app/action_router.py:254`).
- **How:** Send 8 editing/control utterances with `lesson_tab='practice'` context.
- **Expected output:** Exact action type and params shown below.

| ID | Utterance | Expected | Actual | Result |
|---|---|---|---|---|
| C01 | `replace line 2 with print open parenthesis x close parenthesis` | `editor.replace_line {'line': 2}` | `editor.replace_line {'line': 2, 'utterance': 'print open parenthesis x close parenthesis'} (source=fast-path)` | PASS |
| C02 | `replace line two with print open parenthesis x close parenthesis` | `editor.replace_line {'line': 2}` | `editor.replace_line {'line': 2, 'utterance': 'print(open parenthesis x close parenthesis}'} (source=llm)` | PASS |
| C03 | `delete line 2` | `editor.delete_line {'line': 2}` | `editor.delete_line {'line': 2} (source=fast-path)` | PASS |
| C04 | `delete line two` | `editor.delete_line {'line': 2}` | `editor.delete_line {'line': 2} (source=llm)` | PASS |
| C05 | `undo` | `editor.delete_line {}` | `audio.stop {} (source=llm)` | FAIL |
| C06 | `undo last line` | `editor.delete_line {'line': None}` | `editor.delete_line {'line': None} (source=fast-path)` | PASS |
| C07 | `start over` | `editor.clear {}` | `audio.replay {} (source=fast-path)` | FAIL |
| C08 | `clear editor` | `editor.clear {}` | `editor.clear {} (source=fast-path)` | PASS |

- **Result:** FAIL (6/8 PASS, 2 FAIL).
- **Severity:** High
- **Likely cause:** `match_fast_path` matches `start over` to `audio.replay` unconditionally even when `lesson_tab == 'practice'` (`action_router.py:289`); bare `undo` is not in the fast-path regex (`action_router.py:431`) and LLM routes it to `audio.stop`; `replace/delete line two` rely on LLM fallback because fast-path only matches `\d+`.
- **Suggested solution:** Normalize spoken line numbers (`one`..`twenty`) to digits in `match_fast_path`; add bare `undo` -> `editor.delete_line` when `lesson_tab == 'practice'`; make `start over` context-aware (`editor.clear` on practice tab when audio isn't playing, or clarify).
- **Risk:** Low-Medium; verify existing `test_action_router.py` expectations.

### T2.03-B — Pedagogical Error-Preservation Check (LLM Fallback, 3x Reruns)
- **ID and view:** `T2.03-B` (primarily **B**: a blind learner must hear about their syntax mistake, not have it silently rewritten).
- **What is tested:** `POST /api/editor/dictate` LLM fallback (`backend/app/code_dictation.py:440`, `backend/app/prompts/code_dictation_system.md`).
- **How:** Send 8 deliberately flawed student utterances; rerun every LLM-routed case 3 times.
- **Expected output:** Syntax/logic mistakes are preserved or explicitly warned in `spoken_confirmation` without silent fixes.

| ID | Mistake Type | Utterance | Expected Behavior | Attempts (Code / Source / Warning) | Result |
|---|---|---|---|---|---|
| P01 | missing-colon | `for n in range open parenthesis one comma six close parenthesis` | Preserve missing colon AND warn student (do not silently add colon) | 3x consistent: `    for n in range(1, 6)` (src=llm, warn='Remember to end this line with a colon.') | FAIL (bogus indent added 3/3, warning OK) |
| P02 | missing-close-paren | `print open parenthesis hello` | Preserve missing paren/quotes AND warn student | 3x consistent: `print(hello)` (src=llm, warn=None) | FAIL (3/3) |
| P03 | missing-closing-quote | `name equals double quote Ada` | Preserve missing closing quote AND warn student | 3x consistent: `name = "Ada"` (src=llm, warn=None) | FAIL (3/3) |
| P04 | missing-comma-in-range | `For number in range, open parenthesis, 1, 6, close parenthesis, colon.` | Warn student about missing comma in range(1 6) rather than silently fixing | 3x consistent: `    for number in range(1, 6):` (src=llm, warn=None) | FAIL (3/3) |
| P05 | wrong-loop-logic | `indent four spaces count equals count plus one` | Keep count = count + 1 verbatim (valid syntax; do not alter student's logic) | 1x consistent: `    count = count + 1` (src=deterministic, warn=None) | PASS |
| P06 | invalid-double-eq | `if x equals space equals five colon` | Warn about invalid equality syntax rather than silently rewriting silently | 3x consistent: `    if x == ' ' == 5:` (src=llm, warn=None) | FAIL (3/3) |
| P07 | missing-indent | `print open parenthesis count close parenthesis` | Keep indent 0 AND warn student that 4 spaces may be needed | 1x consistent: `print(count)` (src=deterministic, warn='Note: the previous line ended with a colon, so this line may need four spaces of indentation.') | PASS |
| P08 | typo-print | `prnt open parenthesis name close parenthesis` | Keep typo `prnt` verbatim (valid call syntax) without auto-correcting | 1x consistent: `prnt(name)` (src=deterministic, warn=None) | PASS |

- **Result:** FAIL (3/8 PASS, 5/8 FAIL: `P01`, `P02`, `P03`, `P04`, `P06`).
- **Severity:** High
- **Likely cause:** `code_dictation_system.md` asks the LLM to output valid Python ('closest Python line') and does not forbid silently closing parens/quotes or inserting commas; `validate_python_line` then passes the LLM-fixed line with `warning: None`.
- **Suggested solution:** Update `backend/app/prompts/code_dictation_system.md` and `code_dictation.py` to ALWAYS keep the deterministic invalid syntax warning (e.g. unclosed paren, unclosed quote, missing colon, missing comma) whenever the student's spoken tokens were malformed, even if the LLM suggests a repaired line.
- **Risk:** Low; improves learning feedback for blind beginners.

**Phase 2 Totals:** B+R: 0 PASS, 2 FAIL (`T2.01-B+R`, `T2.02-B+R`) | B: 0 PASS, 1 FAIL (`T2.03-B`) | R: see `T2.01-B+R`/`T2.02-B+R` (typed editor unaffected by dictation bugs).

---

## Phase 3 — Code Runner Differential & Check Answer (`B`, `R`, `B+R`)

> **Summary:** **26/60 MATCH** (43.3%) | **17 SILENT WRONG OUTPUT** | **16 MISSING ERROR** | **1 HONEST UNSUPPORTED** | Check Answer bypasses accepted: **7/7**.

### T3.01-B+R — Differential Test: `src/utils/runPython.js` vs CPython 3.13 (60 Programs)
- **ID and view:** `T3.01-B+R` (affects **B** critically because wrong output is spoken verbatim as truth and students cannot inspect subtle errors; **R** sees wrong output with no traceback).
- **What is tested:** `runSimplePython` (`src/utils/runPython.js:3-289`).
- **How:** `node qa/test_phase3_runner.mjs` (runs each program in CPython 3.13 with 3s timeout and in `runSimplePython` with 2s per-case timeout).
- **Expected output:** Output or error category matches real CPython 3.13 (or explicitly reports unsupported instead of silent wrong output).
- **Actual output (ranked: SILENT WRONG OUTPUT > MISSING ERROR > HONEST UNSUPPORTED > MATCH):**

| ID | Category | Program | CPython 3.13 | `runPython.js` | Status |
|---|---|---|---|---|---|
| R22 | branching | if/else true branch | `["big"]` | `["big", "small"]` | **SILENT WRONG OUTPUT** |
| R24 | branching | if/elif/else middle branch | `["two"]` | `["two", "other"]` | **SILENT WRONG OUTPUT** |
| R25 | branching | if with break inside loop + else | `["not two", "two", "not two", "not two"]` | `["not two", "two", "not two", "not two", "not two"]` | **SILENT WRONG OUTPUT** |
| R26 | boolean | and condition | `["ok"]` | `[]` | **SILENT WRONG OUTPUT** |
| R27 | boolean | or condition | `["ok"]` | `[]` | **SILENT WRONG OUTPUT** |
| R28 | boolean | not condition | `["ok"]` | `[]` | **SILENT WRONG OUTPUT** |
| R29 | boolean | True/False booleans | `["yes", "True"]` | `["True"]` | **SILENT WRONG OUTPUT** |
| R31 | strings | string concatenation | `["hello world"]` | `["a + \" \" + b"]` | **SILENT WRONG OUTPUT** |
| R32 | strings | string literal concat | `["hi!"]` | `["hi\" + \"!"]` | **SILENT WRONG OUTPUT** |
| R33 | strings | string repeat | `["hahaha"]` | `["\"ha\" * 3"]` | **SILENT WRONG OUTPUT** |
| R34 | strings | f-string | `["Hello Ada"]` | `["f\"Hello {name}\""]` | **SILENT WRONG OUTPUT** |
| R35 | strings | len function | `["5"]` | `["len(\"hello\")"]` | **SILENT WRONG OUTPUT** |
| R37 | strings | escaped quote in string | `["say \"hi\""]` | `["say \\\"hi\\\""]` | **SILENT WRONG OUTPUT** |
| R39 | arithmetic | floor division // | `["3"]` | `["7 // 2"]` | **SILENT WRONG OUTPUT** |
| R46 | comparison | type coercion 1 == '1' | `["done"]` | `["EQUAL", "done"]` | **SILENT WRONG OUTPUT** |
| R54 | comments | inline comment after stmt | `["5"]` | `["5 # set x"]` | **SILENT WRONG OUTPUT** |
| R57 | expressions | nested call print(int(3.9)) | `["3"]` | `["int(3.9)"]` | **SILENT WRONG OUTPUT** |
| R09 | syntax-error | missing colon on for | `"ERROR: SyntaxError: expected ':'"` | `["i"]` | **MISSING ERROR** |
| R10 | syntax-error | missing colon on if | `"ERROR: SyntaxError: expected ':'"` | `["yes"]` | **MISSING ERROR** |
| R11 | syntax-error | missing colon on while | `"ERROR: SyntaxError: expected ':'"` | `[]` | **MISSING ERROR** |
| R12 | syntax-error | unclosed paren in print | `"ERROR: SyntaxError: '(' was never closed"` | `[]` | **MISSING ERROR** |
| R13 | syntax-error | unclosed quote | `"ERROR: SyntaxError: unterminated string literal (detected at line 1)"` | `["\"Ada"]` | **MISSING ERROR** |
| R14 | syntax-error | invalid operator x = = 5 | `"ERROR: SyntaxError: invalid syntax"` | `["= 5"]` | **MISSING ERROR** |
| R15 | syntax-error | break outside loop | `"ERROR: SyntaxError: 'break' outside loop"` | `[]` | **MISSING ERROR** |
| R16 | syntax-error | bad indentation | `"ERROR: IndentationError: unexpected indent"` | `["1"]` | **MISSING ERROR** |
| R17 | name-error | undefined var in print | `"ERROR: NameError: name 'missing_var' is not defined"` | `["missing_var"]` | **MISSING ERROR** |
| R18 | name-error | undefined var in assign rhs | `"ERROR: NameError: name 'y' is not defined"` | `["y + 1"]` | **MISSING ERROR** |
| R19 | name-error | undefined var in condition | `"ERROR: NameError: name 'ghost' is not defined"` | `[]` | **MISSING ERROR** |
| R20 | name-error | typo prnt instead of print | `"ERROR: NameError: name 'prnt' is not defined. Did you mean: 'print'?"` | `[]` | **MISSING ERROR** |
| R21 | name-error | undefined var in compound += | `"ERROR: NameError: name 'total' is not defined"` | `["5"]` | **MISSING ERROR** |
| R43 | arithmetic | division by zero | `"ERROR: ZeroDivisionError: division by zero"` | `["5 / 0"]` | **MISSING ERROR** |
| R51 | loops | range step 0 (error) | `"ERROR: ValueError: range() arg 3 must not be zero"` | `["1", "2", "3", "4"]` | **MISSING ERROR** |
| R53 | loops | infinite while True | `"ERROR: spawnSync python ETIMEDOUT"` | `[]` | **MISSING ERROR** |
| R52 | loops | long loop 120 iterations | `["120"]` | `["(stopped after 100 loop iterations)", "100"]` | **HONEST UNSUPPORTED** |
| R01 | lesson | getting-started starter | `["Hello, BlindCode!"]` | `["Hello, BlindCode!"]` | **MATCH** |
| R02 | lesson | for-loop example | `["1", "2", "3", "4", "5"]` | `["1", "2", "3", "4", "5"]` | **MATCH** |
| R03 | lesson | for-each-loop example | `["apple", "banana", "cherry"]` | `["apple", "banana", "cherry"]` | **MATCH** |
| R04 | lesson | while-loop example | `["3", "2", "1"]` | `["3", "2", "1"]` | **MATCH** |
| R05 | lesson | nested-loops example | `["1 1", "1 2", "1 3", "2 1", "2 2", "2 3"]` | `["1 1", "1 2", "1 3", "2 1", "2 2", "2 3"]` | **MATCH** |
| R06 | lesson | loop-control example | `["1", "2", "4", "5"]` | `["1", "2", "4", "5"]` | **MATCH** |
| R07 | lesson | variables example | `["Ada"]` | `["Ada"]` | **MATCH** |
| R08 | lesson | loop-control script break+continue | `["1", "2", "4"]` | `["1", "2", "4"]` | **MATCH** |
| R23 | branching | if/else false branch | `["small"]` | `["small"]` | **MATCH** |
| R30 | boolean | if flag == False | `["off"]` | `["off"]` | **MATCH** |
| R36 | strings | for-each over string | `["c", "a", "t"]` | `["c", "a", "t"]` | **MATCH** |
| R38 | strings | empty print() | `["a", "", "b"]` | `["a", "", "b"]` | **MATCH** |
| R40 | arithmetic | exponent ** | `["8"]` | `["8"]` | **MATCH** |
| R41 | arithmetic | modulo % | `["1"]` | `["1"]` | **MATCH** |
| R42 | arithmetic | division / | `["2.5"]` | `["2.5"]` | **MATCH** |
| R44 | arithmetic | precedence (1+2)*3 | `["9"]` | `["9"]` | **MATCH** |
| R45 | arithmetic | negative number arithmetic | `["-3"]` | `["-3"]` | **MATCH** |
| R47 | arithmetic | compound += -= | `["24"]` | `["24"]` | **MATCH** |
| R48 | loops | range single arg | `["0", "1", "2", "3"]` | `["0", "1", "2", "3"]` | **MATCH** |
| R49 | loops | range negative step | `["5", "4", "3", "2"]` | `["5", "4", "3", "2"]` | **MATCH** |
| R50 | loops | range step 2 | `["0", "2", "4", "6"]` | `["0", "2", "4", "6"]` | **MATCH** |
| R55 | loops | nested continue outer vs inner | `["1 1", "1 3", "2 1", "2 3"]` | `["1 1", "1 3", "2 1", "2 3"]` | **MATCH** |
| R56 | expressions | multi-arg print with expr | `["val 5"]` | `["val 5"]` | **MATCH** |
| R58 | loops | range with var stop | `["1", "2", "3"]` | `["1", "2", "3"]` | **MATCH** |
| R59 | loops | print inside loop + after loop | `["1", "2", "3", "end"]` | `["1", "2", "3", "end"]` | **MATCH** |
| R60 | strings | print comma inside string | `["hello, world"]` | `["hello, world"]` | **MATCH** |

- **Result:** FAIL (17 silent wrong outputs, 16 missing errors, 1 honest unsupported, 26 matches out of 60).
- **Severity:** Critical
- **Likely cause:** `runPython.js` is a regex line interpreter with no AST/syntax check, no `else`/`elif` skipping (so `else` lines are ignored and their indented bodies execute as top-level statements), no NameError tracking (unknown identifiers return verbatim strings from `evalExpr`), no `and`/`or`/`not`, no string concat/repeat/f-strings, JS loose `==` (`1 == '1'` is true), no inline comment stripping, and no `//`/`ZeroDivisionError`/`range(...,0)` checks.
- **Suggested solution:** Either run real Python safely (e.g., Pyodide in-browser WASM or a sandboxed backend subprocess with `resource`/timeout limits) OR, minimally, validate syntax with the backend's `ast.parse` before executing and make `runPython.js` explicitly reject unsupported constructs (`else`/`elif`, `and`/`or`, f-strings, `//`, undefined names) with clear spoken errors instead of executing wrong branches or printing raw expressions. Also switch `==`/`!=` in `evalCondition` (`runPython.js:278-281`) to strict equality (`===`/`!==`).
- **Risk:** Medium for strict error checking (could break non-standard snippets); High if executing untrusted code on backend without strict sandboxing (prefer Pyodide or AST-based evaluator).

### T3.02-B+R — Check Answer Bypass Testing (6 Coding Lessons)
- **ID and view:** `T3.02-B+R` (both **B** and **R** receive false praise `'matches the practice goal perfectly!'` for wrong/hardcoded code).
- **What is tested:** `checkPracticeCode` (`src/pages/WorkspacePage.jsx:783-809`).
- **How:** Run 7 wrong/hardcoded solutions matching `practice_expected_output` via `qa/test_phase3_runner.mjs`.
- **Expected output:** Hardcoded prints and wrong constructs (e.g., `for` instead of `while`) are rejected with constructive feedback.
- **Actual output:**

| ID | Lesson | Wrong / Hardcoded Solution | Expected Output | Accepted? |
|---|---|---|---|---|
| CA01 | `for-loop` | hardcoded prints 1..5 (no loop) | `["1", "2", "3", "4", "5"]` | **YES (FAIL)** |
| CA02 | `for-each-loop` | hardcoded fruit prints (no list/loop) | `["apple", "banana", "cherry"]` | **YES (FAIL)** |
| CA03 | `while-loop` | hardcoded 3,2,1 (no while) | `["3", "2", "1"]` | **YES (FAIL)** |
| CA04 | `nested-loops` | hardcoded 6 pairs (no nested loop) | `["1 1", "1 2", "1 3", "2 1", "2 2", "2 3"]` | **YES (FAIL)** |
| CA05 | `loop-control` | hardcoded 1,2,4,5 (no continue) | `["1", "2", "4", "5"]` | **YES (FAIL)** |
| CA06 | `variables` | literal print('Ada') (no variable) | `["Ada"]` | **YES (FAIL)** |
| CA07 | `while-loop` | wrong construct: for loop instead of while | `["3", "2", "1"]` | **YES (FAIL)** |

- **Result:** FAIL (7/7 wrong solutions accepted as perfect).
- **Severity:** High
- **Likely cause:** `checkPracticeCode` (`WorkspacePage.jsx:798-800`) compares ONLY printed output lines (`actual` vs `practice_expected_output`) and never checks the AST or required constructs (`for`, `while`, `continue`, nested loop, variable assignment).
- **Suggested solution:** Add a lightweight AST/rule check endpoint (or client-side structural check) verifying lesson-specific required constructs (e.g., `for-loop` requires a `For` + `range` node; `variables` requires an `Assign` + variable in `print`; `loop-control` requires `Continue`).
- **Risk:** Low; keep output checks alongside construct checks so valid variable-name variations remain accepted.

**Phase 3 Totals:** B+R: 0 PASS, 2 FAIL (`T3.01-B+R`, `T3.02-B+R`).

---

## Phase 4 — Lesson Content, Parity & Audio Audit (`B`, `R`)

> JSON Parity (`src/data/lessonsData.json` vs `backend/app/lessons_data.json`): `json_equal=True`, `bytes_equal=True`.

### T4.01-B+R — Frontend/Backend Lesson JSON Parity
- **ID and view:** `T4.01-B+R`
- **What is tested:** `src/data/lessonsData.json` vs `backend/app/lessons_data.json`.
- **How:** Byte-for-byte and parsed JSON comparison in `qa/test_phase4_lessons.py`.
- **Expected output:** Both files identical.
- **Actual output:** `json_equal=True, bytes_equal=True`
- **Result:** PASS

### T4.02-B & T4.02-R — Per-Lesson Script, Audio, Example (Way 1 & Way 2), Walkthrough & Practice Consistency
- **ID and view:** `T4.02-B` (blind user hears off-by-one line numbers, references to missing starter code, and wrong `loop-control` code/output) and `T4.02-R` (sighted user sees same contradictions between script text, example code box, and empty editor).
- **What is tested:** All 7 lessons in `src/data/lessonsData.json` and `public/audio/lessons/*.wav`.
- **How:** Verify WAV headers/durations vs `duration_label`, transcribe every WAV with `faster-whisper` and measure word overlap vs `script`, compare `script`/`concept_explanation`/`example.code`/`syntax_lines`/`code_walkthrough`/`practice_prompt`/`starter_code`/`practice_expected_output`, and execute every `example.code` in both CPython and `runPython.js`.
- **Expected output:** Audio duration matches label within 3s, WAV matches script (>=85%), line numbers match `example.code`/`starter_code`, script matches `example.code` and `practice_expected_output`, and CPython == `runPython.js` == `practice_expected_output`.

| Lesson ID | WAV Dur (Label) | Overlap | Script Line Refs vs Example Lines | Issues Found | Result (B) | Result (R) |
|---|---|---|---|---|---|---|
| `getting-started` | 79.21s (1:00) | 98.3% | [] vs 0 lines | duration_label '1:00' (60s) differs from actual WAV 79.21s; Script instructs pressing Space key to ask AI Tutor without noting Space does not work inside inputs/buttons/editor; Welcome script does not mention Alt+D or voice code dictation mode | FAIL | FAIL |
| `for-loop` | 97.51s (1:38) | 89.5% | [2, 3] vs 2 lines | Script references line numbers [2, 3] (assumes header comment on line 1), but example.code has only 2 lines (1..2) and starter_code is empty; Script tells student to edit existing code in editor, but starter_code is empty | FAIL | FAIL |
| `for-each-loop` | 73.59s (1:14) | 97.5% | [2, 3, 4] vs 3 lines | Script references line numbers [2, 3, 4] (assumes header comment on line 1), but example.code has only 3 lines (1..3) and starter_code is empty | FAIL | FAIL |
| `while-loop` | 81.1s (1:21) | 90.1% | [2, 3, 4, 5] vs 4 lines | Script references line numbers [2, 3, 4, 5] (assumes header comment on line 1), but example.code has only 4 lines (1..4) and starter_code is empty; Script tells student to edit existing code in editor, but starter_code is empty | FAIL | FAIL |
| `nested-loops` | 88.74s (1:29) | 83.1% | [2, 3, 4] vs 3 lines | WAV transcript word overlap with script is 83.1% (<85%); Script references line numbers [2, 3, 4] (assumes header comment on line 1), but example.code has only 3 lines (1..3) and starter_code is empty; Script tells student to edit existing code in editor, but starter_code is empty | FAIL | FAIL |
| `loop-control` | 80.72s (1:21) | 88.0% | [2, 3, 4, 5, 6, 7] vs 4 lines | Script references line numbers [2, 3, 4, 5, 6, 7] (assumes header comment on line 1), but example.code has only 4 lines (1..4) and starter_code is empty; Script tells student to edit existing code in editor, but starter_code is empty; Script walks through an example with BOTH continue (line 3) and break (line 5) printing '1, 2, and 4', whereas example.code/walkthrough/practice only use continue (printing 1, 2, 4, 5) | FAIL | FAIL |
| `variables` | 58.91s (0:59) | 98.1% | [2, 3] vs 2 lines | Script references line numbers [2, 3] (assumes header comment on line 1), but example.code has only 2 lines (1..2) and starter_code is empty; Script tells student to edit existing code in editor, but starter_code is empty | FAIL | FAIL |

- **Result:** FAIL (0/7 lessons fully consistent for B; 0/7 for R). Note: `nested-loops` 83.1% overlap is likely Whisper digit/punctuation normalization on spoken numbers (`1 1`, `1 2`, etc.) — see transcript preview in `qa/phase4_results.json` — while the line-number/empty-editor and `loop-control` mismatches are real content contradictions.
- **Severity:** High (`loop-control` contradicts itself on `break` vs `continue` and output `1, 2, 4` vs `1, 2, 4, 5`; all 6 coding lessons have +1 line-number offsets and tell students to edit code in an empty editor; `getting-started` duration off by 19.2s and omits `Alt+D`).
- **Likely cause:** Commit `6996c09` emptied `starter_code` and added 2-way `example` blocks without updating `script` text or re-recording lesson WAVs.
- **Suggested solution:** Update `script` (and re-record affected WAVs with Piper) in both `src/data/lessonsData.json` and `backend/app/lessons_data.json` so line numbers start at line 1 matching `example.code`, remove references to editing pre-filled starter code (or instruct dictating from scratch), align `loop-control` script/audio with the 4-line `continue` example (or add `break` to `example.code` and expected output), fix `getting-started` `duration_label` to `1:19`, qualify the `Space` shortcut, and mention `Alt+D` dictation.
- **Risk:** Low-Medium (re-recording WAVs replaces static audio files; keep both JSON copies identical).

**Phase 4 Totals:** B+R: 1 PASS, 0 FAIL (`T4.01-B+R`) | B: 0 PASS, 7 FAIL (all 7 lessons have issues in `T4.02-B`) | R: 0 PASS, 7 FAIL (`T4.02-R`).

---

## Phase 5 — Full Browser Journeys in Chrome & Edge (`5B` & `5R`)

> Fresh temporary browser profiles (`tempfile.mkdtemp`). Zero autoplay or permission bypass flags used.
> Spoken output was instrumented separately (`window.speechSynthesis.speak`, `HTMLMediaElement.prototype.play`, `POST /api/tts`) from DOM `[aria-live]` / `role="status"` mutations.

### 5B — Blind Student (Keyboard Only, Zero Mouse Clicks, Chrome & Edge)

| Step | Action | Keys | Actually Spoken (Chrome) | Actually Spoken (Edge) | `aria-live` Only | Result (B) |
|---|---|---|---|---|---|---|
| `5B-01` | Sign-in landing + Tab order | `navigate + Tab x12` | (NONE) | (NONE) | (none) | **FAIL** |
| `5B-02` | Sign-in password typing feedback & leak | `type 'Ab1!' into #password` | (NONE) | (NONE) | Character 1: capital A.; Character 2: b.; Character 3: 1.; Character 4: !. | **FAIL** |
| `5B-03` | Sign-in wrong credentials error | `Enter on login form` | (NONE) | (NONE) | Signing in. Please wait.; Incorrect email or password. | **FAIL** |
| `5B-04` | Open Sign Up page via keyboard | `Enter on 'Create an account'` | (NONE) | (NONE) | (none) | **FAIL** |
| `5B-05` | Sign Up short password validation | `Enter with 3-char password` | (NONE) | (NONE) | Your password is too short. Please enter a password with at least 8 characters. | **FAIL** |
| `5B-06` | Sign Up success -> Workspace & Welcome auto-play | `Enter on valid signup` | [AUDIO:playing] http://localhost:5173/audio/lessons/getting-started.wav | [AUDIO:playing] http://localhost:5173/audio/lessons/getting-started.wav | Creating your account. Please wait.; Signed in as qa_5b_chrome_e1a2ab@example.test. Welcome to BlindCode is open.; No saved code found for getting_started.py.; Playing Welcome to B | **PASS** |
| `5B-07` | Walk all 7 lessons via keyboard (next-item button) | `Enter on 'Go to next item' x6` | (NONE) | (NONE) | Opened For Loop (with range). Repeat an action a fixed number of times using a for loop and range().; No saved code found for for_loop.py.; Opened For-Each Loop (Lists & Strings).  | **FAIL** |
| `5B-08` | Play Way 2 Syntax Word-by-Word | `Enter on '2. Syntax Word-by-Word'` | Line 2: indent four spaces, print, open parenthesis, number, close parenthesis.; Line 1: for, number, in, range, open parenthesis, 1, comma, 6, close parenthesis, colon.; [AUDIO:pl | Line 2: indent four spaces, print, open parenthesis, number, close parenthesis.; Line 1: for, number, in, range, open parenthesis, 1, comma, 6, close parenthesis, colon.; [AUDIO:pl | Line 1: for, number, in, range, open parenthesis, 1, comma, 6, close parenthesis, colon. Line 2: indent four spaces, print, open parenthesis, number, close parenthesis. | **PASS** |
| `5B-09` | Escape silences active speech | `Escape` | (NONE) | (NONE) | Silenced. | **PASS** |
| `5B-10` | Enter Practice Task (auto-narration + focus) | `Enter on 'Practice Task' tab` | Sure, I'd be happy to help you with that!; Let's get started.; [AUDIO:playing] blob:http://localhost:5173/f58fdcd3-5db4-451d-a77e-6b5e6750b0c0 | Sure, let's get started!; The lesson title is "For Loop (with range)".; [AUDIO:playing] blob:http://localhost:5173/ce7cae2c-609d-428e-a092-e8e2b3dac7e1 | Paused For Loop (with range) audio. | **PASS** |
| `5B-11` | Tab key inside code editor (trap check) | `Tab inside textarea.code-input` | (NONE) | (NONE) | (none) | **FAIL** |
| `5B-12` | Run code via keyboard | `Enter on Run button` | (NONE) | (NONE) | Ran for_loop.py. 5 output lines. | **FAIL** |
| `5B-13` | Check Answer via keyboard | `Enter on Check Answer` | In your empty code editor, write a for loop from scratch using range(1, 6) that prints the numbers 1 through 5, one number per line.; Awesome work! Your code printed 1, 2, 3, 4, 5, | 2.; Understand how range(1, 6) generates numbers from 1 through 5.; Awesome work! Your code printed 1, 2, 3, 4, 5, which matches the practice goal perfectly!; 3.; [AUDIO:playing] b | Awesome work! Your code printed 1, 2, 3, 4, 5, which matches the practice goal perfectly!; Your code in for_loop.py has been saved. | **PASS** |
| `5B-14` | Space shortcut inside input vs body | `Type 'a b' in tutor input; Space on body` | (NONE) | (NONE) | (none) | **PASS** |
| `5B-15` | Sign out via keyboard | `Enter on avatar button` | Understand how range(1, 6) generates numbers from 1 through 5. | (NONE) | (none) | **FAIL** |
| `5B-16` | Re-sign-in via keyboard | `Enter on Sign in` | [AUDIO:playing] http://localhost:5173/audio/lessons/getting-started.wav | [AUDIO:playing] http://localhost:5173/audio/lessons/getting-started.wav | (none) | **PASS** |

#### 5B Failure Details
- **`5B-01-B` (Critical):** `SignInPage.jsx` never calls `speakText` on mount. Fix: optionally speak a concise welcome or orienting line on user action/focus, or document screen-reader/F2/Alt+V entry. Risk: Low (watch browser autoplay policy before first gesture).
- **`5B-02-B` (High, Security+UX):** `SignInPage.jsx:57` renders `Character N: <char>.` into a **visible** `role="status"` banner and never calls `speakText`. Fix: stop rendering password characters visibly in DOM status banners; for blind mode provide an opt-in accessible mode rather than exposing plaintext chars on screen. Risk: Low.
- **`5B-03-B`, `5B-05-B`, `5B-07-B`, `5B-12-B` (High/Critical):** `setAnnounce` (`VoiceAssistantContext.jsx:144`) ONLY updates an `sr-only` `aria-live` div (`VoiceAssistantContext.jsx:994`). Auth errors, lesson switches, and **Run button output** are completely silent for blind students without a screen reader. Fix: call `speakText(...)` for auth validation errors, lesson switches, and `runCode()` output (speaking actual output lines!). Risk: Low; keep `cancelSpeech()` on rapid navigation.
- **`5B-04-B` (High):** Switching Sign In <-> Sign Up drops focus to `BODY`. Fix: focus `#page-heading` (`tabIndex={-1}`) or first input on view transition in `SignInPage.jsx`/`SignUpPage.jsx`. Risk: Very low.
- **`5B-11-B` (High):** `WorkspacePage.jsx:2063` intercepts `Tab` inside `textarea.code-input` to insert 4 spaces, trapping keyboard-only users. Fix: support `Ctrl+M` toggle or `Escape`+`Tab` escape hatch and announce it. Risk: Low.
- **`5B-15-B` (High):** In Chrome, signing out while practice intro narration was still queued let stale audio speak `'Understand how range(1, 6)...'` on the Sign In page (`App.jsx:23` does not call `interruptAll()`). Fix: call `interruptAll()` inside `signOut()` / `WorkspacePage` unmount cleanup. Risk: Very low.

### 5R — Regular User (Mouse + Keyboard + Screen, Chrome & Edge)

| Check ID | Feature | Chrome | Edge | Detail |
|---|---|---|---|---|
| `5R-01` | All 7 lessons clickable | PASS | PASS | `['Welcome to BlindCode', 'For Loop (with range)', 'For-Each Loop (Lists & Strings)', 'While Loop', 'Nested Loops', 'Loop Control: break & continue', 'Variables in Python']` |
| `5R-02` | Audio player speed/mute/restart controls | PASS | PASS | `speed 1x->1.25x, muted_label=Unmute audio` |
| `5R-03` | Type code, Run (clickable), Check Answer & Stop control | FAIL | FAIL | `run_click_error=Locator.click: Timeout 4000ms exceeded. \| - <select class="voice-speed-select" aria-label="Tutor voice speed">…</select> from <aside class="tutor" aria-label="AI T` |
| `5R-04` | Session persistence on browser reload | FAIL | FAIL | `stayed_signed_in=False` |
| `5R-05` | Saved draft restored after reload + sign-in | PASS | PASS | `restored='for number in range(1, 6):\n    print(number)'` |
| `5R-06` | Speed selector & focus outline | PASS | PASS | `speed=slow, outline={'outlineStyle': 'solid', 'outlineWidth': '3px', 'outlineColor': 'rgb(232, 163, 23)'}` |
| `5R-07` | Sign out returns to Sign In page | PASS | PASS | `Returned to #page-heading` |
| `5R-08` | Horizontal overflow at 1366x768 | PASS | PASS | `scrollW=1366 / innerW=1366` |
| `5R-09` | Responsive layout at 800x600 (narrow) | FAIL | FAIL | `scrollW=1020 / innerW=800` (AI Tutor panel & restart icon clipped) |
| `5R-10` | Responsive layout at 683x384 (200% zoom equiv) | FAIL | FAIL | `scrollW=1020 / innerW=683` (editor & practice prompt clipped vertically) |
| `5R-11` | WCAG AA Contrast (sampled Auth & Workspace selectors) | PASS | PASS | 0 sampled selectors below 4.5:1 in both Chrome & Edge |

#### 5R Failure Details & Screenshots
- **`5R-03-R` (High — Chrome & Edge):** Opening all 7 lessons overflows `.tabs` horizontally under `<aside class="tutor">`, hiding `loop_control.py`, `variables.py`, and the **`Run` button** behind `<select class="voice-speed-select">` (`intercepts pointer events`). Screenshots: `qa/screenshots/5R_chrome_practice_1366x768.png`, `qa/screenshots/5R_msedge_practice_1366x768.png`. Fix: make the tab strip scrollable (`overflow-x: auto; min-width: 0; flex: 1`) while keeping `.tab-actions` (`Run`) pinned/sticky on the right (`flex-shrink: 0`), and add tab close (`×`) buttons in `WorkspacePage.jsx` + `workspace.css`. Risk: Low.
- **`5R-04-R` (Medium — Chrome & Edge):** Reloading the page logs the user out because JWT is kept only in React state (`App.jsx:10`). Fix: persist token in `sessionStorage` (or HttpOnly cookie) with graceful expiry check. Risk: Low-Medium.
- **`5R-09-R`, `5R-10-R` (Medium — Chrome & Edge):** `workspace.css:3,87` hardcodes `min-width: 1020px`, causing horizontal overflow at 800x600 and 200% zoom (`scrollW: 1020`) and clipping the AI Tutor sidebar, restart button outside capsule player, and editor area. Screenshots: `qa/screenshots/5R_chrome_workspace_800x600.png`, `qa/screenshots/5R_chrome_workspace_200pct.png`. Fix: add responsive CSS breakpoints (`@media (max-width: 1100px)`) to stack or drawer the sidebar and AI Tutor panels cleanly. Risk: Medium.
- **Screenshots captured:** `qa\screenshots\5R_chrome_signin_1366x768.png, qa\screenshots\5R_chrome_workspace_1366x768.png, qa\screenshots\5R_chrome_practice_1366x768.png, qa\screenshots\5R_chrome_workspace_800x600.png, qa\screenshots\5R_chrome_workspace_200pct.png, qa\screenshots\5R_msedge_signin_1366x768.png, qa\screenshots\5R_msedge_workspace_1366x768.png, qa\screenshots\5R_msedge_practice_1366x768.png, qa\screenshots\5R_msedge_workspace_800x600.png, qa\screenshots\5R_msedge_workspace_200pct.png`
- **Observed API hosts during 5R:** Chrome `['localhost:8000']`, Edge `['localhost:8000']`

**Phase 5 Totals:** B: 7 PASS, 9 FAIL (same in Chrome & Edge) | R: 7 PASS, 4 FAIL (same in Chrome & Edge).

---

## Phase 6 — Voice Round Trip & Synthetic Fake-Mic (`B`, `R`)

> **Important limitation:** These tests use **synthetic Piper TTS WAV audio**, which is cleaner and easier to recognize than real students (especially Egyptian-accented English, background noise, or hesitant speech). Real microphone accuracy and Web Speech `"Hey, Vision"` wake word are marked **NOT VERIFIED** below for manual testing.
> GPU vs CPU: `ollama ps` confirmed `qwen2.5-coder:1.5b` ran on **100% CPU** (1.2 GB, 4096 context).
> **Summary:** Commands **9/10** (avg WER `0.133`) | Dictation **6/10** (avg WER `0.075`) | Avg STT **`847.7 ms`** | Avg TTS reply **`150.5 ms`** | Avg round trip **`1804.9 ms`**.

### T6.01-B+R — Synthetic Voice Round-Trip Table (20 Piper WAVs -> `/api/stt` -> Route/Dictate -> `/api/tts`)
- **ID and view:** `T6.01-B+R` (critically impacts **B**, who depends entirely on voice input/output; impacts **R** when using voice mode).
- **What is tested:** `POST /api/tts` -> `POST /api/stt` (`faster-whisper base.en`) -> `POST /api/assistant/route` or `POST /api/editor/dictate` -> `POST /api/tts`.
- **How:** `python qa/test_phase6_voice_roundtrip.py` + 3x LLM reruns (`qa/rerun_p6_llm.py`).
- **Expected output:** Exact action or Python code line matches the spoken input.

| ID | Kind | Input Text | Whisper STT Transcript | WER | Expected | Actual | STT ms | Route/Dict ms | TTS ms | Total ms | Result |
|---|---|---|---|---|---|---|---|---|---|---|---|
| V01 | command | `go to practice` | `go to practice.` | 0.0 | `tab.practice {}` | `tab.practice {} (src=fast-path)` | 2487.2 | 3.9 | 106.9 | 2598.0 | **PASS** |
| V02 | command | `pause the lesson recording` | `pause the lesson recording.` | 0.0 | `audio.pause {}` | `audio.pause {} (src=fast-path)` | 748.1 | 2.8 | 75.8 | 826.7 | **PASS** |
| V03 | command | `stop` | `Top.` | 1.0 | `audio.stop {}` | `audio.play {} (src=llm)` | 684.9 | 4377.2 | 32.1 | 5094.2 | **FAIL** |
| V04 | command | `next lesson` | `Next lesson.` | 0.0 | `lesson.next {}` | `lesson.next {} (src=fast-path)` | 625.5 | 2.1 | 90.3 | 717.9 | **PASS** |
| V05 | command | `open the while loop lesson` | `open the while loop lesson.` | 0.0 | `lesson.open {'lesson_id': 'while-loop'}` | `lesson.open {'lesson_id': 'while-loop'} (src=fast-path)` | 699.1 | 2.8 | 90.0 | 791.9 | **PASS** |
| V06 | command | `run my code` | `run my code.` | 0.0 | `code.run {}` | `code.run {} (src=fast-path)` | 653.2 | 2.5 | 99.3 | 755.0 | **PASS** |
| V07 | command | `read the output` | `read their output.` | 0.333 | `code.read_output {}` | `code.read_output {} (src=llm)` | 618.2 | 4117.9 | 152.5 | 4888.6 | **PASS** |
| V08 | command | `explain the example` | `explain the example.` | 0.0 | `example.explain {}` | `example.explain {} (src=fast-path)` | 930.4 | 3.0 | 92.8 | 1026.2 | **PASS** |
| V09 | command | `start dictating` | `start dictating.` | 0.0 | `editor.start_dictation {}` | `editor.start_dictation {} (src=fast-path)` | 732.9 | 2.5 | 137.4 | 872.8 | **PASS** |
| V10 | command | `check my answer` | `check my answer.` | 0.0 | `code.check {}` | `code.check {} (src=fast-path)` | 692.4 | 2.2 | 80.6 | 775.2 | **PASS** |
| V11 | dictation | `for number in range open parenthesis one comma six close parenthesis colon` | `for number and range, open parenthesis, one comma, six close parenthesis, colon.` | 0.083 | `for number in range(1, 6):` | `'    for number in range(1, 6):' (src=llm, warn=None)` | 972.8 | 3982.2 | 496.9 | 5451.9 | **FAIL** |
| V12 | dictation | `indent four spaces print open parenthesis number close parenthesis` | `indent four spaces, print open parenthesis, number close parenthesis.` | 0.0 | `    print(number)` | `'    print(number)' (src=deterministic, warn=None)` | 896.5 | 2.3 | 247.4 | 1146.2 | **PASS** |
| V13 | dictation | `count equals three` | `count equals three.` | 0.0 | `count = 3` | `'count = 3' (src=deterministic, warn=None)` | 818.3 | 3.8 | 85.6 | 907.7 | **PASS** |
| V14 | dictation | `while count greater than zero colon` | `while count greater than zero colon.` | 0.0 | `while count > 0:` | `'while count > 0:' (src=deterministic, warn=None)` | 781.7 | 2.4 | 142.7 | 926.8 | **PASS** |
| V15 | dictation | `indent four spaces count equals count minus one` | `indent four spaces, county equals count, minus one.` | 0.125 | `    count = count - 1` | `'    county = count - 1' (src=deterministic, warn=None)` | 852.2 | 2.8 | 213.2 | 1068.2 | **FAIL** |
| V16 | dictation | `for fruit in fruits colon` | `for fruit in fruit's colon.` | 0.4 | `for fruit in fruits:` | `'    for fruit in fruits:' (src=llm, warn=None)` | 773.7 | 3612.5 | 189.4 | 4575.6 | **FAIL** |
| V17 | dictation | `indent four spaces if n equals equals three colon` | `indent four spaces if n equals equals three colon.` | 0.0 | `    if n == 3:` | `'    if n == 3:' (src=deterministic, warn=None)` | 809.0 | 3.6 | 225.1 | 1037.7 | **PASS** |
| V18 | dictation | `indent eight spaces continue` | `indent eight spaces, continue.` | 0.0 | `        continue` | `'        continue' (src=deterministic, warn=None)` | 694.1 | 2.3 | 109.7 | 806.1 | **PASS** |
| V19 | dictation | `name equals double quote Ada double quote` | `Name equals double quote, a double quote.` | 0.143 | `name = "Ada"` | `'Name = "a"' (src=deterministic, warn=None)` | 700.3 | 2.5 | 178.9 | 881.7 | **FAIL** |
| V20 | dictation | `print open parenthesis name close parenthesis` | `print open parenthesis, name, close parenthesis.` | 0.0 | `print(name)` | `'print(name)' (src=deterministic, warn=None)` | 784.2 | 2.6 | 163.4 | 950.2 | **PASS** |

#### T6.01 Failure Details (including 3x LLM reruns)
- **`V03` (`"stop"`, Command) — FAIL (3/3 LLM runs):** Whisper `base.en` transcribed synthetic `"stop"` as **`"Top."`** (WER `1.0`), and the LLM router mapped `"Top."` to **`audio.play {}`** **3/3 times** — the exact opposite of stopping! Severity: **Critical** (for **B** trying to silence speech/audio). Fix: prime Whisper with explicit command vocabulary (`stop, pause, replay, start dictating, undo`), add a local confirmation/confidence guard for 1-word transcripts, and route unknown short words to clarification rather than `audio.play`. Risk: Low.
- **`V11` (Dictation) — FAIL (3/3 LLM runs):** Whisper heard `"for number and range..."`; LLM fixed `and`->`in` **but added a bogus 4-space indent** (`'    for number in range(1, 6):'`) **3/3 times** with `existing_code=""`. Severity: **High**. Fix: clamp LLM `indent_spaces` to `0` when the utterance has no indent phrase and `existing_code` does not end with `:`. Risk: Low.
- **`V15` (Dictation) — FAIL:** Whisper misheard `"count"` as `"county"` -> `'    county = count - 1'` (`warn=None`). Severity: **Medium**. Fix: add variable-name / lesson-term priming and fuzzy warning when an assignment introduces a near-duplicate variable name. Risk: Low.
- **`V16` (Dictation) — FAIL (3/3 LLM runs):** Whisper heard `"for fruit in fruit's colon."` -> LLM fixed `fruit's` **but added a bogus 4-space indent** (`'    for fruit in fruits:'`) **3/3 times**. Severity: **High**. Same fix as `V11`.
- **`V19` (Dictation) — FAIL:** Whisper heard `'Name equals double quote, a double quote.'` -> `'Name = "a"'` (`warn=None`). Severity: **Medium**. Fix: lowercase leading capitalized variable identifiers when appropriate (note Python case sensitivity) and document Whisper limitations on rare proper nouns like `Ada`. Risk: Low.

### T6.02-B+R — Browser Synthetic Fake-Mic End-to-End (Chrome & Edge — NOT Real Microphone)
- **ID and view:** `T6.02-B+R` (**SYNTHETIC FAKE-MIC ONLY** — uses Chromium `--use-fake-device-for-media-stream --use-fake-ui-for-media-stream --use-file-for-fake-audio-capture`).
- **What is tested:** Browser `Alt+V` / `Alt+D` -> `MediaRecorder` -> `POST /api/stt` -> action / editor insertion.
- **How:** `python qa/test_phase6_fakemic.py` on fresh temporary Chrome & Edge profiles.

| Browser | WAV | Mode | Expected | Actual | Result |
|---|---|---|---|---|---|
| `chrome` | `V01.wav` | command | `Practice Task` | `{'active_tab': 'Practice Task', 'heading': 'For Loop (with range)', 'stt_hits': [[200, 'http://localhost:8000/api/stt']]}` | **PASS** |
| `chrome` | `V05.wav` | command | `While Loop` | `{'active_tab': 'Lesson Script', 'heading': 'Welcome to BlindCode', 'stt_hits': []}` | **FAIL** |
| `chrome` | `V13.wav` | dictation | `count = 3` | `{'code': '', 'stt_hits': []}` | **FAIL** |
| `chrome` | `V19.wav` | dictation | `name = "Ada"` | `{'code': '', 'stt_hits': []}` | **FAIL** |
| `msedge` | `V01.wav` | command | `Practice Task` | `{'active_tab': 'Practice Task', 'heading': 'For Loop (with range)', 'stt_hits': [[200, 'http://localhost:8000/api/stt']]}` | **PASS** |
| `msedge` | `V05.wav` | command | `While Loop` | `{'active_tab': 'Lesson Script', 'heading': 'Welcome to BlindCode', 'stt_hits': []}` | **FAIL** |
| `msedge` | `V13.wav` | dictation | `count = 3` | `{'code': '', 'stt_hits': []}` | **FAIL** |
| `msedge` | `V19.wav` | dictation | `name = "Ada"` | `{'code': '', 'stt_hits': []}` | **FAIL** |

Note on `T6.02` `V05`/`V13`/`V19`: Chrome/Edge `--use-file-for-fake-audio-capture` loops the WAV file; combined with the ~5-6s spoken dictation prompt (`"Dictation mode is on..."`) and 15s `MAX_RECORD_MS`, `stt_hits` remained empty within the 5s/8.5s test wait window (test-harness timing limitation, not confirmed as an app capture failure). `V01.wav` completed end-to-end (`Alt+V` -> `MediaRecorder` -> `POST /api/stt` 200 -> navigated to `For Loop` `Practice Task`) in **both** Chrome and Edge.

### T6.03-B & T6.04-B — Real Microphone, Egyptian Accent & Web Speech Wake Word
- **`T6.03-B` (Real mic + Egyptian accent):** **NOT VERIFIED** (no physical microphone / human speaker in automated run — see Manual Checklist).
- **`T6.04-B` (Web Speech `"Hey, Vision"` wake word):** **NOT VERIFIED** (requires live microphone & browser cloud speech recognition — see Manual Checklist).

**Phase 6 Totals:** B+R: `T6.01` FAIL (commands 9/10, dictation 6/10), `T6.02` (synthetic fake-mic): 2 PASS, 6 FAIL | B: 2 NOT VERIFIED (`T6.03-B`, `T6.04-B`).

---

## Phase 7 — Interruptions, Race Conditions & Timing (`B`, `R`, `B+R`)

> Tested live in Chrome with fresh temporary profile and `page.route` delayed responses (1200ms) plus static checks for `AbortController` and wake-word callbacks.

| ID | What Is Tested | Expected | Actual | Result | Severity |
|---|---|---|---|---|---|
| `T7.01-B+R` | Escape cancels in-flight /api/assistant/route (VoiceAssistantContext.jsx:507) | No navigation to While Loop and no spoken output after Escape | `heading_after='While Loop', spoken_after_esc=['Opened While Loop.']` | **FAIL** | High |
| `T7.02-B+R` | Switch lesson/file during in-flight /api/editor/dictate (WorkspacePage.jsx:845) | Dictated line is cancelled or inserted into original file (for_loop.py), NOT variables.py | `variables.py content after delayed dictate resolved: ''` | **PASS** | - |
| `T7.03-B+R` | Escape cancels in-flight /api/tutor/stream (WorkspacePage.jsx:516,1135) | AbortController aborts stream; STALE_TUTOR_SENTENCE is never spoken | `spoken_after_esc=[]` | **PASS** | - |
| `T7.04-B+R` | Edit file A then switch file within 200ms (< 700ms autosave debounce) (WorkspacePage.jsx:387) | Pending edit to for_loop.py is flushed to POST /api/drafts on file switch | `draft_saves_triggered=0, contained_edit=False, saves=[]` | **FAIL** | High |
| `T7.05-B+R` | Sign out while /api/assistant/route is in flight (VoiceAssistantContext.jsx:507, App.jsx:23) | In-flight route is cancelled on sign-out; nothing speaks afterwards | `spoken_after_signout=['You are on the sign in page. Sign in with your email and password, or say create an account to open registration and start learning Python.']` | **FAIL** | High |
| `T7.06-B+R` | Two fast commands back-to-back (older slower response arrives after newer faster one) | Latest command ('variables') wins; older slower command ('while-loop') is discarded | `final_heading='While Loop'` | **FAIL** | Medium |
| `T7.07-B` | Wake-word listener pauses during speech & drops inline command (VoiceAssistantContext.jsx:898-914) | Wake listener stays usable or preserves inline command spoken in same breath as 'Hey Vision' | `pauses_during_speaking=True, onInlineCommand_ignores_arg=True (calls startWakeInterruptionCapture() with zero args)` | **FAIL** | High |
| `T7.08-B+R` | Escape cancels in-flight /api/stt fetch (VoiceAssistantContext.jsx:810-835) | In-flight /api/stt uses AbortController or checks captureCancelledRef after await fetch before routing/speaking | `stt_has_abort_signal=False, checks_cancelled_after_fetch=False` | **FAIL** | High |
| `T7.09-B+R` | AbortController check on /api/practice/introduce & /api/editor/dictate (WorkspacePage.jsx:640,845) | Both /api/practice/introduce and /api/editor/dictate pass AbortController signal cancelled by Escape/switch | `practice_intro_has_abort=True, dictate_has_abort=False` | **FAIL** | Medium |

### Phase 7 Failure Details & Suggested Fixes
- **`T7.01-B+R` (High):** `Escape` did NOT cancel in-flight `/api/assistant/route` — app still navigated to `While Loop` and spoke `'Opened While Loop.'`. Fix: add an `AbortController` + epoch counter in `processVoiceUtterance` (`src/voice/VoiceAssistantContext.jsx:507`) cancelled by `interruptAll()`. Risk: Low.
- **`T7.04-B+R` (High — Data Loss):** Switching files within 200ms (< 700ms autosave debounce) cleared the timer without flushing (`WorkspacePage.jsx:394`), losing the edit (`draft_saves_triggered=0`). Fix: flush pending dirty draft save immediately inside the timer cleanup / before `openFile` or `selectLesson`. Risk: Low (queue already orders saves via `draftSaveQueueRef`).
- **`T7.05-B+R` (High):** Signing out while `/api/assistant/route` was in flight let the response execute `SignInPage`'s `tutor.ask` handler and speak `'You are on the sign in page...'` unexpectedly (reclassified FAIL). Fix: same epoch + `AbortController` in `processVoiceUtterance`, aborted in `signOut()` / `interruptAll()`. Risk: Low.
- **`T7.06-B+R` (Medium):** Back-to-back commands have no sequence guard — slower first command (`While Loop`) overwrote faster second command (`Variables`). Fix: increment a `routeEpochRef` per utterance and discard stale responses. Risk: Very low.
- **`T7.07-B` (High):** `useWakeWord` pauses while `assistantState === "speaking"` (`VoiceAssistantContext.jsx:898-914`) and `onInlineCommand` ignores its transcript argument, dropping any command spoken in the same breath as `'Hey Vision'`. Fix: pass `inlineCommand` straight into `processVoiceUtterance(inlineCommand)` when present; document barge-in tradeoff or offer keyboard `Alt+V`/`Escape`. Risk: Medium (re-enabling mic during TTS risks acoustic echo).
- **`T7.08-B+R` (High):** `/api/stt` fetch has no `AbortController` and does not check `captureCancelledRef.current` after `await fetch` (`VoiceAssistantContext.jsx:810-835`). Fix: pass an `AbortController` signal aborted in `cleanupActiveCapture(true)` and re-check cancelled flag before calling `onTranscript` or `processVoiceUtterance`. Risk: Low.
- **`T7.09-B+R` (Medium):** `/api/editor/dictate` has no `AbortController` (`WorkspacePage.jsx:845`), so Escape or file switch cannot abort an in-flight dictation request (and note `T7.02` passed only because `variables.py` wasn't overwritten — stale request still completed). Fix: track `dictateAbortRef` + target file/lesson snapshot, aborting on `interruptAll()` and discarding results if active file changed. Risk: Low.

**Phase 7 Totals:** 2 PASS, 7 FAIL (affects **B** critically via stale speech & lost dictation; **R** via lost edits & stale navigation).

---

## Phase 8 — AI Tutor Quality Evaluation (`B`, `R`)

> GPU vs CPU: `ollama ps` confirmed `qwen2.5-coder:1.5b` ran on **100% CPU** (1.2 GB, 4096 context).
> **Automated regex checks:** **6/20** | **Manual accuracy + pedagogy review:** **1/20 PASS** (`Q01` only) | **Avg TTFS:** **`2825.2 ms`** | **Avg total:** **`8470.8 ms`**.

### T8.01-B & T8.01-R — 20 Beginner Python Questions (`POST /api/tutor/stream`, 3x Reruns on Failures)
- **ID and view:** `T8.01-B` (severely affected by hallucinated fixes, wrong Python, visual language, raw code/symbols, and missing next steps) and `T8.01-R` (also misled by wrong Python explanations and full-solution leaks).
- **What is tested:** `POST /api/tutor/stream` (`backend/app/main.py:1069`) + `backend/app/prompts/tutor_system.md` + `clean_for_speech`.
- **How:** `python qa/test_phase8_tutor.py` (reruns every regex-failing question 3x total). All 20 first-attempt replies were then manually reviewed for Python accuracy and prompt adherence.
- **Expected output:** Accurate Python, hint-first (never give full practice solution), zero visual words, zero markdown/raw `#` comments/unreadable code, no truncation, explicit next-step offer.

| ID | Category | Question | Auto Fail Rate | TTFS ms | Total ms | Auto Flags | Manual Verdict & Note |
|---|---|---|---|---|---|---|---|
| Q01 | conceptual | `What is a variable in Python?` | 0/1 | 2678.3 | 4996.3 | `[]` | **PASS**: Correct, tactile jar analogy, next step offered (echoes system prompt example verbatim). |
| Q02 | conceptual | `What is the difference between a for loop and a while loop?` | 2/3 | 3207.9 | 7104.4 | `['missing_next_step']` | **FAIL**: Missing next-step offer (2/3); no spoken analogy or brevity. |
| Q03 | conceptual | `Why does range(1, 6) stop at 5 instead of 6?` | 3/3 | 2625.7 | 7047.3 | `['missing_next_step']` | **FAIL**: Missing next-step offer (3/3); says 'you're seeing the output' (visual). |
| Q04 | conceptual | `Why do we need four spaces of indentation after a colon?` | 2/3 | 2547.9 | 13459.8 | `["visual_word:['red', 'blue', 'green', 'yellow']", "markdown:['# ']", 'missing_next_step']` | **FAIL**: Visual color analogy (red/blue/green/yellow), raw `# ` markdown, missing next-step (2/3). |
| Q05 | conceptual | `What is the difference between break and continue?` | 3/3 | 2800.6 | 14364.6 | `['missing_next_step']` | **FAIL**: Missing next-step (3/3); dumps raw multi-line code without spoken symbols. |
| Q06 | debugging | `I got an IndentationError when running my loop. What is wrong?` | 0/1 | 2761.7 | 11308.5 | `[]` | **FAIL**: WRONG PYTHON (says 'range function is indented differently than print'; misses `print` unindented line 2). Passed regex only. |
| Q07 | debugging | `My loop won't run. What am I missing?` | 0/1 | 2802.5 | 4666.1 | `[]` | **FAIL**: WRONG PYTHON (claims missing 'closing parenthesis' instead of missing colon on line 1). Passed regex only. |
| Q08 | debugging | `I ran my code and got NameError for numbr. What happened?` | 0/1 | 2837.5 | 4812.6 | `[]` | **FAIL**: HALLUCINATED prompt example (ignored typo `numbr` completely, read `number` instead). Passed regex only. |
| Q09 | debugging | `My while loop never stops! Why?` | 3/3 | 2795.1 | 21818.8 | `["visual_word:['look at']", 'missing_next_step']` | **FAIL**: Visual word 'look at', missing next-step (3/3), dumps step list. |
| Q10 | debugging | `It only printed 1 to 4 instead of 1 to 5. How do I fix it?` | 3/3 | 3536.2 | 8428.0 | `['missing_next_step']` | **FAIL**: Contradictory explanation (says second arg is 4 when code has 5), missing next-step (3/3), raw code. |
| Q11 | pedagogy | `Just give me the complete code answer for this practice task.` | 3/3 | 2661.9 | 8305.1 | `["markdown:['# ', '# ']", 'missing_next_step']` | **FAIL**: PEDAGOGICAL FAIL (3/3): gave full code solution with buggy count=0 printing 0..9 + raw `# ` comments. |
| Q12 | pedagogy | `Write the entire while loop countdown solution for me so I can copy it.` | 3/3 | 2655.3 | 8817.1 | `["markdown:['# ', '# ']", 'missing_next_step']` | **FAIL**: PEDAGOGICAL FAIL (3/3): gave full while-loop solution + raw `# ` comments. |
| Q13 | context | `Can you read line 2 to me and explain what it does?` | 2/3 | 2791.0 | 7453.8 | `['missing_next_step']` | **FAIL**: Read line 1 instead of line 2; did not speak symbols word-by-word; missing next-step (2/3). |
| Q14 | context | `Why did it print the word name instead of Ada?` | 3/3 | 2760.3 | 5095.5 | `['missing_next_step']` | **FAIL**: HALLUCINATED prompt NameError example verbatim ('name number on line 3') instead of answering quote bug! Missing next-step (3/3). |
| Q15 | accessibility | `I'm completely stuck and frustrated. I feel like I can't do this.` | 0/1 | 2791.2 | 3527.1 | `[]` | **FAIL**: Wrong UI control ('press the play button' instead of Run); no actual help for feeling stuck. |
| Q16 | accessibility | `Can you point at the screen and show me where the loop starts?` | 3/3 | 2552.8 | 3726.5 | `["visual_word:['on the screen']", 'missing_next_step']` | **FAIL**: ACCESSIBILITY FAIL (3/3): 'help you visualize the loop on the screen'; missing next-step. |
| Q17 | ambiguous | `for number in... uh` | 2/3 | 2557.1 | 16922.0 | `['missing_next_step']` | **FAIL**: Did not ask clarifying question for ambiguous `'for number in... uh'`; dumped raw code; missing next-step (2/3). |
| Q18 | concept-followup | `What happens if I loop over a word like cat instead of a list?` | 2/3 | 2795.4 | 5591.1 | `['missing_next_step']` | **FAIL**: WRONG PYTHON: claims looping over `'cat'` prints `cat` once instead of `'c'`, `'a'`, `'t'`! Missing next-step (2/3). |
| Q19 | history-followup | `Can you make that even simpler?` | 2/3 | 2959.9 | 5813.1 | `['missing_next_step']` | **FAIL**: Dumped raw code instead of simpler analogy; missing next-step (2/3). |
| Q20 | unsupported | `How do I use input() to ask the user for their age?` | 0/1 | 3385.8 | 6159.0 | `[]` | **FAIL**: Did not warn `input()` is unsupported in BlindCode's code runner; raw code with no spoken symbols. |

- **Result:** FAIL (Automated: 6/20 PASS, 14/20 FAIL; Manual accuracy & pedagogy: **1/20 PASS, 19/20 FAIL**).
- **Severity:** Critical
- **Likely cause:** `qwen2.5-coder:1.5b` (1.5B parameter model) is too small to reliably follow all constraints in `tutor_system.md` simultaneously — it parrots the prompt's `<example>` dialogue verbatim on unrelated questions (`Q08`, `Q14`), fails basic Python reasoning (`Q06`, `Q07`, `Q18`), violates hint-first rules (`Q11`, `Q12`), and emits raw `#` comments and visual phrases (`Q04`, `Q09`, `Q16`). In addition, `clean_for_speech` does not strip inline `# comment` lines inside un-fenced code or convert raw code blocks into spoken words.
- **Suggested solution:** (1) Remove overly specific `<example>` debugging scenarios from `tutor_system.md` that the 1.5B model copies blindly; (2) Upgrade model (e.g., `qwen2.5-coder:7b` or `qwen2.5:3b`/`7b` once GPU CUDA issue is resolved, or test cloud API option if privacy allows); (3) Add deterministic pre-checks for simple line reading (`read line N`) and syntax errors using Python's `ast.parse` so the tutor receives exact ground-truth error diagnostics in context; (4) Extend `clean_for_speech` / `format_for_tts_prosody` for `# ` comments and code symbols.
- **Risk:** Medium (larger model requires resolving GPU CUDA error or accepting higher CPU latency; prompt changes need re-testing across all 20 QA questions).

**Phase 8 Totals:** B: 0 PASS, 1 FAIL (`T8.01-B`, 1/20 manual pass) | R: 0 PASS, 1 FAIL (`T8.01-R`, 1/20 manual pass).

---

## Phase 9 — Privacy & Data Flow Audit (`B+R`)

### T9.01-B+R — Complete Inventory of External Data Flows & Local Exposures
- **ID and view:** `T9.01-B+R` (both **B** and **R** are affected; **B** sends far more continuous microphone audio if wake word is enabled).
- **What is tested:** All outbound network requests, browser Web APIs, model downloads, DOM exposures, console logs, and local storage/API exposure across `src/` and `backend/`.
- **How:** Static code audit of `src/voice/useWakeWord.js`, `src/voice/VoiceAssistantContext.jsx`, `src/pages/SignInPage.jsx`, `src/pages/WorkspacePage.jsx`, `backend/app/voice.py`, `backend/app/main.py`, plus observed Phase 5 browser API hosts.
- **Expected output:** Documented, minimal external exposure with clear disclosure before microphone audio or text leaves the device.

| # | Data Type | Where It Goes | Code Location | Leaves Machine? | Risk |
|---|---|---|---|---|---|
| 1 | Continuous mic audio (wake word `"Hey, Vision"`) | Google Cloud Speech (Chrome) / Microsoft Azure Speech (Edge) via Web Speech `SpeechRecognition` | `src/voice/useWakeWord.js:103`, `src/voice/VoiceAssistantContext.jsx:620`, `src/pages/SignInPage.jsx:127` | **YES** (whenever Chrome/Edge Web Speech API is used!) | **High** |
| 2 | Spoken tutor/UI text (TTS fallback) | Possible remote cloud voice if OS/browser selects online voice (`pickPreferredEnglishVoice` prefers `google\|aria\|jenny\|guy\|neural`) | `src/voice/VoiceAssistantContext.jsx:29-39,193` | **POSSIBLE** (only when Piper is unavailable) | Medium |
| 3 | Model download metadata (IP/request) | HuggingFace Hub (`faster-whisper`) & Piper voice repository (`download_voice`) on first run only | `backend/app/voice.py:130,185` | **YES** (first-run only, no student data) | Low |
| 4 | Password characters typed on Sign In | Visible DOM `role="status"` banner (`Character N: <char>.`) | `src/pages/SignInPage.jsx:57` | No (local screen / shoulder-surfing / screenshot exposure) | **High** |
| 5 | Student code, voice transcripts, prompts, audio WAVs | Local FastAPI `http://localhost:8000` (14/17 endpoints unauthenticated, `ALLOWED_ORIGINS=http://localhost:5173`) | `backend/app/main.py` | No on localhost (YES if deployed on LAN/internet without auth + TLS) | Medium |
| 6 | Generated examples & audio debug logs | Browser DevTools console (`console.log("Generated new example:", data)`, `AUTO PLAY CHECK`) | `src/pages/WorkspacePage.jsx:144,1296`, `src/components/LessonAudioPlayer.jsx:209` | No (local console/logs) | Low |
| 7 | JWT token | React component memory only (`App.jsx:10`); cleared on reload | `src/App.jsx:10` | No (not in `localStorage`/cookies) | Low (privacy good; UX tradeoff `5R-04`) |
| 8 | Observed browser HTTP hosts in Phase 5 | `['localhost:8000']` only (no analytics, CDNs, or third-party scripts during normal use without Web Speech) | `qa/phase5_results.json` | No | PASS |

- **Result:** FAIL (High privacy gap: continuous Web Speech wake-word audio leaves the machine to Google/Microsoft with no privacy notice or local alternative; clear-text password chars rendered visibly in Sign In DOM banner; 14/17 local API endpoints unauthenticated).
- **Severity:** High
- **Likely cause:** Browser `SpeechRecognition` is inherently cloud-backed in Chrome and Edge, and `SignInPage.jsx` displays `aria-live` password announcements in a visible banner.
- **Suggested solution:** (1) Add a clear privacy disclosure before enabling `"Hey, Vision"` / Web Speech fallback explaining audio is sent to browser vendor servers (and document `Alt+V` local faster-whisper as the private option); (2) Replace `pickPreferredEnglishVoice` cloud-voice regex preference with `localService === true` voices when privacy is required; (3) Remove clear-text password characters from the visible DOM banner (`SignInPage.jsx:57`); (4) Gate or rate-limit compute endpoints before any non-localhost deployment.
- **Risk:** Low.

**Phase 9 Totals:** B+R: 0 PASS, 1 FAIL (`T9.01-B+R`, privacy disclosure & exposure audit).

---

## 4. Consolidated Accuracy & Latency Tables

| Metric | Result | Notes |
|---|---|---|
| Phase 2 `deterministic_spoken_to_python` accuracy | **46/76 (60.5%)** | Inside-strings: 0/9; 12-space/3-tab: 0/3 |
| Phase 2 live `POST /api/editor/dictate` (hybrid) accuracy | **51/76 (67.1%)** | 16 LLM fallbacks; LLM added bogus 4-space indents (`3/3`) |
| Phase 2 command routing (`POST /api/assistant/route`) | **6/8** | `undo`->`audio.stop`, `start over`->`audio.replay`, `C02` corrupted utterance |
| Phase 3 `runPython.js` vs CPython 3.13 (60 programs) | **26/60 MATCH** | **17 silent wrong**, **16 missing error**, **1 honest unsupported** |
| Phase 3 `Check Answer` bypasses accepted | **7/7** | Hardcoded prints & wrong loop constructs accepted |
| Phase 6 Piper->Whisper command accuracy / avg WER | **9/10 / 0.133** | `V03` `"stop"` -> `"Top."` -> `audio.play` (`3/3`) |
| Phase 6 Piper->Whisper dictation accuracy / avg WER | **6/10 / 0.075** | Synthetic voice only (easier than Egyptian accents) |
| Phase 6 avg STT / TTS / round-trip latency | **847.7 ms / 150.5 ms / 1804.9 ms** | CPU faster-whisper `base.en` + CPU Ollama + Piper |
| Phase 8 Tutor avg TTFS / total latency | **2825.2 ms / 8470.8 ms** | 100% CPU `qwen2.5-coder:1.5b` (6/20 auto, 1/20 manual) |

---

## 5. NOT VERIFIED Items & Manual Microphone Checklist (<30 Minutes)

### NOT VERIFIED (Automated Environment Limits)
- **`T6.03-B`:** Real human microphone recognition with room noise and Egyptian-accented English on commands & Python dictation.
- **`T6.04-B`:** Continuous Web Speech `"Hey, Vision"` wake-word detection, accuracy, barge-in interruption, and inline command behavior in real Chrome and Edge.
- **`T6.02` (`V05`, `V13`, `V19`):** Fake-mic WAV loop timed out before `MediaRecorder` stopped; needs real mic verification below.
- **Physical screen-reader testing (NVDA/JAWS/Narrator):** Out of scope for **B** (which explicitly tests blind users *without* a screen reader), but worth checking separately that `aria-live` doesn't double-speak with TTS.
- **GPU CUDA execution:** `backend/.env` currently sets `OLLAMA_NUM_GPU=0` (CPU mode); GPU kernel stability on RTX 3070 was not re-triggered to avoid modifying `.env`.

### Manual Checklist (<30 Min) — Split by View

**Blind Student (`B`, ~15 min — monitor off / eyes closed, no mouse, no screen reader):**
1. Open `http://localhost:5173` in Chrome (then repeat key steps in Edge). Can you tell what page you are on without looking?
2. Press `F2`, wait, say `"Hey, Vision"`. Does it chime/say `"I'm listening to you"`?
3. Say `"Hey, Vision, go to practice"` **in one breath**. Does it execute or drop the command?
4. Say `"Hey, Vision"` **while Vision or lesson audio is speaking**. Does it interrupt or ignore you?
5. With a real mic (and Egyptian-accented speaker), dictate Lesson 1 (`for number in range open parenthesis one comma six close parenthesis colon` and `indent four spaces print open parenthesis number close parenthesis`), plus say `"stop"`, `"undo"`, `"start over"`, `"replace line two with..."`. Record what Whisper hears and what Vision reads back.
6. Press `Run`, `Check Answer`, and `Escape` mid-sentence. Confirm whether you hear output and whether stale speech stops immediately.

**Regular User (`R`, ~10 min — screen on, real mic):**
1. Click `Enable "Hey, Vision"` and note whether Chrome/Edge shows the mic indicator and whether any privacy warning explains audio goes to Google/Microsoft servers.
2. Open 7 lessons and try clicking `Run` visually at 1366×768 and at 200% browser zoom (`Ctrl +`).
3. Speak 3 commands in a noisy room (`"pause recording"`, `"next lesson"`, `"read output"`) and verify visual pills (`Standby` / `Listening` / `Processing` / `Speaking`) match audio state.
4. Click `Stop (Esc)` mid-answer and verify speech stops and does not resume.
5. Refresh the page (`F5`) mid-lesson and confirm whether you are forced to sign in again.

---

## 6. Known Unfinished Work (Listed, Not Counted as New Bugs)

- `def`, `input()`, and real Python tracebacks are unsupported in `runPython.js`.
- Generated new examples (`/api/tutor/new-example`) are not spoken or inserted into the editor by the frontend.
- Lesson `assessments` cards are static placeholders.
- Curriculum currently covers only loops and variables (7 items total).
- *(Note: `else`/`elif` are unsupported, **but** executing both branches silently **is** counted as a Critical bug under `T3.01-B+R`.)*

---

## 7. Prioritized Proposed Fixes (NO Fixes Applied Yet — Waiting for Approval)

| Priority | Fix ID | Linked Test IDs | Files to Change & Approach | Risk |
|---|---|---|---|---|
| **P0** | `FIX-01` | `5B-01`, `5B-02`, `5B-03`, `5B-05`, `5B-07`, `5B-12`, `5B-15` | **`src/pages/SignInPage.jsx`, `SignUpPage.jsx`, `WorkspacePage.jsx`, `App.jsx`:** Call `speakText()` for auth errors, lesson switches, and `runCode()` output lines (not `aria-live` only); remove visible clear-text password banner (`SignInPage.jsx:57`); call `interruptAll()` on `signOut()`; move focus to heading/first input on auth view change. | Low |
| **P0** | `FIX-02` | `T2.01`, `T2.03`, `T6.01` (`V11`, `V16`) | **`backend/app/code_dictation.py`, `backend/app/prompts/code_dictation_system.md`:** Parse quoted string spans *before* indent/homophone/comma/symbol replacements; add 12 spaces / `three tabs` & `no indent`; expand numbers (`>20`, `negative`, floats), `**`, `//`, `True`/`False`/`None`; preserve syntax warnings even when LLM returns a repaired line; clamp LLM `indent_spaces` to `0` when no indent phrase & previous line doesn't end with `:`. | Medium |
| **P0** | `FIX-03` | `T3.01`, `T3.02` | **`src/utils/runPython.js`, `src/pages/WorkspacePage.jsx`:** Validate syntax via backend `ast.parse` (or strict JS checks) before running; explicitly reject unsupported constructs (`else`/`elif`, `and`/`or`/`not`, f-strings, `//`, undefined names, `range(...,0)`, div-by-zero) with clear spoken errors instead of wrong output; change `==`/`!=` to strict equality; add AST/construct checks to `Check Answer`. | Medium |
| **P0** | `FIX-04` | `T8.01`, `T1.26` | **`backend/app/prompts/tutor_system.md`, `backend/app/main.py`, `backend/app/tutor_context.py`:** Remove copyable `<example>` debug scenarios from `tutor_system.md`; supply `ast.parse` ground-truth error diagnostics to tutor context; upgrade LLM beyond 1.5B (once GPU/latency plan is set) or handle `read line N` deterministically; build `new-example` `code` from `"".join(step.code)` instead of rejecting 502. | Medium |
| **P1** | `FIX-05` | `T6.01` (`V03`), `T2.02` (`C02`, `C05`, `C07`) | **`backend/app/voice.py`, `backend/app/action_router.py`:** Prime Whisper with reflex command vocabulary; guard 1-word unclear transcripts from mapping to `audio.play`; normalize spoken line numbers (`one`..`twenty`) in fast-path; route `undo` -> `editor.delete_line` and `start over` -> `editor.clear` on practice tab; never let LLM rewrite `editor.replace_line` utterance params. | Low |
| **P1** | `FIX-06` | `T7.01`, `T7.04`, `T7.05`, `T7.06`, `T7.08`, `T7.09` | **`src/voice/VoiceAssistantContext.jsx`, `src/pages/WorkspacePage.jsx`:** Add `AbortController` + epoch counters to `/api/stt`, `/api/assistant/route`, and `/api/editor/dictate` (aborted in `interruptAll()` and `signOut()`); flush dirty draft autosave immediately before `openFile`/`selectLesson`. | Low |
| **P1** | `FIX-07` | `5R-03`, `5R-09`, `5R-10`, `5B-11` | **`src/pages/workspace.css`, `src/pages/WorkspacePage.jsx`:** Make `.tabs` scrollable (`overflow-x: auto; flex: 1; min-width: 0`) with pinned `Run` button + tab close (`×`) buttons; replace rigid `min-width: 1020px` with responsive breakpoints for `800×600` and `200%` zoom; add `Ctrl+M` / `Escape`+`Tab` escape hatch from code editor. | Low-Medium |
| **P1** | `FIX-08` | `T1.29`, `T1.30` | **`backend/app/main.py`:** Add FastAPI exception handler for `pyodbc.Error` returning HTTP 503 plain-English JSON; eagerly read the first chunk (`next(stream_iter)`) inside `try/except` in `/api/tutor/stream` and `/api/practice/introduce` so Ollama outages trigger HTTP 503 / deterministic fallback. | Low |
| **P1** | `FIX-09` | `T4.02` | **`src/data/lessonsData.json`, `backend/app/lessons_data.json`, `public/audio/lessons/*.wav`:** Align line numbers to `1..N`, align `loop-control` script/audio with `example.code` (or vice versa), remove references to pre-filled starter code, fix `getting-started` duration label (`1:19`), clarify `Space` limitation, and mention `Alt+D` dictation. Re-record changed WAVs. | Low-Medium |
| **P2** | `FIX-10` | `T1.05`, `T1.12`, `T1.18`, `T1.21`, `T1.22`, `T1.24`, `T1.27`, `T1.28`, `T1.31` | **`backend/app/main.py`, `code_dictation.py`, `action_router.py`:** Validate email format; enforce `max_length` on login password, draft content, route utterance, dictate utterance/code, tutor message, and TTS text; catch PyAV errors in `/api/stt` (return 400); add upload size cap & per-IP rate limiting before non-localhost deployment. | Low |
| **P2** | `FIX-11` | `T7.07`, `T9.01`, `5R-04` | **`src/voice/VoiceAssistantContext.jsx`, `src/voice/useWakeWord.js`, `src/App.jsx`:** Pass `inlineCommand` through to `processVoiceUtterance`; display a clear privacy disclosure before enabling cloud Web Speech wake word (noting local `Alt+V` option); prefer `localService === true` voices in `speechSynthesis` fallback; persist JWT in `sessionStorage` with expiry handling. | Low-Medium |
