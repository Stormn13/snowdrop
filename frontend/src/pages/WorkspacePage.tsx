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
    <div className="page" style={{ paddingTop: 20 }}>
      {mode === "demo" ? (
        <div
          className="banner banner-amber fade-in"
          style={{
            marginBottom: 16,
            display: "flex",
            justifyContent: "space-between",
            gap: 10,
            flexWrap: "wrap",
            alignItems: "center",
          }}
        >
          <span style={{ fontWeight: 800, letterSpacing: "0.06em" }}>
            SANDBOX DEMO — Not for real Secret Santa runs
          </span>
          <span className="tiny" style={{ color: "inherit" }}>
            Same Lambda engine + DynamoDB · isolated DEMO# keys · auto-expires in ~2h
          </span>
        </div>
      ) : null}

      {loading && !exchange ? (
        <LoadingBlock label={mode === "demo" ? "Loading sandbox…" : "Loading exchange…"} />
      ) : error && !exchange ? (
        <div className="stack">
          <ErrorBanner message={error} />
          <div className="row-wrap">
            <Link to={mode === "real" ? "/app" : "/"} className="btn btn-sm">
              {mode === "real" ? "← My Rooms" : "← Home"}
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
                ← My Rooms
              </Link>
            </div>
          ) : null}

          <div className="card" style={{ padding: "18px 20px" }}>
            <div className="spread" style={{ alignItems: "flex-start" }}>
              <div style={{ minWidth: 0 }}>
                <div className="card-label" style={{ marginBottom: 4 }}>
                  {mode === "demo" ? "Demo exchange" : "Exchange"}
                </div>
                <h1 className="font-display" style={{ fontSize: 26, margin: 0 }}>
                  {exchange.name}
                </h1>
                <div className="row-wrap" style={{ marginTop: 10 }}>
                  <StatusPill status={exchange.status} />
                  <span className="badge badge-amber">Budget cap {formatInr(exchange.budgetInr)}</span>
                  <span className="badge">Ship by {exchange.shipByDate}</span>
                  <span className="badge">
                    {exchange.memberCount} member{exchange.memberCount === 1 ? "" : "s"}
                  </span>
                  <span className="badge">
                    {exchange.boughtCount} gift{exchange.boughtCount === 1 ? "" : "s"} bought
                  </span>
                  <span className="chip">drawVersion {exchange.drawVersion}</span>
                </div>
              </div>
              <div className="stack" style={{ gap: 8, alignItems: "flex-end" }}>
                <button
                  className="btn btn-sm"
                  onClick={() => void refreshExchange()}
                  disabled={loading}
                >
                  {loading ? <Spinner /> : null} Refresh
                </button>
              </div>
            </div>
          </div>

          {mode === "demo" && personaOptions.length > 0 ? (
            <div
              className="card-soft"
              role="group"
              aria-label="Demo persona switcher"
              style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", padding: "10px 12px" }}
            >
              <span className="label" style={{ marginRight: 4 }}>
                Viewing as
              </span>
              {personaOptions.map((m) => {
                const active = m.sub === persona;
                return (
                  <button
                    key={m.sub}
                    type="button"
                    className={`btn btn-sm ${active ? "btn-primary" : ""}`}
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
          ) : null}

          {exchange.status === "OPEN" && exchange.isHost && activeView !== "host" ? (
            <div
              className="banner banner-pine"
              style={{
                display: "flex",
                justifyContent: "space-between",
                gap: 12,
                alignItems: "center",
                flexWrap: "wrap",
              }}
            >
              <span>
                <strong>Next step:</strong>{" "}
                {exchange.analysis?.feasible === false
                  ? "current rules make a draw impossible — adjust them in Setup & Math."
                  : "review rules if you like, then lock the roster and draw. Rules lock after drawing."}
              </span>
              {exchange.analysis?.feasible === false ? (
                activeView !== "setup" ? (
                  <button
                    className="btn btn-sm btn-amber"
                    onClick={() => navigate(`${baseRoute}/setup`)}
                  >
                    Fix rules in Setup
                  </button>
                ) : null
              ) : (
                <button className="btn btn-amber" onClick={quickDraw} disabled={quickBusy}>
                  {quickBusy ? <Spinner /> : null}
                  {quickBusy ? "Drawing…" : "Lock & Draw"}
                </button>
              )}
            </div>
          ) : null}

          {exchange.status === "DRAWN" ? (
            <div
              className="banner"
              style={{
                display: "flex",
                justifyContent: "space-between",
                gap: 12,
                alignItems: "center",
                flexWrap: "wrap",
              }}
            >
              <span>
                <strong>Draw locked (v{exchange.drawVersion}).</strong>{" "}
                {mode === "demo"
                  ? "Switch persona above, then open My Match to see that person's private card."
                  : "Open My Match to see your private card."}
              </span>
              <div className="row-wrap">
                {activeView !== "match" ? (
                  <button
                    className="btn btn-sm btn-primary"
                    onClick={() => navigate(`${baseRoute}/match`)}
                  >
                    Open My Match
                  </button>
                ) : null}
                {exchange.isHost && activeView !== "host" ? (
                  <button
                    className="btn btn-sm"
                    onClick={() => navigate(`${baseRoute}/host`)}
                  >
                    Host Control
                  </button>
                ) : null}
              </div>
            </div>
          ) : null}

          <ErrorBanner message={error} />

          <div className="tabs">
            {(
              [
                ["setup", "Setup & Math"],
                ["wishlist", "My Wishlist"],
                ["match", "My Match"],
                ...(exchange.isHost ? [["host", "Host Control & Audit"]] : []),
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
