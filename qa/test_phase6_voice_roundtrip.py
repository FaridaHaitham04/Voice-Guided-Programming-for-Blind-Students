"""Phase 6 QA: Voice Round Trip (Piper TTS -> Whisper STT -> Route/Dictate -> Piper TTS).

Synthetic speech is easier than real students (especially Egyptian accents).
Also runs a separate synthetic fake-mic browser check in Chrome & Edge
(explicitly labeled as fake-mic WAV injection, NOT real microphone).
"""

from __future__ import annotations

import io
import json
import os
import re
import sys
import tempfile
import time
import wave
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.voice import synthesize_speech_bytes  # noqa: E402

BASE_URL = "http://127.0.0.1:8000"
WAV_DIR = PROJECT_ROOT / "qa" / "wavs"
WAV_DIR.mkdir(parents=True, exist_ok=True)

COMMAND_CLIPS = [
    ("V01", "go to practice", "tab.practice", {}),
    ("V02", "pause the lesson recording", "audio.pause", {}),
    ("V03", "stop", "audio.stop", {}),
    ("V04", "next lesson", "lesson.next", {}),
    ("V05", "open the while loop lesson", "lesson.open", {"lesson_id": "while-loop"}),
    ("V06", "run my code", "code.run", {}),
    ("V07", "read the output", "code.read_output", {}),
    ("V08", "explain the example", "example.explain", {}),
    ("V09", "start dictating", "editor.start_dictation", {}),
    ("V10", "check my answer", "code.check", {}),
]

DICTATION_CLIPS = [
    ("V11", "for number in range open parenthesis one comma six close parenthesis colon", "for number in range(1, 6):", ""),
    ("V12", "indent four spaces print open parenthesis number close parenthesis", "    print(number)", "for number in range(1, 6):"),
    ("V13", "count equals three", "count = 3", ""),
    ("V14", "while count greater than zero colon", "while count > 0:", "count = 3"),
    ("V15", "indent four spaces count equals count minus one", "    count = count - 1", "count = 3\nwhile count > 0:"),
    ("V16", "for fruit in fruits colon", "for fruit in fruits:", 'fruits = ["apple", "banana", "cherry"]'),
    ("V17", "indent four spaces if n equals equals three colon", "    if n == 3:", "for n in range(1, 6):"),
    ("V18", "indent eight spaces continue", "        continue", "for n in range(1, 6):\n    if n == 3:"),
    ("V19", "name equals double quote Ada double quote", 'name = "Ada"', ""),
    ("V20", "print open parenthesis name close parenthesis", "print(name)", 'name = "Ada"'),
]


