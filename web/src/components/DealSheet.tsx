import { ArrowSquareOut, BookmarkSimple, Check, Copy, Export, HandCoins, Info, Sparkle, TrendDown, WarningOctagon, X } from "@phosphor-icons/react";
import { useCallback, useEffect, useState, type CSSProperties } from "react";
import { ago, askPrice, money, relistTitle, signalText, SITE_NAME, soldLinks, usTitle } from "../lib/format";
import { costs, expectedProfit, soldProfit, suggestedOffer, usdPerUnit } from "../lib/flip";
import type { ActionKind, FeedItem, Settings } from "../lib/types";
import { NumberInput } from "./NumberInput";
import { PhotoViewer } from "./PhotoViewer";
import { Sheet } from "./Sheet";
import { Tag } from "./Tag";

export type ActionExtra = { paid?: number | null };
export type FlipPatch = { paid?: number | null; sold_price?: number | null };

interface Props {
  item: FeedItem;
  settings: Settings | null;
  onClose: () => void;
  onAction: (item: FeedItem, action: ActionKind | null, extra?: ActionExtra) => void;
  /** Only where bought items are shown (Saved screen). */
  onFlip?: (item: FeedItem, patch: FlipPatch) => void;
}

const AI_SIGNALS = new Set(["ai_suspect", "ai_flaws"]);

/** "less 15%" with the default factor; once a search has sold data, say where the number comes from. */
function soldDiscount(factor: number | null | undefined): string {
  const f = factor ?? 0.85;
  const pct = Math.round((1 - f) * 100);
  const learned = Math.abs(f - 0.85) > 0.005;
  return (pct > 0 ? "less " + pct + "%" : "as asked") + (learned ? ", from what similar listings really sold for" : "");
}

