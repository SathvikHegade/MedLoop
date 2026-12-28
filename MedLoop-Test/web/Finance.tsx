import React, { useEffect, useRef, useState } from "react";
import { rupees, paise } from "./money";
import { Code } from "./DeliveryPayments";
type API = (path: string, body?: object) => Promise<any>;

export function Wallet({ api }: { api: API }) {
  const [wallet, setWallet] = useState<any>();
  const [inbox, setInbox] = useState<any>();
  const [error, fail] = useState("");
  const [offset, page] = useState(0);
  async function load(next = offset) {
    fail("");
    try {
      const [balance, messages] = await Promise.all([
        api("finance/wallet?offset=" + next),
        api("finance/notifications"),
      ]);
      setWallet(balance);
      setInbox(messages);
      page(next);
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    void load(0);
  }, [api]);
  return (
    <section className="panel">
      <div className="row">
        <h2>Virtual wallet</h2>
        <button className="light" onClick={() => load()}>
          Refresh wallet
        </button>
      </div>
      <p>
        Virtual funds are for this application exercise and cannot be withdrawn
        or exchanged for money.
      </p>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {wallet ? (
        <>
          <h3>{rupees(wallet.balance_paise)}</h3>
          <h3>Transaction history</h3>
          {wallet.history.length ? (
            wallet.history.map((row) => (
              <article key={row.id}>
                <div className="row">
                  <b>{row.kind}</b>
                  <span>
                    {row.debit ? "-" : "+"}
                    {rupees(row.amount_paise)}
                  </span>
                </div>
                <p>
                  {new Date(row.created).toLocaleString()} / {row.id}
                </p>
                {row.order_id && (
                  <a href={"#receipt/" + row.order_id}>
                    Order #{row.order_id} receipt
                  </a>
                )}
              </article>
            ))
          ) : (
            <p>No transactions yet.</p>
          )}
          <div className="actions">
            <button
              disabled={!offset}
              onClick={() => load(Math.max(0, offset - 100))}
            >
              Newer transactions
            </button>
            <button
              disabled={wallet.history.length < 100}
              onClick={() => load(offset + 100)}
            >
              Older transactions
            </button>
          </div>
        </>
      ) : (
        !error && <p role="status">Loading wallet...</p>
      )}
      {inbox && (
        <>
          <h3>Notifications / {inbox.unread} unread</h3>
          {!inbox.items.length && <p>No notifications yet.</p>}
          {inbox.items.map((row) => (
            <article key={row.id}>
              <p>
                {row.title} / {new Date(row.created).toLocaleString()}
              </p>
              {row.order_id && (
                <a href={"#receipt/" + row.order_id}>Open order receipt</a>
              )}
              {
                <button
                  className="light"
                  onClick={async () => {
                    try {
                      await api("finance/notifications/" + row.id + "/read", {
                        read: !row.read_at,
                      });
                      await load();
                    } catch (e) {
                      fail(e.message);
                    }
                  }}
                >
                  {row.read_at ? "Mark as unread" : "Mark as read"}
                </button>
              }
            </article>
          ))}
        </>
      )}
    </section>
  );
}

export function OrderPayment({
  api,
  order,
  patient,
  revision,
}: {
  api: API;
  order: number;
  patient: boolean;
  revision?: unknown;
}) {
  const [data, update] = useState<any>();
  const [error, fail] = useState("");
  const [busy, work] = useState(false);
  const path = "finance/orders/" + order;
  useEffect(() => {
    let active = true;
    api(path)
      .then((next) => {
        if (active) update(next);
      })
      .catch((e) => {
        if (active) fail(e.message);
      });
    return () => {
      active = false;
    };
  }, [api, path, revision]);
  async function send(action: string, body: object) {
    if (busy) return;
    work(true);
    fail("");
    try {
      await api(path + "/" + action, body);
      update(await api(path));
    } catch (e) {
      fail(e.message);
    } finally {
      work(false);
    }
  }
  if (!data && !error) return <p role="status">Loading payment?</p>;
  return (
    <section className="virtual-payment">
      <h3>Virtual payment</h3>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {data && (
        <>
          <p>
            Medicine {rupees(data.medicine_paise)} / Delivery{" "}
            {rupees(data.delivery_paise)} / Platform{" "}
            {rupees(data.platform_paise)}
          </p>
          <p>
            <b>Total {rupees(data.total_paise)}</b>
          </p>
          <p role="status">
            Payment {data.state} /{" "}
            {data.method === "cod"
              ? "Virtual cash on delivery"
              : data.method === "qr"
                ? "Internal QR at delivery"
                : "Virtual wallet"}
          </p>
          {patient && data.state === "unpaid" && (
            <>
              {data.status === "Reserved" && (
                <label>
                  Payment method
                  <select
                    disabled={busy}
                    value={data.method}
                    onChange={(e) => send("method", { method: e.target.value })}
                  >
                    <option value="online">Virtual wallet</option>
                    <option value="qr">Internal QR at delivery</option>
                    <option value="cod">Virtual cash on delivery</option>
                  </select>
                </label>
              )}
              {data.method === "online" && (
                <button
                  disabled={busy}
                  onClick={() => {
                    if (
                      confirm(
                        "Pay " +
                          rupees(data.total_paise) +
                          " from your virtual wallet?",
                      )
                    )
                      void send("pay", {});
                  }}
                >
                  {busy ? "Processing..." : "Pay with virtual wallet"}
                </button>
              )}
              {data.method === "qr" && (
                <p>
                  At delivery, scan the courier's internal QR and confirm the
                  debit from your virtual wallet.
                </p>
              )}
              {data.method === "cod" && (
                <p>
                  Your virtual wallet will be debited at the confirmed handover.
                  Keep enough virtual funds available.
                </p>
              )}
            </>
          )}
          {data.paid_paise > 0 && (
            <a href={"#receipt/" + order}>View virtual receipt</a>
          )}
        </>
      )}
    </section>
  );
}

