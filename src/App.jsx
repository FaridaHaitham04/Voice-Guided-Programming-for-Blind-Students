
import { useState } from "react";
import SignInPage from "./pages/SignInPage.jsx";
import SignUpPage from "./pages/SignUpPage.jsx";
import WorkspacePage from "./pages/WorkspacePage.jsx";
import { VoiceAssistantProvider } from "./voice/VoiceAssistantContext.jsx";

export default function App() {
  const [view, setView] = useState("signin");
  const [user, setUser] = useState(null);

  // Called after successful sign-in or registration.
  function signIn(nextUser) {
    if (!nextUser?.token) {
      console.error("Sign-in failed: authentication token is missing.");
      return;
    }

    setUser(nextUser);
    setView("workspace");
  }

  // Sign out and return to the sign-in page.
  function signOut() {
    setUser(null);
    setView("signin");
  }

  let screen;
  if (view === "workspace" && user) {
    screen = <WorkspacePage user={user} onSignOut={signOut} />;
  } else if (view === "signup") {
    screen = (
      <SignUpPage
        onBackToSignIn={() => setView("signin")}
        onSignedIn={signIn}
      />
    );
  } else {
    screen = (
      <SignInPage
        onCreateAccount={() => setView("signup")}
        onSignedIn={signIn}
      />
    );
  }

  return <VoiceAssistantProvider>{screen}</VoiceAssistantProvider>;
}
