import type { ReactNode } from "react";

export function Spinner() {
  return <span className="spinner" aria-label="Loading" />;
}

export function LoadingBlock({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="row muted" style={{ padding: "26px 0", justifyContent: "center" }}>
      <Spinner />
      <span>{label}</span>
    </div>
  );
}

export function ErrorBanner({ message }: { message: string | null | undefined }) {
  if (!message) return null;
  return (
    <div className="banner banner-danger" role="alert">
      {message}
    </div>
  );
}

export function SuccessBanner({ message }: { message: string | null | undefined }) {
  if (!message) return null;
  return (
    <div className="banner banner-pine" role="status">
      {message}
    </div>
  );
}

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "pine" | "amber" | "danger";
}) {
  const cls =
    tone === "pine"
      ? "badge badge-pine"
      : tone === "amber"
        ? "badge badge-amber"
        : tone === "danger"
          ? "badge badge-danger"
          : "badge";
  return <span className={cls}>{children}</span>;
}

export function StatusPill({ status }: { status: string }) {
  if (status === "DRAWN") return <span className="badge badge-pine status-dot">Draw locked</span>;
  if (status === "OPEN") return <span className="badge status-dot">Open</span>;
  return <span className="badge status-dot">{status}</span>;
}

export function FeasibilityBadge({ feasible }: { feasible: boolean | null }) {
  if (feasible === true) return <span className="badge badge-pine status-dot">Valid draw possible</span>;
  if (feasible === false) return <span className="badge badge-danger status-dot">Impossible</span>;
  return <span className="badge badge-amber status-dot">Undetermined</span>;
}

export function EmptyState({
  title,
  body,
  children,
}: {
  title: string;
  body?: string;
  children?: ReactNode;
}) {
  return (
    <div className="card" style={{ textAlign: "center", padding: "38px 22px" }}>
      <h3>{title}</h3>
      {body ? <p className="muted" style={{ margin: "8px auto 0", maxWidth: 520 }}>{body}</p> : null}
      {children ? <div style={{ marginTop: 18 }}>{children}</div> : null}
    </div>
  );
}

export function Modal({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  if (!open) return null;
  return (
    <div
      className="modal-overlay"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={onClose}
    >
      <div className="modal-panel fade-in" onClick={(e) => e.stopPropagation()}>
        <div className="spread" style={{ marginBottom: 16 }}>
          <h2 style={{ margin: 0, fontSize: 20, fontWeight: 600 }}>{title}</h2>
          <button className="btn btn-ghost btn-sm" onClick={onClose} type="button">
            Close
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat("en-IN").format(value);
}

export function formatInr(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `₹${new Intl.NumberFormat("en-IN").format(value)}`;
}

export function countModeLabel(mode: string | undefined): string {
  switch (mode) {
    case "EXACT_RYSER":
      return "Exact count (Ryser)";
    case "EXACT_BACKTRACK_2CYCLE":
      return "Exact count (2-cycle constrained)";
    case "UPPER_BOUND_RYSER_2CYCLE":
      return "Upper bound — before 2-cycle filter";
    case "STRUCTURAL_FALLBACK":
      return "Structural fallback (n > 14)";
    default:
      return mode || "—";
  }
}

export function rankingModeLabel(mode: string | undefined): string {
  switch (mode) {
    case "EXACT":
      return "exact";
    case "UPPER_BOUND":
      return "upper-bound deltas";
    case "STRUCTURAL":
      return "structural proxy";
    default:
      return mode || "—";
  }
}

export function eventLabel(eventType: string): string {
  switch (eventType) {
    case "DRAW":
      return "Lock & draw";
    case "REPAIR":
      return "Dropout repair";
    case "ARCHIVE":
      return "Archive run";
    default:
      return eventType;
  }
}

export function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}
