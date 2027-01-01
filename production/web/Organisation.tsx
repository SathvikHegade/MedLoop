import React, { useEffect, useState } from "react";
type API = (path: string, body?: object) => Promise<any>;

export function OrganisationProfile({ api }: { api: API }) {
  const [data, update] = useState<any>();
  const [error, fail] = useState("");
  const [message, inform] = useState("");
  const [busy, work] = useState(false);
  async function load() {
    try {
      update(await api("organisation/profile"));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    void load();
  }, [api]);
  return (
    <section className="panel">
      <h2>Organisation profile</h2>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {message && <p role="status">{message}</p>}
      {data && (
        <form
          key={data.revision}
          onSubmit={async (e) => {
            e.preventDefault();
            if (busy) return;
            const fields = Object.fromEntries(new FormData(e.currentTarget));
            work(true);
            fail("");
            try {
              await api("organisation/profile", {
                ...fields,
                revision: data.revision,
                service_areas: String(fields.service_areas)
                  .split("\n")
                  .map((area) => area.trim())
                  .filter(Boolean),
              });
              await load();
              inform("Profile saved.");
            } catch (e) {
              fail(e.message);
            } finally {
              work(false);
            }
          }}
        >
          <h3>{data.name}</h3>
          <p>
            {data.contact} / Email{" "}
            {data.contact_verified ? "verified" : "unverified"}
          </p>
          <p>Legal verification / {data.legal_status}</p>
          <label>
            Representative
            <input
              name="representative"
              required
              minLength={2}
              maxLength={100}
              defaultValue={data.representative}
            />
          </label>
          <label>
            Business address
            <input
              name="address"
              required
              minLength={5}
              maxLength={250}
              defaultValue={data.address}
            />
          </label>
          <label>
            Contact mobile number
            <input
              name="mobile"
              type="tel"
              required
              pattern="[+][1-9][0-9]{7,14}"
              defaultValue={data.mobile}
            />
          </label>
          <label>
            Service location
            <input
              name="service_location"
              required
              minLength={2}
              maxLength={100}
              defaultValue={data.service_location}
            />
          </label>
          <label>
            Coarse delivery areas, one per line
            <textarea
              name="service_areas"
              required
              defaultValue={(data.service_areas || []).join("\n")}
            />
          </label>
          <button disabled={busy}>Save organisation profile</button>
        </form>
      )}
    </section>
  );
}

export function PatientAssignments({ api }: { api: API }) {
  const [data, update] = useState<any>();
  const [query, search] = useState("");
  const [offset, setOffset] = useState(0);
  const [error, fail] = useState("");
  const [busy, work] = useState(false);
  const [notice, inform] = useState("");
  async function load(next = offset) {
    fail("");
    try {
      update(
        await api(
          "organisation/assignments?offset=" +
            next +
            "&q=" +
            encodeURIComponent(query),
        ),
      );
      setOffset(next);
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    void load(0);
  }, [api]);
  return (
    <section>
      <h2>Patient team assignments</h2>
      <p>Reconcile open orders before changing pharmacy or delivery staff.</p>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void load(0);
        }}
      >
        <label>
          Patient name or number
          <input value={query} onChange={(e) => search(e.target.value)} />
        </label>
        <button>Find patients</button>
      </form>
      {data && (
        <>
          {!data.patients.length && <p>No matching patients.</p>}
          {data.patients.map((row) => (
            <details className="panel" key={row.id}>
              <summary>
                {row.name} / Patient #{row.id}
              </summary>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (busy) return;
                  const fields = Object.fromEntries(
                    new FormData(e.currentTarget),
                  );
                  if (
                    !confirm(
                      "Save this patient's new care team? Previous staff will lose access to this record.",
                    )
                  )
                    return;
                  work(true);
                  fail("");
                  try {
                    await api("organisation/assignments", {
                      ...fields,
                      patient: row.id,
                    });
                    await load();
                    inform("Patient team updated.");
                  } catch (e) {
                    fail(e.message);
                  } finally {
                    work(false);
                  }
                }}
              >
                {[
                  ["clinic", "Clinic staff", row.clinic],
                  ["pharmacy", "Pharmacy staff", row.pharmacy],
                  ["ops", "Delivery staff", row.desk],
                ].map(([role, label, value]) => (
                  <label key={role}>
                    {label}
                    <select
                      name={role === "ops" ? "desk" : role}
                      required
                      defaultValue={value}
                    >
                      {data.members
                        .filter((member) => member.role === role)
                        .map((member) => (
                          <option value={member.login} key={member.login}>
                            {member.login}
                          </option>
                        ))}
                    </select>
                  </label>
                ))}
                <button disabled={busy}>Save patient team</button>
              </form>
            </details>
          ))}
          <div className="actions">
            <button
              disabled={!offset}
              onClick={() => load(Math.max(0, offset - 50))}
            >
              Previous patients
            </button>
            <button
              disabled={data.patients.length < 50}
              onClick={() => load(offset + 50)}
            >
              More patients
            </button>
          </div>
        </>
      )}
    </section>
  );
}

export function CareContext({
  api,
  current,
  revision,
}: {
  api: API;
  current: string;
  revision?: unknown;
}) {
  const [rows, update] = useState<any[]>([]);
  const [error, fail] = useState("");
  useEffect(() => {
    let live = true;
    api("partners/contexts")
      .then((data) => {
        if (live) update(data.items);
      })
      .catch((e) => {
        if (live) fail(e.message);
      });
    return () => {
      live = false;
    };
  }, [api, current, revision]);
  return (
    <>
      {rows.length > 1 && (
        <label>
          Workspace
          <select
            value={current}
            onChange={async (e) => {
              const next = e.target.value;
              if (
                !confirm(
                  "Switch to " + next + "? Save any unfinished form first.",
                )
              )
                return;
              try {
                await api("partners/context", { tenant: next });
                location.reload();
              } catch (e) {
                fail(e.message);
              }
            }}
          >
            {rows.map((row) => (
              <option value={row.tenant} key={row.tenant}>
                {row.tenant}
              </option>
            ))}
          </select>
        </label>
      )}
      {error && <span role="alert">{error}</span>}
    </>
  );
}