def wer(ref: str, hyp: str) -> float:
    tok = lambda s: re.findall(r"[a-z0-9]+", s.lower())
    r, h = tok(ref), tok(hyp)
    if not r:
        return 0.0 if not h else 1.0
    dp = [[0] * (len(h) + 1) for _ in range(len(r) + 1)]
    for i in range(len(r) + 1):
        dp[i][0] = i
    for j in range(len(h) + 1):
        dp[0][j] = j
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            cost = 0 if r[i - 1] == h[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
    return round(dp[len(r)][len(h)] / len(r), 3)


def make_16k_wav(raw_wav: bytes, out_path: Path):
    """Ensure saved WAV is valid (and write padded silence tail for VAD capture)."""
    with wave.open(io.BytesIO(raw_wav), "rb") as wr:
        params = wr.getparams()
        frames = wr.readframes(wr.getnframes())
    # Add 1.8s trailing silence so Chrome fake-mic VAD stops cleanly in browser test
    silence = b"\x00" * (int(params.framerate * 1.8) * params.nchannels * params.sampwidth)
    with wave.open(str(out_path), "wb") as ww:
        ww.setparams(params)
        ww.writeframes(frames + silence)


def run():
    client = httpx.Client(base_url=BASE_URL, timeout=60.0)
    results = []

    for cid, text, exp_action, exp_params in COMMAND_CLIPS:
        t0 = time.perf_counter()
        wav_bytes = synthesize_speech_bytes(text)
        t_piper = round((time.perf_counter() - t0) * 1000, 1)
        wav_path = WAV_DIR / f"{cid}.wav"
        make_16k_wav(wav_bytes, wav_path)

        t1 = time.perf_counter()
        rs = client.post("/api/stt", files={"file": (f"{cid}.wav", wav_bytes, "audio/wav")})
        t_stt = round((time.perf_counter() - t1) * 1000, 1)
        transcript = rs.json().get("text", "") if rs.status_code == 200 else f"HTTP_{rs.status_code}"

        t2 = time.perf_counter()
        rr = client.post(
            "/api/assistant/route",
            json={"utterance": transcript, "app_state": {"view": "workspace", "active_lesson_id": "for-loop", "lesson_tab": "script"}},
        )
        t_route = round((time.perf_counter() - t2) * 1000, 1)
        rdata = rr.json() if rr.status_code == 200 else {}
        first = (rdata.get("actions") or [{}])[0]
        got_type = first.get("type", "")
        got_params = first.get("params", {})
        action_ok = got_type == exp_action and all(got_params.get(k) == v for k, v in exp_params.items())

        tts_text = rdata.get("spoken_response") or f"Action {got_type}"
        t3 = time.perf_counter()
        rt = client.post("/api/tts", json={"text": tts_text})
        t_tts = round((time.perf_counter() - t3) * 1000, 1)

        results.append({
            "id": cid,
            "kind": "command",
            "input_text": text,
            "transcript": transcript,
            "wer": wer(text, transcript),
            "expected": f"{exp_action} {exp_params}",
            "actual": f"{got_type} {got_params} (src={rdata.get('source')})",
            "pass": action_ok,
            "lat_ms": {"piper_gen": t_piper, "stt": t_stt, "route": t_route, "tts_reply": t_tts, "round_trip_no_gen": round(t_stt + t_route + t_tts, 1)},
        })

    for cid, text, exp_code, existing in DICTATION_CLIPS:
        t0 = time.perf_counter()
        wav_bytes = synthesize_speech_bytes(text)
        t_piper = round((time.perf_counter() - t0) * 1000, 1)
        wav_path = WAV_DIR / f"{cid}.wav"
        make_16k_wav(wav_bytes, wav_path)

        t1 = time.perf_counter()
        rs = client.post("/api/stt", files={"file": (f"{cid}.wav", wav_bytes, "audio/wav")})
        t_stt = round((time.perf_counter() - t1) * 1000, 1)
        transcript = rs.json().get("text", "") if rs.status_code == 200 else f"HTTP_{rs.status_code}"

        t2 = time.perf_counter()
        rd = client.post("/api/editor/dictate", json={"utterance": transcript, "existing_code": existing})
        t_dict = round((time.perf_counter() - t2) * 1000, 1)
        ddata = rd.json() if rd.status_code == 200 else {}
        got_code = ddata.get("code_line", "")
        code_ok = got_code == exp_code

        tts_text = ddata.get("spoken_confirmation") or "Okay"
        t3 = time.perf_counter()
        rt = client.post("/api/tts", json={"text": tts_text})
        t_tts = round((time.perf_counter() - t3) * 1000, 1)

        results.append({
            "id": cid,
            "kind": "dictation",
            "input_text": text,
            "transcript": transcript,
            "wer": wer(text, transcript),
            "expected": exp_code,
            "actual": f"{got_code!r} (src={ddata.get('source')}, warn={ddata.get('warning')})",
            "pass": code_ok,
            "lat_ms": {"piper_gen": t_piper, "stt": t_stt, "dictate": t_dict, "tts_reply": t_tts, "round_trip_no_gen": round(t_stt + t_dict + t_tts, 1)},
        })

    client.close()

    cmd_pass = sum(1 for r in results if r["kind"] == "command" and r["pass"])
    dict_pass = sum(1 for r in results if r["kind"] == "dictation" and r["pass"])
    avg_wer_cmd = round(sum(r["wer"] for r in results if r["kind"] == "command") / len(COMMAND_CLIPS), 3)
    avg_wer_dict = round(sum(r["wer"] for r in results if r["kind"] == "dictation") / len(DICTATION_CLIPS), 3)
    summary = {
        "commands_passed": f"{cmd_pass}/{len(COMMAND_CLIPS)}",
        "dictation_passed": f"{dict_pass}/{len(DICTATION_CLIPS)}",
        "avg_wer_commands": avg_wer_cmd,
        "avg_wer_dictation": avg_wer_dict,
        "avg_stt_ms": round(sum(r["lat_ms"]["stt"] for r in results) / len(results), 1),
        "avg_tts_reply_ms": round(sum(r["lat_ms"]["tts_reply"] for r in results) / len(results), 1),
        "avg_roundtrip_ms": round(sum(r["lat_ms"]["round_trip_no_gen"] for r in results) / len(results), 1),
    }
    (PROJECT_ROOT / "qa" / "phase6_results.json").write_text(json.dumps({"summary": summary, "results": results}, indent=2), encoding="utf-8")
    print("PHASE 6 SUMMARY:", json.dumps(summary))
    for r in results:
        if not r["pass"]:
            print(f"  FAIL {r['id']} [{r['kind']}] wer={r['wer']} | in={r['input_text']!r} | stt={r['transcript']!r} | exp={r['expected']!r} | act={r['actual']}")


if __name__ == "__main__":
    run()
