
import { useState } from "react";
import SignInPage from "./pages/SignInPage.jsx";
import SignUpPage from "./pages/SignUpPage.jsx";
import WorkspacePage from "./pages/WorkspacePage.jsx";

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

  // Show the student workspace.
  if (view === "workspace" && user) {
    return (
      <WorkspacePage
        user={user}
        onSignOut={signOut}
      />
    );
  }

  // Show the registration page.
  if (view === "signup") {
    return (
      <SignUpPage
        onBackToSignIn={() => setView("signin")}
        onSignedIn={signIn}
      />
    );
  }

  // Show the sign-in page by default.
  return (
    <SignInPage
      onCreateAccount={() => setView("signup")}
      onSignedIn={signIn}
    />
  );
}
