import { rupees } from "./money";
import { Catalogue } from "./Catalogue";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ClipboardCheck,
  Truck,
  PackagePlus,
  TriangleAlert,
} from "lucide-react";
import "./clinical.css";
import { deferralRisk, formatDate } from "./reminders";

type Save = (path: string, payload: object, message: string) => Promise<void>;
type Offer = {
  id: number;
  cycle: number;
  sku: string;
  quantity: number;
  quoted: number;
  window_name: string;
  status: string;
  depletion: string;
};

// Reuse a request key if the connection drops before the response arrives.
function useRequestKey() {
  const previous = useRef<{ body: string; key: string } | null>(null);
  return (payload: object) => {
    const body = JSON.stringify(payload);
    if (previous.current?.body !== body) {
      previous.current = { body, key: crypto.randomUUID() };
    }
    return { ...payload, key: previous.current.key };
  };
}

export function AssistedChoices({
  person,
  items,
  today,
  fees = 0,
  virtualFinance = false,
  save,
}: {
  person: {
    id: number;
    consent: string;
    messaging: boolean;
    version: number;
    language: string;
  };
  items: Offer[];
  today?: string;
  fees?: number;
  virtualFinance?: boolean;
  save: Save;
}) {
  const [op, choose] = useState("");
  const [selection, select] = useState("");
  const [evidence, setEvidence] = useState("");
  const [reminders, setReminders] = useState(false);
  const request = useRequestKey();
  const pending = person.consent === "Pending";
  const offers = items.filter((x) => x.status === "Offered");
  const offer = offers.find((x) => String(x.id) === selection) ?? offers[0];
  const refill = ["confirm", "skip", "decline_item"].includes(op);
  const terms = offer
    ? `${offer.quantity} pack(s) of ${offer.sku}. Medicine ${rupees(offer.quantity * offer.quoted * 100)}, fees ${rupees(fees)}, total ${rupees(offer.quantity * offer.quoted * 100 + fees)}. ${offer.window_name} delivery.`
    : "";
  const skipRisk =
    op === "skip" && offer && today
      ? deferralRisk(today, offer.depletion)
      : null;
  const skipCaveat =
    skipRisk?.afterRunOut && offer
      ? ` The next reminder would be ${formatDate(skipRisk.nextReminder)}, ${skipRisk.daysAfterRunOut} days after the estimated run-out on ${formatDate(offer.depletion)}. The patient may run out before then.`
      : "";
  const choices = pending
    ? [
        ["consent", "Agree to sharing"],
        ["decline", "Decline sharing"],
      ]
    : [
        ...(offers.length
          ? [
              ["confirm", "Confirm refill"],
              ["skip", "Skip this offer"],
              ["decline_item", "Decline this refill item"],
            ]
          : []),
        [
          "messaging",
          person.messaging
            ? "Stop optional messages"
            : "Allow optional messages",
        ],
        ["withdraw", "Withdraw consent"],
      ];
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fields = new FormData(e.currentTarget);
    const messaging =
      op === "messaging" ? !person.messaging : fields.has("messaging");
    const choice = choices.find(([id]) => id === op);
    if (!choice || (refill && !offer)) return;
    const cod =
      virtualFinance && op === "confirm" && fields.get("payment") === "cod";
    const summary = refill
      ? terms +
        skipCaveat +
        (cod ? " Debit the virtual wallet at handover." : "")
      : op === "consent"
        ? messaging
          ? "Optional messages allowed."
          : "Optional messages off."
        : "";
    if (!confirm(`Record “${choice[1]}” for patient #${person.id}? ${summary}`))
      return;
    void save(
      "control/assisted/" + person.id,
      request({
        op,
        version: person.version,
        evidence: fields.get("evidence"),
        confirmed: fields.has("confirmed"),
        ...(cod
          ? { cod_total_paise: offer.quantity * offer.quoted * 100 + fees }
          : {}),
        ...(refill ? { item: offer.id, cycle: offer.cycle } : {}),
        ...(["messaging", "consent"].includes(op) ? { messaging } : {}),
      }),
      "Patient choice recorded.",
    );
  }

  return (
    <details className="assisted">
      <summary>
        <ClipboardCheck aria-hidden="true" />
        Record patient choice
      </summary>
      <p>
        Ask the patient directly. Explain their options in {person.language}.
        Silence does not count as consent.
      </p>
      {pending && (
        <>
          <p>
            <b>Notice v2.</b> The clinic and its partner pharmacy will store and
            review the prescription to arrange refills and delivery. Messages
            are optional. The patient can withdraw consent through the clinic.
          </p>
          {person.language === "Kannada" && (
            <p lang="kn">
              ನಿಮ್ಮ ಪ್ರಿಸ್ಕ್ರಿಪ್ಷನ್ ಅನ್ನು ಕ್ಲಿನಿಕ್ ಮತ್ತು ಔಷಧಾಲಯದೊಂದಿಗೆ ಹಂಚಿಕೊಳ್ಳಲು ಒಪ್ಪುತ್ತೀರಾ?
              ಸಂದೇಶಗಳನ್ನು ಪಡೆಯುವುದು ಐಚ್ಛಿಕ. ನೀವು ಯಾವಾಗ ಬೇಕಾದರೂ ಸಮ್ಮತಿಯನ್ನು ಹಿಂಪಡೆಯಬಹುದು.
            </p>
          )}
        </>
      )}
      <form onSubmit={submit}>
        <label>
          How did the patient respond?
          <select
            name="evidence"
            required
            value={evidence}
            onChange={(e) => setEvidence(e.target.value)}
          >
            <option value="" disabled>
              Choose a method
            </option>
            <option value="in_person">In person</option>
            {!pending && (
              <option value="verified_call">Call to the verified number</option>
            )}
          </select>
        </label>
        <label>
          Patient choice
          <select
            name="op"
            value={op}
            required
            onChange={(e) => {
              choose(e.target.value);
              setReminders(false);
            }}
          >
            <option value="" disabled>
              Choose a response
            </option>
            {choices.map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {refill && offer && (
          <>
            <label>
              Offered refill
              <select
                name="item"
                value={offer.id}
                onChange={(e) => select(e.target.value)}
              >
                {offers.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.sku}
                  </option>
                ))}
              </select>
            </label>
            <p role="status" className="problem">
              {terms}
            </p>
          </>
        )}
        {virtualFinance && op === "confirm" && (
          <label>
            Patient’s payment choice
            <select name="payment" defaultValue="" required>
              <option value="" disabled>
                Choose with the patient
              </option>
              <option value="cod">
                Virtual wallet debit at handover (no patient sign-in)
              </option>
              <option value="online">
                Patient signs in to pay or choose a method
              </option>
            </select>
          </label>
        )}
        {op === "withdraw" && (
          <p className="problem">
            This stops future refills and messages. The pharmacy will review
            orders already packed or in transit.
          </p>
        )}
        {op === "skip" && (
          <p className="problem" role="status">
            No order will be placed.{" "}
            {skipRisk && offer
              ? skipRisk.afterRunOut
                ? `The next reminder would be ${formatDate(skipRisk.nextReminder)}, ${skipRisk.daysAfterRunOut} days after the estimated run-out on ${formatDate(offer.depletion)}. The patient may run out before the next reminder. Consider confirming now or explaining how to get help earlier.`
                : `The next reminder would be ${formatDate(skipRisk.nextReminder)}; the estimated run-out is ${formatDate(offer.depletion)}. MedLoop will check this refill again in seven days if the prescription is still valid.`
              : "MedLoop will check this refill again in seven days if the prescription is still valid."}
          </p>
        )}
        {op === "decline_item" && (
          <p className="problem">
            Stop future offers for this item. This leaves the patient’s other
            refills unchanged.
          </p>
        )}
        {op === "messaging" && person.messaging && (
          <p className="problem">
            This also stops delivery updates. Each channel requires fresh
            permission to resume.
          </p>
        )}
        {op === "consent" && (
          <label className="choice">
            <input
              type="checkbox"
              name="messaging"
              checked={reminders}
              onChange={(e) => setReminders(e.target.checked)}
            />
            The patient also requested optional reminders and updates.
          </label>
        )}
        <label className="choice">
          <input
            key={[op, selection, evidence, reminders].join("-")}
            type="checkbox"
            name="confirmed"
            required
          />
          I verified the patient’s identity, explained the terms and heard their
          decision.
        </label>
        <button>Save patient choice</button>
      </form>
    </details>
  );
}

