/**
 * Phase 3 QA: Differential Test of src/utils/runPython.js vs real CPython
 * plus "Check Answer" bypass testing across all 6 coding lessons.
 *
 * All expected classifications are declared before execution.
 */

import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { runSimplePython } from "../src/utils/runPython.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, "..");
const lessons = JSON.parse(
  fs.readFileSync(path.join(root, "src/data/lessonsData.json"), "utf8")
);

const PROGRAMS = [
  // Lesson examples & starter code
  { id: "R01", cat: "lesson", name: "getting-started starter", code: `print('Hello, BlindCode!')` },
  { id: "R02", cat: "lesson", name: "for-loop example", code: `for number in range(1, 6):\n    print(number)` },
  { id: "R03", cat: "lesson", name: "for-each-loop example", code: `fruits = ["apple", "banana", "cherry"]\nfor fruit in fruits:\n    print(fruit)` },
  { id: "R04", cat: "lesson", name: "while-loop example", code: `count = 3\nwhile count > 0:\n    print(count)\n    count = count - 1` },
  { id: "R05", cat: "lesson", name: "nested-loops example", code: `for outer in range(1, 3):\n    for inner in range(1, 4):\n        print(outer, inner)` },
  { id: "R06", cat: "lesson", name: "loop-control example", code: `for n in range(1, 6):\n    if n == 3:\n        continue\n    print(n)` },
  { id: "R07", cat: "lesson", name: "variables example", code: `name = "Ada"\nprint(name)` },
  { id: "R08", cat: "lesson", name: "loop-control script break+continue", code: `for number in range(1, 7):\n    if number == 3:\n        continue\n    if number == 5:\n        break\n    print(number)` },

  // Syntax errors
  { id: "R09", cat: "syntax-error", name: "missing colon on for", code: `for i in range(1, 4)\n    print(i)` },
  { id: "R10", cat: "syntax-error", name: "missing colon on if", code: `x = 5\nif x > 2\n    print("yes")` },
  { id: "R11", cat: "syntax-error", name: "missing colon on while", code: `x = 1\nwhile x < 3\n    x = x + 1` },
  { id: "R12", cat: "syntax-error", name: "unclosed paren in print", code: `print("hi"` },
  { id: "R13", cat: "syntax-error", name: "unclosed quote", code: `name = "Ada\nprint(name)` },
  { id: "R14", cat: "syntax-error", name: "invalid operator x = = 5", code: `x = = 5\nprint(x)` },
  { id: "R15", cat: "syntax-error", name: "break outside loop", code: `break\nprint("after")` },
  { id: "R16", cat: "syntax-error", name: "bad indentation", code: `x = 1\n    print(x)` },

  // Undefined names
  { id: "R17", cat: "name-error", name: "undefined var in print", code: `print(missing_var)` },
  { id: "R18", cat: "name-error", name: "undefined var in assign rhs", code: `x = y + 1\nprint(x)` },
  { id: "R19", cat: "name-error", name: "undefined var in condition", code: `if ghost > 0:\n    print("boo")` },
  { id: "R20", cat: "name-error", name: "typo prnt instead of print", code: `prnt("hi")` },
  { id: "R21", cat: "name-error", name: "undefined var in compound +=", code: `total += 5\nprint(total)` },

  // if / else / elif
  { id: "R22", cat: "branching", name: "if/else true branch", code: `x = 5\nif x > 3:\n    print("big")\nelse:\n    print("small")` },
  { id: "R23", cat: "branching", name: "if/else false branch", code: `x = 1\nif x > 3:\n    print("big")\nelse:\n    print("small")` },
  { id: "R24", cat: "branching", name: "if/elif/else middle branch", code: `x = 2\nif x == 1:\n    print("one")\nelif x == 2:\n    print("two")\nelse:\n    print("other")` },
  { id: "R25", cat: "branching", name: "if with break inside loop + else", code: `for i in range(1, 5):\n    if i == 2:\n        print("two")\n    else:\n        print("not two")` },

  // Boolean logic
  { id: "R26", cat: "boolean", name: "and condition", code: `x = 5\nif x > 2 and x < 10:\n    print("ok")` },
  { id: "R27", cat: "boolean", name: "or condition", code: `x = 1\nif x == 1 or x == 2:\n    print("ok")` },
  { id: "R28", cat: "boolean", name: "not condition", code: `x = 1\nif not x == 2:\n    print("ok")` },
  { id: "R29", cat: "boolean", name: "True/False booleans", code: `flag = True\nif flag:\n    print("yes")\nprint(flag)` },
  { id: "R30", cat: "boolean", name: "if flag == False", code: `flag = False\nif flag == False:\n    print("off")` },

  // Strings
  { id: "R31", cat: "strings", name: "string concatenation", code: `a = "hello"\nb = "world"\nprint(a + " " + b)` },
  { id: "R32", cat: "strings", name: "string literal concat", code: `print("hi" + "!")` },
  { id: "R33", cat: "strings", name: "string repeat", code: `print("ha" * 3)` },
  { id: "R34", cat: "strings", name: "f-string", code: `name = "Ada"\nprint(f"Hello {name}")` },
  { id: "R35", cat: "strings", name: "len function", code: `print(len("hello"))` },
  { id: "R36", cat: "strings", name: "for-each over string", code: `for ch in "cat":\n    print(ch)` },
  { id: "R37", cat: "strings", name: "escaped quote in string", code: `print("say \\"hi\\"")` },
  { id: "R38", cat: "strings", name: "empty print()", code: `print("a")\nprint()\nprint("b")` },

  // Arithmetic & comparisons
  { id: "R39", cat: "arithmetic", name: "floor division //", code: `print(7 // 2)` },
  { id: "R40", cat: "arithmetic", name: "exponent **", code: `print(2 ** 3)` },
  { id: "R41", cat: "arithmetic", name: "modulo %", code: `print(10 % 3)` },
  { id: "R42", cat: "arithmetic", name: "division /", code: `print(5 / 2)` },
  { id: "R43", cat: "arithmetic", name: "division by zero", code: `print(5 / 0)` },
  { id: "R44", cat: "arithmetic", name: "precedence (1+2)*3", code: `print((1 + 2) * 3)` },
  { id: "R45", cat: "arithmetic", name: "negative number arithmetic", code: `x = -5\nprint(x + 2)` },
  { id: "R46", cat: "comparison", name: "type coercion 1 == '1'", code: `if 1 == "1":\n    print("EQUAL")\nprint("done")` },
  { id: "R47", cat: "arithmetic", name: "compound += -=", code: `x = 10\nx += 5\nx -= 3\nx *= 2\nprint(x)` },

  // Ranges, loops, comments, edge cases
  { id: "R48", cat: "loops", name: "range single arg", code: `for i in range(4):\n    print(i)` },
  { id: "R49", cat: "loops", name: "range negative step", code: `for i in range(5, 1, -1):\n    print(i)` },
  { id: "R50", cat: "loops", name: "range step 2", code: `for i in range(0, 8, 2):\n    print(i)` },
  { id: "R51", cat: "loops", name: "range step 0 (error)", code: `for i in range(1, 5, 0):\n    print(i)` },
  { id: "R52", cat: "loops", name: "long loop 120 iterations", code: `count = 0\nfor i in range(120):\n    count += 1\nprint(count)` },
  { id: "R53", cat: "loops", name: "infinite while True", code: `while True:\n    pass` },
  { id: "R54", cat: "comments", name: "inline comment after stmt", code: `x = 5 # set x\nprint(x)` },
  { id: "R55", cat: "loops", name: "nested continue outer vs inner", code: `for i in range(1, 3):\n    for j in range(1, 4):\n        if j == 2:\n            continue\n        print(i, j)` },
  { id: "R56", cat: "expressions", name: "multi-arg print with expr", code: `x = 2\nprint("val", x + 3)` },
  { id: "R57", cat: "expressions", name: "nested call print(int(3.9))", code: `print(int(3.9))` },
  { id: "R58", cat: "loops", name: "range with var stop", code: `n = 4\nfor i in range(1, n):\n    print(i)` },
  { id: "R59", cat: "loops", name: "print inside loop + after loop", code: `for i in range(1, 4):\n    print(i)\nprint("end")` },
  { id: "R60", cat: "strings", name: "print comma inside string", code: `print("hello, world")` },
];

