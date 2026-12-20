import { useEffect, useMemo, useState } from "react";
import type { Analysis, ExchangeView, RestorableRule } from "../lib/types";
import type { WorkspaceApi } from "../lib/workspaceApi";
import { friendlyError } from "../lib/api";
import {
  Badge,
  ErrorBanner,
  FeasibilityBadge,
  Spinner,
  countModeLabel,
  formatNumber,
  initials,
  rankingModeLabel,
} from "../components/ui";

interface SetupViewProps {
  exchange: ExchangeView;
  mode: "real" | "demo";
  api: WorkspaceApi;
  onExchange: (ex: ExchangeView) => void;
  onRefresh: () => Promise<void>;
}

function MemberAvatar({ name, host }: { name: string; host?: boolean }) {
  return (
    <span
      style={{
        width: 34,
        height: 34,
        borderRadius: 10,
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        fontSize: 12,
        fontWeight: 700,
        flexShrink: 0,
        background: host
          ? "linear-gradient(145deg, rgba(226,180,92,0.34), rgba(226,180,92,0.12))"
          : "linear-gradient(145deg, rgba(47,143,116,0.4), rgba(47,143,116,0.14))",
        border: "1px solid var(--line-strong)",
        color: host ? "var(--amber-bright)" : "var(--pine-bright)",
      }}
    >
      {initials(name)}
    </span>
  );
}

