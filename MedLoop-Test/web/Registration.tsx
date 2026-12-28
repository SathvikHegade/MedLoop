import React, { useState } from "react";
import { Nav } from "./Public";

type Api = (path: string, body?: object) => Promise<any>;

export function Registration({
  api,
  token = "",
  completed = false,
}: {
  api: Api;
  token?: string;
  completed?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState(
    completed
      ? "Contact verified. Independent operational approval is required before sign-in."
      : "",
  );
  const [codes, setCodes] = useState<string[]>([]);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const values = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true);
    setError("");
    try {
      const result = await api(
        token ? "registration/verify" : "registration",
        token ? { token, secret: values.secret } : values,
      );
      setMessage(result.message);
      setCodes(result.codes || []);
      if (token)
        history.replaceState(
          null,
          "",
          location.pathname + "#organisation-verified",
        );
    } catch (e) {
      setError(e.message || "Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="operations">
      <Nav
        action={
          <a className="btn" href="#staff">
            Staff sign in
          </a>
        }
      />
      <main className="wrap section">
        <h1>
          {token
            ? "Verify your organisation contact"
            : "Register your organisation"}
        </h1>
        <p>
          Contact verification and independent operational approval are
          required. Legal verification is deferred.
        </p>
        {error && (
          <p role="alert" className="problem">
            {error}
          </p>
        )}
        {message ? (
          <section className="panel">
            <p role="status">{message}</p>
            {codes.length > 0 && (
              <>
                <h2>Private one-use sign-in codes</h2>
                <p>
                  Save these privately. Use one unused code each time you sign
                  in after approval.
                </p>
                <ul>
                  {codes.map((code) => (
                    <li key={code}>
                      <code>{code}</code>
                    </li>
                  ))}
                </ul>
                <button onClick={() => setCodes([])}>
                  I have saved my codes
                </button>
              </>
            )}
            <a href="#staff">Go to staff sign in</a>
          </section>
        ) : (
          <form className="panel ops-narrow" onSubmit={submit} aria-busy={busy}>
            {!token && (
              <>
                <label>
                  Organisation name
                  <input
                    name="name"
                    required
                    minLength={3}
                    maxLength={90}
                    autoComplete="organization"
                  />
                </label>
                <label>
                  Organisation type
                  <select name="kind" required>
                    <option value="clinic">Clinic</option>
                    <option value="hospital">Hospital</option>
                    <option value="pharmacy">Pharmacy</option>
                  </select>
                </label>
                <label>
                  Owner or administrator name
                  <input
                    name="representative"
                    required
                    minLength={2}
                    maxLength={100}
                    autoComplete="name"
                  />
                </label>
                <label>
                  Contact email
                  <input
                    name="contact"
                    type="email"
                    required
                    maxLength={150}
                    autoComplete="email"
                  />
                </label>
                <label>
                  Mobile number with country code
                  <input
                    name="mobile"
                    type="tel"
                    required
                    pattern="[+][1-9][0-9]{7,14}"
                    autoComplete="tel"
                  />
                </label>
                <label>
                  Business address
                  <input
                    name="address"
                    required
                    minLength={5}
                    maxLength={250}
                    autoComplete="street-address"
                  />
                </label>
                <label>
                  Service location
                  <input
                    name="service_location"
                    required
                    minLength={2}
                    maxLength={100}
                  />
                </label>
                <label>
                  Administrator username
                  <input
                    name="login"
                    required
                    pattern="[a-z0-9][a-z0-9._-]{2,79}"
                    autoComplete="username"
                  />
                </label>
              </>
            )}
            <label>
              {token ? "Registration password" : "Choose a password"}
              <input
                name="secret"
                type="password"
                required
                minLength={14}
                maxLength={200}
                autoComplete={token ? "current-password" : "new-password"}
              />
            </label>
            <button disabled={busy}>
              {busy
                ? "Please wait..."
                : token
                  ? "Verify contact"
                  : "Register and verify contact"}
            </button>
          </form>
        )}
        {!token && !completed && (
          <details className="panel ops-narrow">
            <summary>Verification link expired or missing?</summary>
            <p>
              Use your administrator username and registration password. A new
              link replaces the previous link.
            </p>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (busy) return;
                const body = Object.fromEntries(new FormData(e.currentTarget));
                setBusy(true);
                setError("");
                try {
                  const result = await api("registration/resend", body);
                  setMessage(result.message);
                } catch (e) {
                  setError(e.message);
                } finally {
                  setBusy(false);
                }
              }}
            >
              <label>
                Registered administrator username
                <input name="login" required autoComplete="username" />
              </label>
              <label>
                Registration password
                <input
                  name="secret"
                  type="password"
                  required
                  minLength={14}
                  autoComplete="current-password"
                />
              </label>
              <button disabled={busy}>Resend verification link</button>
            </form>
          </details>
        )}
      </main>
    </div>
  );
}
