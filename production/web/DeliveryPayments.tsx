import React, { useEffect, useRef, useState } from "react";
import qrcode from "qrcode-generator";

type Api = (path: string, body?: object) => Promise<any>;
type Quote = {
  token?: string;
  state: "pending" | "paid" | "applied" | "closed" | "expired" | "refunded";
  amount_paise: number;
  packs: number;
};
const states = {
  pending: "Waiting for payment",
  paid: "Payment confirmed",
  applied: "Payment recorded at handover",
  closed: "Payment link closed",
  expired: "Payment link expired",
  refunded: "Simulated payment reversed",
};
const rupees = (paise: number) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(
    paise / 100,
  );

export function Code({ url }: { url: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const qr = qrcode(0, "M");
    qr.addData(url);
    qr.make();
    const node = canvas.current;
    const side = qr.getModuleCount();
    node.width = node.height = (side + 8) * 4;
    const ctx = node.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, node.width, node.height);
    ctx.fillStyle = "#111";
    for (let row = 0; row < side; row++) {
      for (let col = 0; col < side; col++) {
        if (qr.isDark(row, col))
          ctx.fillRect((col + 4) * 4, (row + 4) * 4, 4, 4);
      }
    }
  }, [url]);
  return (
    <canvas
      className="payment-qr"
      ref={canvas}
      aria-label="Training payment QR code"
    />
  );
}

export function DispatchPayment({
  reference,
  packs,
  api,
}: {
  reference: string;
  packs: number;
  api: Api;
}) {
  const [open, show] = useState(false);
  const [quote, update] = useState<Quote | null>(null);
  const [error, fail] = useState("");
  const [busy, working] = useState(false);
  const path = "delivery-payment/order/" + reference;
  useEffect(() => {
    if (!open) return undefined;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const refresh = async () => {
      if (!busy) {
        try {
          const next = await api(path);
          if (active) update(next);
        } catch (e) {
          if (active) fail(e.message);
        }
      }
      if (active) timer = setTimeout(refresh, 2500);
    };
    void refresh();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [api, busy, open, path]);
  const url =
    quote?.token && location.origin + "/#training-payment/" + quote.token;
  return (
    <details
      className="delivery-payment"
      onToggle={(e) => show(e.currentTarget.open)}
    >
      <summary>QR payment on delivery</summary>
      <p>Training checkout. The patient pays the pharmacy in a simulation.</p>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {quote && (
        <p role="status">
          {states[quote.state]} · {rupees(quote.amount_paise)} · {quote.packs}{" "}
          pack(s)
        </p>
      )}
      {(!quote || ["pending", "expired"].includes(quote.state)) && (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const counted = Number(new FormData(e.currentTarget).get("packs"));
            working(true);
            fail("");
            try {
              update(await api(path, { packs: counted }));
            } catch (e) {
              fail(e.message);
            } finally {
              working(false);
            }
          }}
        >
          <label>
            Packs being handed over
            <select name="packs" defaultValue={packs}>
              {Array.from({ length: packs }, (_, i) => (
                <option key={i} value={i + 1}>
                  {i + 1} {i === 0 ? "pack" : "packs"}
                </option>
              ))}
            </select>
          </label>
          <button disabled={busy}>
            {quote ? "Update payment QR" : "Generate payment QR"}
          </button>
        </form>
      )}
      {quote?.state === "pending" && url && (
        <>
          <Code url={url} />
          <p>
            Scan from a device that can reach this MedLoop address, or open the
            training checkout on this computer.
          </p>
          <a href={url} target="_blank" rel="noreferrer">
            Open training checkout
          </a>
        </>
      )}
    </details>
  );
}

export function TrainingCheckout({ token, api }: { token: string; api: Api }) {
  const [quote, update] = useState<Quote | null>(null);
  const [error, fail] = useState("");
  const [busy, working] = useState(false);
  const path = "delivery-payment/checkout/" + token;
  useEffect(() => {
    let active = true;
    api(path)
      .then((next) => active && update(next))
      .catch((e) => active && fail(e.message));
    return () => {
      active = false;
    };
  }, [api, path]);
  return (
    <main className="wrap section">
      <section className="panel delivery-payment">
        <h1>Training pharmacy checkout</h1>
        <p>This exercise uses simulated UPI. No bank details are needed.</p>
        {error && (
          <p role="alert" className="problem">
            {error}
          </p>
        )}
        {quote && (
          <>
            <p>
              {rupees(quote.amount_paise)} for {quote.packs}{" "}
              {quote.packs === 1 ? "pack" : "packs"}
            </p>
            <p role="status">{states[quote.state]}</p>
            {quote.state === "pending" && (
              <button
                disabled={busy}
                onClick={async () => {
                  working(true);
                  fail("");
                  try {
                    update(await api(path, {}));
                  } catch (e) {
                    fail(e.message);
                  } finally {
                    working(false);
                  }
                }}
              >
                Simulate UPI payment
              </button>
            )}
          </>
        )}
      </section>
    </main>
  );
}

type Settlement = {
  order_id: number;
  amount_paise: number;
  courier_paise: number | null;
  platform_paise: number | null;
  created: string | null;
};

function toPaise(value: FormDataEntryValue | null) {
  const match = /^(\d{1,7})(?:\.(\d{1,2}))?$/.exec(String(value));
  if (!match)
    throw Error("Enter a rupee amount with up to two decimal places.");
  return Number(match[1]) * 100 + Number((match[2] || "").padEnd(2, "0"));
}

export function Settlements({ api }: { api: Api }) {
  const [rows, setRows] = useState<Settlement[] | null>(null);
  const [busy, working] = useState(false);
  const [error, fail] = useState("");
  const path = "delivery-payment/settlements";
  useEffect(() => {
    let active = true;
    api(path)
      .then((data) => active && setRows(data))
      .catch((e) => active && fail(e.message));
    return () => {
      active = false;
    };
  }, [api]);
  return (
    <section className="list delivery-payment">
      <h2>QR settlements</h2>
      <p>Record the agreed distribution for confirmed training payments.</p>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {rows?.length === 0 && <p>No handed-over QR payments yet.</p>}
      {rows?.map((row) => (
        <article key={row.order_id} className="panel">
          <h3>Order #{row.order_id}</h3>
          <p>Collected {rupees(row.amount_paise)}</p>
          {row.created ? (
            <p role="status">
              Recorded · Courier {rupees(row.courier_paise)} · MedLoop{" "}
              {rupees(row.platform_paise)} · Pharmacy remainder{" "}
              {rupees(
                row.amount_paise - row.courier_paise - row.platform_paise,
              )}
            </p>
          ) : (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                const data = new FormData(e.currentTarget);
                fail("");
                working(true);
                try {
                  await api(path + "/" + row.order_id, {
                    courier_paise: toPaise(data.get("courier")),
                    platform_paise: toPaise(data.get("platform")),
                  });
                  setRows(await api(path));
                } catch (e) {
                  fail(e.message);
                } finally {
                  working(false);
                }
              }}
            >
              <label>
                Courier payout (₹)
                <input name="courier" inputMode="decimal" required />
              </label>
              <label>
                MedLoop fee (₹)
                <input name="platform" inputMode="decimal" required />
              </label>
              <button disabled={busy}>Record simulated distribution</button>
            </form>
          )}
        </article>
      ))}
    </section>
  );
}