export function DealSheet({ item, settings, onClose, onAction, onFlip }: Props) {
  const { fee, sellShip, buyShip, buyShipEstimated, buyerPaysShipping } = costs(item, settings);
  const hot = item.deal_score >= (settings?.alert_threshold ?? 70) && !item.signals.some((x) => x.startsWith("ai_"));
  const [why, setWhy] = useState(false);
  const photos = item.image_urls;
  const suspect = item.signals.includes("ai_suspect");
  const flawed = item.signals.includes("ai_flaws");
  const flags = item.ai?.red_flags?.filter(Boolean) ?? [];
  const offer = suggestedOffer(item);
  const [askPaid, setAskPaid] = useState(false);
  const [viewing, setViewing] = useState<number | null>(null);
  // A flip shows what it made (or is now expected to make, given what was paid), not the original estimate.
  const headProfit = item.action === "bought" ? (soldProfit(item, settings) ?? expectedProfit(item, settings)) : item.est_profit;
  const closeViewer = useCallback(() => setViewing(null), []);
  const platform = settings?.resale_platform === "poshmark" ? "Poshmark" : settings?.resale_platform === "depop" ? "Depop" : "eBay";

  return (
    <Sheet
      title={item.title}
      onClose={onClose}
      hideTitle
      actions={
        canShare && (
          <button className="icon-btn" onClick={() => share(item)} aria-label="Share this listing">
            <Export size={22} />
          </button>
        )
      }
    >
      {photos.length > 0 && (
        <div className="photos" aria-label={photos.length + " photos"}>
          {photos.map((src, i) => (
            <button key={src + i} type="button" onClick={() => setViewing(i)} aria-label={"Photo " + (i + 1) + " of " + photos.length + ", full screen"}>
              <img src={src} alt="" loading={i < 2 ? "eager" : "lazy"} />
            </button>
          ))}
        </div>
      )}
      {viewing !== null && <PhotoViewer photos={photos} start={viewing} onClose={closeViewer} />}

      <div style={{ display: "flex", gap: 12, alignItems: "flex-start", marginTop: 4 }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <h3 className="detail-title">{item.title}</h3>
          <p className="detail-price">
            <span className="num">{askPrice(item, { cents: (item.orig_price ?? item.price) % 1 !== 0 })}</span>
            {item.orig_price != null && <span className="num deal-usd">≈ {money(item.price)}</span>}
            {item.prev_price !== null && item.prev_price > item.price && <s className="num deal-was">{money(item.prev_price)}</s>}
            {headProfit !== null && (
              <span className={"detail-profit " + (headProfit >= 0 ? "gain" : "loss")}>
                <span className="num">{money(headProfit, { sign: true })}</span> {item.sold_price != null ? "made" : "profit"}
              </span>
            )}
          </p>
          <p className="deal-meta detail-meta" style={{ marginTop: 0 }}>
            <span className={"site site-" + item.site}>{SITE_NAME[item.site]}</span>
            <span>{item.search_label}</span>
            {item.size && <span>Size {item.size}</span>}
            <span>{item.listed_at ? "listed " + ago(item.listed_at) : "found " + ago(item.first_seen_at)}</span>
          </p>
        </div>
        <button
          className="tag-btn"
          style={{ marginTop: 18 }}
          onClick={() => setWhy((w) => !w)}
          aria-expanded={why}
          aria-label={"Deal score " + item.deal_score + ". What goes into it?"}
        >
          <Tag score={item.deal_score} hot={hot} size="lg" />
        </button>
      </div>

      {why && <ScoreWhy item={item} threshold={settings?.alert_threshold ?? 70} />}

      {(suspect || flawed) && (
        <div className={"callout " + (suspect ? "callout-bad" : "callout-warn")} role="note">
          <WarningOctagon size={22} weight="fill" />
          <div>
            <strong>{suspect ? "This may not be genuine" : "Flaws in the photos"}</strong>
            {flags.length > 0 ? (
              <ul>
                {flags.slice(0, 4).map((f) => (
                  <li key={f}>{f}</li>
                ))}
              </ul>
            ) : (
              <p>{item.ai_reason}</p>
            )}
            <p className="callout-foot">
              {suspect ? "Kept out of your alerts. Check the photos closely." : "Kept out of your alerts. Price the repair in before buying."}
            </p>
          </div>
        </div>
      )}

      {item.action === "bought" && onFlip && <FlipPanel item={item} settings={settings} onFlip={onFlip} />}

      <div className="ledger" aria-label="Profit estimate">
        <div className="ledger-row">
          <span>
            Likely resale
            {item.comp_sample ? (
              <span className="ledger-note">
                {(item.comp_basis === "listing"
                  ? "Typical asking price of " + item.comp_sample + " eBay listings for this same item, "
                  : item.comp_basis === "similar" && item.comp_word
                    ? "Typical asking price of " + item.comp_sample + " Poshmark listings that also say “" + item.comp_word + "”, "
                    : "Typical asking price of " + item.comp_sample + " similar " + (item.comp_source === "ebay" ? "eBay" : "Poshmark") + " listings, ") +
                  soldDiscount(item.comp_factor)}
              </span>
            ) : null}
            {item.comp_low != null && item.comp_high != null && item.comp_high > item.comp_low ? (
              <span className="ledger-note">
                Most go for {money(item.comp_low)} to {money(item.comp_high)}
              </span>
            ) : null}
          </span>
          <span className="num">{money(item.comp_price)}</span>
        </div>
        <div className="ledger-row">
          <span>
            Price
            {item.orig_price != null && (
              <span className="ledger-note">
                {askPrice(item, { cents: true })} at ${usdPerUnit(item).toFixed(2)} to the pound
              </span>
            )}
          </span>
          <span className="num">−{money(item.price, { cents: true })}</span>
        </div>
        <div className="ledger-row">
          <span>
            Shipping to you{buyShipEstimated ? <span className="muted"> (estimate)</span> : null}
          </span>
          <span className="num">−{money(buyShip, { cents: true })}</span>
        </div>
        <div className="ledger-row">
          <span>
            Shipping to your buyer{" "}
            <span className="muted">{buyerPaysShipping ? "(they pay it on " + platform + ")" : "(estimate)"}</span>
          </span>
          <span className="num">{buyerPaysShipping ? money(0, { cents: true }) : "−" + money(sellShip, { cents: true })}</span>
        </div>
        <div className="ledger-row">
          <span>
            {platform} fees <span className="muted">({fee}%)</span>
          </span>
          <span className="num">−{money(item.comp_price !== null ? (item.comp_price * fee) / 100 : null, { cents: true })}</span>
        </div>
        <div className="ledger-row total">
          <span style={{ fontWeight: 700 }}>Estimated profit</span>
          <span className={"num " + ((item.est_profit ?? 0) >= 0 ? "gain" : "loss")}>{money(item.est_profit, { sign: true })}</span>
        </div>
      </div>

      <p className="sold-check">
        <span>Check what it really sells for</span>
        {soldLinks(usTitle(item), item.search_brand).map((l) => (
          <a key={l.site} href={l.url} target="_blank" rel="noopener noreferrer">
            {l.site} sold <ArrowSquareOut size={14} />
          </a>
        ))}
      </p>

      {offer && item.action !== "bought" && (
        <div className="offer">
          <HandCoins size={22} />
          <p>
            Try offering <strong className="num">{offer.gbp != null ? "£" + offer.gbp : money(offer.offer)}</strong>
            {offer.gbp != null && <> (≈ {money(offer.offer)})</>}
            {offer.profit !== null && (
              <>
                {" "}
                and the profit becomes <strong className="num gain">{money(offer.profit, { sign: true })}</strong>
              </>
            )}
            <span className="offer-note">
              {item.site === "poshmark" ? "Every Poshmark listing takes offers." : "This seller takes offers."} Around 20% off is a
              normal opener.
            </span>
          </p>
        </div>
      )}

      {(item.ai_reason || item.signals.length > 0 || item.discount_pct !== null || item.ai?.condition) && (
        <ul className="reasons" aria-label="Why it was flagged">
          {item.ai_reason && !suspect && (
            <li>
              <Sparkle size={18} weight="fill" />
              <span>{item.ai_reason}</span>
            </li>
          )}
          {item.ai?.condition && !suspect && (
            <li>
              <Info size={18} />
              <span>
                Condition from the photos: {item.ai.condition.toLowerCase()}
                {!flawed && flags.length > 0 ? " (" + flags.join(", ").toLowerCase() + ")" : ""}
              </span>
            </li>
          )}
          {item.discount_pct !== null && (
            <li>
              <Info size={18} />
              <span>
                {item.discount_pct > 0
                  ? Math.round(item.discount_pct) + "% below what similar items sell for, shipping included"
                  : "Priced at or above what similar items sell for"}
              </span>
            </li>
          )}
          {item.prev_price !== null && item.prev_price > item.price && (
            <li>
              <TrendDown size={18} weight="bold" />
              <span>
                Cut from {money(item.prev_price, { cents: true })} to {money(item.price, { cents: true })}
                {item.price_dropped_at ? ", " + ago(item.price_dropped_at) : ""}. A seller who has cut once will often take an offer.
              </span>
            </li>
          )}
          {item.signals
            .filter((s) => !AI_SIGNALS.has(s) && s !== "price_drop")
            .map((s) => (
              <li key={s}>
                <Info size={18} />
                <span>{signalText(s)}</span>
              </li>
            ))}
        </ul>
      )}

      {item.description && <Description text={item.description} />}

      <div className="actions">
        <a className="btn btn-primary btn-block" href={item.url} target="_blank" rel="noopener noreferrer">
          Open on {SITE_NAME[item.site]} <ArrowSquareOut size={18} />
        </a>
        {item.action === "bought" ? (
          <button className="link-btn link-quiet" onClick={() => onAction(item, null)}>
            Didn't buy it after all? Remove from Bought
          </button>
        ) : askPaid ? (
          <PaidPrompt
            initial={Math.round((item.price + buyShip) * 100) / 100}
            onCancel={() => setAskPaid(false)}
            onSave={(paid) => {
              setAskPaid(false);
              onAction(item, "bought", { paid });
            }}
          />
        ) : (
          <div className="actions-row">
            <button
              className="btn"
              aria-pressed={item.action === "saved"}
              onClick={() => onAction(item, item.action === "saved" ? null : "saved")}
            >
              <BookmarkSimple size={18} weight={item.action === "saved" ? "fill" : "regular"} />
              {item.action === "saved" ? "Saved" : "Save"}
            </button>
            <button className="btn" onClick={() => setAskPaid(true)}>
              <Check size={18} weight="bold" />
              Bought
            </button>
            <button className="btn btn-danger" onClick={() => onAction(item, "dismissed")}>
              <X size={18} weight="bold" />
              Dismiss
            </button>
          </div>
        )}
      </div>
    </Sheet>
  );
}

function Description({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const long = text.length > 180;
  return (
    <div className="desc">
      <h4>Seller's description</h4>
      <p className={open || !long ? undefined : "clamp"}>{text}</p>
      {long && (
        <button className="link-btn" onClick={() => setOpen(!open)}>
          {open ? "Show less" : "Show all"}
        </button>
      )}
    </div>
  );
}

function PaidPrompt({ initial, onSave, onCancel }: { initial: number; onSave: (paid: number | null) => void; onCancel: () => void }) {
  const [paid, setPaid] = useState<number | null>(initial);
  return (
    <form
      className="paid-prompt"
      onSubmit={(e) => {
        e.preventDefault();
        onSave(paid);
      }}
    >
      <label htmlFor="paid">What did you pay, shipping included?</label>
      <div className="paid-row">
        <div className="input-money">
          <span>$</span>
          <NumberInput id="paid" className="input" value={paid} onChange={setPaid} autoFocus />
        </div>
        <button className="btn btn-primary" type="submit">
          Mark bought
        </button>
        <button className="icon-btn" type="button" aria-label="Cancel" onClick={onCancel}>
          <X size={20} />
        </button>
      </div>
    </form>
  );
}

/** Bought items: track what it cost and what it sold for. */
function FlipPanel({ item, settings, onFlip }: { item: FeedItem; settings: Settings | null; onFlip: (item: FeedItem, patch: FlipPatch) => void }) {
  const { buyShip, fee, sellShip } = costs(item, settings);
  const paid = item.paid ?? Math.round((item.price + buyShip) * 100) / 100;
  const [sold, setSold] = useState<number | null>(item.sold_price);
  const [editingPaid, setEditingPaid] = useState(false);
  const [paidDraft, setPaidDraft] = useState<number | null>(paid);
  useEffect(() => setSold(item.sold_price), [item.sold_price]);
  const profit = soldProfit(item, settings);
  const expected = expectedProfit(item, settings);

  return (
    <section className="flip" aria-label="Your flip">
      <div className="flip-head">
        <h4>Your flip</h4>
        <span className={"flip-status" + (item.sold_price != null ? " sold" : "")}>
          {item.sold_price != null ? "Sold " + ago(item.sold_at) : item.action_at ? "Bought " + ago(item.action_at) : "To sell"}
        </span>
      </div>
      <div className="flip-grid">
        <div>
          <span className="flip-label">Paid</span>
          {editingPaid ? (
            <form
              className="flip-inline"
              onSubmit={(e) => {
                e.preventDefault();
                setEditingPaid(false);
                onFlip(item, { paid: paidDraft });
              }}
            >
              <div className="input-money">
                <span>$</span>
                <NumberInput className="input" value={paidDraft} onChange={setPaidDraft} autoFocus aria-label="Paid" />
              </div>
              <button className="btn" type="submit">
                Save
              </button>
            </form>
          ) : (
            <button className="flip-value num" onClick={() => setEditingPaid(true)} aria-label={"Paid " + money(paid, { cents: true }) + ", edit"}>
              {money(paid, { cents: true })}
            </button>
          )}
        </div>
        <div>
          <span className="flip-label">{item.sold_price != null ? "Profit" : "Expected"}</span>
          <span className={"flip-value num " + ((profit ?? expected ?? 0) >= 0 ? "gain" : "loss")}>
            {money(profit ?? expected, { sign: true })}
          </span>
        </div>
      </div>
      {item.sold_price != null ? (
        <p className="flip-note">
          Sold for {money(item.sold_price, { cents: true })}, after {fee}% fees and {money(sellShip)} shipping.{" "}
          <button className="link-btn" onClick={() => onFlip(item, { sold_price: null })}>
            Not sold after all
          </button>
        </p>
      ) : (
        <form
          className="flip-inline"
          onSubmit={(e) => {
            e.preventDefault();
            if (sold != null && sold > 0) onFlip(item, { sold_price: sold });
          }}
        >
          <div className="input-money">
            <span>$</span>
            <NumberInput className="input" value={sold} onChange={setSold} placeholder="Sold for" aria-label="Sold for" />
          </div>
          <button className="btn" type="submit" disabled={sold == null || sold <= 0}>
            Mark sold
          </button>
        </form>
      )}
      {item.sold_price == null && <RelistTitle item={item} />}
    </section>
  );
}

/** A ready-made title for listing the flip, one tap to copy. */
function RelistTitle({ item }: { item: FeedItem }) {
  const title = relistTitle({ ...item, title: usTitle(item) });
  const [copied, setCopied] = useState(false);
  const copy = () =>
    navigator.clipboard
      ?.writeText(title)
      .then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 1800);
      })
      .catch(() => undefined);
  return (
    <div className="relist">
      <span className="flip-label">Title for your listing</span>
      <p>{title}</p>
      <button className="btn" type="button" onClick={copy} aria-live="polite">
        {copied ? <Check size={18} weight="bold" /> : <Copy size={18} />}
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

const canShare = typeof navigator !== "undefined" && "share" in navigator;

function share(item: FeedItem) {
  const price = askPrice(item);
  navigator
    .share({ title: item.title, text: `${item.title}, ${price} on ${SITE_NAME[item.site]}`, url: item.url })
    .catch(() => undefined); // cancelled
}

/** What makes up the score on the tag: the same weights the job uses (job/config.py: 40 / 20 / 25 / 15,
 * the first three rescaled to fill 100 when there's no photo check). */
function ScoreWhy({ item, threshold }: { item: FeedItem; threshold: number }) {
  const discount = Math.max(0, Math.min(100, ((item.discount_pct ?? 0) / 70) * 100));
  const profit = Math.max(0, Math.min(100, ((item.est_profit ?? 0) / 75) * 100));
  const w = (x: number) => Math.round(item.ai_score === null ? (x / 85) * 100 : x) + "%";
  const rows: [string, number, string][] = [
    ["Discount to resale", discount, w(40)],
    ["Profit in dollars", profit, w(20)],
    ["Seller signals", item.signal_score, w(25)],
  ];
  if (item.ai_score !== null) rows.push(["Photo check", item.ai_score, "15%"]);
  const capped = item.signals.includes("ai_suspect") ? 25 : item.signals.includes("ai_flaws") ? 60 : null;
  return (
    <div className="score-why">
      <dl>
        {rows.map(([label, v, w]) => (
          <div key={label}>
            <dt>
              {label} <span>{w}</span>
            </dt>
            <dd>
              <span className="bar" style={{ "--v": v / 100 } as CSSProperties} />
              <span className="num">{Math.round(v)}</span>
            </dd>
          </div>
        ))}
      </dl>
      <p>
        {capped !== null
          ? `Held at ${capped} because of what the photo check found. `
          : discount >= 100
            ? "70% or more under resale earns full marks. "
            : ""}
        You get an alert at {threshold} or above.
      </p>
    </div>
  );
}
