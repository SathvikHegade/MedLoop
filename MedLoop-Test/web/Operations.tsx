import { Communications } from "./Communications";
import {
  OrganisationProfile,
  PatientAssignments,
  ConnectedPartners,
} from "./Organisation";
import { FinanceAdministration, FinancialReports, Inbox } from "./Finance";
import React, { useEffect, useRef, useState } from "react";
import { ArrowRight, ChevronDown, LogOut, RefreshCw } from "lucide-react";
import { Nav } from "./Public";
import { Review } from "./Accounts";
import "./operations.css";

type API = (path: string, body?: object, review?: string) => Promise<any>;
type Run = (task: () => Promise<void>) => Promise<void>;
type RecordAction = (path: string, data: object, message: string) => void;
type Organisation = {
  name: string;
  kind: string;
  contact: string;
  address: string;
  representative: string;
  registration: string;
  licence: string;
  state: string;
  revision: number;
  contact_verified?: boolean;
  legal_status?: string;
};
type Member = {
  login: string;
  role: string;
  enabled: boolean;
  offboarded: boolean;
};
type Health = {
  pending: number;
  failures: number;
  oldest: number;
  worker: boolean;
  last_restore: string | null;
  last_backup: string | null;
  connections: number;
  waiting: number;
  alerts: string[];
};
type Overview = {
  summary?: {
    organisations: number;
    staff: number;
    partnerships: number;
    exceptions: number;
  };
  organisations?: Organisation[];
  health?: Health;
  members?: Member[];
  partners?: {
    partner: string;
    pharmacy: string;
    desk: string;
    active: boolean;
  }[];
  tasks?: { order_id: number; status: string; reason: string }[];
  failures?: { state: string; total: number }[];
  history: { actor: string; action: string; recorded: string }[];
};
const roles = { clinic: "Clinic", pharmacy: "Pharmacy", ops: "Dispatch" };
const states = {
  pending: "Pending verification",
  review: "Under review",
  approved: "Approved",
  suspended: "Suspended",
  revoked: "Revoked",
  rejected: "Rejected",
};

function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const feedback = useRef<HTMLDivElement>(null);
  const pending = useRef(false);
  function clear() {
    setError("");
    setNotice("");
  }
  useEffect(() => {
    if (!busy && (error || notice)) feedback.current?.focus();
  }, [busy, error, notice]);
  const run: Run = async (task) => {
    if (pending.current) return;
    pending.current = true;
    clear();
    setBusy(true);
    try {
      await task();
    } catch (e) {
      setError(
        e instanceof TypeError
          ? "Connection interrupted. Check what was saved before trying again."
          : e.message,
      );
    } finally {
      pending.current = false;
      setBusy(false);
    }
  };
  return {
    run,
    busy,
    clear,
    setNotice,
    feedback: (
      <div className="ops-feedback" tabIndex={-1} ref={feedback}>
        {busy && <p role="status">Please wait…</p>}
        {error && (
          <p role="alert" className="problem">
            {error}
          </p>
        )}
        {notice && <p role="status">{notice}</p>}
      </div>
    ),
  };
}

function Header({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children?: React.ReactNode;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    document.title = title + " · MedLoop";
    heading.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [title]);
  return (
    <header className="band">
      <div className="wrap row ops-title">
        <div>
          <h1 tabIndex={-1} ref={heading}>
            {title}
          </h1>
          <p>{subtitle}</p>
        </div>
        {children}
      </div>
    </header>
  );
}