export function FinanceReceipt({ api, order }: { api: API; order: number }) {
  const [data, update] = useState<any>();
  const [error, fail] = useState("");
  useEffect(() => {
    api("finance/orders/" + order)
      .then(update)
      .catch((e) => fail(e.message));
  }, [api, order]);
  return (
    <main className="wrap section">
      <a href="#staff">Back to workspace</a>
      <section className="panel">
        <h1>Virtual transaction receipt</h1>
        <p>Order #{order} / Simulated money</p>
        {error && <p role="alert">{error}</p>}
        {data && (
          <>
            <dl>
              {[
                ["Medicine", data.medicine_paise],
                ["Delivery charge", data.delivery_paise],
                ["Platform fee", data.platform_paise],
                ["Total payable", data.total_paise],
                ["Collected", data.paid_paise],
                ["Settled", data.settled_paise],
                ["Refunded", data.refunded_paise],
              ].map(([name, value]) => (
                <div className="row" key={name}>
                  <dt>{name}</dt>
                  <dd>{rupees(Number(value))}</dd>
                </div>
              ))}
            </dl>
            <p>Payment status / {data.state}</p>
            <p>This receipt records virtual funds within MedLoop.</p>
            <button onClick={() => window.print()}>Print receipt</button>
          </>
        )}
      </section>
    </main>
  );
}

export function FinanceAdministration({
  api,
  tenant,
}: {
  api: API;
  tenant: string;
}) {
  const [policy, setPolicy] = useState<any>();
  const [target, setTarget] = useState(tenant);
  const [error, fail] = useState("");
  const [notice, inform] = useState("");
  const [busy, work] = useState(false);
  const key = useRef(crypto.randomUUID());
  async function load() {
    fail("");
    try {
      setPolicy(
        await api("finance/policy?tenant=" + encodeURIComponent(target)),
      );
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    void load();
  }, [api]);
  return (
    <section className="panel">
      <h2>Virtual finance settings</h2>
      <p>
        Fees apply to future order confirmations. Funding is recorded in the
        ledger.
      </p>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
      <label>
        Organisation
        <input
          value={target}
          onChange={(e) => {
            setTarget(e.target.value);
            setPolicy(undefined);
          }}
        />
      </label>
      <button className="light" onClick={load}>
        Load fee policy
      </button>
      {policy && (
        <form
          key={target + ":" + policy.revision}
          onSubmit={async (e) => {
            e.preventDefault();
            if (busy) return;
            const data = new FormData(e.currentTarget);
            work(true);
            fail("");
            inform("");
            try {
              await api("finance/policy", {
                tenant: target,
                revision: policy.revision,
                delivery_paise: paise(data.get("delivery")),
                platform_paise: paise(data.get("platform")),
                funding_limit_paise: paise(data.get("limit")),
                opening_paise: paise(data.get("opening")),
              });
              await load();
              inform("Virtual finance policy saved.");
            } catch (e) {
              fail(e.message);
            } finally {
              work(false);
            }
          }}
        >
          <label>
            Delivery charge (INR)
            <input
              name="delivery"
              inputMode="decimal"
              required
              defaultValue={(policy.delivery_paise / 100).toFixed(2)}
            />
          </label>
          <label>
            Platform fee (INR)
            <input
              name="platform"
              inputMode="decimal"
              required
              defaultValue={(policy.platform_paise / 100).toFixed(2)}
            />
          </label>
          <label>
            Maximum issued virtual funds per patient (INR)
            <input
              name="limit"
              inputMode="decimal"
              required
              defaultValue={(policy.funding_limit_paise / 100).toFixed(2)}
            />
          </label>
          <label>
            Opening virtual balance for new wallets (INR)
            <input
              name="opening"
              inputMode="decimal"
              required
              defaultValue={(policy.opening_paise / 100).toFixed(2)}
            />
          </label>
          <button disabled={busy}>Save fee and funding policy</button>
        </form>
      )}
      <h3>Issue virtual funds</h3>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          const data = new FormData(e.currentTarget);
          work(true);
          fail("");
          inform("");
          try {
            await api("finance/fund", {
              key: key.current,
              patient: Number(data.get("patient")),
              amount_paise: paise(data.get("amount")),
            });
            key.current = crypto.randomUUID();
            inform("Virtual funds issued and recorded.");
          } catch (e) {
            fail(e.message);
          } finally {
            work(false);
          }
        }}
      >
        <label>
          Patient number
          <input name="patient" type="number" min={1} required />
        </label>
        <label>
          Virtual amount (INR)
          <input name="amount" inputMode="decimal" required />
        </label>
        <button disabled={busy}>Issue virtual funds</button>
      </form>
    </section>
  );
}

