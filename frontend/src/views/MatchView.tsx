import { useCallback, useEffect, useState } from "react";
import { ApiRequestError, friendlyError } from "../lib/api";
import type { ExchangeView, MatchResponse } from "../lib/types";
import type { WorkspaceApi } from "../lib/workspaceApi";
import {
  Badge,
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
        body="The host hasn’t locked & drawn yet. When they do, only you will see who you drew, their city route, wishlist and shipping note — the host never sees this card."
      >
        <Badge tone="amber">Pre-draw — nothing to reveal yet</Badge>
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
        <div className="spread" style={{ marginBottom: 14 }}>
          <div className="eyebrow">Your Secret Santa match</div>
          <Badge tone="pine">Only you can see this card</Badge>
        </div>

        <div className="route-arrow">
          <span>{ownCity || "Your city"}</span>
          <span className="route-line" />
          <span style={{ color: "var(--amber-bright)" }}>{m.receiverDisplayName}</span>
        </div>
        <div className="row-wrap" style={{ marginTop: 10 }}>
          <span className="chip">FROM · {ownCity || "—"}</span>
          <span className="chip">TO · {receiverCity || "—"}</span>
          <span className="chip">DRAW v{m.drawVersion}</span>
          {m.reassigned ? <Badge tone="amber">REASSIGNED</Badge> : null}
        </div>

        <div className="row-wrap" style={{ marginTop: 16 }}>
          <Badge tone="amber">Budget cap {formatInr(match.budgetInr)}</Badge>
          <Badge>Ship by {match.shipByDate}</Badge>
        </div>
      </div>

      <div className="grid-2" style={{ alignItems: "start" }}>
        <div className="card">
          <div className="spread" style={{ marginBottom: 8 }}>
            <h3 className="font-display">{m.receiverDisplayName}’s wishlist</h3>
            <Badge tone="pine">Private</Badge>
          </div>
          {m.wishlistItems.length === 0 ? (
            <div className="tiny">
              {m.receiverDisplayName} hasn’t added any gift ideas yet. Check back before buying.
            </div>
          ) : (
            <div className="stack" style={{ gap: 8 }}>
              {m.wishlistItems.map((item, idx) => (
                <div className="card-soft" key={`${item.title}-${idx}`}>
                  <div className="spread">
                    <strong>{item.title}</strong>
                    {item.priceInr !== undefined && item.priceInr !== null ? (
                      <span className="badge badge-amber">{formatInr(item.priceInr)}</span>
                    ) : null}
                  </div>
                  {item.link ? (
                    <a
                      href={item.link}
                      target="_blank"
                      rel="noreferrer noopener"
                      style={{ color: "var(--pine-bright)", fontSize: 13, wordBreak: "break-all" }}
                    >
                      {item.link}
                    </a>
                  ) : null}
                </div>
              ))}
            </div>
          )}
          {m.shippingNote || m.addressLine ? (
            <div className="card-soft" style={{ marginTop: 12 }}>
              <div className="card-label" style={{ marginBottom: 4 }}>
                Shipping details
              </div>
              {m.shippingNote ? <div style={{ fontSize: 14 }}>{m.shippingNote}</div> : null}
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
            <div className="toggle-row" style={{ background: "transparent", padding: 0, border: "none" }}>
              <div>
                <div style={{ fontWeight: 700, fontSize: 15 }}>I bought my gift</div>
                <div className="tiny">
                  Locked assignments are protected during dropout repair — the engine will not
                  rewrite your edge if you’ve already bought.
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
              <div className="row tiny" style={{ marginTop: 10 }}>
                <Spinner /> Updating…
              </div>
            ) : null}
          </div>

          <details className="card" style={{ padding: 16 }}>
            <summary style={{ cursor: "pointer", fontWeight: 600 }}>
              Minimal disruption, not zero inference
            </summary>
            <p className="tiny" style={{ marginBottom: 0 }}>
              If someone drops out, the giver who was assigned to them may notice the change and
              could infer who the dropped member originally had. We disclose that honestly and never
              claim mathematically zero inference for an individual. The host and the group still
              never see any giver→receiver pair, and the blind audit feed stores counts only.
            </p>
          </details>

          <div className="card-soft tiny">
            Your match card is served only for your own caller identity. The API returns 403 for
            anyone else’s assignment and 404 before the draw.
          </div>
        </div>
      </div>
    </div>
  );
}