export default function SetupView({ exchange, mode, api, onExchange, onRefresh }: SetupViewProps) {
  const activeMembers = useMemo(
    () => exchange.members.filter((m) => m.status === "ACTIVE"),
    [exchange.members],
  );
  const [fromSub, setFromSub] = useState("");
  const [toSub, setToSub] = useState("");
  const [mutual, setMutual] = useState(true);
  const [ruleBusy, setRuleBusy] = useState(false);
  const [ruleError, setRuleError] = useState<string | null>(null);
  const [rosterBusy, setRosterBusy] = useState<string | null>(null);

  const canEdit = exchange.isHost && exchange.status === "OPEN";
  const analysis = exchange.analysis;

  useEffect(() => {
    if (!activeMembers.some((m) => m.sub === fromSub)) {
      setFromSub(activeMembers[0]?.sub || "");
    }
    if (!activeMembers.some((m) => m.sub === toSub) || toSub === fromSub) {
      setToSub(activeMembers.find((m) => m.sub !== (activeMembers[0]?.sub || ""))?.sub || "");
    }
  }, [activeMembers, fromSub, toSub]);

  const saveRules = async (payload: Record<string, unknown>) => {
    setRuleBusy(true);
    setRuleError(null);
    try {
      const res = await api<{ exchange: ExchangeView }>("/rules", {
        method: "PUT",
        body: payload,
      });
      onExchange(res.exchange);
    } catch (err) {
      setRuleError(friendlyError(err));
    } finally {
      setRuleBusy(false);
    }
  };

  const addExclusion = async () => {
    if (!fromSub || !toSub || fromSub === toSub) {
      setRuleError("Pick two different members for an exclusion.");
      return;
    }
    const pairs = [{ fromSub, toSub }];
    if (mutual) pairs.push({ fromSub: toSub, toSub: fromSub });
    await saveRules({ addExclusions: pairs });
  };

  const removeExclusion = async (from: string, to: string) => {
    await saveRules({ removeExclusions: [{ fromSub: from, toSub: to }] });
  };

  const toggleYear = async (year: number, checked: boolean) => {
    const next = checked
      ? Array.from(new Set([...exchange.excludedYears, year])).sort((a, b) => a - b)
      : exchange.excludedYears.filter((y) => y !== year);
    await saveRules({ excludedYears: next });
  };

  const toggleBan = async () => {
    await saveRules({ banTwoCycles: !exchange.banTwoCycles });
  };

  const removeRestorable = async (rule: RestorableRule) => {
    if (rule.kind === "EXCLUSION" && rule.fromSub && rule.toSub) {
      await saveRules({ removeExclusions: [{ fromSub: rule.fromSub, toSub: rule.toSub }] });
    } else if (rule.kind === "YEAR" && rule.year !== undefined) {
      await saveRules({ excludedYears: exchange.excludedYears.filter((y) => y !== rule.year) });
    }
  };

  const removeMember = async (sub: string) => {
    setRosterBusy(sub);
    setRuleError(null);
    try {
      await api(`/members/${encodeURIComponent(sub)}`, { method: "DELETE" });
      await onRefresh();
    } catch (err) {
      setRuleError(friendlyError(err));
    } finally {
      setRosterBusy(null);
    }
  };

  return (
    <div className="stack fade-in">
      <div className="grid-2" style={{ alignItems: "start" }}>
        <div className="card">
          <div className="spread" style={{ marginBottom: 8 }}>
            <h3 className="font-display">Roster</h3>
            <Badge>{exchange.memberCount} active</Badge>
          </div>
          <div className="tiny" style={{ marginBottom: 8 }}>
            Members across cities. City is used for the route arrow on match cards.
          </div>
          {exchange.members.map((m) => (
            <div className="list-row" key={m.sub}>
              <div className="row" style={{ minWidth: 0 }}>
                <MemberAvatar name={m.displayName} host={m.isHost} />
                <div style={{ minWidth: 0 }}>
                  <div className="row" style={{ gap: 7 }}>
                    <span style={{ fontWeight: 600 }}>{m.displayName}</span>
                    {m.isHost ? <Badge tone="amber">HOST</Badge> : null}
                    {m.status !== "ACTIVE" ? <Badge tone="danger">DROPPED</Badge> : null}
                    {m.sub === exchange.mySub ? <Badge tone="pine">YOU</Badge> : null}
                  </div>
                  <div className="tiny">{m.city || "City not set"}</div>
                </div>
              </div>
              <div className="row">
                {mode === "real" && exchange.status === "OPEN" && m.status === "ACTIVE" ? (
                  exchange.isHost && !m.isHost ? (
                    <button
                      className="btn btn-danger btn-sm"
                      disabled={rosterBusy === m.sub}
                      onClick={() => removeMember(m.sub)}
                    >
                      {rosterBusy === m.sub ? <Spinner /> : null} Remove
                    </button>
                  ) : !exchange.isHost && m.sub === exchange.mySub ? (
                    <button
                      className="btn btn-danger btn-sm"
                      disabled={rosterBusy === m.sub}
                      onClick={() => removeMember(m.sub)}
                    >
                      {rosterBusy === m.sub ? <Spinner /> : null} Leave
                    </button>
                  ) : null
                ) : null}
              </div>
            </div>
          ))}
          {exchange.status === "OPEN" && mode === "real" ? (
            <div className="banner" style={{ marginTop: 12 }}>
              Invite friends by sharing this exchange ID:{" "}
              <span className="mono" style={{ color: "var(--pine-bright)" }}>
                {exchange.exchangeId}
              </span>
            </div>
          ) : null}
        </div>

        <div className="card">
          <div className="spread" style={{ marginBottom: 8 }}>
            <h3 className="font-display">Rules</h3>
            <Badge tone={exchange.status === "OPEN" ? "amber" : "neutral"}>
              {exchange.status === "OPEN" ? "Editable before draw" : "Locked after draw"}
            </Badge>
          </div>
          <ErrorBanner message={ruleError} />

          {canEdit ? (
            <div className="stack" style={{ gap: 14, marginTop: 10 }}>
              <div>
                <div className="label" style={{ marginBottom: 6 }}>
                  Add exclusion rule
                </div>
                <div className="grid-2" style={{ gap: 8 }}>
                  <select
                    className="select"
                    value={fromSub}
                    onChange={(e) => setFromSub(e.target.value)}
                    aria-label="Giver excluded from gifting"
                  >
                    {activeMembers.map((m) => (
                      <option key={m.sub} value={m.sub}>
                        {m.displayName} · {m.city || "—"}
                      </option>
                    ))}
                  </select>
                  <select
                    className="select"
                    value={toSub}
                    onChange={(e) => setToSub(e.target.value)}
                    aria-label="Receiver excluded from receiving"
                  >
                    {activeMembers.map((m) => (
                      <option key={m.sub} value={m.sub}>
                        {m.displayName} · {m.city || "—"}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="row-wrap" style={{ marginTop: 8 }}>
                  <label className="row" style={{ gap: 6, cursor: "pointer", fontSize: 13 }}>
                    <input
                      type="checkbox"
                      className="checkbox"
                      checked={mutual}
                      onChange={(e) => setMutual(e.target.checked)}
                    />
                    Also block the reverse direction (mutual)
                  </label>
                  <button
                    className="btn btn-sm"
                    onClick={addExclusion}
                    disabled={ruleBusy || fromSub === toSub}
                  >
                    {ruleBusy ? <Spinner /> : null} Add rule
                  </button>
                </div>
              </div>

              <div>
                <div className="label" style={{ marginBottom: 6 }}>
                  Active exclusions
                </div>
                {exchange.exclusions.length === 0 ? (
                  <div className="tiny">No manual exclusions yet.</div>
                ) : (
                  exchange.exclusions.map((e) => (
                    <div className="list-row" key={`${e.fromSub}->${e.toSub}`}>
                      <span style={{ fontSize: 13.5 }}>
                        <strong>{e.fromName || e.fromSub}</strong>
                        <span className="muted"> → </span>
                        <strong>{e.toName || e.toSub}</strong>
                      </span>
                      <button
                        className="btn btn-ghost btn-sm"
                        onClick={() => removeExclusion(e.fromSub, e.toSub)}
                        disabled={ruleBusy}
                      >
                        Remove
                      </button>
                    </div>
                  ))
                )}
              </div>

              <div>
                <div className="label" style={{ marginBottom: 6 }}>
                  Past-year blind history
                </div>
                {exchange.pastYears.length === 0 ? (
                  <div className="tiny">
                    No archived history in this series yet. Archive a drawn run from Host Control to
                    enable year exclusions.
                  </div>
                ) : (
                  exchange.pastYears.map((y) => {
                    const checked = exchange.excludedYears.includes(y.year);
                    const option = analysis?.yearOptionDamage?.find((o) => o.year === y.year);
                    return (
                      <div className="list-row" key={y.year}>
                        <label className="row" style={{ gap: 8, cursor: "pointer" }}>
                          <input
                            type="checkbox"
                            className="checkbox"
                            checked={checked}
                            disabled={ruleBusy}
                            onChange={(e) => toggleYear(y.year, e.target.checked)}
                          />
                          <span>
                            <strong>Exclude {y.year} pairs</strong>
                            <span className="muted"> · {y.pairCount} pairs archived</span>
                          </span>
                        </label>
                        <span className="tiny">
                          {checked
                            ? "active rule"
                            : option && option.lostDraws !== null
                              ? `−${formatNumber(option.lostDraws)} draws if checked`
                              : option
                                ? "impact shown in analysis"
                                : ""}
                        </span>
                      </div>
                    );
                  })
                )}
                {exchange.excludedYears.length > 0 ? (
                  <div className="tiny" style={{ marginTop: 6 }}>
                    Only pairs where both people are still active members are merged.
                  </div>
                ) : null}
              </div>

              <div className="toggle-row">
                <div>
                  <div style={{ fontWeight: 600 }}>No mutual swaps (no 2-cycles)</div>
                  <div className="tiny">
                    Forbids A↔B. Above 8 members the count is labelled as an upper bound.
                  </div>
                </div>
                <button
                  type="button"
                  className="switch"
                  data-on={exchange.banTwoCycles}
                  disabled={ruleBusy}
                  aria-label="Toggle no mutual swaps"
                  onClick={toggleBan}
                />
              </div>
            </div>
          ) : (
            <div className="stack" style={{ gap: 12, marginTop: 10 }}>
              <div className="tiny">
                {exchange.status === "OPEN"
                  ? "Only the host can edit rules. You can still view the roster and your private wishlist."
                  : "Rules are locked after the draw."}
              </div>
              <div>
                <div className="label" style={{ marginBottom: 6 }}>
                  Active exclusions
                </div>
                {exchange.exclusions.length === 0 ? (
                  <div className="tiny">No manual exclusions.</div>
                ) : (
                  exchange.exclusions.map((e) => (
                    <div className="list-row" key={`${e.fromSub}->${e.toSub}`}>
                      <span style={{ fontSize: 13.5 }}>
                        {e.fromName || e.fromSub} → {e.toName || e.toSub}
                      </span>
                    </div>
                  ))
                )}
              </div>
              <div className="row-wrap">
                {exchange.pastYears.map((y) => (
                  <Badge key={y.year} tone={exchange.excludedYears.includes(y.year) ? "amber" : "neutral"}>
                    {y.year} · {y.pairCount} pairs {exchange.excludedYears.includes(y.year) ? "(excluded)" : ""}
                  </Badge>
                ))}
                <Badge tone={exchange.banTwoCycles ? "amber" : "neutral"}>
                  {exchange.banTwoCycles ? "No mutual swaps ON" : "Mutual swaps allowed"}
                </Badge>
              </div>
            </div>
          )}
        </div>
      </div>

      <MathPanel
        exchange={exchange}
        analysis={analysis}
        onRemoveRestorable={removeRestorable}
        onAddCandidate={(fromSub, toSub) =>
          saveRules({ addExclusions: [{ fromSub, toSub }] })
        }
        ruleBusy={ruleBusy}
      />
    </div>
  );
}

function MathPanel({
  exchange,
  analysis,
  onRemoveRestorable,
  onAddCandidate,
  ruleBusy,
}: {
  exchange: ExchangeView;
  analysis: Analysis | null;
  onRemoveRestorable: (rule: RestorableRule) => Promise<void>;
  onAddCandidate: (fromSub: string, toSub: string) => Promise<void>;
  ruleBusy: boolean;
}) {
  if (!exchange.isHost) {
    return (
      <div className="card">
        <h3 className="font-display">Feasibility & math</h3>
        <p className="muted" style={{ margin: "8px 0 0" }}>
          The host sees the blind math panel (valid draw counts, rule impact, forced/dead edge counts).
          Nobody — including the host — ever sees which pair is forced or selected before draw.
        </p>
      </div>
    );
  }
  if (exchange.status !== "OPEN" || analysis === null) {
    return (
      <div className="card">
        <h3 className="font-display">Feasibility & math</h3>
        <p className="muted" style={{ margin: "8px 0 0" }}>
          Rules are locked after the draw, so the live math panel is no longer editable. Open
          Host Control to change the year archive or manage dropouts.
        </p>
      </div>
    );
  }

  const {
    feasible,
    bottleneck,
    validDrawCount,
    upperBound,
    countMode,
    forcedPairCount,
    deadEdgeCount,
    decompositionMode,
    ruleDamage,
    ruleDamageMode,
    candidateRules,
    rankingMode,
    restorableBy,
  } = analysis;

  return (
    <div className="card fade-in">
      <div className="spread" style={{ marginBottom: 12 }}>
        <div>
          <div className="card-label" style={{ marginBottom: 6 }}>
            Pre-draw math · blind counts only
          </div>
          <div className="row-wrap">
            <FeasibilityBadge feasible={feasible} />
            <span className="chip">{countModeLabel(countMode)}</span>
          </div>
        </div>
        <span className="tiny" style={{ maxWidth: 300 }}>
          Never includes a forced pair, selected draw, or receiver identity.
        </span>
      </div>

      {feasible === false && bottleneck ? (
        <div className="banner banner-danger" style={{ marginBottom: 14 }}>
          <div style={{ fontWeight: 700, marginBottom: 4 }}>No valid draw exists</div>
          <div>{bottleneck.message}</div>
          {bottleneck.violatingGivers !== null && bottleneck.availableRecipients !== null ? (
            <div className="tiny" style={{ color: "inherit", marginTop: 4 }}>
              Blind Hall bottleneck: {bottleneck.violatingGivers} givers share only{" "}
              {bottleneck.availableRecipients} allowed recipient{bottleneck.availableRecipients === 1 ? "" : "s"}.
            </div>
          ) : null}
          {restorableBy.length > 0 ? (
            <div style={{ marginTop: 10 }}>
              <div className="tiny" style={{ color: "inherit", fontWeight: 700 }}>
                Single change that restores a valid draw (highest remaining count first):
              </div>
              {restorableBy.map((r, idx) => (
                <div className="row-wrap" key={`${r.kind}-${r.label}-${idx}`} style={{ marginTop: 6 }}>
                  <span style={{ fontSize: 13 }}>
                    Remove <strong>{r.label}</strong>
                    {r.validDrawCount !== null
                      ? ` → ${formatNumber(r.validDrawCount)} valid draws`
                      : " → restores feasibility"}
                  </span>
                  <button
                    className="btn btn-sm btn-amber"
                    disabled={ruleBusy}
                    onClick={() => onRemoveRestorable(r)}
                  >
                    Remove rule
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <div className="tiny" style={{ color: "inherit", marginTop: 6 }}>
              No single rule removal restores a valid draw — add more members or loosen several rules.
            </div>
          )}
        </div>
      ) : null}

      <div className="stat-grid" style={{ marginBottom: 16 }}>
        <div className="stat">
          <div className="stat-value" style={{ color: "var(--pine-bright)" }}>
            {formatNumber(validDrawCount)}
          </div>
          <div className="stat-label">
            Valid draws {upperBound ? "· upper bound" : ""}
          </div>
        </div>
        <div className="stat">
          <div className="stat-value">{formatNumber(forcedPairCount)}</div>
          <div className="stat-label">Forced pairs (blind)</div>
        </div>
        <div className="stat">
          <div className="stat-value">{formatNumber(deadEdgeCount)}</div>
          <div className="stat-label">Dead edges</div>
        </div>
      </div>

      {forcedPairCount > 0 ? (
        <div className="banner banner-amber" style={{ marginBottom: 14 }}>
          <strong>Blind forced-pair warning:</strong> {formatNumber(forcedPairCount)} pairing
          {forcedPairCount === 1 ? " is" : "s are"} mathematically forced in every valid draw.
          Identities are withheld — the API never returns which pair is forced.
        </div>
      ) : null}
      {deadEdgeCount > 0 ? (
        <div className="banner" style={{ marginBottom: 14 }}>
          {formatNumber(deadEdgeCount)} allowed pairing{deadEdgeCount === 1 ? "" : "s"} can never
          appear in any valid draw (implicitly dead edges). Counts only.
        </div>
      ) : null}
      {upperBound ? (
        <div className="banner banner-amber" style={{ marginBottom: 14 }}>
          Upper bound: with “No mutual swaps” enabled, Ryser counts all valid bijections before the
          2-cycle filter. Exact constrained counting applies up to 8 members.
        </div>
      ) : null}
      {decompositionMode === "UNCONSTRAINED_2CYCLES" ? (
        <div className="banner" style={{ marginBottom: 14 }}>
          Forced/dead edge counts are lower bounds computed before the 2-cycle filter.
        </div>
      ) : null}

      <div className="grid-2" style={{ alignItems: "start" }}>
        <details className="card-soft">
          <summary
            style={{
              cursor: "pointer",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 8,
              fontWeight: 600,
            }}
          >
            <span className="card-label">
              Rule impact ({ruleDamage.length} active rule{ruleDamage.length === 1 ? "" : "s"})
            </span>
            <span className="chip">{rankingModeLabel(ruleDamageMode)}</span>
          </summary>
          <div style={{ marginTop: 8 }}>
            {ruleDamage.length === 0 ? (
              <div className="tiny">No active manual exclusions or year toggles yet.</div>
            ) : (
              ruleDamage.map((rule, idx) => (
                <div className="list-row" key={`${rule.kind}-${rule.label}-${idx}`}>
                  <span style={{ fontSize: 13.5 }}>
                    {rule.kind === "YEAR" ? <Badge tone="amber">YEAR</Badge> : <Badge>EXCLUDE</Badge>}{" "}
                    {rule.label}
                  </span>
                  <span className="tiny">
                    {rule.lostDraws !== null ? `−${formatNumber(rule.lostDraws)} draws` : "—"}
                  </span>
                </div>
              ))
            )}
          </div>
        </details>

        <details className="card-soft">
          <summary
            style={{
              cursor: "pointer",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 8,
              fontWeight: 600,
            }}
          >
            <span className="card-label">
              Suggested rules ({candidateRules.length} top pair{candidateRules.length === 1 ? "" : "s"})
            </span>
            <span className="chip">{rankingModeLabel(rankingMode)}</span>
          </summary>
          <div style={{ marginTop: 8 }}>
            {candidateRules.length === 0 ? (
              <div className="tiny">No candidate exclusions available (roster too small or all pairs blocked).</div>
            ) : (
              candidateRules.map((cand) => (
                <div className="list-row" key={`${cand.fromSub}->${cand.toSub}`}>
                  <span style={{ fontSize: 13.5 }}>
                    {cand.fromName} → {cand.toName}
                  </span>
                  <div className="row" style={{ gap: 8 }}>
                    <span className="tiny">
                      {cand.lostDraws !== null
                        ? `−${formatNumber(cand.lostDraws)} draws`
                        : cand.structuralScore !== undefined
                          ? `proxy score ${cand.structuralScore}`
                          : "—"}
                    </span>
                    <button
                      className="btn btn-ghost btn-sm"
                      disabled={ruleBusy}
                      onClick={() => onAddCandidate(cand.fromSub, cand.toSub)}
                    >
                      + Add rule
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </details>
      </div>
    </div>
  );
}
