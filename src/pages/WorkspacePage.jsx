
import { useEffect, useMemo, useRef, useState } from "react";
import LessonAudioPlayer from "../components/LessonAudioPlayer.jsx";
import MicIcon from "../components/MicIcon.jsx";
import VisionBar from "../components/VisionBar.jsx";
import DEFAULT_LESSONS from "../data/lessonsData.json";
import { highlightPython } from "../utils/highlightPython.js";
import { runSimplePython } from "../utils/runPython.js";
import {
  API_BASE,
  SPEECH_RATE_PRESETS,
  useVoiceActions,
  useVoiceAssistant,
} from "../voice/VoiceAssistantContext.jsx";
import "./workspace.css";

function describeIndentForSpeech(lineText) {
  const leading = lineText.match(/^[ \t]*/)?.[0] || "";
  const spaces = leading.replace(/\t/g, "    ").length;
  const trimmed = lineText.trim();
  if (!trimmed) return "blank line";
  if (spaces > 0) return `indented ${spaces} spaces, ${trimmed}`;
  return trimmed;
}

const INITIAL_FILES = {
  ...Object.fromEntries(DEFAULT_LESSONS.map((l) => [l.file, l.starter_code])),
  "trial.py": '# Practice in this file\nprint("hello")\n',
  "test.py": "# Quick test\nprint(1 + 1)\n",
};

const INITIAL_CHAT = [
  {
    from: "ai",
    text: "Welcome! Open Lesson 1 Loops on the left, listen to the For Loop audio or read its script, and ask me anytime you want extra help.",
    audio: true,
  },
];

