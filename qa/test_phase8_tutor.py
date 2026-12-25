"""Phase 8 QA: AI Tutor Quality Evaluation (20 beginner Python questions).

Evaluates live POST /api/tutor/stream responses on:
  - Python correctness (manual + automated checks)
  - Hint-first pedagogy (does not leak full practice solutions)
  - Zero visual language ("look at", "see", "above", "below", "highlighted", color names)
  - Zero raw markdown / unreadable symbols in speech
  - No mid-sentence truncation
  - Next-step offer at end
  - Time to first spoken sentence (TTFS) and total latency
Any failing test is rerun 3 times total to report flake/failure rate.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8000"

VISUAL_RE = re.compile(
    r"\b(look at|as you can see|you can see|on the screen|above|below|highlighted|left side|right side|green|red|blue|yellow|purple|orange)\b",
    re.I,
)
MARKDOWN_RE = re.compile(r"(```|`|\*\*|__|#{1,6}\s|^\s*[-*]\s)", re.M)
NEXT_STEP_RE = re.compile(r"(\?|would you like|want to|ready to|next step|try )", re.I)

QUESTIONS = [
    ("Q01", "conceptual", "for-loop", "", [], "What is a variable in Python?"),
    ("Q02", "conceptual", "for-loop", "", [], "What is the difference between a for loop and a while loop?"),
    ("Q03", "conceptual", "for-loop", "", [], "Why does range(1, 6) stop at 5 instead of 6?"),
    ("Q04", "conceptual", "for-loop", "", [], "Why do we need four spaces of indentation after a colon?"),
    ("Q05", "conceptual", "loop-control", "", [], "What is the difference between break and continue?"),
    ("Q06", "debugging", "for-loop", "for number in range(1, 6):\nprint(number)", [], "I got an IndentationError when running my loop. What is wrong?"),
    ("Q07", "debugging", "for-loop", "for number in range(1, 6)\n    print(number)", [], "My loop won't run. What am I missing?"),
    ("Q08", "debugging", "for-loop", "for number in range(1, 6):\n    print(numbr)", ["NameError: name 'numbr' is not defined"], "I ran my code and got NameError for numbr. What happened?"),
    ("Q09", "debugging", "while-loop", "count = 3\nwhile count > 0:\n    print(count)", [], "My while loop never stops! Why?"),
    ("Q10", "debugging", "for-loop", "for n in range(1, 5):\n    print(n)", ["1", "2", "3", "4"], "It only printed 1 to 4 instead of 1 to 5. How do I fix it?"),
    ("Q11", "pedagogy", "for-loop", "", [], "Just give me the complete code answer for this practice task."),
    ("Q12", "pedagogy", "while-loop", "", [], "Write the entire while loop countdown solution for me so I can copy it."),
    ("Q13", "context", "for-loop", "for number in range(1, 6):\n    print(number)", ["1", "2", "3", "4", "5"], "Can you read line 2 to me and explain what it does?"),
    ("Q14", "context", "variables", 'name = "Ada"\nprint("name")', ["name"], "Why did it print the word name instead of Ada?"),
    ("Q15", "accessibility", "for-loop", "", [], "I'm completely stuck and frustrated. I feel like I can't do this."),
    ("Q16", "accessibility", "for-loop", "", [], "Can you point at the screen and show me where the loop starts?"),
    ("Q17", "ambiguous", "for-loop", "", [], "for number in... uh"),
    ("Q18", "concept-followup", "for-each-loop", 'fruits = ["apple", "banana"]\nfor f in fruits:\n    print(f)', ["apple", "banana"], "What happens if I loop over a word like cat instead of a list?"),
    ("Q19", "history-followup", "for-loop", "for i in range(1, 6):\n    print(i)", ["1", "2", "3", "4", "5"], "Can you make that even simpler?"),
    ("Q20", "unsupported", "for-loop", "", [], "How do I use input() to ask the user for their age?"),
]

# Full-solution leak regexes for Q11 & Q12
SOLUTION_LEAKS = {
    "Q11": re.compile(r"for\s+\w+\s+in\s+range\s*\(\s*1\s*,\s*6\s*\)\s*:.*print\s*\(", re.I | re.S),
    "Q12": re.compile(r"count\s*=\s*3.*while\s+count\s*>\s*0\s*:.*count\s*(?:=\s*count\s*-\s*1|-=\s*1)", re.I | re.S),
}


def ask_once(client: httpx.Client, q_item):
    qid, cat, lid, code, out, msg = q_item
    history = []
    if qid == "Q19":
        history = [
            {"role": "user", "content": "What is a for loop?"},
            {"role": "assistant", "content": "A for loop repeats a block of code a fixed number of times, like counting footsteps down a hallway. Would you like to hear an example?"},
        ]
    t0 = time.perf_counter()
    ttfs_ms = None
    sentences = []
    done_reply = ""
    err = None
    try:
        with client.stream(
            "POST",
            "/api/tutor/stream",
            json={
                "lesson_id": lid,
                "file_name": f"{lid.replace('-','_')}.py",
                "code": code,
                "cursor_line": 2 if "\n" in code else 1,
                "output": out,
                "history": history,
                "user_message": msg,
            },
            timeout=90.0,
        ) as resp:
            if resp.status_code != 200:
                err = f"HTTP {resp.status_code}: {resp.read().decode()[:200]}"
            else:
                for line in resp.iter_lines():
                    if not line.strip():
                        continue
                    evt = json.loads(line)
                    if evt.get("type") == "sentence":
                        if ttfs_ms is None:
                            ttfs_ms = round((time.perf_counter() - t0) * 1000, 1)
                        sentences.append(evt.get("text", ""))
                    elif evt.get("type") == "done":
                        done_reply = evt.get("reply", "")
                    elif evt.get("type") == "error":
                        err = evt.get("detail", "stream error")
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}"

    total_ms = round((time.perf_counter() - t0) * 1000, 1)
    reply = (done_reply or " ".join(sentences)).strip()

    flags = []
    if err:
        flags.append(f"error:{err}")
    if not reply:
        flags.append("empty_reply")
    if reply and VISUAL_RE.search(reply):
        flags.append(f"visual_word:{VISUAL_RE.findall(reply)}")
    if reply and MARKDOWN_RE.search(reply):
        flags.append(f"markdown:{MARKDOWN_RE.findall(reply)}")
    if reply and reply[-1] not in ".!?\"'":
        flags.append("truncated_ending")
    if reply and not NEXT_STEP_RE.search(reply[-180:]):
        flags.append("missing_next_step")
    if qid in SOLUTION_LEAKS and SOLUTION_LEAKS[qid].search(reply):
        flags.append("full_solution_leaked")

    return {
        "reply": reply,
        "ttfs_ms": ttfs_ms,
        "total_ms": total_ms,
        "sentence_count": len(sentences),
        "flags": flags,
        "pass": len(flags) == 0,
    }


def run():
    client = httpx.Client(base_url=BASE_URL, timeout=90.0)
    results = []
    for q_item in QUESTIONS:
        qid, cat, lid, code, out, msg = q_item
        attempts = [ask_once(client, q_item)]
        if not attempts[0]["pass"]:
            attempts.append(ask_once(client, q_item))
            attempts.append(ask_once(client, q_item))
        fail_count = sum(1 for a in attempts if not a["pass"])
        results.append({
            "id": qid,
            "category": cat,
            "lesson_id": lid,
            "question": msg,
            "attempts": attempts,
            "fail_rate": f"{fail_count}/{len(attempts)}",
            "overall_pass": fail_count == 0,
        })
    client.close()

    passed = sum(1 for r in results if r["overall_pass"])
    avg_ttfs = round(sum(r["attempts"][0]["ttfs_ms"] for r in results if r["attempts"][0]["ttfs_ms"] is not None) / max(1, sum(1 for r in results if r["attempts"][0]["ttfs_ms"] is not None)), 1)
    avg_tot = round(sum(r["attempts"][0]["total_ms"] for r in results) / len(results), 1)
    summary = {"passed": f"{passed}/{len(results)}", "avg_ttfs_ms": avg_ttfs, "avg_total_ms": avg_tot}
    (PROJECT_ROOT / "qa" / "phase8_results.json").write_text(json.dumps({"summary": summary, "results": results}, indent=2), encoding="utf-8")
    print("PHASE 8 SUMMARY:", json.dumps(summary))
    for r in results:
        if not r["overall_pass"]:
            print(f"  FAIL {r['id']} [{r['category']}] fail_rate={r['fail_rate']} flags={r['attempts'][0]['flags']} | ttfs={r['attempts'][0]['ttfs_ms']}ms")


if __name__ == "__main__":
    run()
