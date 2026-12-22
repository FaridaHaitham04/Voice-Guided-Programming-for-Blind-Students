import MicIcon from "./MicIcon.jsx";
import VisionBar from "./VisionBar.jsx";
import "../pages/auth.css";

export default function AuthShell({ children }) {
  return (
    <main className="auth-page">
      <header className="brand">
        <span className="brand-mark" aria-hidden="true">
          <MicIcon />
        </span>
        <span className="brand-name">BlindCode</span>
      </header>
      <div className="auth-vision-wrap">
        <VisionBar compact />
      </div>
      <section className="auth-card" aria-labelledby="page-heading">
        {children}
      </section>
    </main>
  );
}