export function CourierAssignment({
  parcel,
  save,
}: {
  parcel: { ref: string; state: string; carrier?: string; shipment?: string };
  save: Save;
}) {
  if (parcel.carrier)
    return (
      <p className="assigned-carrier">
        <b>Courier</b> {parcel.carrier} · {parcel.shipment}
      </p>
    );
  if (parcel.state !== "Packed") return null;
  return (
    <details className="carrier">
      <summary>
        <Truck aria-hidden="true" />
        Assign courier
      </summary>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const data = Object.fromEntries(new FormData(e.currentTarget));
          if (
            confirm(
              `Assign ${parcel.ref} to ${data.carrier} with shipment reference ${data.shipment}?`,
            )
          )
            void save(
              "control/shipment/" + parcel.ref,
              data,
              "Courier assigned.",
            );
        }}
      >
        <label>
          Courier service
          <input
            name="carrier"
            minLength={2}
            maxLength={48}
            pattern="[A-Za-z0-9 _\-]+"
            required
          />
        </label>
        <label>
          Shipment reference
          <input
            name="shipment"
            minLength={3}
            maxLength={64}
            pattern="[A-Za-z0-9_\-]+"
            required
          />
        </label>
        <small>
          Use the courier’s reference. Keep names, phone numbers and addresses
          out of these fields.
        </small>
        <button>Save assignment</button>
      </form>
    </details>
  );
}

