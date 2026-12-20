import { useEffect, useState } from "react";
import type { ExchangeView, MyWishlist } from "../lib/types";
import type { WorkspaceApi } from "../lib/workspaceApi";
import { friendlyError } from "../lib/api";
import { Badge, ErrorBanner, SuccessBanner, Spinner } from "../components/ui";

interface FormItem {
  title: string;
  priceInr: string;
  link: string;
}

interface WishlistViewProps {
  exchange: ExchangeView;
  api: WorkspaceApi;
  onSaved: (wishlist: MyWishlist) => void;
}

function toFormItems(wishlist: MyWishlist): FormItem[] {
  return wishlist.wishlistItems.map((item) => ({
    title: item.title || "",
    priceInr: item.priceInr !== undefined && item.priceInr !== null ? String(item.priceInr) : "",
    link: item.link || "",
  }));
}

export default function WishlistView({ exchange, api, onSaved }: WishlistViewProps) {
  const [items, setItems] = useState<FormItem[]>(() => toFormItems(exchange.myWishlist));
  const [city, setCity] = useState(exchange.myWishlist.city || "");
  const [shippingNote, setShippingNote] = useState(exchange.myWishlist.shippingNote || "");
  const [addressLine, setAddressLine] = useState(exchange.myWishlist.addressLine || "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  useEffect(() => {
    setItems(toFormItems(exchange.myWishlist));
    setCity(exchange.myWishlist.city || "");
    setShippingNote(exchange.myWishlist.shippingNote || "");
    setAddressLine(exchange.myWishlist.addressLine || "");
    setError(null);
    setSaved(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [exchange.mySub]);

  const updateItem = (index: number, patch: Partial<FormItem>) => {
    setItems((prev) => prev.map((it, i) => (i === index ? { ...it, ...patch } : it)));
  };

  const addItem = () => setItems((prev) => [...prev, { title: "", priceInr: "", link: "" }]);
  const removeItem = (index: number) => setItems((prev) => prev.filter((_, i) => i !== index));

  const handleSave = async () => {
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const cleaned = [];
      for (const item of items) {
        const title = item.title.trim();
        if (!title) throw new Error("Every wishlist item needs a title (or remove the empty row).");
        const out: { title: string; priceInr?: number; link?: string } = { title };
        if (item.priceInr.trim() !== "") {
          const price = Number(item.priceInr);
          if (!Number.isFinite(price) || price < 0 || !Number.isInteger(price)) {
            throw new Error(`“${title}” needs a whole-number INR price.`);
          }
          out.priceInr = price;
        }
        if (item.link.trim() !== "") out.link = item.link.trim();
        cleaned.push(out);
      }
      const res = await api<{ myWishlist: MyWishlist }>("/wishlist", {
        method: "PUT",
        body: {
          city: city.trim(),
          wishlistItems: cleaned,
          shippingNote: shippingNote.trim(),
          addressLine: addressLine.trim(),
        },
      });
      onSaved(res.myWishlist);
      setSaved("Wishlist saved.");
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid-2 fade-in" style={{ alignItems: "start" }}>
      <div className="card">
        <div className="spread" style={{ marginBottom: 10 }}>
          <div>
            <h3 className="font-display">My private wishlist</h3>
            <div className="tiny">A few ideas make your Secret Santa’s life easier.</div>
          </div>
          <Badge tone="pine">Only your Secret Santa sees this</Badge>
        </div>
        <div className="banner banner-pine" style={{ marginBottom: 14 }}>
          Wishlists, city and shipping details are never shown to the group — only the single
          friend who drew you can open this card.
        </div>
        <ErrorBanner message={error} />
        <SuccessBanner message={saved} />

        <div className="stack" style={{ gap: 12, marginTop: 12 }}>
          {items.length === 0 ? (
            <div className="tiny">No wishlist items yet. Add one below.</div>
          ) : (
            items.map((item, index) => (
              <div className="card-soft" key={index}>
                <div className="row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
                  <span className="card-label">Item {index + 1}</span>
                  <button className="btn btn-ghost btn-sm" onClick={() => removeItem(index)}>
                    Remove
                  </button>
                </div>
                <div className="stack" style={{ gap: 8 }}>
                  <input
                    className="input"
                    placeholder="Gift idea (e.g., Handmade ceramic mug)"
                    value={item.title}
                    onChange={(e) => updateItem(index, { title: e.target.value })}
                  />
                  <div className="row-wrap">
                    <input
                      className="input"
                      style={{ maxWidth: 160 }}
                      type="number"
                      min={0}
                      placeholder="Rough price ₹"
                      value={item.priceInr}
                      onChange={(e) => updateItem(index, { priceInr: e.target.value })}
                    />
                    <input
                      className="input"
                      style={{ flex: 1, minWidth: 200 }}
                      placeholder="Optional link"
                      value={item.link}
                      onChange={(e) => updateItem(index, { link: e.target.value })}
                    />
                  </div>
                </div>
              </div>
            ))
          )}
          <div>
            <button className="btn btn-sm" onClick={addItem}>
              + Add gift idea
            </button>
          </div>
        </div>
      </div>

      <div className="card">
        <h3 className="font-display" style={{ marginBottom: 10 }}>
          City & shipping note
        </h3>
        <div className="stack" style={{ gap: 12 }}>
          <div className="field">
            <label className="label" htmlFor="wishlist-city">
              Your city
            </label>
            <input
              id="wishlist-city"
              className="input"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="Delhi"
            />
          </div>
          <div className="field">
            <label className="label" htmlFor="wishlist-note">
              Shipping note
            </label>
            <textarea
              id="wishlist-note"
              className="textarea"
              value={shippingNote}
              onChange={(e) => setShippingNote(e.target.value)}
              placeholder="e.g., Leave at the front desk if I’m out."
            />
          </div>
          <div className="field">
            <label className="label" htmlFor="wishlist-address">
              Delivery address line
            </label>
            <input
              id="wishlist-address"
              className="input"
              value={addressLine}
              onChange={(e) => setAddressLine(e.target.value)}
              placeholder="Only visible to your Secret Santa"
            />
          </div>
          <div className="row" style={{ justifyContent: "flex-end" }}>
            <button className="btn btn-primary" onClick={handleSave} disabled={busy}>
              {busy ? <Spinner /> : null}
              {busy ? "Saving…" : "Save wishlist"}
            </button>
          </div>
          <div className="tiny">
            You can update this before or after the draw. Your receiver’s card always shows your
            latest note.
          </div>
        </div>
      </div>
    </div>
  );
}
