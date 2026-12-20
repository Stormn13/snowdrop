import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiFetch, friendlyError } from "../lib/api";
import type { DemoSessionResponse } from "../lib/types";
import { ErrorBanner, Spinner } from "../components/ui";

const PROMISES = [
  {
    title: "Zero organizer god-mode",
    body: "The host sets rules, triggers the draw and repairs dropouts — then participates blindly like everyone else. No admin screen, route or log exposes a giver-to-receiver pair.",
  },
  {
    title: "Pre-draw math you can trust",
    body: "Counts valid draws, reports impossible rules with a blind Hall bottleneck, and ranks which rule removes the most pairings — without ever naming a forced pair.",
  },
  {
    title: "Private, match-only wishlists",
    body: "Wishlists, city and delivery notes stay hidden from the group. Only the one friend who drew that person can open them.",
  },
  {
    title: "Multi-year blind history",
    body: "Archive past runs to a series and exclude 2024 or 2025 pairs before the next draw. Pairings are stored server-side and never returned — only year and pair count.",
  },
  {
    title: "Minimal-disruption dropout repair",
    body: "If someone drops out late, the engine flips the fewest assignments and never touches anyone who already marked “I bought my gift”.",
  },
];

const SERVICES = [
  { name: "Amplify Hosting", role: "SPA hosting with deep-link routing" },
  { name: "Cognito", role: "Email sign-in and JWT authorizer" },
  { name: "API Gateway", role: "HTTP API, throttling and locked CORS" },
  { name: "AWS Lambda", role: "One arm64 Python 3.13 matching engine" },
  { name: "DynamoDB", role: "Single table, conditional transactions, TTL" },
  { name: "CloudWatch Logs", role: "Structured blind request logs" },
];

const STEPS = [
  {
    n: "01",
    title: "Build the room",
    body: "Set a budget cap, ship-by date and a roster across cities. Add exclusions and watch the valid-draw count update live.",
  },
  {
    n: "02",
    title: "Lock and draw",
    body: "One atomic DynamoDB transaction writes a valid draw that respects every rule and past-year exclusion. The host sees only their own card.",
  },
  {
    n: "03",
    title: "Reveal privately",
    body: "Each person opens their own match card, reads their receiver’s wishlist, and locks in “I bought my gift”. The audit feed logs counts only.",
  },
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
      <section className="landing-hero">
        <div className="hero-copy">
          <div className="hero-eyebrow">WeMakeDevs × AWS Winter Hacks · Bharat Builds Tour</div>
          <h1 className="hero-title">Zero leaks. Even from the host.</h1>
          <p className="hero-sub">
            Secret Santa, Sorted is a zero-leak gift exchange for friend groups. Set the rules, see
            the exact math before you draw, and trust the engine — nobody, not even the organizer,
            can see who drew whom.
          </p>
          <div className="hero-actions">
            <button className="btn btn-primary" onClick={startDemo} disabled={busy}>
              {busy ? <Spinner /> : null}
              {busy ? "Seeding a sandbox…" : "Try demo sandbox"}
            </button>
            <Link className="btn" to="/auth">
              Sign in
            </Link>
          </div>
          <div className="hero-caption">No account needed · 6 friends · 2-hour sandbox</div>
          <div style={{ marginTop: 16, maxWidth: 520 }}>
            <ErrorBanner message={error} />
          </div>
        </div>

        <div className="hero-visual" aria-label="Preview of a private match card">
          <div className="preview-window">
            <div className="preview-top">
              <span className="preview-room">Winter Secret Santa</span>
              <span className="preview-status">
                <span className="dot" />
                Draw locked
              </span>
            </div>

            <div className="preview-route">
              <div className="preview-city">
                Delhi
                <small>Aarav</small>
              </div>
              <div className="preview-line" />
              <div className="preview-city preview-city-end">
                Jaipur
                <small>Rohan</small>
              </div>
            </div>
            <div className="preview-meta">Budget cap ₹1,500 · Ship by 24 Dec</div>

            <div className="preview-block">
              <div className="preview-label">Rohan’s wishlist</div>
              <div className="preview-item">
                <span>Rajasthani block-print notebook</span>
                <span className="mono">₹300</span>
              </div>
              <div className="preview-item">
                <span>Indie bookstore voucher</span>
                <span className="mono">₹500</span>
              </div>
              <div className="preview-note">Only you can see this card</div>
            </div>

            <div className="preview-bought">
              <div>
                <div className="preview-bought-title">I bought my gift</div>
                <div className="preview-bought-sub">
                  Locked edges survive dropout repair
                </div>
              </div>
              <span className="switch" data-on="true" aria-hidden="true" />
            </div>
          </div>
          <div className="preview-audit">
            <span className="preview-audit-label">Blind audit</span>
            <span className="preview-audit-row">
              <span>Draw v1</span>
              <span className="mono">6 active · 0 bought · 0 flipped</span>
            </span>
          </div>
        </div>
      </section>

      <section className="landing-section">
        <div className="section-head">
          <h2>Built on AWS</h2>
          <p>
            The demo sandbox and real rooms run the same Lambda engine and DynamoDB table in
            ap-south-1, isolated by key prefix and a two-hour TTL.
          </p>
        </div>
        <div className="services-grid">
          {SERVICES.map((service) => (
            <div className="service" key={service.name}>
              <div className="service-name">{service.name}</div>
              <div className="service-role">{service.role}</div>
            </div>
          ))}
        </div>
      </section>

      <section className="landing-section">
        <div className="section-head">
          <h2>What stays private</h2>
          <p>Five guarantees that make a gift exchange safe to run in a group chat.</p>
        </div>
        <div className="features-grid">
          {PROMISES.map((promise, index) => (
            <div className="feature" key={promise.title}>
              <div className="feature-num">0{index + 1}</div>
              <div>
                <h3>{promise.title}</h3>
                <p>{promise.body}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="landing-section">
        <div className="section-head">
          <h2>How it works</h2>
          <p>Three steps from roster to private match card.</p>
        </div>
        <div className="steps-grid">
          {STEPS.map((step) => (
            <div className="step" key={step.n}>
              <div className="step-num">{step.n}</div>
              <h3>{step.title}</h3>
              <p>{step.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="cta-section">
        <h2>Try the sandbox</h2>
        <p>
          Switch between personas in one tab: change exclusions, watch the draw count move, lock
          the draw, then trigger a late dropout and see the repair land in the blind audit.
        </p>
        <div className="cta-actions">
          <button className="btn btn-primary" onClick={startDemo} disabled={busy}>
            {busy ? <Spinner /> : null}
            {busy ? "Seeding a sandbox…" : "Open demo sandbox"}
          </button>
          <Link className="btn" to="/auth">
            Sign in
          </Link>
        </div>
      </section>
    </div>
  );
}