export default function WorkspacePage({ user, onSignOut }) {
  const [lessons, setLessons] = useState(DEFAULT_LESSONS);
  const [files, setFiles] = useState(INITIAL_FILES);
  const [activeFile, setActiveFile] = useState(DEFAULT_LESSONS[0].file);
  const [openFiles, setOpenFiles] = useState([DEFAULT_LESSONS[0].file]);
  const [activeLesson, setActiveLesson] = useState(DEFAULT_LESSONS[0].id);
  const [expandedModules, setExpandedModules] = useState({ "lesson-1": true });
  const [lessonTab, setLessonTab] = useState("script");

  const [cursorLine, setCursorLine] = useState(3);
  const [output, setOutput] = useState(
    DEFAULT_LESSONS[0].default_output || ["1", "2", "3", "4", "5"]
  );
  const [chat, setChat] = useState(INITIAL_CHAT);
  const [isThinking, setIsThinking] = useState(false);
  const [tutorInput, setTutorInput] = useState("");
  const [lessonAudioPlaying, setLessonAudioPlaying] = useState(false);
  const [welcomeAudioReady, setWelcomeAudioReady] = useState(false);

  const {
    speechRate,
    setSpeechRate,
    assistantState,
    setAnnounce,
    speakText,
    enqueueSpeechSentence,
    cancelSpeech,
    repeatLastSpoken,
    interruptAll,
    registerInterrupter,
    processVoiceUtterance,
    startCommandCapture,
  } = useVoiceAssistant();

  const listening = assistantState === "listening";

  // Draft saving and restoring
  const [dirtyFiles, setDirtyFiles] = useState({});
  const [draftLoadedFor, setDraftLoadedFor] = useState(null);

  const editorRef = useRef(null);
  const lessonAudioRef = useRef(null);
  const autoWelcomeAttemptedRef = useRef(false);
  const tutorAbortRef = useRef(null);
  const draftSaveTimerRef = useRef(null);
  const draftRequestIdRef = useRef(0);
  const draftSaveQueueRef = useRef(Promise.resolve());
  const chatEndRef = useRef(null);

  const code = files[activeFile] ?? "";

  // Each student's lesson and practice files have separate draft IDs.
  const draftFileId = useMemo(() => {
    const matchingLesson =
      lessons.find(
        (lesson) =>
          lesson.file === activeFile && lesson.id === activeLesson
      ) || lessons.find((lesson) => lesson.file === activeFile);

    return matchingLesson
      ? `${matchingLesson.id}:${activeFile}`
      : `practice:${activeFile}`;
  }, [activeFile, activeLesson, lessons]);

  const draftLoadKey = `${user?.student_id ?? user?.email}:${draftFileId}`;

  const lines = useMemo(
    () => highlightPython(code.replace(/\n$/, "") || " "),
    [code]
  );

  const currentLessonIndex = useMemo(() => {
    const idx = lessons.findIndex((l) => l.id === activeLesson);
    return idx >= 0 ? idx : 0;
  }, [lessons, activeLesson]);

  const currentLesson = lessons[currentLessonIndex] || lessons[0];
  const isGettingStartedLesson = currentLesson?.id === "getting-started";
  const nextLesson =
    currentLessonIndex < lessons.length - 1
      ? lessons[currentLessonIndex + 1]
      : null;

  // Automatically play the welcome lesson for the first four successful starts.
  useEffect(() => {
    console.log("AUTO PLAY CHECK:", {
  token: !!user?.token,
  shouldAutoPlay: user?.should_auto_play_welcome,
  lesson: currentLesson?.id,
  audioReady: welcomeAudioReady,
  attempted: autoWelcomeAttemptedRef.current,
});
    if (
      !user?.token ||
      user?.should_auto_play_welcome !== true ||
      currentLesson?.id !== "getting-started" ||
      !welcomeAudioReady ||
      autoWelcomeAttemptedRef.current
    ) {
      return;
    }

    // Prevent duplicate attempts during the same workspace session.
    autoWelcomeAttemptedRef.current = true;

    async function startWelcomeLesson() {
      try {
        const started = await lessonAudioRef.current?.play();

        // Do not update the database if audio did not start.
        if (!started) {
          return;
        }

        const response = await fetch(
          `${API_BASE}/api/auth/welcome-lesson-played`,
          {
            method: "POST",
            headers: {
              Authorization: `Bearer ${user.token}`,
            },
          }
        );

        if (!response.ok) {
          throw new Error("Could not update welcome lesson play count.");
        }

        setAnnounce("Welcome lesson playback started.");
      } catch (error) {
        console.error("Automatic welcome lesson playback:", error);
        setAnnounce(
          "Automatic playback was unavailable. You can start the welcome lesson using the Play button."
        );
      }
    }

    startWelcomeLesson();
  }, [
    user?.token,
    user?.should_auto_play_welcome,
    currentLesson?.id,
    setAnnounce,
    welcomeAudioReady,
  ]);

  const modules = useMemo(() => {
    const map = new Map();

    for (const lesson of lessons) {
      const modId = lesson.module_id || "lesson-1";
      const modTitle = lesson.module_title || "Lesson 1 · Loops";

      if (!map.has(modId)) {
        map.set(modId, { id: modId, title: modTitle, items: [] });
      }

      map.get(modId).items.push(lesson);
    }

    return Array.from(map.values());
  }, [lessons]);

  // Save one file's draft to the backend.
  function saveDraft(fileId, content) {
    if (!user?.token) return Promise.resolve();

    const saveTask = async () => {
      const response = await fetch(`${API_BASE}/api/drafts`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${user.token}`,
        },
        body: JSON.stringify({
          file_id: fileId,
          code_content: content,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => null);
        throw new Error(
          errorData?.detail || `Save failed. Server returned ${response.status}.`
        );
      }
    };

    // Keep saves in order so an older request cannot overwrite a newer edit.
    draftSaveQueueRef.current = draftSaveQueueRef.current
      .catch(() => {})
      .then(saveTask);

    return draftSaveQueueRef.current;
  }

  // Restore the current student's saved code when a file is opened.
  useEffect(() => {
    const requestId = ++draftRequestIdRef.current;
    let cancelled = false;

    async function loadDraft() {
      if (!user?.token) {
        setAnnounce("No login token found. Draft restoration is unavailable.");
        return;
      }

      setDraftLoadedFor(null);

      try {
        const response = await fetch(
          `${API_BASE}/api/drafts/${encodeURIComponent(draftFileId)}`,
          {
            method: "GET",
            headers: {
              Authorization: `Bearer ${user.token}`,
            },
          }
        );

        if (cancelled || requestId !== draftRequestIdRef.current) return;

        // No draft exists yet for this file.
        if (response.status === 404) {
          setDraftLoadedFor(draftLoadKey);
          setAnnounce(`No previous draft found for ${activeFile}.`);
          return;
        }

        if (!response.ok) {
          throw new Error(
            `Could not load draft. Server returned ${response.status}.`
          );
        }

        const data = await response.json();

        if (cancelled || requestId !== draftRequestIdRef.current) return;

        if (typeof data.code_content === "string") {
          setFiles((current) => ({
            ...current,
            [activeFile]: data.code_content,
          }));

          setDirtyFiles((current) => ({
            ...current,
            [activeFile]: false,
          }));

          setAnnounce(`Your saved code for ${activeFile} has been restored.`);
        } else {
          setAnnounce(`No saved code found for ${activeFile}.`);
        }

        setDraftLoadedFor(draftLoadKey);
      } catch (error) {
        if (!cancelled && requestId === draftRequestIdRef.current) {
          setAnnounce(`Draft restoration failed: ${error.message}`);
        }
      }
    }

    loadDraft();

    return () => {
      cancelled = true;
    };
  }, [
    user?.token,
    activeFile,
    activeLesson,
    draftFileId,
    draftLoadKey,
  ]);

  // Automatically save after 700ms without typing.
  useEffect(() => {
    if (!user?.token) return;
    if (draftLoadedFor !== draftLoadKey) return;
    if (!dirtyFiles[activeFile]) return;

    if (draftSaveTimerRef.current) {
      clearTimeout(draftSaveTimerRef.current);
    }

    const fileToSave = activeFile;
    const fileIdToSave = draftFileId;
    const codeToSave = code;

    draftSaveTimerRef.current = setTimeout(async () => {
      try {
        await saveDraft(fileIdToSave, codeToSave);
        setAnnounce(`Your code in ${fileToSave} has been saved.`);
      } catch (error) {
        setAnnounce(`Could not save your draft: ${error.message}`);
      }
    }, 700);

    return () => {
      if (draftSaveTimerRef.current) {
        clearTimeout(draftSaveTimerRef.current);
      }
    };
  }, [
    code,
    activeFile,
    draftFileId,
    draftLoadKey,
    draftLoadedFor,
    dirtyFiles,
    user?.token,
  ]);

  // Save pending edits before leaving the workspace.
  useEffect(() => {
    return () => {
      if (draftSaveTimerRef.current) {
        clearTimeout(draftSaveTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    document.title = "BlindCode — Workspace";
    setAnnounce(`Signed in as ${user.email}. ${DEFAULT_LESSONS[0].title} is open.`);

    return () => {
      document.title = "BlindCode — Sign in";
      cancelSpeech();
    };
  }, [user.email]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chat]);

  // Sync structured lessons on mount.
  useEffect(() => {
    let active = true;

    async function syncLessons() {
      try {
        const res = await fetch(`${API_BASE}/api/lessons`);

        if (res.ok) {
          const data = await res.json();

          if (active && Array.isArray(data) && data.length > 0) {
            setLessons(data);
          }
        }
      } catch {
        // Offline mode keeps DEFAULT_LESSONS.
      }
    }

    syncLessons();

    return () => {
      active = false;
    };
  }, []);

  // Register global interruption handler so "Hey, Vision" or Escape stops
  // lesson playback and any streaming tutor request immediately.
  useEffect(() => {
    return registerInterrupter(() => {
      lessonAudioRef.current?.pause();
      if (tutorAbortRef.current) {
        tutorAbortRef.current.abort();
        tutorAbortRef.current = null;
        setIsThinking(false);
      }
    });
  }, [registerInterrupter]);

  function computeOutputForFile(fileName, sourceText) {
    const result = runSimplePython(sourceText);

    if (result.length > 0) return result;

    const matchedLesson = lessons.find((l) => l.file === fileName);

    if (matchedLesson && Array.isArray(matchedLesson.default_output)) {
      return matchedLesson.default_output;
    }

    return ["(no output)"];
  }

  function openFile(name, lessonId) {
    setActiveFile(name);

    setOpenFiles((current) =>
      current.includes(name) ? current : [...current, name]
    );

    if (lessonId) {
      setActiveLesson(lessonId);
    } else {
      const matched = lessons.find((l) => l.file === name);

      if (matched) {
        setActiveLesson(matched.id);
      }
    }

    const fileContent = files[name] ?? "";

    const printLine =
      fileContent
        .split("\n")
        .findIndex((line) => line.trim().startsWith("print(")) + 1;

    setCursorLine(printLine || 1);
    setOutput(computeOutputForFile(name, fileContent));
    setAnnounce(`${name} opened.`);
  }

  function toggleModuleDropdown(moduleId) {
    setExpandedModules((prev) => ({
      ...prev,
      [moduleId]: !prev[moduleId],
    }));
  }

  function selectLesson(lesson) {
    cancelSpeech();

    setActiveLesson(lesson.id);

    if (lesson.module_id) {
      setExpandedModules((prev) => ({
        ...prev,
        [lesson.module_id]: true,
      }));
    }
    setLessonTab("script");
    setActiveFile(lesson.file);

    setOpenFiles((current) =>
      current.includes(lesson.file) ? current : [...current, lesson.file]
    );

    const fileContent = files[lesson.file] ?? lesson.starter_code ?? "";

    const printLine =
      fileContent
        .split("\n")
        .findIndex((line) => line.trim().startsWith("print(")) + 1;

    setCursorLine(printLine || 1);
    setOutput(computeOutputForFile(lesson.file, fileContent));
    setAnnounce(`Opened ${lesson.title}. ${lesson.summary}`);
  }

  function updateCode(next) {
    setFiles((current) => ({
      ...current,
      [activeFile]: next,
    }));

    setDirtyFiles((current) => ({
      ...current,
      [activeFile]: true,
    }));

    const line = next
      .slice(0, editorRef.current?.selectionStart || 0)
      .split("\n").length;

    setCursorLine(line);
  }

  function runCode() {
    const result = runSimplePython(files[activeFile] ?? "");
    const nextOutput = result.length ? result : ["(no output)"];
    setOutput(nextOutput);
    setAnnounce(`Ran ${activeFile}. ${result.length} output lines.`);
    return nextOutput;
  }

  async function askTutor(text) {
    if (!text || !text.trim() || isThinking) return;

    const trimmed = text.trim();

    cancelSpeech();
    if (tutorAbortRef.current) {
      tutorAbortRef.current.abort();
    }
    const controller = new AbortController();
    tutorAbortRef.current = controller;
    setIsThinking(true);

    const history = chat.map((m) => ({
      role: m.from === "ai" ? "assistant" : "user",
      content: m.text,
    }));

    setChat((current) => [
      ...current,
      { from: "you", text: trimmed },
      { from: "ai", text: "Thinking...", audio: true, streaming: true },
    ]);

    setAnnounce("Tutor is thinking...");

    const payload = {
      lesson_id: currentLesson?.id || activeLesson,
      lesson_title: currentLesson ? currentLesson.title : "Python Practice",
      file_name: activeFile,
      code,
      cursor_line: cursorLine,
      output,
      history,
      user_message: trimmed,
    };
    let streamedSentences = [];

    const updateLastBubble = (nextText, streaming = false) => {
      setChat((current) => {
        if (current.length === 0) return current;

        const next = [...current];
        const last = next[next.length - 1];

        if (last.from === "ai") {
          next[next.length - 1] = {
            ...last,
            text: nextText,
            audio: true,
            streaming,
          };
        }

        return next;
      });
    };

    try {
      const streamResp = await fetch(`${API_BASE}/api/tutor/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });

      if (streamResp.ok && streamResp.body) {
        const reader = streamResp.body.getReader();
        const decoder = new TextDecoder();

        let buffer = "";
        let finalReply = "";

        const handleStreamLine = (rawLine) => {
          const cleanedLine = rawLine.trim();

          if (!cleanedLine) return;

          const evt = JSON.parse(cleanedLine);

          if (evt.type === "sentence" && evt.text) {
            streamedSentences.push(evt.text);
            updateLastBubble(streamedSentences.join(" "), true);
            enqueueSpeechSentence(evt.text);
          } else if (evt.type === "done") {
            finalReply =
              evt.reply || streamedSentences.join(" ") || "I am listening.";
          } else if (evt.type === "error") {
            throw new Error(evt.detail || "Streaming error");
          }
        };

        while (true) {
          const { value, done } = await reader.read();

          if (done) break;

          buffer += decoder.decode(value, { stream: true });

          const linesOut = buffer.split("\n");
          buffer = linesOut.pop() ?? "";

          for (const line of linesOut) {
            handleStreamLine(line);
          }
        }

        if (buffer.trim()) {
          handleStreamLine(buffer);
        }

        const resolved =
          finalReply || streamedSentences.join(" ") || "I am listening.";

        updateLastBubble(resolved, false);
        setAnnounce(resolved);

        if (streamedSentences.length === 0) {
          speakText(resolved);
        }

        return;
      }

      if (streamResp.status >= 500) {
        const errData = await streamResp.json().catch(() => null);

        throw new Error(
          errData?.detail || `Server returned status ${streamResp.status}`
        );
      }

      const response = await fetch(`${API_BASE}/api/tutor`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => null);

        throw new Error(
          errData?.detail || `Server returned status ${response.status}`
        );
      }

      const data = await response.json();
      const reply = data.reply || data.raw_reply || "I am listening.";

      updateLastBubble(reply, false);
      setAnnounce(reply);
      speakText(reply);
    } catch (err) {
      if (err?.name === "AbortError") {
        updateLastBubble("Stopped.", false);
        return;
      }
      const detail =
        err?.message && !/failed to fetch/i.test(err.message)
          ? err.message
          : "";

      const errorMsg =
        detail ||
        "I could not connect to the tutor service. Please check that Ollama and the backend server are running.";

      if (streamedSentences.length > 0) {
        const partialReply = streamedSentences.join(" ");
        const recoveryMsg =
          "The tutor connection ended before the explanation was complete. Please ask me to continue.";
        updateLastBubble(`${partialReply} ${recoveryMsg}`, false);
        setAnnounce(recoveryMsg);
        // Keep already queued tutor audio intact; append the recovery message
        // after it instead of clearing the queue with speakText().
        enqueueSpeechSentence(recoveryMsg);
      } else {
        updateLastBubble(errorMsg, false);
        setAnnounce(errorMsg);
        speakText(errorMsg);
      }
    } finally {
      if (tutorAbortRef.current === controller) {
        tutorAbortRef.current = null;
      }
      setIsThinking(false);
    }
  }