function RoleSelect({ label, exclude }: { label: string; exclude?: string }) {
  return (
    <label>
      {label}
      <select name="role" defaultValue="" required>
        <option value="" disabled>
          Choose a role
        </option>
        {Object.entries(roles)
          .filter(([id]) => id !== exclude)
          .map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
      </select>
    </label>
  );
}

function Access({ api }: { api: API }) {
  const { run, busy, setNotice, feedback } = useAction();
  const ticket = useRef("");
  const [queue, setQueue] = useState<any>();
  const [codes, setCodes] = useState<string[]>([]);

  function discard() {
    ticket.current = "";
    setQueue(null);
    setCodes([]);
  }
  useEffect(() => {
    if (!queue) return undefined;
    const timer = setTimeout(() => {
      discard();
      setNotice("Review expired. Open a new queue.");
    }, queue.remaining_ms);
    return () => clearTimeout(timer);
  }, [queue]);
  useEffect(
    () => () => {
      if (ticket.current)
        void api("accounts/close", {}, ticket.current).catch(() => {});
      ticket.current = "";
    },
    [api],
  );
  async function send(path: string, body = {}) {
    const key = ticket.current;
    try {
      const result = await api("accounts/" + path, body, key);
      if (!key || key !== ticket.current)
        throw Error("Review closed. Refresh to check the decision.");
      return result;
    } catch (e) {
      if (e.status === 403) discard();
      throw e;
    }
  }
  async function load() {
    setQueue(await send("queue"));
  }
  function open(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const role = new FormData(e.currentTarget).get("role");
    run(async () => {
      ticket.current = (await api("control/ticket", { role })).key;
      await load();
    });
  }
  function decide(item: number, action: string) {
    const verified = ["approve", "resend", "resolve"].includes(action);
    if (
      !confirm(
        action === "resolve"
          ? "Have you verified this person’s identity and completed recovery separately?"
          : verified
            ? "Have you independently verified employment, the work address and authority for the " +
              roles[queue.role] +
              " role?"
            : action === "reject"
              ? "Reject this request?"
              : "Revoke the invitation?",
      )
    )
      return;
    run(async () => {
      const response = await send("decision", { item, action, verified });
      setNotice(response.message);
      if (response.codes?.length) setCodes(response.codes);
      else await load();
    });
  }
  return (
    <div className="ops-narrow" aria-busy={busy}>
      {feedback}
      {codes.length ? (
        <div className="review">
          <h2>One-use codes</h2>
          <ol>
            {codes.map((code, i) => (
              <li key={i}>{code}</li>
            ))}
          </ol>
          <button
            onClick={() =>
              run(async () => {
                setCodes([]);
                await load();
              })
            }
          >
            Hide codes
          </button>
        </div>
      ) : queue ? (
        <Review
          queue={queue}
          decide={decide}
          refresh={() => run(load)}
          close={() =>
            run(async () => {
              try {
                await send("close");
              } finally {
                discard();
              }
            })
          }
        />
      ) : (
        <form onSubmit={open}>
          <p>
            Choose the role you can verify. Check each applicant’s employment
            and work address against independent records.
          </p>
          <RoleSelect label="Role to approve" />
          <button disabled={busy}>Open review queue</button>
        </form>
      )}
    </div>
  );
}

const transitions = {
  pending: { review: "Start review", rejected: "Reject" },
  review: { approved: "Approve", rejected: "Reject" },
  approved: { suspended: "Suspend", revoked: "Revoke" },
  suspended: { review: "Reopen review", revoked: "Revoke" },
};

function RegistryEntry({
  org,
  api,
  save,
}: {
  org: Organisation;
  api: API;
  save: RecordAction;
}) {
  const { run, busy, feedback } = useAction();
  const [proof, setProof] = useState<Blob>();
  const [src, setSrc] = useState("");
  const { name, revision, state } = org;
  useEffect(() => {
    if (!proof) return undefined;
    const url = URL.createObjectURL(proof);
    setSrc(url);
    return () => URL.revokeObjectURL(url);
  }, [proof]);
  function showProof() {
    if (proof) {
      setSrc("");
      setProof(undefined);
      return;
    }
    run(async () => {
      const { image } = await api("control/proof", { name, revision });
      const bytes = Uint8Array.from(atob(image), (v) => v.charCodeAt(0));
      setProof(new Blob([bytes], { type: "image/png" }));
    });
  }
  function decide(next: string, action: string) {
    let prompt = action + " " + name + "?";
    if (next === "approved")
      prompt =
        "Have you independently approved operational access for " + name + "?";
    if (next === "suspended" || next === "revoked")
      prompt +=
        " Staff will lose access. Affected orders will need reconciliation.";
    if (next === "revoked" || next === "rejected")
      prompt += " This decision is permanent.";
    if (confirm(prompt))
      save(
        "decision",
        { name, revision, state: next, verified: next === "approved" },
        name + " · " + states[next],
      );
  }
  return (
    <details
      className="ops-entry"
      onToggle={(e) => {
        if (!e.currentTarget.open) {
          setProof(undefined);
          setSrc("");
        }
      }}
    >
      <summary>
        <span>
          {name}
          <small>{org.kind}</small>
        </span>
        <span>{states[state]}</span>
        <ChevronDown aria-hidden />
      </summary>
      <div className="ops-detail" aria-busy={busy}>
        <dl className="ops-grid">
          <div>
            <dt>Authorised representative</dt>
            <dd>{org.representative}</dd>
          </div>
          <div>
            <dt>Official email</dt>
            <dd>{org.contact}</dd>
          </div>
          <div>
            <dt>Email verification</dt>
            <dd>{org.contact_verified ? "Verified" : "Unverified"}</dd>
          </div>
          <div>
            <dt>Legal verification</dt>
            <dd>{org.legal_status || "Deferred"}</dd>
          </div>
          <div>
            <dt>Business address</dt>
            <dd>{org.address}</dd>
          </div>
          <div>
            <dt>Registration number</dt>
            <dd>{org.registration || "Not required"}</dd>
          </div>
          {org.licence && (
            <div>
              <dt>Pharmacy licence</dt>
              <dd>{org.licence}</dd>
            </div>
          )}
        </dl>
        {feedback}
        {org.registration && (
          <button className="light" disabled={busy} onClick={showProof}>
            {proof ? "Hide document" : "View document"}
          </button>
        )}
        {src && (
          <img
            className="ops-proof"
            src={src}
            alt={"Registration document for " + name}
          />
        )}
        {transitions[state] && (
          <div className="actions">
            {Object.entries<string>(transitions[state]).map(
              ([next, action]) => (
                <button
                  key={next}
                  className={
                    ["review", "approved"].includes(next) ? "" : "light"
                  }
                  disabled={
                    busy ||
                    (next === "approved" && !(org.contact_verified || src))
                  }
                  onClick={() => decide(next, action)}
                >
                  {action}
                </button>
              ),
            )}
            {state === "review" && (
              <small>
                Contact verification and independent operational review precede
                approval. Legal verification is deferred.
              </small>
            )}
          </div>
        )}
      </div>
    </details>
  );
}

function TeamEntry({ member, save }: { member: Member; save: RecordAction }) {
  const { login, role, enabled, offboarded } = member;
  function manage(action: string, description: string, nextRole?: string) {
    if (
      confirm(
        description +
          " for " +
          login +
          "? All active sessions will end." +
          (action === "offboard" ? " This cannot be undone." : ""),
      )
    )
      save(
        "member",
        { login, action, role: nextRole },
        "Updated access for " + login + ".",
      );
  }
  return (
    <details className="ops-entry">
      <summary>
        <span>
          {login}
          <small>{roles[role] || role}</small>
        </span>
        <span>
          {offboarded ? "Offboarded" : enabled ? "Active" : "Suspended"}
        </span>
        <ChevronDown aria-hidden />
      </summary>
      <div className="ops-detail">
        {offboarded ? (
          <p>This member has left the organisation.</p>
        ) : (
          <>
            <div className="actions">
              {enabled ? (
                <>
                  <button
                    className="light"
                    onClick={() => manage("end_sessions", "End sessions")}
                  >
                    End sessions
                  </button>
                  <button
                    className="light"
                    onClick={() => manage("suspend", "Suspend access")}
                  >
                    Suspend
                  </button>
                </>
              ) : (
                <button onClick={() => manage("restore", "Restore access")}>
                  Restore access
                </button>
              )}
              <button
                className="light"
                onClick={() => manage("offboard", "Permanently remove access")}
              >
                Offboard
              </button>
            </div>
            {enabled && (
              <form
                className="ops-inline"
                onSubmit={(e) => {
                  e.preventDefault();
                  const next = String(
                    new FormData(e.currentTarget).get("role"),
                  );
                  if (next !== role)
                    manage("role", "Change role to " + roles[next], next);
                }}
              >
                <RoleSelect label="New role" exclude={role} />
                <button>Change role</button>
              </form>
            )}
          </>
        )}
      </div>
    </details>
  );
}

function Directory({
  data,
  api,
  save,
  offset,
  go,
}: {
  data: Overview;
  api: API;
  save: RecordAction;
  offset: number;
  go: (offset: number) => void;
}) {
  const [query, setQuery] = useState("");
  const [descending, setDescending] = useState(false);
  const [filter, setFilter] = useState("");
  const organisations = data.organisations;
  const source = organisations || data.members;
  const filtered = source.filter((row: Member | Organisation) => {
    const key = "name" in row ? row.name : row.login;
    const state = "state" in row ? row.state : row.role;
    return (
      (!filter || filter === state) &&
      key.toLowerCase().includes(query.trim().toLowerCase())
    );
  });
  if (descending) filtered.reverse();
  return (
    <>
      <div className="ops-tools">
        <label>
          Search this page
          <input
            type="search"
            placeholder={organisations ? "Registered name" : "Staff username"}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <label>
          {organisations ? "Verification status" : "Role"}
          <select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">
              {organisations ? "All statuses" : "All roles"}
            </option>
            {Object.entries(organisations ? states : roles).map(
              ([key, title]) => (
                <option key={key} value={key}>
                  {title}
                </option>
              ),
            )}
          </select>
        </label>
        <button className="light" onClick={() => setDescending(!descending)}>
          {descending ? "Z to A" : "A to Z"}
        </button>
      </div>
      {filtered.map((row: Member | Organisation) =>
        "name" in row ? (
          <RegistryEntry
            key={row.name + "-" + row.revision}
            org={row}
            api={api}
            save={save}
          />
        ) : (
          <TeamEntry
            key={row.login + "-" + row.role}
            member={row}
            save={save}
          />
        ),
      )}
      {!filtered.length && (
        <p>
          {source.length
            ? "No matches on this page. Try another name or clear the filters."
            : offset
              ? "No more records. Go back to the previous page."
              : organisations
                ? "No organisations have applied for verification."
                : "No staff accounts yet. Open Access requests to review applications."}
        </p>
      )}
      {(offset > 0 || source.length === 25) && (
        <div className="actions ops-pages">
          <button
            className="light"
            disabled={!offset}
            onClick={() => go(offset - 25)}
          >
            Previous
          </button>
          <span>Page {1 + offset / 25}</span>
          <button
            className="light"
            disabled={source.length < 25}
            onClick={() => go(offset + 25)}
          >
            Next
          </button>
        </div>
      )}
    </>
  );
}

function Partners({ data, save }: { data: Overview; save: RecordAction }) {
  return (
    <div className="ops-split">
      <section>
        <h2>Linked teams</h2>
        {!data.partners.length && <p>No pharmacy teams linked.</p>}
        {data.partners.map(({ partner, pharmacy, desk, active }) => (
          <article className="row ops-line" key={pharmacy + "/" + desk}>
            <div>
              <h3>{partner}</h3>
              <p>
                {active ? "Active" : "Revoked"} · {pharmacy} / {desk}
              </p>
            </div>
            <button
              className="light"
              onClick={() => {
                if (
                  confirm(
                    active
                      ? "Revoke " +
                          partner +
                          "? Open orders may need reconciliation."
                      : "Restore the partnership with " + partner + "?",
                  )
                )
                  save(
                    "partner",
                    { partner, pharmacy, desk, active: !active },
                    active
                      ? "Partnership revoked. Review order exceptions."
                      : "Partnership restored.",
                  );
              }}
            >
              {active ? "Revoke" : "Restore"}
            </button>
          </article>
        ))}
      </section>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const pair = Object.fromEntries(new FormData(e.currentTarget));
          if (
            confirm(
              "Approve " +
                pair.partner +
                " for the selected pharmacy and dispatch accounts?",
            )
          )
            save("partner", { ...pair, active: true }, "Partnership approved.");
        }}
      >
        <h2>Approve a partner</h2>
        <p>
          Use the operationally approved pharmacy’s registered name and both
          staff usernames from your team.
        </p>
        <label>
          Registered pharmacy
          <input name="partner" required maxLength={90} />
        </label>
        <label>
          Pharmacy username
          <input name="pharmacy" required maxLength={100} />
        </label>
        <label>
          Dispatch username
          <input name="desk" required maxLength={100} />
        </label>
        <button>Approve partnership</button>
      </form>
    </div>
  );
}

