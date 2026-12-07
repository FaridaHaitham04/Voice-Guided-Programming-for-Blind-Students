
import { useState } from "react";
import AuthShell from "../components/AuthShell.jsx";
import MicIcon from "../components/MicIcon.jsx";
import { useVoiceActions, useVoiceAssistant } from "../voice/VoiceAssistantContext.jsx";
import "./auth.css";

const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export default function SignInPage({ onCreateAccount, onSignedIn }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [voiceStatus, setVoiceStatus] = useState("idle");
  const [message, setMessage] = useState("");
  const [messageType, setMessageType] = useState("error");
  const [isLoading, setIsLoading] = useState(false);

  const { speakText, repeatLastSpoken, interruptAll, setSpeechRate } =
    useVoiceAssistant();

  useVoiceActions(
    {
      "auth.go_signup": () => {
        onCreateAccount();
        return "Opening the create account page.";
      },
      "auth.go_signin": () => "You are already on the sign in page.",
      "app.help": () =>
        "You are on the BlindCode sign in page. Enter your email and password, or say create an account to register.",
      "tutor.ask": ({ question } = {}) => {
        const msg = question
          ? `You are on the sign in page. Sign in with your email and password, or say create an account to open registration and start learning Python.`
          : "You are on the sign in page.";
        speakText(msg);
      },
      "tutor.stop": () => interruptAll(),
      "tutor.repeat": () => repeatLastSpoken(),
      "tutor.set_speed": ({ rate } = {}) => {
        if (rate) setSpeechRate(rate);
      },
    },
    { view: "signin" }
  );

  function announce(text, type = "error") {
    setMessage(text);
    setMessageType(type);
  }

  function handlePasswordChange(event) {
    const next = event.target.value;
    setPassword(next);

    if (next.length === 0) {
      announce("Password cleared.");
      return;
    }

    const lastChar = next[next.length - 1];
    announce(`Character ${next.length}: ${describeChar(lastChar)}.`);
  }

  async function handleEmailSubmit(event) {
    event.preventDefault();

    if (!email.trim() || !password) {
      announce("Please enter both your email address and password.");
      return;
    }

    setIsLoading(true);
    announce("Signing in. Please wait.", "info");

    try {
      const response = await fetch(`${API_BASE_URL}/api/auth/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          email: email.trim(),
          password,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : "Sign-in failed. Please check your email and password, or create an account."
        );
      }

      announce("Sign-in successful. Opening BlindCode.", "success");

      onSignedIn({
        ...data.student,
        token: data.access_token,
        email: data.student.email,
        initials: initialsFromEmail(data.student.email),
      });
    } catch (error) {
      if (error instanceof TypeError) {
        announce(
          "Cannot connect to the server. Please make sure the BlindCode server is running and try again."
        );
      } else {
        announce(
          error.message ||
          "Something went wrong. Please check your details and try again."
        );
      }
    } finally {
      setIsLoading(false);
    }
  }

  function handleVoiceSignIn() {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
      setVoiceStatus("unsupported");
      announce(
        "Voice sign-in is not supported in this browser. Use email and password instead."
      );
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = "en-US";
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    setVoiceStatus("listening");
    announce("Listening. Say your name and passphrase when ready.", "info");

    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      setVoiceStatus("heard");
      announce(
        `Heard: ${transcript}. Please use email and password to authenticate for now.`,
        "info"
      );
    };

    recognition.onerror = () => {
      setVoiceStatus("error");
      announce("Voice sign-in did not complete. You can try again or use email.");
    };

    recognition.onend = () => {
      setVoiceStatus((current) =>
        current === "listening" ? "idle" : current
      );
    };

    recognition.start();
  }

  const voiceLabel =
    voiceStatus === "listening"
      ? "Listening for your name and passphrase"
      : "Say your name and passphrase when ready";

  return (
    <AuthShell>
      <h1 id="page-heading" className="auth-title">
        Welcome back
      </h1>

      <p className="auth-subtitle">
        Sign in by voice, or use your email if you&apos;d rather type.
      </p>

      {message && (
        <div
          role="status"
          aria-live="polite"
          aria-atomic="true"
          style={{
            padding: "12px",
            marginBottom: "16px",
            borderRadius: "8px",
            backgroundColor:
              messageType === "success"
                ? "#eaf7ee"
                : messageType === "info"
                ? "#eef4ff"
                : "#fff0f0",
            color:
              messageType === "success"
                ? "#18733b"
                : messageType === "info"
                ? "#174ea6"
                : "#b42318",
            border:
              messageType === "success"
                ? "1px solid #b7e1c1"
                : messageType === "info"
                ? "1px solid #c5d7f5"
                : "1px solid #f5c2c0",
            fontSize: "14px",
            lineHeight: "1.5",
          }}
        >
          {message}
        </div>
      )}

      <button
        type="button"
        className={`voice-btn${voiceStatus === "listening" ? " is-listening" : ""}`}
        onClick={handleVoiceSignIn}
        aria-describedby="voice-help"
      >
        <span className="voice-icon" aria-hidden="true">
          <MicIcon />
        </span>

        <span className="voice-copy">
          <strong>Sign in with your voice</strong>
          <span id="voice-help">{voiceLabel}</span>
        </span>
      </button>

      <div
        className="divider"
        role="separator"
        aria-label="or sign in with email"
      >
        <span>or sign in with email</span>
      </div>

      <form className="auth-form" onSubmit={handleEmailSubmit}>
        <label htmlFor="email">Email address</label>

        <input
          id="email"
          name="email"
          type="email"
          autoComplete="username"
          placeholder="you@university.edu"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />

        <label htmlFor="password">Password</label>

        <input
          id="password"
          name="password"
          type="password"
          autoComplete="current-password"
          placeholder="Enter your password"
          value={password}
          onChange={handlePasswordChange}
          aria-describedby="password-help"
        />

        <p id="password-help" className="field-help">
          Your screen reader will announce each character as you type.
        </p>

        <button
          type="submit"
          className="submit-btn"
          disabled={isLoading}
        >
          {isLoading ? "Signing in..." : "Sign in"}
        </button>
      </form>

      <p className="auth-footer">
        New to BlindCode?{" "}
        <button
          type="button"
          className="text-link"
          onClick={onCreateAccount}
        >
          Create an account
        </button>
      </p>
    </AuthShell>
  );
}

function initialsFromEmail(email) {
  const local = email.split("@")[0] || "fa";
  const parts = local.split(/[._-]+/).filter(Boolean);

  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }

  return local.slice(0, 2).toUpperCase();
}

function describeChar(char) {
  if (char === " ") return "space";
  if (/[A-Z]/.test(char)) return `capital ${char}`;
  if (/[a-z]/.test(char)) return char;
  if (/[0-9]/.test(char)) return char;
  return char;
}