async function generateNewExample(userMessage) {
  if (!userMessage?.trim() || isThinking) return;

  cancelSpeech();
  setIsThinking(true);

  const payload = {
    lesson_id: currentLesson?.id || activeLesson,
    lesson_title: currentLesson
      ? currentLesson.title
      : "Python Practice",
    file_name: activeFile,
    code,
    user_message: userMessage.trim(),
  };

  try {
    const response = await fetch(
      `${API_BASE}/api/tutor/new-example`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      }
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => null);
      throw new Error(
        errorData?.detail || "Could not generate a new example."
      );
    }

    const data = await response.json();

    console.log("Generated new example:", data);

    setChat((current) => [
      ...current,
      { from: "ai", text: data.introduction, audio: false },
    ]);

    setAnnounce("A new example has been generated successfully.");

    return data;
  } catch (error) {
    console.error("New example error:", error);

    const message =
      error.message || "Could not generate a new example.";

    setChat((current) => [
      ...current,
      { from: "ai", text: message, audio: false },
    ]);

    setAnnounce(message);
    return null;
  } finally {
    setIsThinking(false);
  }
} console.log("New example function is ready");


  function handleTutorSubmit(e) {
    e.preventDefault();

    if (!tutorInput.trim() || isThinking) return;

    const text = tutorInput;
    setTutorInput("");
    processVoiceUtterance(text);
  }

  // Register every workspace feature with the app-wide "Hey, Vision" router.
  useVoiceActions(
    {
      "audio.play": async () => {
        const ok = await lessonAudioRef.current?.play();
        return ok ? "" : "Lesson audio could not start.";
      },
      "audio.pause": () => {
        lessonAudioRef.current?.pause();
        return "Paused lesson recording.";
      },
      "audio.stop": () => {
        lessonAudioRef.current?.stop();
        return "";
      },
      "audio.replay": async () => {
        const ok = await lessonAudioRef.current?.replay();
        return ok ? `Replaying ${currentLesson?.title || "lesson"}.` : "Could not replay lesson audio.";
      },
      "audio.seek_relative": ({ seconds = 15 } = {}) => {
        const delta = Number(seconds) || 15;
        lessonAudioRef.current?.seekRelative(delta);
        return delta < 0
          ? `Rewound ${Math.abs(delta)} seconds.`
          : `Skipped forward ${delta} seconds.`;
      },
      "audio.set_speed": ({ rate = 1 } = {}) => {
        const chosen = lessonAudioRef.current?.setSpeed(rate);
        return `Lesson audio speed set to ${chosen || rate}x.`;
      },
      "audio.mute": () => {
        lessonAudioRef.current?.setMuted(true);
        return "Lesson audio muted.";
      },
      "audio.unmute": () => {
        lessonAudioRef.current?.setMuted(false);
        return "Lesson audio unmuted.";
      },
      "lesson.next": () => {
        if (!nextLesson) {
          return "You are already on the last lesson.";
        }
        selectLesson(nextLesson);
        return `Moved to ${nextLesson.title}.`;
      },
      "lesson.previous": () => {
        if (currentLessonIndex <= 0) {
          return "You are already on the first lesson.";
        }
        const prevLesson = lessons[currentLessonIndex - 1];
        selectLesson(prevLesson);
        return `Moved back to ${prevLesson.title}.`;
      },
      "lesson.open": ({ lesson_id } = {}) => {
        const found = lessons.find((l) => l.id === lesson_id);
        if (!found) {
          return "I could not find that lesson.";
        }
        selectLesson(found);
        return `Opened ${found.title}.`;
      },
      "lesson.list": () => {
        const titles = lessons.map((l) => l.title).join(", ");
        return `Available lessons are: ${titles}.`;
      },
      "lesson.where_am_i": () => {
        const tabLabel = lessonTab === "practice" ? "Practice Task and Code Editor" : "Lesson Script";
        return `You are on ${currentLesson?.title || "a lesson"}, viewing the ${tabLabel}, in file ${activeFile}, cursor on line ${cursorLine}.`;
      },
      "tab.practice": () => {
        if (isGettingStartedLesson) {
          const firstCoding = lessons.find((l) => l.id !== "getting-started");
          if (firstCoding) {
            selectLesson(firstCoding);
            setLessonTab("practice");
            return `Opened ${firstCoding.title} practice task and code editor.`;
          }
          return "The Getting Started tutorial does not have a practice editor.";
        }
        setLessonTab("practice");
        return `Switched to practice task for ${currentLesson?.title || "this lesson"}.`;
      },
      "tab.script": () => {
        setLessonTab("script");
        return `Switched to the lesson script for ${currentLesson?.title || "this lesson"}.`;
      },
      "file.open": ({ file_name } = {}) => {
        if (!file_name || !(file_name in files)) {
          return `File ${file_name || ""} was not found.`;
        }
        openFile(file_name);
        if (!isGettingStartedLesson) {
          setLessonTab("practice");
        }
        return `Opened ${file_name}.`;
      },
      "editor.focus": () => {
        if (!isGettingStartedLesson) {
          setLessonTab("practice");
        }
        setTimeout(() => editorRef.current?.focus(), 60);
        return `Focused the code editor for ${activeFile} on line ${cursorLine}.`;
      },
      "code.run": () => {
        const linesOut = runCode();
        if (linesOut.length === 1 && linesOut[0] === "(no output)") {
          return `Ran ${activeFile}. There was no output.`;
        }
        return `Ran ${activeFile}. Output is: ${linesOut.join(", ")}.`;
      },
      "code.read_output": () => {
        if (!output || output.length === 0 || (output.length === 1 && output[0] === "(no output)")) {
          return "There is no output yet.";
        }
        return `The output is: ${output.join(", ")}.`;
      },
      "code.read_line": ({ line = cursorLine } = {}) => {
        const codeLines = (code || "").split("\n");
        const idx = Math.max(1, Number(line) || cursorLine);
        if (idx > codeLines.length) {
          return `Line ${idx} does not exist. ${activeFile} has ${codeLines.length} lines.`;
        }
        return `Line ${idx} is ${describeIndentForSpeech(codeLines[idx - 1])}.`;
      },
      "code.read_all": () => {
        const codeLines = (code || "").trimEnd().split("\n");
        if (!codeLines.length || (codeLines.length === 1 && !codeLines[0])) {
          return `${activeFile} is empty.`;
        }
        return codeLines
          .map((text, idx) => `Line ${idx + 1}: ${describeIndentForSpeech(text)}`)
          .join(". ");
      },
      "code.save": async () => {
        try {
          await saveDraft(draftFileId, code);
          return `Saved your code in ${activeFile}.`;
        } catch {
          return "Could not save your draft right now.";
        }
      },
      "code.reset": () => {
        const starter = currentLesson?.starter_code ?? INITIAL_FILES[activeFile] ?? "";
        updateCode(starter);
        return `Reset ${activeFile} back to starter code.`;
      },
      "tutor.stop": () => {
        interruptAll();
      },
      "tutor.repeat": () => {
        repeatLastSpoken();
      },
      "tutor.set_speed": ({ rate } = {}) => {
        const resolved = setSpeechRate(rate);
        return `Tutor voice speed set to ${resolved}.`;
      },
      "tutor.teach": () => {
        askTutor(
          `Walk me through ${currentLesson?.title || "this lesson"} step by step and give me a small challenge.`
        );
      },
      "tutor.ask": ({ question } = {}) => {
        if (question) {
          askTutor(question);
        }
      },

      "tutor.new_example": async ({ question } = {}) => {
        if (question) {
          await generateNewExample(question);
        }
      },
      "app.help": () =>
        "You can say Hey Vision anytime, then say stop or replay the recording, move to the next lesson, go to practice, run my code, read line 2, or ask any Python question. You can also press Alt+V to talk or Escape to stop.",
      "auth.signout": () => {
        interruptAll();
        onSignOut();
      },
    },
    {
      view: "workspace",
      active_lesson_id: currentLesson?.id || activeLesson,
      active_lesson_title: currentLesson?.title || "",
      lesson_tab: lessonTab,
      active_file: activeFile,
      cursor_line: cursorLine,
      audio_playing: lessonAudioPlaying,
      available_lessons: lessons.map((l) => ({
        id: l.id,
        title: l.title,
        module_title: l.module_title || "",
        file: l.file || "",
      })),
    }
  );

  return (
    <div className="workspace">
      <header className="app-bar">
        <div className="app-brand">
          <span className="app-mic" aria-hidden="true">
            <MicIcon />
          </span>

          <span className="app-name">BlindCode</span>

          <VisionBar />
        </div>

        <div className="app-actions">
          <button
            type="button"
            className="icon-btn"
            aria-label="Help"
            title="Help"
            onClick={() =>
              setAnnounce(
                "Click any lesson on the left to open its lesson guide and starter code, edit code in the center, and ask the AI tutor on the right."
              )
            }
          >
            ?
          </button>

          <button
            type="button"
            className="avatar"
            onClick={onSignOut}
            aria-label={`Signed in as ${user.email}. Sign out.`}
            title="Sign out"
          >
            {user.initials || "FA"}
          </button>
        </div>
      </header>

      <div className="workspace-body">
        <nav className="sidebar" aria-label="Course">
          <p className="nav-label">Course</p>
          <p className="nav-course">Python Programming</p>

          <div className="module-list">
            {modules.map((mod) => {
              const isExpanded = Boolean(expandedModules[mod.id]);

              return (
                <section key={mod.id} className="module-group">
                  <button
                    type="button"
                    className={`module-toggle${isExpanded ? " is-open" : ""}`}
                    aria-expanded={isExpanded}
                    onClick={() => toggleModuleDropdown(mod.id)}
                  >
                    <span className="module-toggle-text">
                      <span className="module-toggle-title">
                        {mod.title}
                      </span>

                      <span className="module-toggle-count">
                        {mod.items.length}{" "}
                        {mod.items.length === 1 ? "item" : "items"}
                      </span>
                    </span>

                    <svg
                      className={`module-chevron${isExpanded ? " is-open" : ""}`}
                      width="16"
                      height="16"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2.2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      aria-hidden="true"
                    >
                      <polyline points="6 9 12 15 18 9" />
                    </svg>
                  </button>

                  {isExpanded ? (
                    <ul className="module-lesson-list">
                      {mod.items.map((lesson) => {
                        const isSelected = activeLesson === lesson.id;

                        return (
                          <li key={lesson.id}>
                            <button
                              type="button"
                              aria-current={isSelected ? "page" : undefined}
                              className={`module-lesson-btn${
                                isSelected ? " is-active" : ""
                              }`}
                              onClick={() => selectLesson(lesson)}
                            >
                              <span
                                className="module-lesson-dot"
                                aria-hidden="true"
                              />

                              <span className="module-lesson-info">
                                <span className="module-lesson-title">
                                  {lesson.title}
                                </span>

                                <span className="module-lesson-meta">
                                  {lesson.subtitle ||
                                    `Audio & Script · ${
                                      lesson.duration_label || "1:00"
                                    }`}
                                </span>
                              </span>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  ) : null}
                </section>
              );
            })}
          </div>

        </nav>

        <section
          className="editor-pane"
          aria-label="Lesson and code workspace"
        >
          <div className="tabs" role="tablist">
            {openFiles.map((name) => (
              <button
                key={name}
                type="button"
                role="tab"
                aria-selected={activeFile === name}
                className={`tab${
                  activeFile === name ? " is-active" : ""
                }`}
                onClick={() => openFile(name)}
              >
                {name}
              </button>
            ))}

            <div className="tab-actions">
              <button type="button" className="run-btn" onClick={runCode}>
                Run
              </button>
            </div>
          </div>

          {currentLesson ? (
            <section
              className={`lesson-viewer${lessonTab === "script" ? " is-script-only" : ""}`}
              aria-label={`${currentLesson.title} guide`}
            >
              <div className="lesson-viewer-header">
                <div className="lesson-viewer-titles">
                  <div className="lesson-title-row">
                    <h2>{currentLesson.title}</h2>
                    <span className="lesson-file-badge">
                      {currentLesson.file}
                    </span>
                  </div>
                </div>

                <div className="lesson-viewer-actions">
                  <button
                    type="button"
                    className="lesson-action-btn secondary"
                    disabled={isThinking}
                    onClick={() =>
                      askTutor(
                        `Walk me through ${currentLesson.title} step by step and give me a small challenge.`
                      )
                    }
                  >
                    Ask Vision to Teach Me
                  </button>
                </div>
              </div>

              <LessonAudioPlayer
                ref={lessonAudioRef}
                lesson={currentLesson}
                apiBase={API_BASE}
                onBeforePlay={cancelSpeech}
                onAnnounce={setAnnounce}
                onPlayingChange={setLessonAudioPlaying}
                onAudioReady={() => setWelcomeAudioReady(true)}
              />

              <div
                className="lesson-subtabs"
                role="tablist"
                aria-label="Lesson sections"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={lessonTab === "script"}
                  aria-controls="lesson-tabpanel"
                  className={`lesson-subtab${
                    lessonTab === "script" ? " is-active" : ""
                  }`}
                  onClick={() => setLessonTab("script")}
                >
                  Lesson Script
                </button>
                {!isGettingStartedLesson ? (
                  <button
                    type="button"
                    role="tab"
                    aria-selected={lessonTab === "practice"}
                    aria-controls="lesson-tabpanel"
                    className={`lesson-subtab${lessonTab === "practice" ? " is-active" : ""}`}
                    onClick={() => setLessonTab("practice")}
                  >
                    Practice Task
                  </button>
                ) : null}
              </div>

              <div
                id="lesson-tabpanel"
                role="tabpanel"
                className="lesson-tabpanel"
              >
                {lessonTab === "script" && (
                  <div className="lesson-script-view">
                    {(
                      Array.isArray(currentLesson.script) &&
                      currentLesson.script.length > 0
                        ? currentLesson.script
                        : [currentLesson.concept_explanation]
                    )
                      .filter(Boolean)
                      .map((paragraph, idx) => (
                        <p
                          key={idx}
                          className="lesson-script-paragraph"
                        >
                          {paragraph}
                        </p>
                      ))}
                  </div>
                )}

                {!isGettingStartedLesson && lessonTab === "practice" && (
                  <div className="lesson-practice-view">
                    <p className="practice-prompt-text">
                      <strong>Try this:</strong>{" "}
                      {currentLesson.practice_prompt}
                    </p>

                    {currentLesson.objectives?.length ? (
                      <ul className="lesson-objectives">
                        {currentLesson.objectives.map((goal) => (
                          <li key={goal}>{goal}</li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                )}
              </div>

              <div className="lesson-viewer-footer">
                <span className="lesson-constant-note">
                  {currentLesson.module_title}
                </span>

                {nextLesson ? (
                  <button
                    type="button"
                    className="next-item-btn"
                    onClick={() => selectLesson(nextLesson)}
                  >
                    Go to next item →
                  </button>
                ) : null}
              </div>
            </section>
          ) : null}

          {!isGettingStartedLesson && lessonTab === "practice" ? (
            <>
              <div className="editor">
                <div className="gutter" aria-hidden="true">
                  {lines.map((_, index) => (
                    <div
                      key={index}
                      className={index + 1 === cursorLine ? "is-current" : undefined}
                    >
                      {index + 1}
                    </div>
                  ))}
                </div>
                <div className="code-wrap">
                  <pre className="code-highlight" aria-hidden="true">
                    {lines.map((tokens, index) => (
                      <div
                        key={index}
                        className={`code-line${index + 1 === cursorLine ? " is-current" : ""}`}
                      >
                        {tokens.map((token, tokenIndex) => (
                          <span key={tokenIndex} className={`tok-${token.type}`}>
                            {token.value}
                          </span>
                        ))}
                      </div>
                    ))}
                  </pre>
                  <textarea
                    ref={editorRef}
                    className="code-input"
                    spellCheck="false"
                    value={code}
                    aria-label={`${activeFile} code editor`}
                    onChange={(event) => updateCode(event.target.value)}
                    onClick={(event) => {
                      const line = event.target.value
                        .slice(0, event.target.selectionStart)
                        .split("\n").length;
                      setCursorLine(line);
                    }}
                    onKeyUp={(event) => {
                      const line = event.target.value
                        .slice(0, event.target.selectionStart)
                        .split("\n").length;
                      setCursorLine(line);
                    }}
                  />
                </div>
              </div>

              <div className="output-panel">
                <p className="output-label">
                  <span className="output-dot" aria-hidden="true" />
                  Output
                </p>
                <pre className="output-body">{output.join("\n")}</pre>
              </div>
            </>
          ) : null}
        </section>

        <aside className="tutor" aria-label="AI Tutor">
          <header className="tutor-head">
            <h1>AI Tutor</h1>

            <select
              className="voice-speed-select"
              aria-label="Tutor voice speed"
              value={speechRate}
              onChange={(e) => {
                const nextRate = e.target.value;
                setSpeechRate(nextRate);

                const label =
                  SPEECH_RATE_PRESETS[nextRate]?.label || nextRate;

                setAnnounce(`Tutor voice speed set to ${label}`);
              }}
            >
              {Object.entries(SPEECH_RATE_PRESETS).map(
                ([key, preset]) => (
                  <option key={key} value={key}>
                    {preset.label}
                  </option>
                )
              )}
            </select>
          </header>

          <div className="chat">
            {chat.map((message, index) => (
              <div
                key={index}
                className={`bubble-row ${message.from}`}
              >
                <span
                  className={`who ${message.from}`}
                  aria-hidden="true"
                >
                  {message.from === "ai"
                    ? "AI"
                    : user.initials || "FA"}
                </span>

                <div className="bubble">
                  <p>{message.text}</p>

                  {message.audio && !message.streaming ? (
                    <button
                      type="button"
                      className="audio-bars"
                      aria-label="Play tutor audio"
                      onClick={() => speakText(message.text)}
                    >
                      <span />
                      <span />
                      <span />
                    </button>
                  ) : null}
                </div>
              </div>
            ))}

            <div ref={chatEndRef} />
          </div>

          <button
            type="button"
            className={`speak-tutor${
              listening ? " is-listening" : ""
            }`}
            onClick={startCommandCapture}
            disabled={isThinking}
            aria-label={
              isThinking
                ? "Tutor is thinking"
                : listening
                ? "Stop listening"
                : "Speak to Vision (Alt+V)"
            }
          >
            <span className="listen-dot" aria-hidden="true" />

            {isThinking
              ? "Tutor is thinking..."
              : listening
              ? "Listening... (click or pause when done)"
              : "Speak to Vision (Alt+V)"}
          </button>

          <form
            className="tutor-text-form"
            onSubmit={handleTutorSubmit}
          >
            <input
              type="text"
              className="tutor-input-field"
              placeholder="Or type a question..."
              value={tutorInput}
              disabled={isThinking}
              onChange={(e) => setTutorInput(e.target.value)}
              aria-label="Type a question for the AI tutor"
            />

            <button
              type="submit"
              className="tutor-send-btn"
              disabled={isThinking || !tutorInput.trim()}
              aria-label="Send question"
            >
              Ask
            </button>
          </form>
        </aside>
      </div>
    </div>
  );
}
