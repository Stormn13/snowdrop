import { useCallback, useEffect, useState } from "react";
import { ApiRequestError, friendlyError } from "../lib/api";
import type { BlindAuditEvent, ExchangeView } from "../lib/types";
import type { WorkspaceApi } from "../lib/workspaceApi";
import {
  Badge,
  ErrorBanner,
  FeasibilityBadge,
  LoadingBlock,
  Spinner,
  SuccessBanner,
  eventLabel,
  formatNumber,
  formatTimestamp,
} from "../components/ui";

interface HostViewProps {
  exchange: ExchangeView;
  api: WorkspaceApi;
  onRefresh: () => Promise<void>;
  onOpenSetup: () => void;
}

export default function HostView({ exchange, api, onRefresh, onOpenSetup }: HostViewProps) {
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [dropoutSub, setDropoutSub] = useState("");
  const [archiveYear, setArchiveYear] = useState(String(new Date().getFullYear()));
  const [events, setEvents] = useState<BlindAuditEvent[]>([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);

  const activeMembers = exchange.members.filter((m) => m.status === "ACTIVE");
  const droppable = activeMembers.filter((m) => !m.isHost);
  const remainingBought = exchange.memberCount > 0 ? exchange.boughtCount : 0;

  const loadAudit = useCallback(async () => {
    setAuditLoading(true);
    setAuditError(null);
    try {
      const res = await api<{ events: BlindAuditEvent[] }>("/audit", { query: "limit=50" });
      setEvents(res.events);
    } catch (err) {
      setAuditError(friendlyError(err));
    } finally {
      setAuditLoading(false);
    }
  }, [api]);

  useEffect(() => {
    if (exchange.isHost) void loadAudit();
  }, [exchange.isHost, exchange.drawVersion, exchange.status, loadAudit]);

  useEffect(() => {
    if (!droppable.some((m) => m.sub === dropoutSub)) {
      setDropoutSub("");
    }
  }, [droppable, dropoutSub]);

  const handleDraw = async () => {
    if (!window.confirm("Lock the roster and draw? Rules and membership will lock permanently for this run.")) {
      return;
    }
    setBusyAction("draw");
    setError(null);
    setSuccess(null);
    try {
      const res = await api<{ audit: BlindAuditEvent; drawVersion: number }>("/draw", {
        method: "POST",
      });
      setSuccess(
        `Draw locked at version ${res.drawVersion}. Everyone can now open their private match card — you included, blindly.`,
      );
      await onRefresh();
      await loadAudit();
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
      setBusyAction(null);
    }
  };

  const handleDropout = async () => {
    const member = activeMembers.find((m) => m.sub === dropoutSub);
    if (!member) {
      setError("Pick a member to mark as dropped out.");
      return;
    }
    if (
      !window.confirm(
        `Mark ${member.displayName} as dropped out and repair the draw?\n\nLocked (gift-bought) assignments are never disturbed.`,
      )
    ) {
      return;
    }
    setBusyAction("dropout");
    setError(null);
    setSuccess(null);
    try {
      const res = await api<{
        result: string;
        edgesFlipped: number;
        unaffectedCount: number;
        droppedCount: number;
        drawVersion: number;
        audit: BlindAuditEvent;
      }>("/dropout", { method: "POST", body: { memberSub: dropoutSub } });
      setSuccess(
        `Repaired: ${res.edgesFlipped} edge${res.edgesFlipped === 1 ? "" : "s"} flipped, ${res.unaffectedCount} member assignment${res.unaffectedCount === 1 ? "" : "s"} untouched. Draw version ${res.drawVersion}.`,
      );
      setDropoutSub("");
      await onRefresh();
      await loadAudit();
    } catch (err) {
      if (err instanceof ApiRequestError && err.code === "MANUAL_HOST_RESET_REQUIRED") {
        const details = err.details as { lockedEdgesBlocking?: boolean; reason?: string };
        setError(
          `Manual host reset required — ${err.message}${
            details?.lockedEdgesBlocking ? " Locked (gift-bought) assignments are blocking the repair." : ""
          } Nothing was changed.`,
        );
      } else {
        setError(friendlyError(err));
      }
    } finally {
      setBusyAction(null);
    }
  };

  const handleArchive = async () => {
    const year = Number(archiveYear);
    if (!Number.isInteger(year) || year < 2000 || year > 2100) {
      setError("Archive year must be a whole number between 2000 and 2100.");
      return;
    }
    setBusyAction("archive");
    setError(null);
    setSuccess(null);
    try {
      const res = await api<{ year: number; pairCount: number; archivedAt: string }>("/archive", {
        method: "POST",
        body: { year },
      });
      setSuccess(
        `Archived ${res.pairCount} pair${res.pairCount === 1 ? "" : "s"} into the ${res.year} blind history. Pairings remain hidden — only year + pair count are exposed.`,
      );
      await onRefresh();
      await loadAudit();
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusyAction(null);
    }
  };

  const feasible = exchange.analysis?.feasible ?? null;
  const feasibleCount = exchange.analysis?.validDrawCount ?? null;

  return (
    <div className="stack fade-in">
      <div className="banner banner-amber">
        <strong>Host Control & Blind Audit.</strong> You can lock, repair and archive — but there is
        no screen, route or log that reveals a giver→receiver pair. You participate blindly too.
      </div>

      <ErrorBanner message={error} />
      <SuccessBanner message={success} />

      <div className="grid-2" style={{ alignItems: "start" }}>
        <div className="card">
          <div className="spread" style={{ marginBottom: 10 }}>
            <h3 className="font-display">Lock & Draw</h3>
            <Badge tone={exchange.status === "OPEN" ? "amber" : "pine"}>
              {exchange.status === "OPEN" ? "Pre-draw" : `Drawn · v${exchange.drawVersion}`}
            </Badge>
          </div>

          {exchange.status === "OPEN" ? (
            <div className="stack" style={{ gap: 12 }}>
              <div className="row-wrap">
                <FeasibilityBadge feasible={feasible} />
                {feasibleCount !== null ? (
                  <span className="chip">{formatNumber(feasibleCount)} valid draws</span>
                ) : null}
                <span className="chip">{exchange.memberCount} active members</span>
              </div>
              {feasible === false ? (
                <div className="banner banner-danger">
                  {exchange.analysis?.bottleneck?.message ||
                    "Current rules make a valid draw impossible."}
                  <div style={{ marginTop: 8 }}>
                    <button className="btn btn-sm btn-amber" onClick={onOpenSetup}>
                      Fix rules in Setup
                    </button>
                  </div>
                </div>
              ) : feasible === null ? (
                <div className="banner banner-amber">
                  Feasibility is undetermined within the bounded 2-cycle search. The draw will try
                  the same search; if it cannot finish you’ll get a search-limit error instead of a
                  false result.
                </div>
              ) : (
                <div className="tiny">
                  The draw solves a valid bijection respecting every manual exclusion, checked year
                  and the 2-cycle rule, then commits assignments + a blind audit row in one
                  conditional DynamoDB transaction.
                </div>
              )}
              <div className="row-wrap">
                <button
                  className="btn btn-amber"
                  onClick={handleDraw}
                  disabled={busyAction !== null || feasible === false}
                >
                  {busyAction === "draw" ? <Spinner /> : null}
                  {busyAction === "draw" ? "Drawing…" : "Lock & Draw"}
                </button>
                {exchange.memberCount < 3 ? (
                  <span className="tiny">At least 3 active members are required.</span>
                ) : null}
              </div>
            </div>
          ) : (
            <div className="stack" style={{ gap: 10 }}>
              <div className="banner banner-pine">
                Draw locked at version {exchange.drawVersion}. Rules and roster are frozen; late
                changes go through Dropout Repair.
              </div>
              <div className="row-wrap">
                <span className="chip">active {exchange.memberCount}</span>
                <span className="chip">gifts bought {remainingBought}</span>
                <span className="chip">drawVersion {exchange.drawVersion}</span>
              </div>
            </div>
          )}
        </div>

        <div className="card">
          <h3 className="font-display" style={{ marginBottom: 4 }}>
            Late dropout → repair
          </h3>
          <div className="tiny" style={{ marginBottom: 12 }}>
            Fast path flips one edge when possible; otherwise the shortest alternating path avoids
            every locked (gift-bought) assignment. If locks block a safe repair, nothing is
            written.
          </div>
          {exchange.status !== "DRAWN" ? (
            <div className="tiny">Available after the draw is locked.</div>
          ) : droppable.length === 0 ? (
            <div className="tiny">No non-host active members to mark dropped.</div>
          ) : (
            <div className="stack" style={{ gap: 10 }}>
              <div className="row-wrap">
                <select
                  className="select"
                  style={{ maxWidth: 260 }}
                  value={dropoutSub}
                  onChange={(e) => setDropoutSub(e.target.value)}
                  aria-label="Member dropping out"
                >
                  <option value="">Select member…</option>
                  {droppable.map((m) => (
                    <option key={m.sub} value={m.sub}>
                      {m.displayName} · {m.city || "—"}
                    </option>
                  ))}
                </select>
                <button
                  className="btn btn-danger"
                  onClick={handleDropout}
                  disabled={busyAction !== null || !dropoutSub}
                >
                  {busyAction === "dropout" ? <Spinner /> : null}
                  {busyAction === "dropout" ? "Repairing…" : "Mark Dropped Out → Repair"}
                </button>
              </div>
              <div className="tiny">
                The dropped member’s assignment is removed; affected givers are flagged
                “reassigned” and unlocked only if they had not bought their gift.
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <div className="spread" style={{ marginBottom: 10 }}>
          <div>
            <h3 className="font-display">Archive run to series history</h3>
            <div className="tiny">
              Stores pairings server-side for future year exclusions. The response is blind: year +
              pair count only.
            </div>
          </div>
        </div>
        {exchange.status !== "DRAWN" ? (
          <div className="tiny">Available after the draw is locked.</div>
        ) : (
          <div className="row-wrap">
            <div className="field" style={{ width: 140 }}>
              <label className="label" htmlFor="archive-year">
                Year
              </label>
              <input
                id="archive-year"
                className="input mono"
                type="number"
                min={2000}
                max={2100}
                value={archiveYear}
                onChange={(e) => setArchiveYear(e.target.value)}
              />
            </div>
            <div style={{ alignSelf: "flex-end" }}>
              <button className="btn" onClick={handleArchive} disabled={busyAction !== null}>
                {busyAction === "archive" ? <Spinner /> : null}
                {busyAction === "archive" ? "Archiving…" : "Archive Run"}
              </button>
            </div>
            <div style={{ alignSelf: "flex-end" }} className="tiny">
              Series: <span className="mono">{exchange.seriesId}</span>
            </div>
          </div>
        )}
        {exchange.pastYears.length > 0 ? (
          <div className="row-wrap" style={{ marginTop: 12 }}>
            {exchange.pastYears.map((y) => (
              <span className="chip" key={y.year}>
                {y.year} · {y.pairCount} pairs
              </span>
            ))}
          </div>
        ) : null}
      </div>

      <div className="card">
        <div className="spread" style={{ marginBottom: 8 }}>
          <div>
            <h3 className="font-display">Blind Audit Feed</h3>
            <div className="tiny">
              drawVersion · timestamp · active/bought counts · edges flipped · unaffected count —
              zero name pairs ever.
            </div>
          </div>
          <button className="btn btn-sm" onClick={() => void loadAudit()} disabled={auditLoading}>
            {auditLoading ? <Spinner /> : null} Refresh
          </button>
        </div>
        <ErrorBanner message={auditError} />
        {auditLoading && events.length === 0 ? (
          <LoadingBlock label="Loading audit feed…" />
        ) : events.length === 0 ? (
          <div className="tiny">No audit events yet. Lock & Draw writes the first blind record.</div>
        ) : (
          events.map((ev, idx) => (
            <div className="audit-row" key={`${ev.createdAt}-${ev.eventType}-${idx}`}>
              <div>
                <Badge
                  tone={ev.eventType === "DRAW" ? "pine" : ev.eventType === "REPAIR" ? "amber" : "neutral"}
                >
                  {eventLabel(ev.eventType)}
                </Badge>
              </div>
              <div>
                <div style={{ fontWeight: 600 }}>
                  Draw v{ev.drawVersion} · {formatTimestamp(ev.createdAt)}
                </div>
                <div className="tiny">
                  active {ev.activeCount} · bought {ev.boughtCount} · edges flipped {ev.edgesFlipped}{" "}
                  · unaffected {ev.unaffectedCount}
                  {ev.droppedCount ? ` · dropped ${ev.droppedCount}` : ""}
                </div>
              </div>
              <span className="chip">blind</span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