export function InternalPaymentQR({ api, order }: { api: API; order: number }) {
  const [quote, setQuote] = useState<any>();
  const [state, setState] = useState("");
  const [error, fail] = useState("");
  const [busy, work] = useState(false);
  useEffect(() => {
    if (!quote) return undefined;
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const result = await api("finance/checkout/" + quote.token);
        if (live) setState(result.state);
      } catch (e) {
        if (live) fail(e.message);
      }
      if (live) timer = setTimeout(refresh, 2500);
    }
    void refresh();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [api, quote]);
  const url = quote && location.origin + "/#virtual-checkout/" + quote.token;
  return (
    <details className="delivery-payment">
      <summary>Internal QR payment</summary>
      <p>
        The patient pays from their persistent virtual wallet. The checkout
        expires in five minutes.
      </p>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {quote && (
        <p role="status">
          Payment {state || "unpaid"} / {rupees(quote.amount_paise)}
        </p>
      )}
      {url && state === "unpaid" && (
        <>
          <Code url={url} />
          <a href={url} target="_blank" rel="noreferrer">
            Open patient checkout
          </a>
          <p>
            Use the patient's separate browser session. A phone must be able to
            reach this MedLoop address.
          </p>
        </>
      )}
      {(!quote || state === "expired") && (
        <button
          disabled={busy}
          onClick={async () => {
            work(true);
            fail("");
            try {
              setQuote(await api("finance/orders/" + order + "/qr", {}));
            } catch (e) {
              fail(e.message);
            } finally {
              work(false);
            }
          }}
        >
          Generate internal payment QR
        </button>
      )}
    </details>
  );
}