function Exceptions({ data, save }: { data: Overview; save: RecordAction }) {
  return (
    <div className="ops-split">
      <section>
        <h2>Orders to reconcile</h2>
        {!data.tasks.length && <p>No outstanding orders.</p>}
        {data.tasks.map((task) => (
          <article className="row ops-line" key={task.order_id}>
            <div>
              <h3>
                Order {task.order_id} · {task.status}
              </h3>
              <p>{task.reason}</p>
            </div>
            {["Cancelled", "Quarantined", "Delivered"].includes(task.status) ? (
              <button
                className="light"
                onClick={() => {
                  if (
                    confirm(
                      "Have you checked the stock and confirmed who holds the goods?",
                    )
                  )
                    save(
                      "resolve/" + task.order_id,
                      {},
                      "Order exception closed.",
                    );
                }}
              >
                Close exception
              </button>
            ) : (
              <small>Confirm custody with the pharmacy before closing.</small>
            )}
          </article>
        ))}
      </section>
      <section>
        <h2>Notification issues</h2>
        {!data.failures.length ? (
          <p>No failed or uncertain notifications.</p>
        ) : (
          <>
            {data.failures.map((f) => (
              <p key={f.state} className="row ops-line">
                <strong>{f.state}</strong>
                {f.total}
              </p>
            ))}
            <p>
              Ask the assigned pharmacy to check delivery receipts before
              resending.
            </p>
          </>
        )}
      </section>
    </div>
  );
}

