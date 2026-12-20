import { useCallback, useEffect, useState } from "react";
import { ApiRequestError, friendlyError } from "../lib/api";
import type { ExchangeView, MatchResponse } from "../lib/types";
import type { WorkspaceApi } from "../lib/workspaceApi";
import {
  EmptyState,
  ErrorBanner,
  LoadingBlock,
  Spinner,
  formatInr,
} from "../components/ui";

interface MatchViewProps {
  exchange: ExchangeView;
  api: WorkspaceApi;
  onRefresh: () => Promise<void>;
}

export default function MatchView({ exchange, api, onRefresh }: MatchViewProps) {
  const [match, setMatch] = useState<MatchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    setMissing(false);
    try {
      const res = await api<MatchResponse>("/my-match");
      setMatch(res);
    } catch (err) {
      if (err instanceof ApiRequestError && err.status === 404) {
        setMatch(null);
        setMissing(true);
      } else {
        setError(friendlyError(err));
      }
    } finally {
      setLoading(false);
    }
  }, [api]);

  useEffect(() => {
    if (exchange.status !== "DRAWN") {
      setMatch(null);
      setMissing(false);
      setError(null);
      return;
    }
    void load();
  }, [exchange.status, exchange.drawVersion, exchange.mySub, load]);

  const toggleBought = async () => {
    if (!match) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api<{ giftBought: boolean; boughtCount: number }>("/gift-bought", {
        method: "PUT",
        body: { bought: !match.match.giftBought },
      });
      setMatch((prev) =>
        prev ? { ...prev, match: { ...prev.match, giftBought: res.giftBought } } : prev,
      );
      await onRefresh();
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusy(false);
    }
  };

  if (exchange.status !== "DRAWN") {
    return (
      <EmptyState
        title="Your match card is sealed"
        body="The host hasn’t locked and drawn yet. When they do, only you will see who you drew, their city route, wishlist and shipping note — the host never sees this card."
      >
        <span className="badge status-dot">Pre-draw</span>
      </EmptyState>
    );
  }

  if (loading && !match) return <LoadingBlock label="Opening your private match card…" />;
  if (error && !match) return <ErrorBanner message={error} />;
  if (missing || !match) {
    return (
      <EmptyState
        title="No match card available"
        body="Your membership may have changed after the draw. Ask the host if you expected a match."
      />
    );
  }

  const ownMember = exchange.members.find((m) => m.sub === exchange.mySub);
  const ownCity = ownMember?.city || "";
  const receiverCity = match.match.receiverCity || "";
  const m = match.match;

  return (
    <div className="stack fade-in">
      <ErrorBanner message={error} />
      {m.reassigned ? (
        <div className="banner banner-amber">
          <strong>You were reassigned after a dropout.</strong> Draw version {m.drawVersion}. Your
          “I bought my gift” lock was cleared because your assignment changed — please check the
          new receiver’s wishlist before buying.
        </div>
      ) : null}

      <div className="card match-card">
        <div className="spread" style={{ marginBottom: 4 }}>
          <div className="eyebrow">Your match</div>
          <span className="badge badge-pine">Only you can see this card</span>
        </div>

        <div className="route-arrow">
          <span>{ownCity || "Your city"}</span>
          <span className="route-line" />
          <span>{m.receiverDisplayName}</span>
        </div>
        <div className="row-wrap" style={{ gap: 16 }}>
          <span className="chip">
            {ownCity || "—"} → {receiverCity || "—"}
          </span>
          <span className="chip">Draw v{m.drawVersion}</span>
          {m.reassigned ? <span className="badge badge-amber">Reassigned</span> : null}
        </div>

        <div className="row-wrap" style={{ marginTop: 16, gap: 16 }}>
          <span className="badge">Budget cap {formatInr(match.budgetInr)}</span>
          <span className="badge">Ship by {match.shipByDate}</span>
        </div>
      </div>

      <div className="grid-2" style={{ alignItems: "start" }}>
        <div className="card">
          <div className="spread" style={{ marginBottom: 4 }}>
            <h3>{m.receiverDisplayName}’s wishlist</h3>
            <span className="badge">Private</span>
          </div>
          {m.wishlistItems.length === 0 ? (
            <div className="tiny" style={{ marginTop: 8 }}>
              {m.receiverDisplayName} hasn’t added any gift ideas yet. Check back before buying.
            </div>
          ) : (
            <div>
              {m.wishlistItems.map((item, idx) => (
                <div className="wish-item" key={`${item.title}-${idx}`}>
                  <div>
                    <div style={{ fontWeight: 500 }}>{item.title}</div>
                    {item.link ? (
                      <a href={item.link} target="_blank" rel="noreferrer noopener">
                        {item.link}
                      </a>
                    ) : null}
                  </div>
                  {item.priceInr !== undefined && item.priceInr !== null ? (
                    <span className="mono tiny">{formatInr(item.priceInr)}</span>
                  ) : null}
                </div>
              ))}
            </div>
          )}
          {m.shippingNote || m.addressLine ? (
            <div className="wish-note">
              <div className="card-label" style={{ marginBottom: 4 }}>
                Shipping details
              </div>
              {m.shippingNote ? <div style={{ fontSize: 15 }}>{m.shippingNote}</div> : null}
              {m.addressLine ? (
                <div className="tiny" style={{ marginTop: 4 }}>
                  {m.addressLine}
                </div>
              ) : null}
            </div>
          ) : null}
        </div>

        <div className="stack">
          <div className="card">
            <div className="toggle-row" style={{ borderTop: "none", paddingTop: 0 }}>
              <div>
                <div style={{ fontWeight: 500, fontSize: 15 }}>I bought my gift</div>
                <div className="tiny">
                  Locked assignments survive dropout repair — the engine will not rewrite your edge
                  if you have already bought.
                </div>
              </div>
              <button
                type="button"
                className="switch"
                data-on={m.giftBought}
                disabled={busy}
                aria-label="Toggle gift bought"
                onClick={toggleBought}
              />
            </div>
            {busy ? (
              <div className="row tiny" style={{ marginTop: 12 }}>
                <Spinner /> Updating…
              </div>
            ) : null}
          </div>

          <details className="card" style={{ padding: "16px 20px" }}>
            <summary style={{ cursor: "pointer", fontWeight: 500, fontSize: 14 }}>
              Minimal disruption, not zero inference
            </summary>
            <p className="tiny" style={{ margin: "8px 0 0" }}>
              If someone drops out, the giver who was assigned to them may notice the change and
              could infer who the dropped member originally had. We disclose that honestly and never
              claim mathematically zero inference for an individual. The host and the group still
              never see any giver-to-receiver pair, and the blind audit feed stores counts only.
            </p>
          </details>

          <div className="tiny" style={{ padding: "0 4px" }}>
            Your match card is served only to your own identity. Anyone else gets 403; before the
            draw, 404.
          </div>
        </div>
      </div>
    </div>
  );
}
