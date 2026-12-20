import type { ReactNode } from "react";
import { Link, Navigate, Route, Routes, useLocation, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "./context/AuthContext";
import LandingPage from "./pages/LandingPage";
import AuthPage from "./pages/AuthPage";
import MyRoomsPage from "./pages/MyRoomsPage";
import WorkspacePage from "./pages/WorkspacePage";

function Topbar() {
  const { session, signOut } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const inDemo = location.pathname.startsWith("/demo");

  return (
    <header className="topbar">
      <div className="shell topbar-inner">
        <Link to="/" className="brand">
          <span className="brand-mark">✦</span>
          <span>
            Secret Santa, <span style={{ color: "var(--pine-bright)" }}>Sorted</span>
          </span>
        </Link>
        <div className="topbar-actions">
          {inDemo ? <span className="badge badge-amber">DEMO SANDBOX</span> : null}
          {session ? (
            <>
              <Link to="/app" className="btn btn-ghost btn-sm">
                My Rooms
              </Link>
              <span className="tiny" style={{ maxWidth: 190, overflow: "hidden", textOverflow: "ellipsis" }}>
                {session.email}
              </span>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  signOut();
                  navigate("/");
                }}
              >
                Sign Out
              </button>
            </>
          ) : (
            <Link to="/auth" className="btn btn-sm">
              Sign In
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