export function VirtualCheckout({ api, token }: { api: API; token: string }) {
  const [data, update] = useState<any>();
  const [signedIn, identify] = useState(false);
  const [busy, work] = useState(false);
  const [error, fail] = useState("");
  const path = "finance/checkout/" + token;
  useEffect(() => {
    let live = true;
    api(path)
      .then((row) => {
        if (live) update(row);
      })
      .catch((e) => {
        if (live) fail(e.message);
      });
    api("work")
      .then((row) => {
        if (live) identify(row.user?.role === "patient");
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [api, path]);
  return (
    <main className="wrap section">
      <section className="panel">
        <h1>MedLoop virtual checkout</h1>
        <p>Payment uses virtual funds stored in your MedLoop wallet.</p>
        {error && (
          <p role="alert" className="problem">
            {error}
          </p>
        )}
        {data && (
          <>
            <h2>{rupees(data.amount_paise)}</h2>
            <p>
              {data.packs} pack(s) / Payment {data.state}
            </p>
            {data.state === "unpaid" &&
              (signedIn ? (
                <button
                  disabled={busy}
                  onClick={async () => {
                    if (
                      !confirm(
                        "Pay " +
                          rupees(data.amount_paise) +
                          " from your virtual wallet?",
                      )
                    )
                      return;
                    work(true);
                    fail("");
                    try {
                      await api(path, {});
                      update(await api(path));
                    } catch (e) {
                      fail(e.message);
                    } finally {
                      work(false);
                    }
                  }}
                >
                  Confirm virtual payment
                </button>
              ) : (
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    const form = new FormData(e.currentTarget);
                    work(true);
                    fail("");
                    try {
                      await api("login", {
                        login: "",
                        secret: form.get("code"),
                      });
                      identify(true);
                    } catch (e) {
                      fail(e.message);
                    } finally {
                      work(false);
                    }
                  }}
                >
                  <label>
                    Private patient access code
                    <input
                      name="code"
                      type="password"
                      required
                      autoComplete="off"
                    />
                  </label>
                  <button disabled={busy}>Sign in to your wallet</button>
                </form>
              ))}
          </>
        )}
      </section>
    </main>
  );
}

export function Inbox({ api }: { api: API }) {
  const [data, update] = useState<any>();
  const [error, fail] = useState("");
  const [unreadOnly, filter] = useState(false);
  const [pending, saving] = useState<number | null>(null);
  const [cursor, page] = useState<number | undefined>();
  async function load(before = cursor) {
    fail("");
    try {
      const params = new URLSearchParams({ unread_only: String(unreadOnly) });
      if (before) params.set("before", String(before));
      update(await api("finance/notifications?" + params));
      page(before);
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    void load(0);
  }, [api, unreadOnly]);
  return (
    <section className="panel">
      <div className="row">
        <h2>Notifications {data ? "/ " + data.unread + " unread" : ""}</h2>
        <button
          onClick={() => {
            page(undefined);
            void load(0);
          }}
        >
          Latest notifications
        </button>
      </div>
      <label className="choice">
        <input
          type="checkbox"
          checked={unreadOnly}
          onChange={(e) => {
            page(undefined);
            filter(e.target.checked);
          }}
        />
        Unread only
      </label>
      {error && <p role="alert">{error}</p>}
      {!data && !error && <p role="status">Loading notifications...</p>}
      {data && (
        <>
          {!data.items.length && (
            <p>
              {unreadOnly
                ? "No unread notifications on this page."
                : "No notifications on this page."}
            </p>
          )}
          {data.items.map((row) => (
            <article key={row.id}>
              <p>
                <b>{row.read_at ? "Read" : "Unread"}</b> / {row.title}
              </p>
              <p>
                <time>{new Date(row.created).toLocaleString()}</time>
              </p>
              {row.order_id && (
                <a href={"#receipt/" + row.order_id}>Open order receipt</a>
              )}
              <button
                className="light"
                disabled={pending !== null}
                onClick={async () => {
                  if (pending !== null) return;
                  saving(row.id);
                  fail("");
                  try {
                    await api("finance/notifications/" + row.id + "/read", {
                      read: !row.read_at,
                    });
                    await load();
                  } catch (e) {
                    fail(e.message);
                  } finally {
                    saving(null);
                  }
                }}
              >
                {pending === row.id
                  ? "Saving..."
                  : row.read_at
                    ? "Mark as unread"
                    : "Mark as read"}
              </button>
            </article>
          ))}
          {data.items.length === 50 && (
            <button
              disabled={pending !== null}
              onClick={() => load(data.items[data.items.length - 1].id)}
            >
              Older notifications
            </button>
          )}
        </>
      )}
    </section>
  );
}

export function FinancialReports({ api }: { api: API }) {
  const [data, update] = useState<any>();
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [offset, page] = useState(0);
  const [error, fail] = useState("");
  async function load(next = offset) {
    fail("");
    const params = new URLSearchParams({ offset: String(next) });
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    try {
      update(await api("finance/reports?" + params));
      page(next);
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    void load(0);
  }, [api]);
  return (
    <section className="panel">
      <h2>Virtual financial report</h2>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void load(0);
        }}
      >
        <label>
          From date
          <input
            type="date"
            value={start}
            onChange={(e) => setStart(e.target.value)}
          />
        </label>
        <label>
          Through date
          <input
            type="date"
            value={end}
            onChange={(e) => setEnd(e.target.value)}
          />
        </label>
        <button>Apply report dates</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {data && (
        <>
          <dl>
            {[
              ["Orders", data.totals.orders],
              ["Collected", rupees(data.totals.paid_paise)],
              ["Settled", rupees(data.totals.settled_paise)],
              ["Refunded", rupees(data.totals.refunded_paise)],
              ["Pending settlement", rupees(data.totals.pending_paise)],
              ["Ledger discrepancies", data.discrepancies],
            ].map(([name, value]) => (
              <div className="row" key={name}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          {!data.orders.length && <p>No financial orders in this period.</p>}
          {data.orders.map((row) => (
            <article key={row.order_id}>
              <h3>Order #{row.order_id}</h3>
              <p>
                {row.status} / Payment {row.state} / {row.method}
              </p>
              <p>
                Collected {rupees(row.paid_paise)} / Settled{" "}
                {rupees(row.settled_paise)} / Refunded{" "}
                {rupees(row.refunded_paise)}
              </p>
            </article>
          ))}
          <div className="actions">
            <button
              disabled={!offset}
              onClick={() => load(Math.max(0, offset - 50))}
            >
              Newer orders
            </button>
            <button
              disabled={data.orders.length < 50}
              onClick={() => load(offset + 50)}
            >
              Older orders
            </button>
          </div>
        </>
      )}
    </section>
  );
}
