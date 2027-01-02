/// <reference types="vite/client" />
import { rupees } from "./money";
import { CareContext, PartnerReturns } from "./Organisation";
import {
  Wallet,
  Inbox,
  OrderPayment,
  FinanceReceipt,
  InternalPaymentQR,
  VirtualCheckout,
} from "./Finance";
import { SampleDetails, sampleDirectory } from "./StaffPreview";
import { Nav, Landing } from "./Public";
import { Operations } from "./Operations";
import { Registration } from "./Registration";
import { Contact, Parcel, ReviewQueue } from "./Delivery";
import {
  DispatchPayment,
  Settlements,
  TrainingCheckout,
} from "./DeliveryPayments";
import { AccountPage, accountRoute, patientHelp } from "./Accounts";
import { BetaBar, type BetaInfo } from "./BetaBar";
import React, { useState as useS, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Users,
  ClipboardCheck,
  Package,
  ArrowRight,
  Plus,
  Search,
  RefreshCw,
  LogOut,
  ChevronRight,
  X,
  Clock3,
  Truck,
  ShieldCheck,
  MessageCircle,
  Activity,
  Eye,
  EyeOff,
  LockKeyhole,
  UserRound,
  ArrowUpDown,
  CircleHelp,
  ArrowUp,
  WalletCards,
  Undo2,
  QrCode,
  Bell,
  type LucideIcon,
} from "lucide-react";
import "./theme.css";
import { AssistedChoices, CourierAssignment, Inventory } from "./Clinical";
import { daysBetween, deferralRisk, formatDate } from "./reminders";
import "./design-refresh.css";
import "./workspace.css";
import "./beta.css";
import { useCountUp, StatusBar, PrescriptionFile, DocumentImage } from "./ui";

const training = import.meta.env.MODE === "training";
const patientHash = training ? "#simulator" : "#patient";
const demo = import.meta.env.MODE === "demo";