type Lot = {
  batch: string;
  expiry: string;
  available: number;
  expired: boolean;
};
type Stock = {
  sku: string;
  price: number;
  name?: string;
  pack_size?: number;
  unit?: string;
  active?: boolean;
  revision?: number;
  qty: number;
  minimum: number;
  usable: number;
  lots: Lot[];
};

function AdjustStock({ stock, save }: { stock: Stock; save: Save }) {
  const [reason, setReason] = useState(
    stock.qty === 0 && !stock.lots.length ? "initial" : "receipt",
  );
  const [batch, setBatch] = useState("");
  const [direction, setDirection] = useState("add");
  const request = useRequestKey();
  const selected = stock.lots.find((x) => x.batch === batch);
  const unbatched =
    stock.qty - stock.lots.reduce((sum, lot) => sum + lot.available, 0);
  const opening = reason === "opening";
  const increase =
    opening ||
    reason === "receipt" ||
    reason === "initial" ||
    (reason === "count" && direction === "add");
  const allowed = stock.lots.filter((x) =>
    increase
      ? opening || !x.expired
      : x.available > 0 && (reason !== "expiry" || x.expired),
  );
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const delta = Number(form.get("packs")) * (increase ? 1 : -1);
    const minimum = Number(form.get("minimum"));
    const expiry = form.get("expiry");
    if (
      !confirm(
        `${opening ? "Assign existing" : increase ? "Add" : "Remove"} ${Math.abs(delta)} pack(s) of ${stock.sku}, batch ${batch}, expiry ${expiry}? Low stock threshold ${minimum}.`,
      )
    )
      return;
    void save(
      "control/inventory",
      request({ sku: stock.sku, batch, expiry, reason, minimum, delta }),
      "Stock movement recorded.",
    );
  }
  return (
    <details className="movement">
      <summary>
        <PackagePlus aria-hidden="true" />
        Record stock movement
      </summary>
      {unbatched > 0 && (
        <p className="problem">
          Finish unbatched reservations, then record the {unbatched} existing
          packs as an opening lot. This leaves the total unchanged.
        </p>
      )}
      <form onSubmit={submit}>
        <label>
          Reason
          <select
            name="reason"
            value={reason}
            onChange={(e) => {
              setReason(e.target.value);
              setBatch("");
              setDirection("add");
            }}
          >
            {stock.qty === 0 && !stock.lots.length && (
              <option value="initial">Opening inventory</option>
            )}
            {unbatched > 0 && (
              <option value="opening">Reconcile existing opening lot</option>
            )}
            <option value="receipt">Receipt</option>
            <option value="count">Stock count correction</option>
            <option value="damage">Damaged packs</option>
            <option value="expiry">Expired packs</option>
          </select>
        </label>
        {reason === "count" && (
          <label>
            Correction
            <select
              value={direction}
              onChange={(e) => {
                setDirection(e.target.value);
                setBatch("");
              }}
            >
              <option value="add">Add missing packs</option>
              <option value="remove">Remove excess packs</option>
            </select>
          </label>
        )}
        {increase ? (
          <label>
            Batch number
            <input
              name="batch"
              value={batch}
              onChange={(e) => setBatch(e.target.value)}
              required
              maxLength={48}
              list={"lots-" + stock.sku}
              pattern="[A-Za-z0-9._\/\-]+"
            />
            <datalist id={"lots-" + stock.sku}>
              {allowed.map((l) => (
                <option key={l.batch} value={l.batch} />
              ))}
            </datalist>
          </label>
        ) : (
          <label>
            Batch number
            <select
              name="batch"
              required
              value={batch}
              onChange={(e) => setBatch(e.target.value)}
            >
              <option disabled value="">
                {allowed.length ? "Choose a batch" : "No eligible batches"}
              </option>
              {allowed.map((l) => (
                <option key={l.batch} value={l.batch}>
                  {l.batch} · {l.available} packs
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          Batch expiry
          <input
            key={selected?.batch ?? "new"}
            name="expiry"
            type="date"
            defaultValue={selected?.expiry}
            readOnly={!!selected}
            required
          />
        </label>
        <label>
          Packs to {opening ? "assign" : increase ? "add" : "remove"}
          <input
            name="packs"
            type="number"
            required
            min={1}
            max={
              increase
                ? 100000
                : Math.min(100000, selected?.available ?? 100000)
            }
          />
        </label>
        <label>
          Low stock threshold
          <input
            name="minimum"
            type="number"
            required
            min={0}
            max={10000}
            defaultValue={stock.minimum}
          />
        </label>
        <button disabled={!increase && !allowed.length}>Save movement</button>
      </form>
    </details>
  );
}

type Movement = {
  id: string;
  batch: string;
  delta: number;
  reason: string;
  actor: string;
  recorded: string;
};

function StockHistory({
  sku,
  api,
  revision,
}: {
  sku: string;
  api: (path: string) => Promise<unknown>;
  revision: unknown;
}) {
  const [rows, setRows] = useState<Movement[]>([]);
  const [offset, page] = useState(0);
  const [open, show] = useState(false);
  const [error, fail] = useState("");
  useEffect(() => {
    if (!open) return undefined;
    let active = true;
    fail("");
    api(
      "control/inventory/" +
        encodeURIComponent(sku) +
        "/history?offset=" +
        offset,
    )
      .then((result) => {
        if (active) setRows(result as Movement[]);
      })
      .catch(() => {
        if (active)
          fail("Could not load stock history. Refresh and try again.");
      });
    return () => {
      active = false;
    };
  }, [api, sku, offset, revision, open]);
  return (
    <details onToggle={(e) => show(e.currentTarget.open)}>
      <summary>Stock movement history</summary>
      {error ? (
        <p role="alert">{error}</p>
      ) : (
        <>
          {!rows.length && <p>No movements on this page.</p>}
          <ol>
            {rows.map((row) => (
              <li key={row.id}>
                <time>{new Date(row.recorded).toLocaleString()}</time>
                {" / "}
                {row.batch} / {row.delta > 0 ? "+" : ""}
                {row.delta} packs / {row.reason} / {row.actor}
              </li>
            ))}
          </ol>
          <div className="row">
            <button
              className="light"
              disabled={!offset}
              onClick={() => page(offset - 50)}
            >
              Previous movements
            </button>
            <button
              className="light"
              disabled={rows.length < 50}
              onClick={() => page(offset + 50)}
            >
              Older movements
            </button>
          </div>
        </>
      )}
    </details>
  );
}

export function Inventory({
  api,
  save,
  revision,
}: {
  api: (path: string) => Promise<Stock[]>;
  save: Save;
  revision: unknown;
}) {
  const [rows, setRows] = useState<Stock[]>();
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [lowOnly, filterLow] = useState(false);
  const [search, setSearch] = useState("");
  const [offset, page] = useState(0);
  useEffect(() => {
    let active = true;
    setError("");
    setRows(undefined);
    api(
      "control/inventory?offset=" +
        offset +
        "&q=" +
        encodeURIComponent(search) +
        "&low=" +
        lowOnly,
    )
      .then((result) => {
        if (active) setRows(result);
      })
      .catch(() => {
        if (active)
          setError(
            "Could not load inventory. Check your connection and select Refresh.",
          );
      });
    return () => {
      active = false;
    };
  }, [api, revision, offset, search, lowOnly]);
  if (error) return <p role="alert">{error}</p>;
  if (!rows) return <p role="status">Loading batches…</p>;
  const results = rows;
  return (
    <section className="inventory" aria-label="Batch inventory">
      <Catalogue rows={rows} save={save} />
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          page(0);
          setSearch(query.trim());
        }}
      >
        <label>
          Find a stock code or batch
          <input
            value={query}
            type="search"
            maxLength={140}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <label className="choice">
          <input
            type="checkbox"
            checked={lowOnly}
            onChange={(e) => {
              page(0);
              filterLow(e.target.checked);
            }}
          />
          Low stock only
        </label>
        <button>Search inventory</button>
      </form>
      {!results.length && (
        <p role="status">
          No matches. Try a different stock code or clear the filters.
        </p>
      )}
      {results.map((row) => {
        const unbatched =
          row.qty - row.lots.reduce((total, lot) => total + lot.available, 0);
        return (
          <article key={row.sku}>
            <div className="row">
              <h2>
                {row.name || row.sku}
                {row.name && <small> / {row.sku}</small>}
              </h2>
              {row.usable <= row.minimum && (
                <span className="tag">
                  <TriangleAlert aria-hidden="true" />
                  Low stock
                </span>
              )}
            </div>
            <p>
              <b>{row.usable} available</b> · {row.qty} on hand · ₹{row.price}{" "}
              each · Low at {row.minimum}
            </p>
            {row.lots.length > 0 && (
              <>
                <table>
                  <caption>Batch details for {row.sku}</caption>
                  <thead>
                    <tr>
                      <th scope="col">Batch</th>
                      <th scope="col">Expiry</th>
                      <th scope="col">Packs</th>
                    </tr>
                  </thead>
                  <tbody>
                    {row.lots.map((lot) => (
                      <tr key={lot.batch}>
                        <th scope="row">{lot.batch}</th>
                        <td>
                          {lot.expiry}
                          {lot.expired && <strong>Expired</strong>}
                        </td>
                        <td>{lot.available}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {unbatched > 0 && (
                  <p>{unbatched} unbatched packs excluded from reservations.</p>
                )}
              </>
            )}
            <AdjustStock stock={row} save={save} />
            <StockHistory sku={row.sku} api={api} revision={revision} />
          </article>
        );
      })}
      <div className="row">
        <button
          className="light"
          disabled={!offset}
          onClick={() => page(offset - 100)}
        >
          Previous medicines
        </button>
        <span>Page {offset / 100 + 1}</span>
        <button
          className="light"
          disabled={rows.length < 100}
          onClick={() => page(offset + 100)}
        >
          Next medicines
        </button>
      </div>
    </section>
  );
}