function timestamp(value: string) {
  return (
    new Intl.DateTimeFormat("en-IN", {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: "Asia/Kolkata",
    }).format(new Date(value)) + " IST"
  );
}

function Monitoring({ health }: { health: Health }) {
  const readings = {
    "Worker heartbeat": health.worker ? "Current" : "Overdue",
    "Pending notifications": health.pending,
    "Oldest pending job": health.oldest + " s",
    "Failed or uncertain notifications": health.failures,
    "Database pool size": health.connections,
    "Waiting for a connection": health.waiting,
    "Last completed backup": health.last_backup
      ? timestamp(health.last_backup)
      : "No completed backup recorded",
    "Last verified restore": health.last_restore
      ? timestamp(health.last_restore)
      : "No record",
  };
  return (
    <div className="ops-split">
      <section>
        <h2>Service readings</h2>
        <dl>
          {Object.entries(readings).map(([name, value]) => (
            <div className="row ops-line" key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section>
        <h2>Alerts</h2>
        {health.alerts.length ? (
          health.alerts.map((message) => (
            <p className="ops-line" key={message}>
              {message}
            </p>
          ))
        ) : (
          <p>No active alerts.</p>
        )}
      </section>
    </div>
  );
}

const platformViews = {
  "Organisation verification":
    "Review contact verification and operational access for each organisation.",
  "Service health":
    "Review the worker, notification queue, database connections and recovery checks.",
};
const teamViews = {
  "Team members": "Manage roles and account access for your organisation.",
  "Organisation profile":
    "Manage your organisation contact and service details.",
  "Patient assignments": "Assign authorised staff to patient records.",
  "Access requests": "Verify applicants before sending invitations.",
  "Partner pharmacies": "Connect an approved pharmacy to a delivery team.",
  "Communication settings":
    "Prepare approved provider templates and view account email configuration.",
  Exceptions: "Review affected orders and notification issues.",
};

export function Operations({
  api,
  user,
  virtualFinance = false,
}: {
  api: API;
  virtualFinance?: boolean;
  user: { role: string; tenant: string };
}) {
  const views = {
    ...(user.role === "platform" ? platformViews : teamViews),
    ...(virtualFinance
      ? {
          "Virtual finance":
            "Configure fees and issue ledger-backed virtual funds.",
          Notifications: "Review operational notifications.",
          "Financial reports":
            "Review recorded payments, settlement and reconciliation.",
        }
      : {}),
    "Audit history": "Recent administrative actions, newest first.",
  };
  const [view, setView] = useState(Object.keys(views)[0]);
  const [data, setData] = useState<Overview>();
  const [offset, setOffset] = useState(0);
  const { run, busy, feedback, setNotice, clear } = useAction();
  function changeView(name: string) {
    clear();
    setView(name);
  }
  useEffect(() => {
    const selected = document.querySelector<HTMLElement>(
      ".ops-tabs [aria-pressed=true]",
    );
    if (
      selected &&
      selected.parentElement!.scrollWidth > selected.parentElement!.clientWidth
    ) {
      selected.scrollIntoView({ inline: "nearest", block: "nearest" });
    }
  }, [view]);
  async function load(next = offset) {
    const snapshot = await api("control/overview?offset=" + next);
    setOffset(next);
    setData(snapshot);
  }
  useEffect(() => {
    void run(() => load(0));
  }, []);
  const save: RecordAction = (path, body, message) =>
    run(async () => {
      await api("control/" + path, body);
      try {
        await load();
      } catch {
        setData(undefined);
        throw Error("Change saved. Refresh to see the latest records.");
      }
      setNotice(message);
    });
  return (
    <div className="operations">
      <Nav
        palette={
          busy || !data
            ? []
            : Object.entries(views).map(([name, hint]) => ({
                title: name,
                hint,
                group: "Administration",
                run: () => changeView(name),
              }))
        }
        action={
          <button
            disabled={busy}
            onClick={() =>
              run(async () => {
                await api("logout", {});
                location.reload();
              })
            }
          >
            <LogOut aria-hidden /> Sign out
          </button>
        }
      >
        <span>
          {user.tenant} ·{" "}
          {user.role === "platform" ? "Platform" : "Organisation"} administrator
          {import.meta.env.MODE === "training" ? " · Training" : ""}
        </span>
      </Nav>
      <main>
        <Header title={view} subtitle={views[view]}>
          {(view !== "Access requests" || !data) && (
            <button disabled={busy} onClick={() => run(() => load())}>
              <RefreshCw aria-hidden /> Refresh
            </button>
          )}
        </Header>
        <div className="wrap ops-body" aria-busy={busy}>
          <nav className="ops-tabs" aria-label="Administration">
            {Object.keys(views).map((name) => (
              <button
                disabled={busy || !data}
                key={name}
                aria-pressed={name === view}
                onClick={() => changeView(name)}
              >
                {name}
              </button>
            ))}
          </nav>
          {feedback}
          {data?.summary && (
            <dl className="ops-grid" aria-label="Platform totals">
              {[
                ["Organisations", data.summary.organisations],
                ["Enabled staff", data.summary.staff],
                ["Active partnerships", data.summary.partnerships],
                ["Open exceptions", data.summary.exceptions],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          )}
          {data &&
            (view === "Communication settings" ? (
              <Communications api={api} />
            ) : view === "Financial reports" ? (
              <FinancialReports api={api} />
            ) : view === "Organisation profile" ? (
              <OrganisationProfile api={api} />
            ) : view === "Patient assignments" ? (
              <PatientAssignments api={api} />
            ) : view === "Notifications" ? (
              <Inbox api={api} />
            ) : view === "Virtual finance" ? (
              <FinanceAdministration api={api} tenant={user.tenant} />
            ) : view === "Service health" ? (
              <Monitoring health={data.health} />
            ) : view === "Partner pharmacies" ? (
              <>
                <ConnectedPartners
                  api={api}
                  tenant={user.tenant}
                  onAccess={() => setView("Access requests")}
                />
                <Partners data={data} save={save} />
              </>
            ) : view === "Exceptions" ? (
              <Exceptions data={data} save={save} />
            ) : view === "Access requests" ? (
              <Access api={api} />
            ) : view === "Audit history" ? (
              <section>
                {data.history.length ? (
                  data.history.map((item, i) => (
                    <article className="ops-log ops-line" key={i}>
                      <strong>{item.action}</strong>
                      <span>{item.actor}</span>
                      <time dateTime={item.recorded}>
                        {timestamp(item.recorded)}
                      </time>
                    </article>
                  ))
                ) : (
                  <p>No administrative actions recorded.</p>
                )}
              </section>
            ) : (
              <Directory
                key={offset}
                data={data}
                api={api}
                save={save}
                offset={offset}
                go={(next) =>
                  run(async () => {
                    await load(next);
                    window.scrollTo(0, 0);
                  })
                }
              />
            ))}
        </div>
      </main>
    </div>
  );
}