async function api(path: string, b?: any, review = "") {
  let file = b instanceof FormData;
  let res = await fetch(
    "/api/" + path,
    b
      ? {
          method: "POST",
          headers: {
            "X-MedLoop": "1",
            ...(review ? { "X-Review": review } : {}),
            ...(file ? {} : { "Content-Type": "application/json" }),
          },
          body: file ? b : JSON.stringify(b),
        }
      : {},
  );
  if (res.status === 401 && path != "login" && path != "work") {
    location.hash = "#staff";
    location.reload();
    throw Error("Sign in again");
  }
  if (!res.ok) {
    const reason = (await res.json().catch(() => ({}))).detail;
    throw Object.assign(
      new Error(reason || "Request failed. Check your connection."),
      { status: res.status },
    );
  }
  return res.json();
}
const values = (e) => {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget));
};
function CountUp({ value }: { value: number }) {
  const shown = useCountUp(value);
  return <>{shown}</>;
}
function mark(text: string, term: string) {
  const needle = term.trim().toLowerCase();
  const at = needle ? text.toLowerCase().indexOf(needle) : -1;
  if (at < 0) return text;
  return (
    <>
      {text.slice(0, at)}
      <mark>{text.slice(at, at + needle.length)}</mark>
      {text.slice(at + needle.length)}
    </>
  );
}
function Sheet({ children, close }: any) {
  const ref = React.useRef<HTMLDialogElement>(null);
  React.useLayoutEffect(() => {
    const el = ref.current;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className="overlay"
      aria-label="Patient details"
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      {children}
    </dialog>
  );
}
function Workspace({
  plan,
  publicDemo = false,
}: {
  plan?: string[];
  publicDemo?: boolean;
}) {
  const opener = React.useRef<HTMLButtonElement>(null);
  const [chosenPharmacy, setChosenPharmacy] = useS("");
  const [upTop, setUpTop] = useS(false);
  useEffect(() => {
    if (demo) document.title = "MedLoop · Staff preview";
    const onScroll = () => setUpTop(window.scrollY > 360);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  let [data, D] = useS<any>(() =>
      demo ? sampleDirectory(plan || []) : undefined,
    ),
    [id, I] = useS(0),
    [detail, B] = useS<any>(),
    [view, V] = useS("Patients"),
    [search, Q] = useS(""),
    [msg, M] = useS(""),
    [busy, S] = useS(false),
    [invite, N] = useS(""),
    [show, toggle] = useS(false),
    [filter, FilterBy] = useS("All statuses"),
    [sort, Sort] = useS(false),
    [patient, P] = useS(location.hash === patientHash),
    [count, C] = useS(1),
    [reply, R] = useS("");
  async function run(task) {
    if (busy) return;
    S(true);
    M("");
    try {
      await task();
    } catch (e) {
      if (e.status === 409 && data && !demo) {
        try {
          await load();
        } catch {
          M("Refresh to check the current record before retrying.");
          return;
        }
      }
      M(
        e instanceof TypeError
          ? "Connection interrupted. Refresh to check what was saved."
          : e.message,
      );
    } finally {
      S(false);
    }
  }
  function directory(query: string, before = 2147483647) {
    return query
      ? api("directory", { q: query, before })
      : api("work?before=" + before);
  }
  async function load(target = id, query: string = data?.query ?? "") {
    if (demo) {
      I(target);
      return;
    }
    let d = query ? await directory(query) : await api("work"),
      key = d.user.patient || target;
    d.query = query;
    while (
      key &&
      d.patients.length &&
      !d.patients.some((x) => x.id === key) &&
      d.patients.length % 100 === 0
    ) {
      const next = await directory(query, d.patients.at(-1).id);
      if (!next.patients.length) break;
      d.patients.push(...next.patients);
    }
    D(d);
    I(key);
    B(null);
    if (key && d.patients.some((p) => p.id === key)) {
      const detail = await api(key + "/details");
      if (detail.version !== d.patients.find((x) => x.id === key).version)
        throw Error("Record changed. Refresh to see updates.");
      B(detail);
    }
  }
  function save(path: string, payload: object, message: string) {
    return run(async () => {
      await api(path, payload);
      await load();
      M(message);
    });
  }
  useEffect(() => {
    if (demo) return undefined;
    const route = () => {
      P(location.hash === patientHash);
      M("");
      toggle(false);
    };
    window.addEventListener("hashchange", route);
    api("work")
      .then(() => run(() => load()))
      .catch(() => D(null));
    return () => window.removeEventListener("hashchange", route);
  }, []);
  let toast = msg && (
    <button className="toast" onClick={() => M("")}>
      <span role="alert">{msg}</span>
      <X />
    </button>
  );
  if (data === undefined)
    return (
      <main className="wrap section" role="status">
        <span className="spinner" aria-hidden="true" /> Opening MedLoop…
      </main>
    );
  if (!data)
    return (
      <>
        <Nav
          action={
            <a href="#home" className="btn">
              Home
            </a>
          }
        />
        <main className="entry">
          <header className="band">
            <div className="wrap section">
              <span className="eyebrow">
                MedLoop / {training ? "Training" : "Secure access"}
              </span>
              <h1>
                {patient
                  ? training
                    ? "Patient simulator"
                    : "Patient access"
                  : "Welcome back"}
              </h1>
              <p>
                {patient
                  ? publicDemo
                    ? "Enter the sample patient code shown at the top of the page."
                    : !training
                      ? "Enter the single-use code from your clinic."
                      : "Use your clinic invitation or type P in the Windows launcher to copy a sample code."
                  : publicDemo
                    ? "Sign in with the shared test accounts shown at the top of the page."
                    : "Sign in to your MedLoop staff workspace."}
              </p>
            </div>
          </header>
          <div className="wrap section sign access">
            {!patient && !publicDemo && (
              <div className="access-mobile">
                <strong>New to MedLoop?</strong>
                <a href="#request">
                  Request access <ArrowRight />
                </a>
                <a href="#activate">Activate your account</a>
                <a href="#organisation">Register an organisation</a>
                {training && <a href={patientHash}>Use an invitation</a>}
              </div>
            )}
            <form
              key={String(patient)}
              onSubmit={(e) => {
                const b = values(e);
                run(async () => {
                  await api("login", {
                    ...b,
                    login: String(b.login || "").trim(),
                  });
                  await load(0);
                });
              }}
            >
              {!patient && (
                <label>
                  Staff username
                  <span className="field">
                    <UserRound />
                    <input
                      name="login"
                      placeholder="Enter your username"
                      required
                      autoComplete="username"
                      autoCapitalize="none"
                    />
                  </span>
                </label>
              )}
              <div className="password">
                <div className="access-line">
                  <label htmlFor="secret">
                    {patient ? "Private access code" : "Password"}
                  </label>
                  {!patient && !publicDemo && (
                    <a href="#forgot">Forgot password?</a>
                  )}
                </div>
                <div className="field">
                  <LockKeyhole />
                  <input
                    id="secret"
                    name="secret"
                    placeholder={
                      patient ? "Enter your code" : "Enter your password"
                    }
                    required
                    autoComplete="current-password"
                    type={show ? "text" : "password"}
                  />
                  <button
                    type="button"
                    className="reveal"
                    aria-label={show ? "Hide password" : "Show password"}
                    onClick={() => toggle(!show)}
                  >
                    {show ? <EyeOff /> : <Eye />}
                  </button>
                </div>
              </div>
              {patient && patientHelp}
              {!patient && (
                <label>
                  {publicDemo ? "Sign-in code" : "One-time verification code"}{" "}
                  {training && (
                    <small>
                      Required for activated staff. Sample accounts can leave
                      this blank.
                    </small>
                  )}
                  <input
                    type="password"
                    name="factor"
                    required={!training}
                    autoComplete="one-time-code"
                  />
                </label>
              )}
              {msg && (
                <div className="problem" role="alert">
                  {msg === "Invalid credentials"
                    ? "Check your username, password and verification code."
                    : msg === "Invalid code"
                      ? "That code is invalid, expired or already used. Ask your clinic for a replacement."
                      : msg}
                </div>
              )}
              <button className="go" disabled={busy} aria-busy={busy}>
                {busy && <span className="spinner" aria-hidden="true" />}
                {busy ? "Signing in…" : "Sign in"} <ArrowRight />
              </button>
              {patient && <a href="#staff">Back to staff sign-in</a>}
              {!patient && !publicDemo && (
                <a href="#help">Lost your verification codes?</a>
              )}
              {!patient && training && (
                <details className="support">
                  <summary>
                    <CircleHelp />
                    Need help signing in?
                  </summary>
                  <p>
                    Use <b>clinic</b>, <b>pharmacy</b> or <b>ops</b>. In the
                    Windows launcher, type S and press Enter to copy the staff
                    password. It is also saved as DEMO_SECRET in your local .env
                    file.
                  </p>
                  <p>
                    <a href="#simulator">Open the patient simulator</a> to try
                    Meera’s refill. Type P and press Enter in the launcher to
                    copy her code.
                  </p>
                </details>
              )}
            </form>
            <section className="guidance">
              {!patient && !publicDemo && (
                <div className="access-options">
                  <h2 className="access-wide">New to MedLoop?</h2>
                  <a className="access-wide" href="#request">
                    Request access <ArrowRight />
                  </a>
                  <a className="access-wide" href="#activate">
                    Activate your account <ArrowRight />
                  </a>
                  <a className="access-wide" href="#organisation">
                    Register an organisation <ArrowRight />
                  </a>
                  {training && (
                    <>
                      <h3>Patient access</h3>
                      <a className="access-wide" href={patientHash}>
                        Use an invitation <ArrowRight />
                      </a>
                      {patientHelp}
                    </>
                  )}
                </div>
              )}
              <ShieldCheck />
              <h2>{training ? "Training workspace" : "Private workspace"}</h2>
              <p>
                {training
                  ? "Use fictional records only. Messages, payments and deliveries are simulated."
                  : "Sign out on shared devices. Contact your clinic if your access code has expired."}
              </p>
              {!patient && !publicDemo && <a href="#review">Operator review</a>}
            </section>
          </div>
        </main>
      </>
    );
  if (["org_admin", "platform"].includes(data.user.role))
    return (
      <Operations
        api={api}
        user={data.user}
        virtualFinance={data.virtual_finance}
      />
    );
  let { user, patients, stock, orders } = data,
    role = user.role,
    pat = role == "patient",
    ph = role == "pharmacy",
    clinic = role == "clinic",
    ops = role == "ops",
    p = patients.find((x) => x.id == id);
  let queue = (x) =>
    ph
      ? x.review == "In review" || x.callback || x.reserved
      : x.requested ||
        [
          "Clarification",
          "Needs upload",
          "Expired",
          "Rejected",
          "Recalled",
        ].includes(x.review) ||
        x.recalled;
  const tabs: [string, LucideIcon][] = ops
    ? [["Dispatch", Truck]]
    : pat
      ? [["My refills", MessageCircle]]
      : [
          ["Patients", Users],
          ["Needs attention", Clock3],
        ];
  if (ph) {
    tabs.push(["Inventory", Package], ["Returns", Undo2]);
    if (training && !data.virtual_finance)
      tabs.push(["QR settlements", QrCode]);
  }
  if (data.virtual_finance) {
    if (ops || pat || ph) tabs.push(["Virtual wallet", WalletCards]);
  }
  if (!demo) tabs.push(["Notifications", Bell]);
  let visible = patients.filter(
    (x) =>
      (view != "Needs attention" || queue(x)) &&
      (filter === "All statuses" || x.review === filter) &&
      (data.query === search.trim() ||
        (x.name + " " + x.id + " ML-" + String(x.id).padStart(4, "0"))
          .toLowerCase()
          .includes(search.trim().toLowerCase())),
  );
  if (sort) visible.sort((a, b) => a.name.localeCompare(b.name));
  function choose(label) {
    V(label === "Needs attention" ? label : "Patients");
    FilterBy(label === "Verified" ? "Verified" : "All statuses");
    Q("");
    if (data.query) run(() => load(0, ""));
  }
  function act(op, more: any = {}, question = "") {
    if (question && !confirm(question)) return;
    run(async () => {
      let key = more.patient || id;
      if (op === "slot") {
        const token = await api(key + "/action", {
          op: "propose",
          version: p.version,
          ...more,
        });
        if (!confirm("Move order #" + more.order + " to " + more.slot + "?"))
          return;
        more = { ...more, token };
      }
      let result = await api(key + "/action", {
        op,
        version: p?.version,
        ...more,
      });
      if (op == "chat") R(result);
      if (op == "slot") M("Delivery window updated.");
      if (op == "privacy") M("The clinic received your request.");
      await load();
    });
  }
  let close = () => {
    if (id || invite) {
      const previous = opener.current;
      requestAnimationFrame(() => {
        if (!document.querySelector("dialog[open]"))
          previous?.focus({ preventScroll: true });
      });
    }
    I(0);
    B(null);
    C(1);
    N("");
    M("");
  };
  const showDetail =
    !demo && p && detail && !["Virtual wallet", "Notifications"].includes(view);
  const Frame = pat ? React.Fragment : Sheet;
  let title = ["Virtual wallet", "Notifications"].includes(view)
    ? view
    : ops
      ? "Dispatch"
      : pat
        ? "My refills"
        : view;
  const offerFees =
    (data.fees?.delivery_paise || 0) + (data.fees?.platform_paise || 0);
  const offerTotal = (x: { quoted: number; quantity: number }) =>
    data.virtual_finance
      ? rupees(x.quoted * x.quantity * 100 + offerFees)
      : "₹" + x.quoted * x.quantity;
  let line = (x: { id: number; cycle: number }) => ({
    item: x.id,
    cycle: x.cycle,
  });
  let skipQuestion = (x: any) => {
    if (!detail?.today) return "Remind me about this refill in seven days?";
    const risk = deferralRisk(detail.today, x.depletion);
    const next = formatDate(risk.nextReminder);
    const runOut = formatDate(x.depletion);
    if (risk.afterRunOut) {
      return (
        `Remind in 7 days on ${next}? Estimated run-out is ${runOut} ` +
        `(${risk.daysAfterRunOut} days earlier). You may run out before the next reminder. ` +
        "Cancel to keep the original reminder, or choose Pause instead."
      );
    }
    return `Remind in 7 days on ${next}? Estimated run-out is ${runOut}.`;
  };
  let status = (x) => (
    <span
      className={
        "tag " +
        (["Verified", "Delivered", "Scheduled"].includes(x)
          ? "good"
          : ["In review", "Offered", "Packed"].includes(x)
            ? "blue"
            : [
                  "Clarification",
                  "Needs upload",
                  "Expired",
                  "Recalled",
                  "Rejected",
                ].includes(x)
              ? "warning"
              : ["Closed", "Cancelled"].includes(x)
                ? "gray"
                : "")
      }
    >
      {x}
    </span>
  );
  function order(o: {
    parcel?: any;
    id: number;
    patient?: number;
    version?: number;
    sku?: string;
    quantity: number;
    slot: string;
    status: string;
    owner?: string;
    next_step?: string;
    reason?: string;
    amount?: number;
    reserved_batch?: string;
    reserved_expiry?: string;
  }) {
    return (
      <article key={o.id}>
        <div className="row">
          <b>{ops ? o.parcel.ref : "#" + o.id + " · " + o.sku}</b>
          {status(o.status)}
        </div>
        <p>
          {o.quantity} {o.quantity === 1 ? "pack" : "packs"} · {o.slot} delivery{" "}
          {ops
            ? ""
            : " · ₹" +
              o.amount +
              (data.virtual_finance
                ? " · Virtual transaction"
                : " · Simulated pay on delivery")}
        </p>
        {o.owner && (
          <p>
            {o.owner} · {o.reason && o.reason + " · "}
            {o.next_step}
          </p>
        )}
        {data.virtual_finance && (
          <OrderPayment api={api} order={o.id} patient={pat} revision={data} />
        )}
        {data.virtual_finance && ops && o.status === "In transit" && (
          <InternalPaymentQR api={api} order={o.id} />
        )}
        {ops && o.parcel?.accepted_at && (
          <p>
            Delivery accepted /{" "}
            {new Date(o.parcel.accepted_at).toLocaleString()}
          </p>
        )}
        {ops && o.status === "Packed" && o.parcel && !o.parcel.accepted_at && (
          <div className="actions">
            <button
              onClick={() => {
                if (
                  confirm("Accept responsibility for this assigned delivery?")
                )
                  void save(
                    "parcel/accept/" + o.parcel.ref,
                    {},
                    "Delivery accepted.",
                  );
              }}
            >
              Accept delivery
            </button>
            <small>
              Dispatch also confirms acceptance and pharmacy pickup.
            </small>
          </div>
        )}
        {o.parcel?.picked_up_at && (
          <p>
            Collected from pharmacy /{" "}
            {new Date(o.parcel.picked_up_at).toLocaleString()}
          </p>
        )}
        {ops &&
          o.status === "Packed" &&
          o.parcel?.accepted_at &&
          !o.parcel.picked_up_at && (
            <button
              onClick={() => {
                if (
                  confirm("Have you collected this parcel from the pharmacy?")
                )
                  void save(
                    "parcel/pickup/" + o.parcel.ref,
                    {},
                    "Pharmacy pickup recorded.",
                  );
              }}
            >
              Record pharmacy pickup
            </button>
          )}
        {ops && o.parcel && <CourierAssignment parcel={o.parcel} save={save} />}
        {training &&
          !data.virtual_finance &&
          ops &&
          o.status === "In transit" &&
          o.parcel && (
            <DispatchPayment
              reference={o.parcel.ref}
              packs={o.quantity}
              api={api}
            />
          )}
        {o.parcel && !pat && (
          <Parcel
            key={o.parcel.ref + "-" + o.parcel.latest}
            parcel={o.parcel}
            ops={ops}
            quantity={o.quantity}
            areas={data.areas}
            send={(action, body) => {
              if (
                !confirm(
                  "Confirm this courier update for " + o.parcel.ref + "?",
                )
              )
                return;
              run(async () => {
                await api("parcel/dispatch/" + o.parcel.ref, {
                  action,
                  expected: o.parcel.latest || 0,
                  ...body,
                });
                await load();
                M("Parcel updated. Refresh to check message status.");
              });
            }}
          />
        )}
        {o.status == "On hold" && (
          <p>Stop fulfilment. Refer to pharmacy for manual review.</p>
        )}
        {o.status == "Reserved" && (
          <>
            {ph && (
              <form
                onSubmit={(e) =>
                  act(
                    "pack",
                    { ...values(e), order: o.id },
                    "Confirm pharmacist review and packing?",
                  )
                }
              >
                {o.reserved_batch && (
                  <p>
                    Reserved batch <b>{o.reserved_batch}</b> · Expires{" "}
                    {o.reserved_expiry}. Check the physical pack and enter both
                    details to confirm.
                  </p>
                )}
                <label>
                  Batch
                  <input name="text" required maxLength={48} />
                </label>
                <label>
                  Pack expiry
                  <input type="date" name="expiry" required />
                </label>
                <button>Approve & pack</button>
              </form>
            )}
            {pat && (
              <button
                onClick={() =>
                  act(
                    "slot",
                    {
                      order: o.id,
                      slot: o.slot == "Morning" ? "Evening" : "Morning",
                    },
                    "",
                  )
                }
              >
                Switch to {o.slot == "Morning" ? "evening" : "morning"}
              </button>
            )}
            {(ph || pat) && (
              <button
                className="light"
                onClick={() =>
                  act("cancel", { order: o.id }, "Cancel reservation?")
                }
              >
                Cancel reservation
              </button>
            )}
          </>
        )}
      </article>
    );
  }
  const goView = (name: string) => {
    if (!pat) close();
    V(name);
    FilterBy("All statuses");
    Q("");
    if (data.query) run(() => load(0, ""));
  };
  const signOut = () =>
    run(async () => {
      await api("logout", {});
      location.reload();
    });
  const commandEntries = [
    ...tabs.map(([name]) => ({
      title: name,
      hint:
        name === "Patients"
          ? "Browse the patient directory"
          : name === "Needs attention"
            ? "Review records that need follow-up"
            : "Open " + name.toLowerCase(),
      group: "Views",
      run: () => goView(name),
    })),
    ...(clinic
      ? [
          {
            title: "Invite patient",
            hint: "Create a single-use invitation code",
            group: "Actions",
            run: () => {
              setChosenPharmacy("");
              N("new");
            },
          },
        ]
      : []),
    ...(!demo
      ? [
          {
            title: "Refresh workspace",
            hint: "Reload the latest records",
            group: "Actions",
            run: () => run(() => load()),
          },
          {
            title: "Sign out",
            hint: "End this session",
            group: "Account",
            run: signOut,
          },
        ]
      : [
          {
            title: "Refill example",
            hint: "Open the sample refill on the home page",
            group: "Public",
            href: "#refill",
          },
        ]),
  ];
  return (
    <div className="shell" aria-busy={busy}>
      {!invite && !p && toast}
      <a
        className="skip"
        href="#workspace"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("workspace")?.focus();
        }}
      >
        Skip to content
      </a>
      <Nav
        collapsible
        palette={busy ? [] : commandEntries}
        action={
          demo ? (
            <a className="btn" href="#home" title="Home">
              <span>Home</span> <ArrowRight />
            </a>
          ) : (
            <button title="Sign out" onClick={signOut}>
              <LogOut />
              <span>Sign out</span>
            </button>
          )
        }
      >
        {tabs.map(([name, Icon]) => (
          <button
            key={name}
            className={title == name ? "active" : ""}
            title={name}
            aria-pressed={title === name}
            onClick={() => goView(name)}
          >
            <Icon />
            <span>{name}</span>
            {name === "Needs attention" && (
              <em>{patients.filter(queue).length}</em>
            )}
          </button>
        ))}
        {!demo && !publicDemo && !pat && (
          <CareContext api={api} current={user.tenant} revision={data} />
        )}
      </Nav>
      <main id="workspace" tabIndex={-1}>
        <header className="band">
          <div className="wrap section heading">
            <div className="intro">
              <span className="eyebrow">
                {demo
                  ? "Clinic · Staff preview"
                  : `${user.tenant} / ${role}${training ? " / Training" : ""}`}
              </span>
              <div>
                <h1>{title}</h1>
                <p>
                  {demo
                    ? view === "Needs attention"
                      ? "These sample prescriptions need a clinic follow-up."
                      : "Open Anu Rao’s fictional record to see your refill choices."
                    : ops
                      ? "Manage packed orders and delivery exceptions."
                      : pat
                        ? "Review your upcoming refills and track orders."
                        : view == "Inventory"
                          ? "Available packs and unit prices."
                          : view == "Needs attention"
                            ? "Resolve pending tasks for your team."
                            : ph
                              ? "Review prescriptions and prepare refills."
                              : "Manage enrolment, prescriptions and follow-ups."}
                </p>
              </div>
            </div>
            <div className="actions">
              {clinic && (
                <button
                  onClick={(e) => {
                    opener.current = e.currentTarget;
                    setChosenPharmacy("");
                    N("new");
                  }}
                >
                  <Plus />
                  Invite patient
                </button>
              )}
              {demo ? (
                <>
                  <a className="btn" href="#refill">
                    Refill example <ArrowRight />
                  </a>
                  <a className="btn light" href="#staff">
                    Staff sign in
                  </a>
                </>
              ) : (
                <button className="light" onClick={() => run(() => load())}>
                  <RefreshCw />
                  Refresh
                </button>
              )}
            </div>
          </div>
        </header>
        <div className="wrap section content">
          {ph &&
            data.pharmacy_summary &&
            !["Virtual wallet", "Notifications"].includes(view) && (
              <section
                aria-label="Pharmacy dashboard"
                className="panel role-overview"
              >
                <h2>Pharmacy overview</h2>
                <StatusBar
                  label="Stock by expiry"
                  segments={[
                    [
                      "Other unexpired",
                      data.pharmacy_summary.usable -
                        data.pharmacy_summary.expiring,
                      "success",
                    ],
                    [
                      "Expiring within 30 days",
                      data.pharmacy_summary.expiring,
                      "warning",
                    ],
                    ["Expired", data.pharmacy_summary.expired, "error"],
                  ]}
                />
                <dl className="overview-grid">
                  {[
                    ["Medicines", data.pharmacy_summary.products],
                    ["Available unexpired packs", data.pharmacy_summary.usable],
                    ["Low-stock medicines", data.pharmacy_summary.low],
                    [
                      "Packs expiring within 30 days",
                      data.pharmacy_summary.expiring,
                    ],
                    ["Expired packs", data.pharmacy_summary.expired],
                    [
                      "Orders to pack in this workspace",
                      data.pharmacy_summary.reserved,
                    ],
                    [
                      "Active deliveries in this workspace",
                      data.pharmacy_summary.delivering,
                    ],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <dt>{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
                <p>
                  Inventory covers your pharmacy. Order counts cover your
                  assigned workspace.
                </p>
              </section>
            )}
          {ops &&
            ["Patients", "Dispatch"].includes(view) &&
            data.delivery_summary && (
              <section
                aria-label="Delivery dashboard"
                className="panel role-overview"
              >
                <h2>Assigned deliveries</h2>
                <StatusBar
                  label="Delivery status"
                  segments={[
                    [
                      "Awaiting dispatch",
                      data.delivery_summary.packed,
                      "brand",
                    ],
                    ["In transit", data.delivery_summary.moving, "transit"],
                    ["Completed", data.delivery_summary.delivered, "success"],
                    ["On hold", data.delivery_summary.held, "warning"],
                    ["Failed attempts", data.delivery_summary.failed, "error"],
                  ]}
                />
                <dl className="overview-grid">
                  {[
                    ["Awaiting dispatch", data.delivery_summary.packed],
                    ["In transit", data.delivery_summary.moving],
                    ["Failed attempts", data.delivery_summary.failed],
                    ["Completed", data.delivery_summary.delivered],
                    ["On hold", data.delivery_summary.held],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <dt>{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
                <p>
                  Totals cover your assigned workspace, including deliveries on
                  later pages.
                </p>
              </section>
            )}
          {!demo && <ReviewQueue items={data.delivery_review} />}
          {ph && data.holds?.length > 0 && (
            <section className="holds">
              <h2>Returns on hold</h2>
              {data.holds.map((h) => (
                <article className="row" key={h.id}>
                  <p>
                    #{h.id} · {h.outstanding} outstanding · {h.next_step}
                  </p>
                  <button
                    onClick={() => {
                      if (
                        confirm(
                          "All outstanding packs physically received and isolated? Stock will stay unchanged.",
                        )
                      )
                        run(async () => {
                          await api("holds/" + h.id + "/quarantine", {});
                          await load();
                          M("Return recorded. No stock added.");
                        });
                    }}
                  >
                    Record quarantine
                  </button>
                </article>
              ))}
            </section>
          )}
          {ph && view === "Inventory" && (
            <p role="status">
              {data.differences} discrepancies in recorded order movements and
              cash receipts
            </p>
          )}
          {ph && view === "Returns" ? (
            <PartnerReturns api={api} />
          ) : !demo && view === "Notifications" ? (
            <Inbox api={api} />
          ) : data.virtual_finance && view === "Virtual wallet" ? (
            <Wallet api={api} />
          ) : ops ? (
            <div className="grid">
              {orders.length ? (
                orders.map(order)
              ) : (
                <div className="empty-state" role="status">
                  <Truck aria-hidden="true" />
                  <strong>No deliveries yet</strong>
                  <p>Packed orders will appear here.</p>
                </div>
              )}
              {data.has_more && (
                <button
                  className="light"
                  onClick={() =>
                    run(async () => {
                      const next = await api("work?offset=" + orders.length);
                      D({
                        ...data,
                        orders: [...orders, ...next.orders],
                        has_more: next.has_more,
                      });
                    })
                  }
                >
                  Load more deliveries
                </button>
              )}
            </div>
          ) : training && ph && view === "QR settlements" ? (
            <Settlements api={api} />
          ) : view == "Inventory" ? (
            <Inventory api={api} save={save} revision={data} />
          ) : (
            !pat && (
              <>
                <div className="metrics">
                  {[
                    ["Patients", data.summary?.total ?? patients.length, Users],
                    [
                      "Needs attention",
                      data.summary?.attention ?? patients.filter(queue).length,
                      Activity,
                    ],
                    [
                      "Verified",
                      data.summary?.verified ??
                        patients.filter((x) => x.review == "Verified").length,
                      ClipboardCheck,
                    ],
                  ].map(([text, num, Icon]: any) => (
                    <button
                      key={text}
                      aria-pressed={
                        filter === "Verified"
                          ? text === "Verified"
                          : text === view
                      }
                      onClick={() => choose(text)}
                    >
                      <span>
                        <Icon />
                      </span>
                      <span>
                        <strong>
                          <CountUp value={num} />
                        </strong>
                        {text === "Patients" ? "All patients" : text}
                      </span>
                      <ChevronRight />
                    </button>
                  ))}
                </div>
                <article className="list">
                  <div className="row">
                    <h2>Patient directory</h2>
                    <span className="total" aria-live="polite">
                      {visible.length}
                      <span className="sr-only"> matching patients</span>
                    </span>
                    <button
                      type="button"
                      className="light mobile-sort"
                      aria-label="Sort patients alphabetically"
                      aria-pressed={sort}
                      onClick={() => Sort(!sort)}
                    >
                      <ArrowUpDown aria-hidden="true" />
                    </button>
                    <form
                      className="directory-query"
                      role="search"
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (!demo) run(() => load(0, search.trim()));
                      }}
                    >
                      <label className="search">
                        <Search />
                        <input
                          aria-label="Search"
                          placeholder="Search name or ID"
                          autoComplete="off"
                          maxLength={70}
                          value={search}
                          onChange={(e) => {
                            Q(e.target.value);
                            if (!e.target.value && data.query)
                              run(() => load(0, ""));
                          }}
                        />
                      </label>
                      {!demo && <button className="light">Search all</button>}
                    </form>
                    <select
                      className="filter"
                      aria-label="Filter by prescription"
                      value={filter}
                      onChange={(e) => {
                        FilterBy(e.target.value);
                      }}
                    >
                      {[
                        "All statuses",
                        ...new Set<string>([
                          "Verified",
                          ...patients.map((x) => x.review),
                        ]),
                      ].map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                  </div>
                  {!demo && (patients.length >= 100 || data.query) && (
                    <p className="directory-scope" role="status">
                      {data.query
                        ? "Showing search results. Clear the search to return to the full directory."
                        : "Counts and filters cover loaded records. Choose Search all to include older patients."}
                    </p>
                  )}
                  <div className="record labels">
                    <button
                      className="sort"
                      onClick={() => Sort(!sort)}
                      aria-label={
                        sort
                          ? "Patient, sort newest first"
                          : "Patient, sort alphabetically"
                      }
                    >
                      Patient <ArrowUpDown />
                    </button>
                    <span>Language</span>
                    <span>Prescription</span>
                    <span>Follow-up</span>
                  </div>
                  {visible.map((x) => (
                    <button
                      className="record"
                      key={x.id}
                      onClick={(e) => {
                        opener.current = e.currentTarget;
                        run(() => load(x.id));
                      }}
                    >
                      <span>
                        <span>
                          {mark(x.name, search)}
                          <small>
                            {mark(
                              "ML-" + String(x.id).padStart(4, "0"),
                              search,
                            )}
                          </small>
                          <span className="mobileTask">
                            {x.requested
                              ? "Privacy review"
                              : x.reserved
                                ? "Packing required"
                                : x.callback
                                  ? "Callback"
                                  : x.recalled
                                    ? "Follow-up due"
                                    : ""}
                          </span>
                        </span>
                      </span>
                      <span>{x.language}</span>
                      <span>
                        {status(x.review)}
                        {x.version > 0 && <small>v{x.version}</small>}
                      </span>
                      <span>
                        {x.requested
                          ? "Privacy review"
                          : x.reserved
                            ? "To pack"
                            : x.callback
                              ? "Callback"
                              : x.recalled
                                ? "Due"
                                : "—"}
                      </span>
                      <ChevronRight />
                    </button>
                  ))}
                  {!visible.length && (
                    <div className="empty-state" role="status">
                      <Search aria-hidden="true" />
                      <strong>No matching patients</strong>
                      <p>
                        {data.query
                          ? "No patient on this page matches that search. Choose Search all to include older records."
                          : "Try a different name or ID, clear the search, or switch back to all statuses."}
                      </p>
                      <button
                        type="button"
                        className="light"
                        onClick={() => {
                          Q("");
                          FilterBy("All statuses");
                          if (data.query) run(() => load(0, ""));
                        }}
                      >
                        Clear search and filters
                      </button>
                    </div>
                  )}
                  {!demo && patients.length >= 100 && (
                    <button
                      onClick={() =>
                        run(async () => {
                          const next = await directory(
                            data.query,
                            patients.at(-1).id,
                          );
                          D({
                            ...data,
                            patients: patients.concat(next.patients),
                            end: next.patients.length < 100,
                          });
                        })
                      }
                      disabled={data.end}
                    >
                      {data.end ? "All records loaded" : "Load more records"}
                    </button>
                  )}
                </article>
              </>
            )
          )}
        </div>
        {invite && (
          <Sheet close={close}>
            {toast}
            <article className="panel">
              <button className="light exit" onClick={close}>
                Close <X />
              </button>
              <h2>Invite patient</h2>
              {invite == "new" ? (
                <form
                  onSubmit={(e) => {
                    let b = values(e);
                    run(async () => {
                      let z = await api("invite", b);
                      N(z.code);
                      Q("");
                      FilterBy("All statuses");
                      V("Patients");
                      await load(0, "");
                    });
                  }}
                >
                  <label>
                    {training ? "Synthetic name" : "Patient name"}
                    <input
                      required
                      name="name"
                      minLength={2}
                      maxLength={70}
                      autoComplete="off"
                    />
                  </label>
                  <label>
                    Clinic record ID{training && " (optional in training)"}
                    <input
                      name="record_key"
                      minLength={3}
                      maxLength={48}
                      required={!training}
                      autoComplete="off"
                    />
                    <small>
                      Use the existing clinic reference to prevent duplicate
                      registrations. Leave out phone numbers and government IDs.
                    </small>
                  </label>
                  <label>
                    Language
                    <select name="language">
                      <option>English</option>
                      <option>Kannada</option>
                    </select>
                  </label>
                  <label>
                    Assigned pharmacy
                    <select
                      name="pharmacy"
                      required
                      onChange={(e) => setChosenPharmacy(e.target.value)}
                    >
                      {data.pharmacies.map((name) => (
                        <option key={name}>{name}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Delivery staff
                    <select name="desk">
                      <option value="">
                        Use the only available delivery team
                      </option>
                      {(data.delivery_teams || [])
                        .filter(
                          (team) =>
                            team.pharmacy ===
                            (chosenPharmacy || data.pharmacies[0]),
                        )
                        .map((team) => (
                          <option key={team.desk} value={team.desk}>
                            {team.desk}
                          </option>
                        ))}
                    </select>
                  </label>
                  {!data.pharmacies.length && (
                    <p role="status">
                      Ask your administrator to approve a pharmacy and delivery
                      desk before registering a patient.
                    </p>
                  )}
                  <button disabled={!data.pharmacies.length}>
                    Create invitation
                  </button>
                </form>
              ) : (
                <>
                  <p>
                    The clinic can record choices without a patient login. Open
                    the patient record and choose Record patient choice. For
                    optional online access, check identity in person and give
                    the patient this single-use code. It expires in 15 minutes.
                  </p>
                  <code>{invite}</code>
                </>
              )}
            </article>
          </Sheet>
        )}
        {demo && p && (
          <Sheet close={close}>
            <SampleDetails person={p} choices={plan} close={close} />
          </Sheet>
        )}
        {!demo && p && !detail && !pat && (
          <Sheet close={close}>
            <section
              className="panel"
              aria-busy={busy}
              aria-label={
                busy ? "Opening patient record" : "Patient record unavailable"
              }
            >
              <button className="light exit" onClick={close}>
                Close <X />
              </button>
              {busy ? (
                <>
                  <div className="skeleton" aria-hidden="true">
                    <span className="sk-line sk-short" />
                    <span className="sk-line sk-title" />
                    <span className="sk-line sk-tag" />
                    <span className="sk-row" />
                    <span className="sk-row" />
                    <span className="sk-block" />
                  </div>
                  <span className="sr-only" role="status">
                    Opening {p.name}’s record…
                  </span>
                </>
              ) : (
                <>
                  <h2>Couldn’t open the record</h2>
                  <p className="problem" role="alert">
                    {msg || "Check your connection and try again."}
                  </p>
                  <button onClick={() => run(() => load(p.id))}>
                    Try again
                  </button>
                </>
              )}
            </section>
          </Sheet>
        )}
        {showDetail && (
          <Frame {...(pat ? {} : { close })}>
            {!pat && toast}
            <section
              className={pat ? "panel personal" : "panel"}
              key={p.id + "-" + p.version + p.review}
            >
              {!pat && (
                <button className="light exit" onClick={close}>
                  Close <X />
                </button>
              )}
              <small>
                PATIENT #{id} · V{p.version}
              </small>
              <h2>{p.name}</h2>
              {status(p.review)}
              {pat && msg && (
                <button className="notice" onClick={() => M("")}>
                  <span role="alert">{msg}</span>
                  <X />
                </button>
              )}
              {pat && p.review === "In review" && (
                <p className="problem" role="status">
                  A pharmacist is reviewing prescription v{p.version}. Earlier
                  offers are closed. Check back after review or ask for a
                  callback below.
                </p>
              )}
              {p.note && <p>{p.note}</p>}
              {clinic && ["Pending", "Active"].includes(p.consent) && (
                <AssistedChoices
                  person={p}
                  items={detail.items}
                  fees={offerFees}
                  virtualFinance={data.virtual_finance}
                  today={detail.today}
                  save={save}
                />
              )}
              {clinic && detail.delivery_contact && (
                <Contact
                  key={p.id}
                  initial={detail.delivery_contact}
                  patient={p.id}
                  api={api}
                />
              )}
              {clinic &&
                detail.requests?.map((request) => (
                  <article key={request.id}>
                    <h3>Data {request.kind} requested</h3>
                    <p>
                      Refer to the privacy lead for identity and retention
                      review.
                    </p>
                    <button
                      onClick={() =>
                        act(
                          "privacy_done",
                          { item: request.id },
                          "Confirm the review and patient response are complete?",
                        )
                      }
                    >
                      Record review completed
                    </button>
                  </article>
                ))}
              {p.recalled && <p>Clinic follow-up due · {p.expires}</p>}
              {clinic &&
                !p.reusable_demo &&
                !p.protected_code &&
                ["Pending", "Active"].includes(p.consent) && (
                  <button
                    className="light"
                    onClick={() => {
                      if (
                        confirm(
                          "Identity checked in person? This revokes prior sessions and codes.",
                        )
                      )
                        run(async () => {
                          const z = await api(id + "/recover", {
                            identity_checked: true,
                          });
                          close();
                          N(z.code);
                        });
                    }}
                  >
                    Reissue patient code
                  </button>
                )}
              {pat && p.consent == "Pending" && (
                <article>
                  <h3>Refill invitations · Notice v2</h3>
                  {p.language === "Kannada" && (
                    <p lang="kn">
                      ನಿಮ್ಮ ಪ್ರಿಸ್ಕ್ರಿಪ್ಷನ್ ಅನ್ನು ಕ್ಲಿನಿಕ್ ಮತ್ತು ಔಷಧಾಲಯದೊಂದಿಗೆ ಹಂಚಿಕೊಳ್ಳಲು
                      ಒಪ್ಪುತ್ತೀರಾ? ಸಂದೇಶಗಳನ್ನು ಪಡೆಯುವುದು ಐಚ್ಛಿಕ. ನೀವು ಯಾವಾಗ ಬೇಕಾದರೂ
                      ಸಮ್ಮತಿಯನ್ನು ಹಿಂಪಡೆಯಬಹುದು.
                    </p>
                  )}
                  <p>
                    Allow this clinic and its partner pharmacy to store and
                    review your sample prescription and coordinate simulated
                    orders. You can withdraw below. Historical records remain in
                    this training database. Use fictional details only.
                  </p>
                  <form
                    onSubmit={(e) =>
                      act("consent", {
                        messaging: values(e).messaging === "on",
                      })
                    }
                  >
                    <label className="choice">
                      <input type="checkbox" name="messaging" /> Also send
                      optional reminders and updates
                    </label>
                    <button>
                      {p.language === "Kannada"
                        ? "ಹಂಚಿಕೊಳ್ಳಲು ಒಪ್ಪುತ್ತೇನೆ"
                        : "Agree to sharing"}
                    </button>
                  </form>
                  <button
                    className="light"
                    onClick={() =>
                      run(async () => {
                        await api(id + "/action", {
                          op: "decline",
                          version: p.version,
                        });
                        await api("logout", {});
                        location.reload();
                      })
                    }
                  >
                    {p.language === "Kannada" ? "ನಿರಾಕರಿಸಿ" : "Decline and exit"}
                  </button>
                </article>
              )}
              {p.consent == "Active" && (
                <>
                  {pat && (
                    <button
                      className="light"
                      onClick={() =>
                        act("messaging", { messaging: !p.messaging })
                      }
                    >
                      {p.messaging
                        ? "Stop optional messages"
                        : "Allow optional messages"}
                    </button>
                  )}
                  {clinic && p.version > 0 && p.review !== "Recalled" && (
                    <details>
                      <summary>Recall prescription</summary>
                      <form
                        onSubmit={(e) =>
                          act(
                            "recall",
                            values(e),
                            "Close offers and hold released packs?",
                          )
                        }
                      >
                        <label>
                          Reason
                          <input name="text" required />
                        </label>
                        <button>Recall this version</button>
                      </form>
                    </details>
                  )}
                  {ph && p.callback && (
                    <button onClick={() => act("resolve")}>
                      Mark callback complete
                    </button>
                  )}
                  {clinic && (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        let f = new FormData(e.currentTarget);
                        run(async () => {
                          await api(id + "/upload?version=" + p.version, f);
                          await load();
                        });
                      }}
                    >
                      <PrescriptionFile
                        label={
                          training ? "Synthetic prescription" : "Prescription"
                        }
                      />
                      <button>
                        {p.version
                          ? "Replace prescription"
                          : "Upload for review"}
                      </button>
                    </form>
                  )}
                  <div
                    className={
                      ph && p.review === "In review" ? "comparison" : ""
                    }
                  >
                    {!pat && !!p.version && (
                      <details open={ph && p.review == "In review"}>
                        <summary>Original prescription</summary>
                        <DocumentImage
                          alt={
                            training
                              ? "Synthetic prescription"
                              : "Original prescription"
                          }
                          src={"/api/" + id + "/image?version=" + p.version}
                        />
                        {ph && (
                          <>
                            <h3>OCR draft · check against the source</h3>
                            <pre>
                              {detail.doc?.extracted ||
                                "No reliable text. Check manually."}
                            </pre>
                          </>
                        )}
                        {detail.versions.map((v) => (
                          <p key={v.version}>
                            <a
                              target="_blank"
                              rel="noreferrer"
                              href={
                                "/api/" + id + "/image?version=" + v.version
                              }
                            >
                              View v{v.version}
                            </a>{" "}
                            · {v.decision || "Awaiting decision"} {v.reason}{" "}
                            {v.reviewer} {v.decided_at?.slice(0, 10)}
                          </p>
                        ))}
                      </details>
                    )}
                    {ph && p.review == "In review" && (
                      <div>
                        <form
                          onSubmit={(e) => {
                            let f = values(e);
                            act(
                              "approve",
                              {
                                expiry: f.expiry,
                                text: f.reason,
                                lines: Array.from(
                                  { length: count },
                                  (_, n) => ({
                                    sku: f["s" + n],
                                    days: +f["d" + n],
                                    remaining: +f["r" + n],
                                  }),
                                ),
                              },
                              "Verify all items against the original?",
                            );
                          }}
                        >
                          <label>
                            Review notes or corrections
                            <input required name="reason" maxLength={250} />
                          </label>
                          <label>
                            Prescription valid through
                            <input type="date" name="expiry" required />
                          </label>
                          {Array.from({ length: count }, (_, n) => (
                            <div key={n} className="row">
                              <label>
                                Pack
                                <select name={"s" + n} required>
                                  <option value="">Choose</option>
                                  {stock.map((s) => (
                                    <option key={s.sku} value={s.sku}>
                                      {s.name ? s.name + " / " + s.sku : s.sku}
                                    </option>
                                  ))}
                                </select>
                              </label>
                              <label>
                                Days per pack
                                <input
                                  type="number"
                                  min="1"
                                  name={"d" + n}
                                  required
                                />
                              </label>
                              <label>
                                Days left
                                <input
                                  type="number"
                                  min="0"
                                  name={"r" + n}
                                  required
                                />
                              </label>
                            </div>
                          ))}
                          <div className="row">
                            <button
                              type="button"
                              className="light"
                              onClick={() => C(count + 1)}
                            >
                              Add item
                            </button>
                            {count > 1 && (
                              <button
                                type="button"
                                className="light"
                                onClick={() => C(count - 1)}
                              >
                                Remove
                              </button>
                            )}
                            <label className="choice">
                              <input type="checkbox" required /> Fixed supply
                              verified for every item
                            </label>
                            <button>Verify</button>
                          </div>
                        </form>
                        <form
                          onSubmit={(e) => {
                            const reason = values(e);
                            act(
                              String(reason.route),
                              { text: reason.text },
                              "Send decision to clinic?",
                            );
                          }}
                        >
                          <label>
                            Uncertain or variable supply
                            <select name="route">
                              <option value="clarify">Clarify</option>
                              <option value="reject">Reject</option>
                            </select>
                          </label>
                          <input
                            required
                            name="text"
                            aria-label="Reason for clarification"
                            placeholder="Reason for clarification"
                          />
                          <button className="light">
                            Send decision to clinic
                          </button>
                        </form>
                      </div>
                    )}
                  </div>
                  {detail.items.map((x) => (
                    <article key={x.id}>
                      <div className="row">
                        <b>{x.sku}</b>
                        {status(x.status)}
                      </div>
                      <p>Estimated run-out · {x.depletion}</p>
                      {pat &&
                        ["Scheduled", "Deferred", "Offered"].includes(
                          x.status,
                        ) && (
                          <details>
                            <summary>Correct remaining supply</summary>
                            <form
                              onSubmit={(e) =>
                                act(
                                  "remaining",
                                  { ...line(x), ...values(e) },
                                  "Update your estimate and close any open offer?",
                                )
                              }
                            >
                              <label>
                                Days left
                                <input
                                  type="number"
                                  required
                                  min="0"
                                  max="365"
                                  name="remaining"
                                />
                              </label>
                              <button>Update estimate</button>
                            </form>
                          </details>
                        )}
                      {pat && x.status === "Deferred" && (
                        <>
                          <p>Next reminder · {formatDate(x.remind_after)}</p>
                          {x.remind_after > x.depletion && (
                            <p className="problem" role="status">
                              The next reminder on {formatDate(x.remind_after)}{" "}
                              is {daysBetween(x.depletion, x.remind_after)} days
                              after the estimated run-out on{" "}
                              {formatDate(x.depletion)}. You may run out before
                              the next reminder. Ask a pharmacist to call if you
                              need help earlier.
                            </p>
                          )}
                        </>
                      )}
                      {pat && x.status === "Offered" && (
                        <>
                          <p>
                            Medicine {rupees(x.quoted * x.quantity * 100)} /
                            Fees {rupees(offerFees)} / Total {offerTotal(x)} /{" "}
                            {x.window_name} delivery
                          </p>
                          <details>
                            <summary>Edit packs or delivery window</summary>
                            <form
                              onSubmit={(e) =>
                                act("edit", { ...line(x), ...values(e) })
                              }
                            >
                              <label>
                                Packs
                                <select
                                  name="quantity"
                                  defaultValue={x.quantity}
                                >
                                  <option>1</option>
                                  <option>2</option>
                                </select>
                              </label>
                              <label>
                                Delivery window
                                <select
                                  name="slot"
                                  defaultValue={x.window_name}
                                >
                                  <option>Morning</option>
                                  <option>Evening</option>
                                </select>
                              </label>
                              <button>Review updated total</button>
                            </form>
                          </details>
                        </>
                      )}
                      {pat && x.status == "Offered" && (
                        <div className="row">
                          <button
                            onClick={() =>
                              act(
                                "confirm",
                                line(x),
                                "Reserve " +
                                  x.quantity +
                                  " pack(s) of " +
                                  x.sku +
                                  " for " +
                                  offerTotal(x) +
                                  " including fees?",
                              )
                            }
                          >
                            Confirm {offerTotal(x)}
                          </button>
                          <button
                            className="light"
                            onClick={() =>
                              act(
                                "decline_item",
                                line(x),
                                "Decline this item and stop its reminders?",
                              )
                            }
                          >
                            Decline item
                          </button>
                          {["skip", "pause"].map((op) => (
                            <button
                              key={op}
                              className="light"
                              onClick={() =>
                                act(
                                  op,
                                  line(x),
                                  op === "skip"
                                    ? skipQuestion(x)
                                    : "Pause this item?",
                                )
                              }
                            >
                              {op == "skip" ? "Remind in 7 days" : "Pause"}
                            </button>
                          ))}
                        </div>
                      )}
                      {pat && x.status == "Paused" && (
                        <button onClick={() => act("resume", line(x))}>
                          Resume
                        </button>
                      )}
                    </article>
                  ))}
                  {detail.orders.map(order)}
                  {pat && (
                    <article>
                      <h3>
                        {training ? "Message simulator" : "Refill support"}
                      </h3>
                      {p.review === "Verified" &&
                        detail.messages.map((m, n) => <p key={n}>{m.body}</p>)}
                      <form onSubmit={(e) => act("chat", values(e))}>
                        <input
                          name="text"
                          required
                          aria-label="Message"
                          placeholder="Type status or help"
                        />
                        <button>Send</button>
                      </form>
                      <button
                        className="light"
                        onClick={() => act("chat", { text: "callback" })}
                      >
                        {p.language === "Kannada"
                          ? "ಔಷಧ ತಜ್ಞರನ್ನು ಸಂಪರ್ಕಿಸಿ"
                          : "Ask a pharmacist to call"}
                      </button>
                      <p
                        role="status"
                        lang={p.language === "Kannada" ? "kn" : "en"}
                      >
                        {reply}
                      </p>
                    </article>
                  )}
                  {pat && (
                    <button
                      className="light"
                      onClick={() =>
                        act(
                          "withdraw",
                          {},
                          "Stop reminders and hold active fulfilment?",
                        )
                      }
                    >
                      Withdraw consent
                    </button>
                  )}
                </>
              )}
              {pat && p.consent === "Active" && (
                <details>
                  <summary>Manage my data</summary>
                  {["correction", "deletion"].map((kind) => (
                    <button
                      key={kind}
                      onClick={() =>
                        act(
                          "privacy",
                          { text: kind },
                          "Send a request for clinic review?",
                        )
                      }
                    >
                      Request {kind}
                    </button>
                  ))}
                </details>
              )}
              {!pat && (
                <>
                  <h3>Activity</h3>
                  {detail.events.map((e, n) => (
                    <p className="log" key={n}>
                      <span>
                        {e.action
                          .split(" • ")[0]
                          .replace(/^./, (c) => c.toUpperCase())}
                      </span>
                      <time dateTime={e.created}>
                        {new Date(e.created).toLocaleString("en-IN", {
                          day: "numeric",
                          month: "short",
                          hour: "numeric",
                          minute: "2-digit",
                        })}
                      </time>
                    </p>
                  ))}
                </>
              )}
            </section>
          </Frame>
        )}
      </main>
      <button
        type="button"
        className={"top-button" + (upTop ? " shown" : "")}
        aria-label="Back to top"
        title="Back to top"
        tabIndex={upTop ? 0 : -1}
        aria-hidden={!upTop}
        onClick={() => {
          window.scrollTo(0, 0);
          document.getElementById("workspace")?.focus({ preventScroll: true });
        }}
      >
        <ArrowUp aria-hidden="true" />
      </button>
    </div>
  );
}
function Routes({ beta }: { beta: BetaInfo }) {
  const [route, select] = useS(accountRoute);
  const { hash, token } = route;
  const [plan, setPlan] = useS<string[]>([]);
  const publicDemo = beta.public_demo;
  useEffect(() => {
    const onRoute = () => select(accountRoute());
    window.addEventListener("hashchange", onRoute);
    return () => window.removeEventListener("hashchange", onRoute);
  }, []);
  const directory = demo && hash === "#directory";
  const work = hash === "#staff" || hash === patientHash;
  const closed = [
    "#request",
    "#activate",
    "#forgot",
    "#reset",
    "#help",
    "#review",
  ].includes(hash);
  const organisation = hash.startsWith("#organisation");
  useEffect(() => {
    document.title = directory
      ? "MedLoop · Staff preview"
      : work
        ? training
          ? "MedLoop · Training workspace"
          : "MedLoop · Workspace"
        : "MedLoop · Medicine refills";
    if (work || directory) window.scrollTo(0, 0);
  }, [hash]);
  if (publicDemo && (closed || organisation))
    return (
      <main className="wrap section" role="main">
        <header className="band">
          <div className="wrap section">
            <span className="eyebrow">MedLoop / Beta</span>
            <h1>Not available in this beta</h1>
            <p>
              Sign in with the shared test accounts shown at the top of the
              page.
            </p>
            <a className="btn" href="#staff">
              Go to sign in <ArrowRight />
            </a>
          </div>
        </header>
      </main>
    );
  if (!demo && /^#receipt\/[0-9]+$/.test(hash))
    return <FinanceReceipt api={api} order={Number(hash.split("/")[1])} />;
  if (!demo && /^#virtual-checkout\/[a-f0-9-]{36}$/.test(hash))
    return <VirtualCheckout api={api} token={hash.split("/")[1]} />;
  if (!demo && hash === "#organisation")
    return <Registration key="register" api={api} />;
  if (!demo && hash === "#organisation-verified")
    return <Registration key="verified" api={api} completed />;
  if (!demo && hash.startsWith("#organisation-verify/"))
    return (
      <Registration
        key={hash}
        api={api}
        token={hash.slice("#organisation-verify/".length)}
      />
    );
  if (training) {
    const checkout = /^#training-payment\/([a-f0-9-]{36})$/.exec(hash);
    if (checkout)
      return (
        <TrainingCheckout key={checkout[1]} token={checkout[1]} api={api} />
      );
  }
  if (directory) return <Workspace plan={plan} publicDemo={publicDemo} />;
  if (
    !demo &&
    ["#request", "#activate", "#forgot", "#reset", "#help", "#review"].includes(
      hash,
    )
  )
    return (
      <AccountPage
        key={hash + token}
        page={hash.slice(1)}
        token={token}
        api={api}
      />
    );
  if (work && demo)
    return (
      <div className="offline">
        <Nav
          demo
          action={
            <a className="btn" href="#home">
              Home
            </a>
          }
        />
        <main>
          <header className="band">
            <div className="wrap section">
              <span className="kicker">MedLoop</span>
              <h1>Staff sign in</h1>
              <p>Open your running MedLoop app to sign in securely.</p>
            </div>
          </header>
          <div className="wrap section">
            <h2>Local training workspace</h2>
            <p>
              Staff accounts are available when the MedLoop server is running on
              this computer. You can try the sample refill here without an
              account.
            </p>
            <div className="actions">
              <a className="btn" href="http://127.0.0.1:8001/#staff">
                Open local app <ArrowRight />
              </a>
              <a className="btn light" href="#directory">
                Staff preview
              </a>
            </div>
          </div>
        </main>
      </div>
    );
  return work ? (
    <Workspace publicDemo={publicDemo} />
  ) : (
    <Landing
      hash={hash}
      plan={plan}
      setPlan={setPlan}
      demo={demo}
      publicDemo={publicDemo}
    />
  );
}
function App({ beta }: { beta: BetaInfo }) {
  return (
    <>
      {beta.public_demo && <BetaBar info={beta} />}
      <Routes beta={beta} />
    </>
  );
}
fetch("/api/beta")
  .then((res) => (res.ok ? res.json() : { public_demo: false }))
  .catch(() => ({ public_demo: false }))
  .then((beta: BetaInfo) =>
    createRoot(document.getElementById("root")!).render(<App beta={beta} />),
  );
