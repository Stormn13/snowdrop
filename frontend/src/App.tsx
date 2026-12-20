import { useEffect, useState, type ReactNode } from "react";
import { Link, Navigate, Route, Routes, useLocation, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "./context/AuthContext";
import { apiFetch, friendlyError } from "./lib/api";
import type { DemoSessionResponse } from "./lib/types";
import { ErrorBanner, LoadingBlock } from "./components/ui";
import LandingPage from "./pages/LandingPage";
import AuthPage from "./pages/AuthPage";
import MyRoomsPage from "./pages/MyRoomsPage";
import WorkspacePage from "./pages/WorkspacePage";

function Topbar() {
  const { session, signOut } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const inDemo = location.pathname.startsWith("/demo");
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    try {
      return localStorage.getItem("ss_theme") === "light" ? "light" : "dark";
    } catch {
      return "dark";
    }
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("ss_theme", theme);
    } catch {
      /* ignore */
    }
  }, [theme]);

  return (
    <header className="topbar">
      <div className="shell topbar-inner">
        <Link to="/" className="brand" aria-label="Secret Santa, Sorted home">
          <span className="brand-mark" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 20 20" fill="none">
              <path d="M2.5 6h11" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              <path
                d="M10.5 3l3 3-3 3"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <path d="M17.5 14h-11" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              <path
                d="M9.5 11l-3 3 3 3"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </span>
          <span>Secret Santa, Sorted</span>
        </Link>
        <div className="topbar-actions">
          {inDemo ? <span className="badge status-dot">Sandbox</span> : null}
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
            aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
          >
            {theme === "light" ? "Dark" : "Light"}
          </button>
          {session ? (
            <>
              <Link to="/app" className="btn btn-ghost btn-sm">
                My rooms
              </Link>
              <span className="topbar-user">{session.email}</span>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  signOut();
                  navigate("/");
                }}
              >
                Sign out
              </button>
            </>
          ) : (
            <Link to="/auth" className="btn btn-sm">
              Sign in
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}

function Protected({ children }: { children: ReactNode }) {
  const { session } = useAuth();
  if (!session) return <Navigate to="/auth" replace />;
  return <>{children}</>;
}

function JoinPage() {
  const { exchangeId } = useParams();
  // Reuse the room join flow; show a focused join prompt via MyRooms-style page.
  return <MyRoomsPage initialJoinId={exchangeId || ""} />;
}

function DemoEntry() {
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    apiFetch<DemoSessionResponse>("/demo/sessions", { method: "POST", body: {} })
      .then((data) => {
        if (!cancelled) navigate(`/demo/${data.sessionId}/setup`, { replace: true });
      })
      .catch((err) => {
        if (!cancelled) setError(friendlyError(err));
      });
    return () => {
      cancelled = true;
    };
  }, [navigate, attempt]);

  return (
    <div className="page" style={{ maxWidth: 480, margin: "0 auto" }}>
      {error ? (
        <div className="stack">
          <ErrorBanner message={`Could not start a sandbox session. ${error}`} />
          <div className="row-wrap">
            <button className="btn btn-primary" onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </button>
            <Link to="/" className="btn">
              ← Home
            </Link>
          </div>
        </div>
      ) : (
        <LoadingBlock label="Starting a fresh sandbox…" />
      )}
    </div>
  );
}

export default function App() {
  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      <Topbar />
      <main style={{ flex: 1 }}>
        <div className="shell">
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/auth" element={<AuthPage />} />
            <Route
              path="/app"
              element={
                <Protected>
                  <MyRoomsPage />
                </Protected>
              }
            />
            <Route
              path="/app/join/:exchangeId"
              element={
                <Protected>
                  <JoinPage />
                </Protected>
              }
            />
            <Route
              path="/app/ex/:exchangeId/:view?"
              element={
                <Protected>
                  <WorkspacePage mode="real" />
                </Protected>
              }
            />
            <Route path="/demo" element={<DemoEntry />} />
            <Route path="/demo/:sessionId/:view?" element={<WorkspacePage mode="demo" />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </div>
      </main>
      <div className="shell">
        <footer className="footer-note">
          <span>Secret Santa, Sorted · zero-leak matching engine · AWS ap-south-1</span>
          <span>Minimal disruption, not zero inference · hosts stay blind</span>
        </footer>
      </div>
    </div>
  );
}