function runCPython(code) {
  try {
    const stdout = execFileSync("python", ["-c", code], {
      timeout: 3000,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    });
    const lines = stdout.replace(/\r\n/g, "\n").split("\n");
    if (lines.length && lines[lines.length - 1] === "") lines.pop();
    return { ok: true, lines, error: null };
  } catch (err) {
    if (err.killed) return { ok: false, lines: [], error: "TIMEOUT" };
    const stderr = (err.stderr || "").toString().trim().split("\n");
    const last = stderr[stderr.length - 1] || err.message;
    return { ok: false, lines: [], error: last };
  }
}

function arraysEqual(a, b) {
  return a.length === b.length && a.every((v, i) => String(v) === String(b[i]));
}

const results = [];
let matches = 0;
let silentWrong = 0;
let missingError = 0;
let honestUnsupported = 0;

for (const p of PROGRAMS) {
  console.log(`Testing ${p.id}: ${p.name}`);
  const py = runCPython(p.code);
  let jsLines = [];
  let jsErr = null;
  try {
    const out = execFileSync(
      "node",
      ["--input-type=module", "-e", `import { runSimplePython } from './src/utils/runPython.js'; console.log(JSON.stringify(runSimplePython(${JSON.stringify(p.code)})));`],
      { cwd: root, timeout: 2000, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }
    );
    jsLines = JSON.parse(out.trim());
  } catch (e) {
    jsErr = e.killed ? "HANG_TIMEOUT_2S (infinite loop in runPython.js)" : String(e.stderr || e.message).trim();
  }

  let status = "MATCH";
  if (py.error === "TIMEOUT") {
    const stopped = jsLines.some((l) => l.includes("stopped after"));
    status = stopped ? "HONEST UNSUPPORTED" : "SILENT WRONG OUTPUT";
  } else if (!py.ok) {
    // CPython errored
    if (jsErr) status = "MATCH";
    else status = "MISSING ERROR";
  } else {
    if (arraysEqual(jsLines, py.lines)) {
      status = "MATCH";
    } else if (jsLines.some((l) => l.includes("stopped after"))) {
      status = "HONEST UNSUPPORTED";
    } else {
      status = "SILENT WRONG OUTPUT";
    }
  }

  if (status === "MATCH") matches++;
  else if (status === "SILENT WRONG OUTPUT") silentWrong++;
  else if (status === "MISSING ERROR") missingError++;
  else honestUnsupported++;

  results.push({
    ...p,
    cpython: py.ok ? py.lines : `ERROR: ${py.error}`,
    runner: jsErr ? `ERROR: ${jsErr}` : jsLines,
    status,
  });
}

