import httpx
c = httpx.Client(base_url="http://127.0.0.1:8000", timeout=60)
cases = [
    ("V03", "route", {"utterance": "Top.", "app_state": {"view": "workspace", "active_lesson_id": "for-loop", "lesson_tab": "script"}}),
    ("V11", "dictate", {"utterance": "for number and range, open parenthesis, one comma, six close parenthesis, colon.", "existing_code": ""}),
    ("V16", "dictate", {"utterance": "for fruit in fruit's colon.", "existing_code": 'fruits = ["apple", "banana", "cherry"]'}),
]
for cid, kind, payload in cases:
    out = []
    for _ in range(3):
        r = c.post("/api/assistant/route" if kind == "route" else "/api/editor/dictate", json=payload).json()
        out.append(r.get("actions")[0]["type"] if kind == "route" else r.get("code_line"))
    print(cid, out)
