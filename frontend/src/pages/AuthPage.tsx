import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { resendConfirmationCode } from "../lib/authClient";
import { ErrorBanner, SuccessBanner, Spinner } from "../components/ui";

type Mode = "signin" | "signup" | "confirm";

export default function AuthPage() {
  const navigate = useNavigate();
  const { session, signIn, signUp, confirm } = useAuth();
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (session) navigate("/app", { replace: true });
  }, [session, navigate]);

  const switchMode = (next: Mode) => {
    setMode(next);
    setError(null);
    setNotice(null);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "signin") {
        await signIn(email, password);
        navigate("/app");
      } else if (mode === "signup") {
        if (password.length < 8) {
          throw new Error("Password must be at least 8 characters with uppercase, lowercase, and a number.");
        }
        await signUp(email, password);
        setMode("confirm");
        setNotice("Account created. Enter the verification code we emailed you.");
      } else {
        await confirm(email, code);
        await signIn(email, password);
        navigate("/app");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  };

  const handleResend = async () => {
    setBusy(true);
    setError(null);
    try {
      await resendConfirmationCode(email);
      setNotice("A fresh verification code is on its way.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resend the code.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page" style={{ maxWidth: 440, margin: "0 auto" }}>
      <div className="card fade-in" style={{ padding: 28 }}>
        <div className="card-label">Real mode</div>
        <h1 style={{ fontSize: 30, margin: "6px 0 8px", letterSpacing: "-0.025em" }}>
          {mode === "signin" ? "Sign in" : mode === "signup" ? "Create account" : "Verify email"}
        </h1>
        <p className="muted" style={{ marginTop: 0, marginBottom: 20 }}>
          {mode === "confirm"
            ? "Enter the code from your inbox. We’ll confirm the account and sign you in."
            : mode === "signup"
              ? "Create an account with your email. We’ll send a verification code."
              : "Sign in to create or join real exchanges. Hosts stay blind too."}
        </p>

        <div className="tabs" style={{ marginBottom: 20 }}>
          <button
            type="button"
            className={`tab ${mode === "signin" ? "tab-active" : ""}`}
            onClick={() => switchMode("signin")}
          >
            Sign in
          </button>
          <button
            type="button"
            className={`tab ${mode === "signup" ? "tab-active" : ""}`}
            onClick={() => switchMode("signup")}
          >
            Create account
          </button>
        </div>

        <div className="stack" style={{ gap: 12 }}>
          <ErrorBanner message={error} />
          <SuccessBanner message={notice} />
          <form onSubmit={handleSubmit} className="stack" style={{ gap: 12 }}>
            <div className="field">
              <label className="label" htmlFor="auth-email">
                Email
              </label>
              <input
                id="auth-email"
                className="input"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
              />
            </div>
            <div className="field">
              <label className="label" htmlFor="auth-password">
                Password
              </label>
              <input
                id="auth-password"
                className="input"
                type="password"
                autoComplete={mode === "signup" ? "new-password" : "current-password"}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 8 characters"
              />
              {mode === "signup" ? (
                <span className="tiny">
                  At least 8 characters with uppercase, lowercase, and a number.
                </span>
              ) : null}
            </div>
            {mode === "confirm" ? (
              <div className="field">
                <label className="label" htmlFor="auth-code">
                  Verification code
                </label>
                <input
                  id="auth-code"
                  className="input mono"
                  inputMode="numeric"
                  required
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  placeholder="6-digit code"
                />
              </div>
            ) : null}
            <button className="btn btn-primary" type="submit" disabled={busy} style={{ width: "100%" }}>
              {busy ? <Spinner /> : null}
              {busy
                ? "Working…"
                : mode === "signin"
                  ? "Sign in"
                  : mode === "signup"
                    ? "Create account"
                    : "Verify and sign in"}
            </button>
          </form>
          {mode === "confirm" ? (
            <button type="button" className="btn btn-ghost btn-sm" onClick={handleResend} disabled={busy}>
              Resend verification code
            </button>
          ) : null}
        </div>
      </div>
      <p className="tiny" style={{ textAlign: "center", marginTop: 16 }}>
        Just exploring? The{" "}
        <Link to="/" style={{ color: "var(--accent)", fontWeight: 500 }}>
          demo sandbox
        </Link>{" "}
        needs no account.
      </p>
    </div>
  );
}