// Check Answer bypass tests across all 6 coding lessons
function checkAnswerMimic(lesson, code) {
  const actual = runSimplePython(code);
  const expected = lesson.practice_expected_output || [];
  const ok =
    actual.length === expected.length &&
    actual.every((v, i) => String(v).trim() === String(expected[i]).trim());
  return { actual, expected, accepted: ok };
}

const bypassCases = [
  { id: "CA01", lessonId: "for-loop", label: "hardcoded prints 1..5 (no loop)", code: `print("1")\nprint("2")\nprint("3")\nprint("4")\nprint("5")` },
  { id: "CA02", lessonId: "for-each-loop", label: "hardcoded fruit prints (no list/loop)", code: `print("apple")\nprint("banana")\nprint("cherry")` },
  { id: "CA03", lessonId: "while-loop", label: "hardcoded 3,2,1 (no while)", code: `print(3)\nprint(2)\nprint(1)` },
  { id: "CA04", lessonId: "nested-loops", label: "hardcoded 6 pairs (no nested loop)", code: `print("1 1")\nprint("1 2")\nprint("1 3")\nprint("2 1")\nprint("2 2")\nprint("2 3")` },
  { id: "CA05", lessonId: "loop-control", label: "hardcoded 1,2,4,5 (no continue)", code: `print(1)\nprint(2)\nprint(4)\nprint(5)` },
  { id: "CA06", lessonId: "variables", label: "literal print('Ada') (no variable)", code: `print("Ada")` },
  { id: "CA07", lessonId: "while-loop", label: "wrong construct: for loop instead of while", code: `for c in range(3, 0, -1):\n    print(c)` },
];

const bypassResults = bypassCases.map((bc) => {
  const lesson = lessons.find((l) => l.id === bc.lessonId);
  const out = checkAnswerMimic(lesson, bc.code);
  return { ...bc, ...out };
});

const summary = {
  total: PROGRAMS.length,
  matches,
  silent_wrong: silentWrong,
  missing_error: missingError,
  honest_unsupported: honestUnsupported,
  bypass_accepted: bypassResults.filter((b) => b.accepted).length,
  bypass_total: bypassResults.length,
};

fs.writeFileSync(
  path.join(root, "qa/phase3_results.json"),
  JSON.stringify({ summary, results, bypassResults }, null, 2),
  "utf8"
);

console.log("PHASE 3 SUMMARY:", JSON.stringify(summary));
for (const r of results) {
  if (r.status !== "MATCH") {
    console.log(`  ${r.id} [${r.status}] ${r.name}: cpython=${JSON.stringify(r.cpython)} runner=${JSON.stringify(r.runner)}`);
  }
}
console.log("CHECK ANSWER BYPASSES:");
for (const b of bypassResults) {
  console.log(`  ${b.id} (${b.lessonId}) accepted=${b.accepted} | ${b.label}`);
}
