import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiFetch, friendlyError } from "../lib/api";
import type { DemoSessionResponse } from "../lib/types";
import { ErrorBanner, Spinner } from "../components/ui";

const PROMISES = [
  {
    title: "Zero organizer god-mode",
    body: "The host sets rules, triggers the draw and repairs dropouts — then participates blindly like everyone else. No admin screen, API route or log ever exposes a giver→receiver pair.",
  },
  {
    title: "Pre-draw math you can trust",
    body: "It counts valid draws, warns about impossible rules with a blind Hall bottleneck, and ranks which rule removes the most pairings — without ever naming a forced pair.",
  },
  {
    title: "Private match-only wishlists",
    body: "Wishlists, city and delivery notes stay invisible to the group. Only the one friend who drew that person can open them.",
  },
  {
    title: "Multi-year blind history",
    body: "Archive past runs to a series and toggle year exclusions before the next draw. Past pairings are stored server-side and never returned — only year + pair counts.",
  },
  {
    title: "Minimal-disruption dropout repair",
    body: "If someone drops out late, the engine changes the fewest assignments and never touches anyone who already marked “I bought my gift”.",
  },
];

const STEPS = [
  {
    n: "01",
    title: "Build the room",
    body: "Pick a budget cap, ship-by date and a roster of friends across cities. Add exclusions and watch the feasibility badge and math panel update live.",
  },
  {
    n: "02",
    title: "Lock & draw",
    body: "One atomic DynamoDB transaction writes a valid draw that respects every rule and past-year exclusion — even the host never sees the pairing table.",
  },
  {
    n: "03",
    title: "Reveal privately",
    body: "Each person opens their own match card with their receiver’s wishlist and shipping note, toggles “I bought my gift”, and the blind audit feed logs counts only.",
  },
];

const AWS_STACK = [
  "Amplify Hosting SPA",
  "Cognito JWT",
  "API Gateway HTTP API",
  "Lambda arm64",
  "DynamoDB single table + TTL",
  "CloudWatch structured logs",
];

export default function LandingPage() {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const startDemo = async () => {
    setBusy(true);
    setError(null);
    try {
      const data = await apiFetch<DemoSessionResponse>("/demo/sessions", {
        method: "POST",
        body: {},
      });
      navigate(`/demo/${data.sessionId}/setup`);
    } catch (err) {
      setError(friendlyError(err));
      setBusy(false);
    }
  };

  return (
    <div>
      <section className="hero">
        <div className="eyebrow">WeMakeDevs × AWS Winter Hacks · Bharat Builds Tour</div>
        <h1>
          Secret Santa, <span style={{ color: "var(--pine-bright)" }}>Sorted.</span>
          <br />
          Zero leaks. Even from the host.
        </h1>
        <p className="lede">
          A multi-city, zero-leak Christmas gift exchange. Configure exclusions, see the exact
          math before you draw, and trust the engine — nobody, not even the organizer, can see
          who drew whom.
        </p>
        <div className="row-wrap">
          <button className="btn btn-amber" onClick={startDemo} disabled={busy}>
            {busy ? <Spinner /> : null}
            {busy ? "Seeding a sandbox…" : "Try Demo Sandbox"}
          </button>
          <Link className="btn btn-primary" to="/auth">
            Sign In / Create Account
          </Link>
          <span className="tiny">
            Demo needs no sign-up · 6 friends · live DynamoDB TTL sandbox
          </span>
        </div>
        <div style={{ marginTop: 16, maxWidth: 620 }}>
          <ErrorBanner message={error} />
        </div>
      </section>

      <section className="card" style={{ marginBottom: 22 }}>
        <div className="spread">
          <div>
            <div className="card-label">Live on AWS · ap-south-1 (Mumbai)</div>
            <div className="row-wrap" style={{ marginTop: 10 }}>
              {AWS_STACK.map((item) => (
                <span className="chip" key={item}>
                  {item}
                </span>
              ))}
            </div>
          </div>
          <div className="tiny" style={{ maxWidth: 330 }}>
            The demo sandbox runs the exact same Lambda matching engine and DynamoDB table as
            real rooms, isolated strictly inside <span className="mono">DEMO#</span> keys with a
            2-hour TTL.
          </div>
        </div>
      </section>

      <section style={{ marginBottom: 28 }}>
        <div className="card-label" style={{ marginBottom: 12 }}>
          Five promises
        </div>
        <div className="grid-3">
          {PROMISES.map((p, i) => (
            <div className="promise-card" key={p.title}>
              <span className="promise-num">{i + 1}</span>
              <h3>{p.title}</h3>
              <p className="muted" style={{ margin: 0, fontSize: 14 }}>
                {p.body}
              </p>
            </div>
          ))}
        </div>
      </section>

      <section style={{ marginBottom: 22 }}>
        <div className="card-label" style={{ marginBottom: 12 }}>
          How it works
        </div>
        <div className="grid-3">
          {STEPS.map((s) => (
            <div className="card" key={s.n} style={{ boxShadow: "none" }}>
              <div className="row" style={{ gap: 10 }}>
                <span className="promise-num">{s.n}</span>
                <h3 className="font-display" style={{ fontSize: 16 }}>
                  {s.title}
                </h3>
              </div>
              <p className="muted" style={{ margin: "10px 0 0", fontSize: 14 }}>
                {s.body}
              </p>
            </div>
          ))}
        </div>
      </section>

      <section className="card" style={{ marginTop: 8 }}>
        <div className="spread">
          <div style={{ maxWidth: 640 }}>
            <h2 className="font-display" style={{ fontSize: 20 }}>
              Ready to see the sandbox?
            </h2>
            <p className="muted" style={{ margin: "8px 0 0" }}>
              Switch between personas in one browser tab: toggle 2024/2025 exclusions, watch the
              draw count change, lock the draw, open a match card, mark a gift bought, then
              trigger a late dropout and watch a minimal repair land in the blind audit feed.
            </p>
          </div>
          <button className="btn btn-amber" onClick={startDemo} disabled={busy}>
            {busy ? <Spinner /> : null}
            {busy ? "Seeding a sandbox…" : "Open Demo Sandbox"}
          </button>
        </div>
      </section>
    </div>
  );
}
