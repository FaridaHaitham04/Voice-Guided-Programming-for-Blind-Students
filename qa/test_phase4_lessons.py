"""Phase 4 QA: Lesson Content, Parity, Audio Transcription & Example Execution Audit."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import wave
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.voice import transcribe_audio_file  # noqa: E402

FE_JSON = PROJECT_ROOT / "src" / "data" / "lessonsData.json"
BE_JSON = PROJECT_ROOT / "backend" / "app" / "lessons_data.json"
AUDIO_DIR = PROJECT_ROOT / "public" / "audio" / "lessons"


def word_overlap_ratio(ref: str, hyp: str) -> float:
    norm = lambda s: re.findall(r"[a-z0-9]+", s.lower())
    rw = norm(ref)
    hw = set(norm(hyp))
    if not rw:
        return 1.0
    matched = sum(1 for w in rw if w in hw)
    return round(matched / len(rw), 3)


def parse_mmss(label: str) -> int:
    m = re.match(r"^(\d+):(\d{2})$", (label or "").strip())
    if not m:
        return -1
    return int(m.group(1)) * 60 + int(m.group(2))


def run_node_runner(code: str) -> list[str]:
    script = (
        "import { runSimplePython } from './src/utils/runPython.js'; "
        f"console.log(JSON.stringify(runSimplePython({json.dumps(code)})));"
    )
    out = subprocess.check_output(
        ["node", "--input-type=module", "-e", script],
        cwd=str(PROJECT_ROOT),
        timeout=10,
    ).decode().strip()
    return json.loads(out)


def run_cpython(code: str) -> list[str]:
    out = subprocess.check_output(["python", "-c", code], timeout=5).decode()
    lines = out.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def run():
    fe_text = FE_JSON.read_text(encoding="utf-8")
    be_text = BE_JSON.read_text(encoding="utf-8")
    fe_data = json.loads(fe_text)
    be_data = json.loads(be_text)

    json_equal = fe_data == be_data
    bytes_equal = fe_text == be_text

    lessons_report = []
    for lesson in fe_data:
        lid = lesson["id"]
        issues = []

        # 1. Audio file checks
        audio_path = AUDIO_DIR / f"{lid}.wav"
        audio_exists = audio_path.is_file()
        duration_s = None
        wav_info = {}
        transcript = ""
        overlap = None
        if audio_exists:
            with wave.open(str(audio_path), "rb") as w:
                frames = w.getnframes()
                rate = w.getframerate()
                duration_s = round(frames / float(rate), 2)
                wav_info = {
                    "channels": w.getnchannels(),
                    "sample_width": w.getsampwidth(),
                    "frame_rate": rate,
                    "duration_s": duration_s,
                    "size_bytes": audio_path.stat().st_size,
                }
            label_s = parse_mmss(lesson.get("duration_label", ""))
            if label_s >= 0 and abs(duration_s - label_s) > 3.0:
                issues.append(f"duration_label '{lesson.get('duration_label')}' ({label_s}s) differs from actual WAV {duration_s}s")

            transcript = transcribe_audio_file(str(audio_path))
            full_script = " ".join(lesson.get("script") or [])
            overlap = word_overlap_ratio(full_script, transcript)
            if overlap < 0.85:
                issues.append(f"WAV transcript word overlap with script is {overlap:.1%} (<85%)")
        else:
            issues.append(f"Missing audio file: {audio_path}")

        # 2. Check script vs concept_explanation
        joined_script = "\n\n".join(lesson.get("script") or [])
        script_eq_concept = joined_script.strip() == (lesson.get("concept_explanation") or "").strip()
        if not script_eq_concept and lid != "getting-started":
            issues.append("script != concept_explanation")

        # 3. Line number references in script vs example.code / starter_code
        script_text = " ".join(lesson.get("script") or [])
        ex = lesson.get("example")
        ex_code = ex.get("code", "") if ex else ""
        ex_lines = ex_code.splitlines() if ex_code else []
        line_refs = sorted({int(x) for x in re.findall(r"\bline\s+(\d+)\b", script_text, re.I)})
        if lid != "getting-started":
            # starter_code is empty for coding lessons; script talks about "line 2", "line 3", etc.
            if ex_lines and max(line_refs, default=0) > len(ex_lines):
                issues.append(
                    f"Script references line numbers {line_refs} (assumes header comment on line 1), "
                    f"but example.code has only {len(ex_lines)} lines (1..{len(ex_lines)}) and starter_code is empty"
                )
            if re.search(r"\bclick Run\b|\btry changing\b|\bin the editor\b", script_text, re.I) and lesson.get("starter_code", "") == "":
                issues.append("Script tells student to edit existing code in editor, but starter_code is empty")
            if lid == "loop-control" and "break" in script_text.lower() and "break" not in ex_code.lower():
                issues.append("Script walks through an example with BOTH continue (line 3) and break (line 5) printing '1, 2, and 4', whereas example.code/walkthrough/practice only use continue (printing 1, 2, 4, 5)")
            if lid == "getting-started":
                pass

        # 4. Way 1 & Way 2 checks
        if ex:
            syn_lines = ex.get("syntax_lines") or []
            if len(syn_lines) != len(ex_lines):
                issues.append(f"syntax_lines count ({len(syn_lines)}) != example.code lines ({len(ex_lines)})")
            joined_syn = " ".join(syn_lines)
            if joined_syn.strip() != (ex.get("syntax_reading") or "").strip():
                issues.append("syntax_reading != ' '.join(syntax_lines)")
            # Execute example.code in CPython & runPython.js
            py_out = run_cpython(ex_code)
            js_out = run_node_runner(ex_code)
            expected_out = lesson.get("practice_expected_output") or []
            if py_out != js_out:
                issues.append(f"example.code output mismatch: CPython={py_out} vs runPython.js={js_out}")
            if py_out != expected_out:
                issues.append(f"example.code output {py_out} != practice_expected_output {expected_out}")
        else:
            py_out = run_cpython(lesson.get("starter_code", ""))
            js_out = run_node_runner(lesson.get("starter_code", ""))
            expected_out = lesson.get("default_output") or []

        # 5. Walkthrough parity with example
        wt = lesson.get("code_walkthrough") or []
        if ex and len(wt) != len(ex_lines):
            issues.append(f"code_walkthrough count ({len(wt)}) != example.code lines ({len(ex_lines)})")
        elif ex:
            for item, line_text in zip(wt, ex_lines):
                if item.get("code") != line_text:
                    issues.append(f"walkthrough line {item.get('line')} code {item.get('code')!r} != example {line_text!r}")

        # 6. Check getting-started shortcut accuracy
        if lid == "getting-started":
            if "Alt and V" in script_text and "Space key" in script_text:
                # Space only works outside inputs/buttons/textareas
                issues.append("Script instructs pressing Space key to ask AI Tutor without noting Space does not work inside inputs/buttons/editor")
            if "Alt+D" not in script_text and "dictat" not in script_text.lower():
                issues.append("Welcome script does not mention Alt+D or voice code dictation mode")

        lessons_report.append({
            "id": lid,
            "title": lesson.get("title"),
            "duration_label": lesson.get("duration_label"),
            "wav_info": wav_info,
            "transcript_overlap": overlap,
            "transcript_preview": transcript[:260],
            "script_line_refs": line_refs,
            "example_line_count": len(ex_lines),
            "script_eq_concept": script_eq_concept,
            "example_cpython": py_out,
            "example_runner": js_out,
            "expected_output": expected_out,
            "issues": issues,
        })

    out = {
        "json_equal": json_equal,
        "bytes_equal": bytes_equal,
        "lessons": lessons_report,
    }
    (PROJECT_ROOT / "qa" / "phase4_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"PHASE 4 DONE: json_equal={json_equal}, bytes_equal={bytes_equal}")
    for lr in lessons_report:
        print(f"  {lr['id']}: dur={lr['wav_info'].get('duration_s')}s (label {lr['duration_label']}), overlap={lr['transcript_overlap']}, issues={len(lr['issues'])}")
        for iss in lr["issues"]:
            print(f"    - {iss}")


if __name__ == "__main__":
    run()
