import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { friendlyError } from "../lib/api";
import type { ExchangeView, MeResponse } from "../lib/types";
import {
  EmptyState,
  ErrorBanner,
  LoadingBlock,
  Modal,
  StatusPill,
  Spinner,
} from "../components/ui";

export default function MyRoomsPage({ initialJoinId = "" }: { initialJoinId?: string }) {
  const navigate = useNavigate();
  const { session, authedFetch } = useAuth();
  const [data, setData] = useState<MeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);

  const [name, setName] = useState("");
  const [budgetInr, setBudgetInr] = useState("1500");
  const [shipByDate, setShipByDate] = useState("2026-12-24");
  const [displayName, setDisplayName] = useState("");
  const [city, setCity] = useState("");
  const [banTwoCycles, setBanTwoCycles] = useState(false);
  const [seriesId, setSeriesId] = useState("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const [joinId, setJoinId] = useState(initialJoinId);
  const [joinName, setJoinName] = useState("");
  const [joinCity, setJoinCity] = useState("");
  const [joining, setJoining] = useState(false);
  const [joinError, setJoinError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await authedFetch<MeResponse>("/v1/me");
      setData(res);
      if (!displayName) setDisplayName(res.email.split("@")[0] || "Host");
      if (!joinName) setJoinName(res.email.split("@")[0] || "Friend");
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authedFetch]);

  useEffect(() => {
    if (!session) {
      navigate("/auth", { replace: true });
      return;
    }
    void load();
  }, [session, load, navigate]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setCreateError(null);
    try {
      const budget = Number(budgetInr);
      if (!name.trim()) throw new Error("Give the exchange a name.");
      if (!Number.isFinite(budget) || budget < 0) throw new Error("Budget must be a non-negative number.");
      const body: Record<string, unknown> = {
        name: name.trim(),
        budgetInr: Math.round(budget),
        shipByDate,
        displayName: displayName.trim() || undefined,
        city: city.trim(),
        banTwoCycles,
      };
      if (seriesId.trim()) body.seriesId = seriesId.trim();
      const res = await authedFetch<{ exchange: ExchangeView }>("/v1/exchanges", {
        method: "POST",
        body,
      });
      navigate(`/app/ex/${res.exchange.exchangeId}/setup`);
    } catch (err) {
      setCreateError(friendlyError(err));
    } finally {
      setCreating(false);
    }
  };

  const handleJoin = async (e: FormEvent) => {
    e.preventDefault();
    setJoining(true);
    setJoinError(null);
    try {
      const id = joinId.trim().replace(/^.*\/app\/ex\//, "").replace(/\/.*$/, "");
      if (!id) throw new Error("Enter the exchange ID or invite link.");
      await authedFetch(`/v1/exchanges/${encodeURIComponent(id)}/join`, {
        method: "POST",
        body: { displayName: joinName.trim() || undefined, city: joinCity.trim() },
      });
      navigate(`/app/ex/${id}/setup`);
    } catch (err) {
      setJoinError(friendlyError(err));
    } finally {
      setJoining(false);
    }
  };

  return (
    <div className="page">
      <div className="spread" style={{ marginBottom: 24, alignItems: "flex-end" }}>
        <div>
          <div className="eyebrow">Real mode</div>
          <h1 style={{ fontSize: 34, margin: "4px 0 0", letterSpacing: "-0.025em" }}>
            My rooms
          </h1>
          <p className="muted" style={{ margin: "4px 0 0" }}>
            Signed in as {session?.email || data?.email}. Hosts participate blindly too.
          </p>
        </div>
        <button className="btn btn-primary" onClick={() => setCreateOpen(true)}>
          + Create exchange
        </button>
      </div>

      <ErrorBanner message={error} />
      {loading ? (
        <LoadingBlock label="Loading your rooms…" />
      ) : (
        <div className="stack">
          {data && data.rooms.length === 0 ? (
            <EmptyState
              title="No exchanges yet"
              body="Create an exchange and share its ID with friends, or paste an exchange ID below to join one."
            >
              <button className="btn btn-primary" onClick={() => setCreateOpen(true)}>
                Create your first exchange
              </button>
            </EmptyState>
          ) : (
            <div className="panel-list">
              {data?.rooms.map((room) => (
                <Link
                  key={room.exchangeId}
                  to={`/app/ex/${room.exchangeId}/setup`}
                  className="room-row"
                >
                  <div style={{ minWidth: 0 }}>
                    <div className="row-wrap" style={{ gap: 10 }}>
                      <span style={{ fontWeight: 500, fontSize: 16 }}>{room.name}</span>
                      {room.isHost ? <span className="badge">Host</span> : null}
                    </div>
                    <div className="tiny mono" style={{ marginTop: 2 }}>
                      {room.exchangeId}
                    </div>
                  </div>
                  <div className="row-wrap" style={{ gap: 16, justifyContent: "flex-end" }}>
                    <span className="badge">
                      {room.memberCount} member{room.memberCount === 1 ? "" : "s"}
                    </span>
                    <span className="badge">
                      {room.boughtCount} gift{room.boughtCount === 1 ? "" : "s"} bought
                    </span>
                    <StatusPill status={room.status} />
                  </div>
                </Link>
              ))}
            </div>
          )}

          <div className="card">
            <h3>Join an exchange</h3>
            <p className="tiny" style={{ marginTop: 4 }}>
              Paste an exchange ID or an invite link ending in{" "}
              <span className="mono">/app/ex/&lt;id&gt;</span>.
            </p>
            <form onSubmit={handleJoin} className="stack" style={{ gap: 12, marginTop: 12 }}>
              <ErrorBanner message={joinError} />
              <div className="grid-3">
                <div className="field" style={{ gridColumn: "span 2" }}>
                  <label className="label" htmlFor="join-id">
                    Exchange ID
                  </label>
                  <input
                    id="join-id"
                    className="input mono"
                    value={joinId}
                    onChange={(e) => setJoinId(e.target.value)}
                    placeholder="exchange id or invite URL"
                  />
                </div>
                <div className="field">
                  <label className="label" htmlFor="join-name">
                    Your name
                  </label>
                  <input
                    id="join-name"
                    className="input"
                    value={joinName}
                    onChange={(e) => setJoinName(e.target.value)}
                    placeholder="Display name"
                  />
                </div>
              </div>
              <div className="row-wrap">
                <input
                  className="input"
                  style={{ maxWidth: 220 }}
                  value={joinCity}
                  onChange={(e) => setJoinCity(e.target.value)}
                  placeholder="City (optional)"
                  aria-label="City"
                />
                <button className="btn" type="submit" disabled={joining}>
                  {joining ? <Spinner /> : null}
                  {joining ? "Joining…" : "Join exchange"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      <Modal open={createOpen} title="Create an exchange" onClose={() => setCreateOpen(false)}>
        <form onSubmit={handleCreate} className="stack" style={{ gap: 12 }}>
          <ErrorBanner message={createError} />
          <div className="field">
            <label className="label" htmlFor="create-name">
              Exchange name
            </label>
            <input
              id="create-name"
              className="input"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Office Secret Santa"
              required
            />
          </div>
          <div className="grid-2">
            <div className="field">
              <label className="label" htmlFor="create-budget">
                Budget cap (INR)
              </label>
              <input
                id="create-budget"
                className="input"
                type="number"
                min={0}
                value={budgetInr}
                onChange={(e) => setBudgetInr(e.target.value)}
              />
            </div>
            <div className="field">
              <label className="label" htmlFor="create-date">
                Ship-by date
              </label>
              <input
                id="create-date"
                className="input"
                type="date"
                value={shipByDate}
                onChange={(e) => setShipByDate(e.target.value)}
              />
            </div>
          </div>
          <div className="grid-2">
            <div className="field">
              <label className="label" htmlFor="create-display">
                Your display name
              </label>
              <input
                id="create-display"
                className="input"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="How friends see you"
              />
            </div>
            <div className="field">
              <label className="label" htmlFor="create-city">
                Your city
              </label>
              <input
                id="create-city"
                className="input"
                value={city}
                onChange={(e) => setCity(e.target.value)}
                placeholder="Delhi"
              />
            </div>
          </div>
          <div className="toggle-row">
            <div>
              <div style={{ fontWeight: 600 }}>No mutual swaps (no 2-cycles)</div>
              <div className="tiny">Forbid A↔B pairs. Counts may show an upper-bound label.</div>
            </div>
            <button
              type="button"
              className="switch"
              data-on={banTwoCycles}
              aria-label="Toggle no mutual swaps"
              onClick={() => setBanTwoCycles((v) => !v)}
            />
          </div>
          <div className="field">
            <label className="label" htmlFor="create-series">
              Series ID (optional — link multi-year history)
            </label>
            <input
              id="create-series"
              className="input mono"
              value={seriesId}
              onChange={(e) => setSeriesId(e.target.value)}
              placeholder="Leave blank for a new series"
            />
          </div>
          <div className="row" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="btn btn-ghost" onClick={() => setCreateOpen(false)}>
              Cancel
            </button>
            <button className="btn btn-primary" type="submit" disabled={creating}>
              {creating ? <Spinner /> : null}
              {creating ? "Creating…" : "Create exchange"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