export function ConnectedPartners({
  api,
  tenant,
  onAccess,
}: {
  api: API;
  tenant: string;
  onAccess: () => void;
}) {
  const [rows, update] = useState<any[]>([]);
  const [directory, setDirectory] = useState<any[]>([]);
  const [members, setMembers] = useState<any[]>([]);
  const [error, fail] = useState("");
  const [notice, inform] = useState("");
  const [busy, work] = useState(false);
  async function load() {
    try {
      const [requests, pharmacies, team] = await Promise.all([
        api("partners"),
        api("partners/directory"),
        api("organisation/assignments"),
      ]);
      update(requests);
      setDirectory(pharmacies);
      setMembers(team.members);
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    void load();
  }, [api]);
  async function decide(id: number, body: object) {
    if (busy) return;
    work(true);
    fail("");
    inform("");
    try {
      await api("partners/" + id, body);
      await load();
      inform("Partnership updated.");
    } catch (e) {
      fail(e.message);
    } finally {
      work(false);
    }
  }
  return (
    <section className="panel">
      <div className="row">
        <h2>Organisation partnerships</h2>
        <button className="light" onClick={load}>
          Refresh partnerships
        </button>
      </div>
      <p>
        The clinic requests access and the pharmacy independently accepts with
        named staff.
      </p>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          const partner = new FormData(e.currentTarget).get("partner");
          work(true);
          fail("");
          try {
            await api("partners", { partner });
            await load();
            inform("Partnership request recorded.");
          } catch (e) {
            fail(e.message);
          } finally {
            work(false);
          }
        }}
      >
        <label>
          Approved pharmacy
          <select name="partner" required>
            <option value="">Choose a pharmacy</option>
            {directory
              .filter((row) => row.name !== tenant)
              .map((row) => (
                <option key={row.name} value={row.name}>
                  {row.name} / {row.service_location}
                </option>
              ))}
          </select>
        </label>
        <button
          disabled={busy || !directory.some((row) => row.name !== tenant)}
        >
          Request pharmacy partnership
        </button>
      </form>
      {!rows.length && <p>No partnership requests yet.</p>}
      {rows.map((row) => (
        <article key={row.id}>
          <h3>
            {row.clinic} / {row.partner}
          </h3>
          <p>{row.state}</p>
          {row.pharmacy && (
            <p>
              Pharmacy staff {row.pharmacy} / Delivery staff {row.desk}
            </p>
          )}
          {row.state === "pending" && row.partner === tenant && (
            <>
              {!members.some((member) => member.role === "pharmacy") ||
              !members.some((member) => member.role === "ops") ? (
                <p>
                  Invite pharmacy and delivery staff first.{" "}
                  <button className="light" onClick={onAccess}>
                    Open staff access
                  </button>
                </p>
              ) : (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    const selected = Object.fromEntries(
                      new FormData(e.currentTarget),
                    );
                    if (
                      confirm(
                        "Approve this clinic's care team access for the selected staff?",
                      )
                    )
                      void decide(row.id, { ...selected, action: "accept" });
                  }}
                >
                  {[
                    ["pharmacy", "Pharmacy staff"],
                    ["ops", "Delivery staff"],
                  ].map(([role, label]) => (
                    <label key={role}>
                      {label}
                      <select name={role === "ops" ? "desk" : role} required>
                        {members
                          .filter((member) => member.role === role)
                          .map((member) => (
                            <option key={member.login} value={member.login}>
                              {member.login}
                            </option>
                          ))}
                      </select>
                    </label>
                  ))}
                  <button disabled={busy}>Accept partnership</button>
                </form>
              )}
              <button
                className="light"
                disabled={busy}
                onClick={() => decide(row.id, { action: "reject" })}
              >
                Reject request
              </button>
            </>
          )}
          {row.state === "active" && (
            <button
              className="light"
              disabled={busy}
              onClick={() => {
                if (
                  confirm(
                    "Revoke this partnership? Open orders will stop for reconciliation.",
                  )
                )
                  void decide(row.id, { action: "revoke" });
              }}
            >
              Revoke partnership
            </button>
          )}
        </article>
      ))}
    </section>
  );
}

export function PartnerReturns({ api }: { api: API }) {
  const [rows, update] = useState<any[]>([]);
  const [error, fail] = useState("");
  async function load() {
    try {
      update(await api("partners/returns"));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    void load();
  }, [api]);
  return (
    <section className="panel">
      <h2>Returned packs awaiting reconciliation</h2>
      <p>
        Confirm the physical return before closing custody. Returned packs are
        quarantined.
      </p>
      {error && <p role="alert">{error}</p>}
      {!rows.length && <p>No returns awaiting reconciliation.</p>}
      {rows.map((row) => (
        <article key={row.id}>
          <h3>
            Order #{row.id} / {row.sku}
          </h3>
          <p>
            {row.outstanding} pack(s) / {row.tenant}
          </p>
          <p>{row.next_step}</p>
          <button
            onClick={async () => {
              if (
                !confirm(
                  "Have these packs physically returned to pharmacy custody for quarantine?",
                )
              )
                return;
              try {
                await api("partners/returns/" + row.id, { confirmed: true });
                await load();
              } catch (e) {
                fail(e.message);
              }
            }}
          >
            Confirm return and quarantine
          </button>
        </article>
      ))}
    </section>
  );
}
