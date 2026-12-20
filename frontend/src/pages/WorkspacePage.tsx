import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ApiRequestError, apiFetch, friendlyError } from "../lib/api";
import type { ExchangeView, MyWishlist } from "../lib/types";
import type { WorkspaceApi } from "../lib/workspaceApi";
import {
  ErrorBanner,
  LoadingBlock,
  Spinner,
  StatusPill,
  formatInr,
} from "../components/ui";
import SetupView from "../views/SetupView";
import WishlistView from "../views/WishlistView";
import MatchView from "../views/MatchView";
import HostView from "../views/HostView";

const VIEWS = ["setup", "wishlist", "match", "host"] as const;
type ViewName = (typeof VIEWS)[number];

function isView(value: string | undefined): value is ViewName {
  return !!value && (VIEWS as readonly string[]).includes(value);
}

function readStoredPersona(key: string): string | null {
  try {
    return sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

export default function WorkspacePage({ mode }: { mode: "real" | "demo" }) {
  const params = useParams();
  const navigate = useNavigate();
  const { session, authedFetch } = useAuth();
  const id = mode === "real" ? params.exchangeId || "" : params.sessionId || "";
  const viewParam = params.view;
  const baseRoute = mode === "real" ? `/app/ex/${id}` : `/demo/${id}`;
  const activeView: ViewName = isView(viewParam) ? viewParam : "setup";

  const personaKey = `ss_demo_persona_${id}`;
  const [persona, setPersona] = useState<string>(() => {
    if (mode !== "demo") return "";
    return readStoredPersona(personaKey) || "demo:host";
  });
  const [exchange, setExchange] = useState<ExchangeView | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const [quickBusy, setQuickBusy] = useState(false);

  const basePath = mode === "real" ? `/v1/exchanges/${id}` : `/demo/sessions/${id}`;

  const api = useCallback<WorkspaceApi>(
    async (suffix, opts) => {
      const query = opts?.query ? `?${opts.query}` : "";
      const path = `${basePath}${suffix}${query}`;
      if (mode === "real") {
        return authedFetch(path, { method: opts?.method, body: opts?.body });
      }
      return apiFetch(path, {
        method: opts?.method,
        body: opts?.body,
        persona,
      });
    },
    [mode, basePath, authedFetch, persona],
  );

  // Reset state when switching session/exchange or persona.
  useEffect(() => {
    if (mode === "demo") {
      const stored = readStoredPersona(`ss_demo_persona_${id}`);
      setPersona(stored || "demo:host");
    }
    setExchange(null);
    setError(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, mode]);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await api<{ exchange: ExchangeView }>("");
        if (cancelled) return;
        setExchange(data.exchange);
        if (mode === "demo") {
          const active = data.exchange.members.filter((m) => m.status === "ACTIVE");
          if (active.length > 0 && !active.some((m) => m.sub === persona)) {
            const fallback = active.find((m) => m.isHost) || active[0];
            setPersona(fallback.sub);
            try {
              sessionStorage.setItem(personaKey, fallback.sub);
            } catch {
              /* ignore */
            }
          }
        }
      } catch (err) {
        if (cancelled) return;
        if (
          mode === "demo" &&
          persona !== "demo:host" &&
          err instanceof ApiRequestError &&
          err.status === 403
        ) {
          try {
            sessionStorage.removeItem(`ss_demo_persona_${id}`);
          } catch {
            /* ignore */
          }
          setPersona("demo:host");
          return;
        }
        setError(friendlyError(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, tick, mode]);

  const refreshExchange = useCallback(async () => {
    try {
      const data = await api<{ exchange: ExchangeView }>("");
      setExchange(data.exchange);
      setError(null);
    } catch (err) {
      setError(friendlyError(err));
    }
  }, [api]);

  const quickDraw = async () => {
    if (quickBusy) return;
    setQuickBusy(true);
    setError(null);
    try {
      await api("/draw", { method: "POST" });
      await refreshExchange();
      navigate(`${baseRoute}/host`);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        const details = err.details as { bottleneck?: { message?: string } };
        if (err.code === "IMPOSSIBLE_DRAW" && details?.bottleneck?.message) {
          setError(`Cannot draw: ${details.bottleneck.message}`);
        } else {
          setError(err.message);
        }
      } else {
        setError(friendlyError(err));
      }
    } finally {
      setQuickBusy(false);
    }
  };

  const switchPersona = (next: string) => {
    if (next === persona) return;
    try {
      sessionStorage.setItem(personaKey, next);
    } catch {
      /* ignore */
    }
    setExchange(null);
    setPersona(next);
  };

  if (mode === "real" && !session) {
    return <Navigate to="/auth" replace />;
  }
  if (!id) {
    return (
      <div className="page">
        <ErrorBanner message="Missing exchange identifier." />
      </div>
    );
  }

  const activeMembers = exchange ? exchange.members.filter((m) => m.status === "ACTIVE") : [];
  const personaOptions = [...activeMembers].sort(
    (a, b) => Number(b.isHost) - Number(a.isHost) || a.displayName.localeCompare(b.displayName),
  );

  return (
    <div className="page">
      {mode === "demo" ? (
        <div className="banner demo-note fade-in">
          <span className="row" style={{ gap: 8 }}>
            <span className="dot" />
            <strong>Sandbox demo — not for real Secret Santa runs</strong>
          </span>
          <span className="tiny">Same engine and table · isolated DEMO# keys · 2-hour TTL</span>
        </div>
      ) : null}

      {loading && !exchange ? (
        <LoadingBlock label={mode === "demo" ? "Loading sandbox…" : "Loading exchange…"} />
      ) : error && !exchange ? (
        <div className="stack">
          <ErrorBanner message={error} />
          <div className="row-wrap">
            <Link to={mode === "real" ? "/app" : "/"} className="btn btn-sm">
              {mode === "real" ? "← My rooms" : "← Home"}
            </Link>
            <button className="btn btn-sm" onClick={() => setTick((t) => t + 1)}>
              Retry
            </button>
          </div>
        </div>
      ) : exchange ? (
        <div className="stack fade-in">
          {mode === "real" ? (
            <div>
              <Link to="/app" className="btn btn-ghost btn-sm">
                ← My rooms
              </Link>
            </div>
          ) : null}

          <header className="room-header">
            <div style={{ minWidth: 0 }}>
              <div className="card-label">{mode === "demo" ? "Demo exchange" : "Exchange"}</div>
              <h1>{exchange.name}</h1>
              <div className="room-meta">
                <StatusPill status={exchange.status} />
                <span>Budget cap {formatInr(exchange.budgetInr)}</span>
                <span>Ship by {exchange.shipByDate}</span>
                <span>
                  {exchange.memberCount} member{exchange.memberCount === 1 ? "" : "s"}
                </span>
                <span>
                  {exchange.boughtCount} gift{exchange.boughtCount === 1 ? "" : "s"} bought
                </span>
                <span className="mono">v{exchange.drawVersion}</span>
              </div>
            </div>
            <button
              className="btn btn-sm"
              onClick={() => void refreshExchange()}
              disabled={loading}
            >
              {loading ? <Spinner /> : null} Refresh
            </button>
          </header>

          {mode === "demo" && personaOptions.length > 0 ? (
            <div className="row-wrap" style={{ gap: 12 }}>
              <span className="label">Viewing as</span>
              <div className="segmented" role="group" aria-label="Demo persona switcher">
                {personaOptions.map((m) => {
                  const active = m.sub === persona;
                  return (
                    <button
                      key={m.sub}
                      type="button"
                      className="segment"
                      aria-pressed={active}
                      onClick={() => switchPersona(m.sub)}
                    >
                      {m.isHost
                        ? `Host · ${m.displayName}${m.city ? ` (${m.city})` : ""}`
                        : `${m.displayName}${m.city ? ` · ${m.city}` : ""}`}
                    </button>
                  );
                })}
              </div>
            </div>
          ) : null}

          {exchange.status === "OPEN" && exchange.isHost && activeView !== "host" ? (
            <div className="next-step">
              <span>
                <strong>Next step:</strong>{" "}
                {exchange.analysis?.feasible === false
                  ? "current rules make a draw impossible — adjust them in Setup & math."
                  : "review rules if you like, then lock the roster and draw. Rules lock after drawing."}
              </span>
              {exchange.analysis?.feasible === false ? (
                activeView !== "setup" ? (
                  <button
                    className="btn btn-sm"
                    onClick={() => navigate(`${baseRoute}/setup`)}
                  >
                    Fix rules in Setup
                  </button>
                ) : null
              ) : (
                <button className="btn btn-primary" onClick={quickDraw} disabled={quickBusy}>
                  {quickBusy ? <Spinner /> : null}
                  {quickBusy ? "Drawing…" : "Lock & draw"}
                </button>
              )}
            </div>
          ) : null}

          {exchange.status === "DRAWN" ? (
            <div className="next-step">
              <span>
                <strong>Draw locked (v{exchange.drawVersion}).</strong>{" "}
                {mode === "demo"
                  ? "Switch persona above, then open My match to see that person's private card."
                  : "Open My match to see your private card."}
              </span>
              <div className="row-wrap">
                {activeView !== "match" ? (
                  <button
                    className="btn btn-sm btn-primary"
                    onClick={() => navigate(`${baseRoute}/match`)}
                  >
                    Open my match
                  </button>
                ) : null}
                {exchange.isHost && activeView !== "host" ? (
                  <button
                    className="btn btn-sm"
                    onClick={() => navigate(`${baseRoute}/host`)}
                  >
                    Host controls
                  </button>
                ) : null}
              </div>
            </div>
          ) : null}

          <ErrorBanner message={error} />

          <div className="tabs">
            {(
              [
                ["setup", "Setup & math"],
                ["wishlist", "My wishlist"],
                ["match", "My match"],
                ...(exchange.isHost ? [["host", "Host controls"]] : []),
              ] as [ViewName, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={`tab ${activeView === key ? "tab-active" : ""}`}
                onClick={() => navigate(`${baseRoute}/${key}`)}
              >
                {label}
              </button>
            ))}
          </div>

          {activeView === "setup" ? (
            <SetupView
              exchange={exchange}
              mode={mode}
              api={api}
              onExchange={(ex) => setExchange(ex)}
              onRefresh={refreshExchange}
            />
          ) : null}
          {activeView === "wishlist" ? (
            <WishlistView
              exchange={exchange}
              api={api}
              onSaved={(myWishlist: MyWishlist) =>
                setExchange((prev) => (prev ? { ...prev, myWishlist } : prev))
              }
            />
          ) : null}
          {activeView === "match" ? (
            <MatchView exchange={exchange} api={api} onRefresh={refreshExchange} />
          ) : null}
          {activeView === "host" ? (
            exchange.isHost ? (
              <HostView
                exchange={exchange}
                api={api}
                onRefresh={refreshExchange}
                onOpenSetup={() => navigate(`${baseRoute}/setup`)}
              />
            ) : (
              <div className="card">
                <h3 className="font-display">Host controls are only available to the host</h3>
                <p className="muted" style={{ margin: "8px 0 0" }}>
                  Switch to the host persona (demo) or sign in as the host to manage draws,
                  dropouts and archives. Even the host never sees pairs.
                </p>
              </div>
            )
          ) : null}

          <div className="tiny" style={{ textAlign: "center", paddingTop: 6 }}>
            {mode === "demo"
              ? "Sandbox data lives only in DEMO# partitions and expires automatically via DynamoDB TTL."
              : "Your caller identity comes only from your verified Cognito JWT — never request bodies."}
          </div>
        </div>
      ) : null}
    </div>
  );
}
