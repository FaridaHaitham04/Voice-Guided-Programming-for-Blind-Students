
import { useState } from "react";
import AuthShell from "../components/AuthShell.jsx";
import { useVoiceActions, useVoiceAssistant } from "../voice/VoiceAssistantContext.jsx";
import "./auth.css";

const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export default function SignUpPage({ onBackToSignIn, onSignedIn }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [messageType, setMessageType] = useState("error");
  const [isLoading, setIsLoading] = useState(false);

  const { speakText, repeatLastSpoken, interruptAll, setSpeechRate } =
    useVoiceAssistant();

  useVoiceActions(
    {
      "auth.go_signin": () => {
        onBackToSignIn();
        return "Returning to the sign in page.";
      },
      "auth.go_signup": () => "You are already on the create account page.",
      "app.help": () =>
        "You are on the create account page. Fill in your full name, email address, and an eight character password, or say sign in to go back.",
      "tutor.ask": () => {
        speakText(
          "You are on the create account page. Enter your full name, email address, and a password with at least eight characters, then submit to open BlindCode."
        );
      },
      "tutor.stop": () => interruptAll(),
      "tutor.repeat": () => repeatLastSpoken(),
      "tutor.set_speed": ({ rate } = {}) => {
        if (rate) setSpeechRate(rate);
      },
    },
    { view: "signup" }
  );

  function showMessage(text, type = "error") {
    setMessage(text);
    setMessageType(type);
  }

  async function handleSubmit(event) {
    event.preventDefault();

    if (!name.trim() || !email.trim() || !password) {
      showMessage("Please fill in your name, email address, and password.");
      return;
    }

    if (password.length < 8) {
      showMessage(
        "Your password is too short. Please enter a password with at least 8 characters."
      );
      return;
    }

    setIsLoading(true);
    showMessage("Creating your account. Please wait.", "info");

    try {
      const response = await fetch(`${API_BASE_URL}/api/auth/register`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          name: name.trim(),
          email: email.trim(),
          password,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : "Account creation failed. Please check your information and try again."
        );
      }

      showMessage("Account created successfully. Opening BlindCode.", "success");

      onSignedIn({
        ...data.student,
        token: data.access_token,
        email: data.student.email,
        name: data.student.name,
        initials: data.student.name
          .trim()
          .split(/\s+/)
          .map((part) => part[0])
          .join("")
          .slice(0, 2)
          .toUpperCase(),
      });
    } catch (error) {
      if (error instanceof TypeError) {
        showMessage(
          "Cannot connect to the server. Please make sure the BlindCode server is running and try again."
        );
      } else {
        showMessage(
          error.message ||
          "Something went wrong. Please check your information and try again."
        );
      }
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <AuthShell>
      <h1 id="page-heading" className="auth-title">
        Create an account
      </h1>

      <p className="auth-subtitle">
        Set up BlindCode with your name, email, and a passphrase.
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

      <form className="auth-form" onSubmit={handleSubmit}>
        <label htmlFor="full-name">Full name</label>

        <input
          id="full-name"
          name="name"
          type="text"
          autoComplete="name"
          placeholder="Your name"
          value={name}
          onChange={(event) => setName(event.target.value)}
        />

        <label htmlFor="signup-email">Email address</label>

        <input
          id="signup-email"
          name="email"
          type="email"
          autoComplete="email"
          placeholder="you@university.edu"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />

        <label htmlFor="signup-password">Password</label>

        <input
          id="signup-password"
          name="password"
          type="password"
          autoComplete="new-password"
          placeholder="Create a password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          aria-describedby="password-help"
        />

        <p id="password-help" className="field-help">
          Your password must contain at least 8 characters.
        </p>

        <button
          type="submit"
          className="submit-btn"
          disabled={isLoading}
        >
          {isLoading ? "Creating account..." : "Create account"}
        </button>
      </form>

      <p className="auth-footer">
        Already have an account?{" "}
        <button
          type="button"
          className="text-link"
          onClick={onBackToSignIn}
        >
          Sign in
        </button>
      </p>
    </AuthShell>
  );
}
