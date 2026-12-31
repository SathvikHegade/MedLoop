import React, { useEffect, useRef, useState } from "react";
import { Nav } from "./Public";
import { ArrowRight, ShieldCheck } from "lucide-react";

export function accountRoute() {
  const match = /^#(reset|activate)\/(.*)$/.exec(location.hash);
  if (!match) return { hash: location.hash, token: "" };
  const hash = "#" + match[1];
  history.replaceState(null, "", location.pathname + hash);
  return { hash, token: match[2] };
}

export const patientHelp = (
  <details className="support code-help">
    <summary>
      Code expired or lost? <span lang="kn">ಕೋಡ್ ಕಳೆದುಹೋಗಿದೆಯೇ?</span>
    </summary>
    <p>
      Visit the clinic that invited you. After verifying your identity, staff
      can issue a new code for the same record. The old code stops working. Use
      the new code once within 15 minutes. Your consent choices stay the same.
    </p>
    <p lang="kn">
      ಕೋಡ್ ಅವಧಿ ಮುಗಿದಿದ್ದರೆ ಅಥವಾ ಕಳೆದುಹೋಗಿದ್ದರೆ ನಿಮ್ಮನ್ನು ಆಹ್ವಾನಿಸಿದ ಕ್ಲಿನಿಕ್‌ಗೆ ಭೇಟಿ ನೀಡಿ. ಗುರುತನ್ನು
      ಪರಿಶೀಲಿಸಿದ ನಂತರ ಅದೇ ದಾಖಲೆಗೆ ಹೊಸ ಕೋಡ್ ನೀಡುತ್ತಾರೆ. ಹಳೆಯ ಕೋಡ್ ಕೆಲಸ ಮಾಡುವುದಿಲ್ಲ. ಹೊಸ ಕೋಡ್
      ಅನ್ನು 15 ನಿಮಿಷಗಳಲ್ಲಿ ಒಮ್ಮೆ ಮಾತ್ರ ಬಳಸಿ. ನಿಮ್ಮ ಸಮ್ಮತಿಯ ಆಯ್ಕೆಗಳು ಬದಲಾಗುವುದಿಲ್ಲ.
    </p>
  </details>
);

const pages = {
  request: [
    "Request access",
    "Use your work email and the name your organisation uses in MedLoop.",
    "Send request",
    "How approval works",
    "An operator checks your employment, work address and role. If approved, you receive an invitation by email and verification codes separately.",
  ],
  activate: [
    "Activate your account",
    "Use your invitation and one privately delivered verification code.",
    "Activate account",
    "Keep your codes private",
    "Invitations expire after 15 minutes. Ask your operator for a replacement if yours has expired or was revoked. Each verification code works once.",
  ],
  forgot: [
    "Forgot password?",
    "Enter your staff username to request a reset link.",
    "Send reset link",
    "Can’t receive a link?",
    "Only a verified work address can receive a reset link. If you have no verified address or lost your second factor, ask your operator for help.",
  ],
  reset: [
    "Reset your password",
    "Choose a new password. Your previous sessions will end.",
    "Change password",
    "After the change",
    "Your verification codes stay the same. Sign in again with your new password. The reset link works once within 15 minutes.",
  ],
  help: [
    "Request sign-in help",
    "Your operator will check your identity in person.",
    "Request help",
    "Protect your information",
    "Use your staff username and organisation only. Never share medical details, passwords or verification codes. A lost factor needs a separate identity check.",
  ],
  review: [
    "Operator review",
    "Use a private key from the authorised operator console.",
    "Open review queue",
    "Independent verification",
    "Check the work address, organisation, employment and permitted role against independent records. Only approve someone else. Never send codes with the invitation.",
  ],
};

export function Review({ queue, decide, refresh, close }) {
  return (
    <div className="review">
      <h2>{queue.organisation}</h2>
      <p>
        Authorised role for this session <strong>{queue.role}</strong>
      </p>
      <div className="actions">
        <button onClick={refresh}>Refresh</button>
        <button className="light" onClick={close}>
          End review
        </button>
      </div>
      <h3>Access requests</h3>
      {!queue.applications.length && <p>No applications to review.</p>}
      {queue.applications.map((row) => (
        <article key={row.id}>
          <strong>{row.email}</strong>
          <p>
            Request {row.id} — {row.state} {row.role}
          </p>
          {row.state === "pending" && (
            <div className="actions">
              <button onClick={() => decide(row.id, "approve")}>
                Verify and approve
              </button>
              <button
                className="light"
                onClick={() => decide(row.id, "reject")}
              >
                Reject
              </button>
            </div>
          )}
          {["expired", "invited", "failed"].includes(row.state) && (
            <div className="actions">
              {row.role === queue.role && (
                <button onClick={() => decide(row.id, "resend")}>
                  Reissue invitation
                </button>
              )}
              <button
                className="light"
                onClick={() => decide(row.id, "revoke")}
              >
                Revoke
              </button>
            </div>
          )}
        </article>
      ))}
      <h3>Assisted recovery</h3>
      {!queue.support.length && <p>No open help requests.</p>}
      {queue.support.map((row) => (
        <article key={row.id}>
          <strong>{row.login}</strong>
          <p>
            Case {row.id} — {row.reason}
          </p>
          <p>
            Verify identity through the organisation. Complete recovery in the
            private operator console. Reissue lost factors separately.
          </p>
          <button onClick={() => decide(row.id, "resolve")}>
            Record resolution
          </button>
        </article>
      ))}
    </div>
  );
}

export function AccountPage({ page, token, api }) {
  const [title, subtitle, action, heading, guidance] = pages[page];
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [codes, setCodes] = useState<string[]>([]);
  const [queue, setQueue] = useState<any>();
  const key = useRef("");
  const result = useRef<HTMLDivElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const finish = page === "reset" || page === "activate";
  const review = page === "review";
  useEffect(() => {
    document.title = title + " · MedLoop";
    titleRef.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [page]);
  useEffect(() => {
    if (!busy && (error || message)) result.current?.focus();
  }, [error, message, busy]);
  useEffect(() => {
    if (!queue) return undefined;
    const id = setTimeout(() => {
      key.current = "";
      setQueue(null);
      setCodes([]);
      setMessage("");
      setError("Review closed. Open a fresh operator session.");
    }, queue.remaining_ms);
    return () => clearTimeout(id);
  }, [queue]);
  async function run(task) {
    if (busy) return;
    setError("");
    setMessage("");
    setBusy(true);
    try {
      await task();
    } catch (e) {
      if (e.status === 403 && review) {
        key.current = "";
        setQueue(null);
        setCodes([]);
      }
      setError(
        e instanceof TypeError
          ? "Connection interrupted. Check what was saved before retrying."
          : e.message,
      );
    } finally {
      setBusy(false);
    }
  }
  const send = (path, data = {}) => api("accounts/" + path, data, key.current);
  async function load() {
    setQueue(await send("queue"));
  }
  function submit(e) {
    e.preventDefault();
    const b: any = Object.fromEntries(new FormData(e.currentTarget));
    run(async () => {
      if (review) {
        key.current = String(b.key).trim();
        await load();
        setMessage("Review queue opened.");
        return;
      }
      if (finish) {
        if (b.secret !== b.repeat)
          throw Error("Passwords do not match. Enter the same password twice.");
        delete b.repeat;
        b.token =
          token ||
          String(b.token || "")
            .trim()
            .split("#" + page + "/")
            .pop();
        b.purpose = page;
      }
      const response = await send(finish ? "finish" : page, b);
      setMessage(response.message);
    });
  }
  function decide(item, operation) {
    const verified = ["approve", "resend", "resolve"].includes(operation);
    if (
      !confirm(
        operation === "resolve"
          ? "Have you verified identity and completed support separately?"
          : verified
            ? "Have you independently verified the person, work address, organisation and authority for the " +
              queue.role +
              " role?"
            : "Confirm this decision?",
      )
    )
      return;
    run(async () => {
      const r = await send("decision", { item, action: operation, verified });
      setCodes(r.codes || []);
      setMessage(r.message);
      if (!r.codes) await load();
    });
  }
  return (
    <>
      <Nav
        action={
          <a href="#staff" className="btn">
            Staff sign in
          </a>
        }
      />
      <main className="entry">
        <header className="band">
          <div className="wrap section">
            <span className="eyebrow">
              MedLoop /{" "}
              {import.meta.env.MODE === "training"
                ? "Training"
                : "Secure access"}
            </span>
            <h1 ref={titleRef} tabIndex={-1}>
              {title}
            </h1>
            <p>{subtitle}</p>
          </div>
        </header>
        <div className="wrap section sign access">
          <div className="access-content" aria-busy={busy}>
            {(message || error) && (
              <div className="access-result" ref={result} tabIndex={-1}>
                {error && (
                  <p role="alert" className="problem">
                    {error}
                  </p>
                )}
                {message && <p role="status">{message}</p>}
              </div>
            )}
            {codes.length > 0 ? (
              <div className="review">
                <ol>
                  {codes.map((code, i) => (
                    <li key={i}>
                      <code>{code}</code>
                    </li>
                  ))}
                </ol>
                <button
                  onClick={() => {
                    setCodes([]);
                    run(load);
                  }}
                >
                  Hide codes and return to queue
                </button>
              </div>
            ) : queue ? (
              <Review
                queue={queue}
                decide={decide}
                refresh={() => run(load)}
                close={() =>
                  run(async () => {
                    await send("close");
                    key.current = "";
                    location.hash = "staff";
                  })
                }
              />
            ) : (
              !message && (
                <form onSubmit={submit}>
                  {page === "request" && (
                    <label>
                      Work email
                      <input
                        type="email"
                        required
                        name="email"
                        autoComplete="email"
                        maxLength={200}
                      />
                    </label>
                  )}
                  {["forgot", "help"].includes(page) && (
                    <label>
                      Staff username
                      <input
                        name="login"
                        required
                        autoComplete="username"
                        maxLength={100}
                        autoCapitalize="none"
                      />
                    </label>
                  )}
                  {["request", "help"].includes(page) && (
                    <label>
                      Organisation
                      <input
                        name="organisation"
                        required
                        minLength={2}
                        autoComplete="organization"
                        maxLength={100}
                      />
                    </label>
                  )}
                  {page === "help" && (
                    <label>
                      What do you need help with?
                      <select name="reason">
                        <option value="password">Work email or password</option>
                        <option value="factor">Lost verification codes</option>
                      </select>
                    </label>
                  )}
                  {review && (
                    <label>
                      Private operator key
                      <input
                        name="key"
                        type="password"
                        required
                        autoComplete="off"
                      />
                    </label>
                  )}
                  {finish && (
                    <>
                      {!token && (
                        <label>
                          {page === "reset" ? "Reset link" : "Invitation link"}
                          <input
                            type="password"
                            name="token"
                            required
                            autoComplete="off"
                            maxLength={500}
                          />
                        </label>
                      )}
                      <label>
                        New password <small>Use at least 14 characters.</small>
                        <input
                          name="secret"
                          minLength={14}
                          maxLength={200}
                          type="password"
                          autoComplete="new-password"
                          required
                        />
                      </label>
                      <label>
                        Confirm password
                        <input
                          name="repeat"
                          autoComplete="new-password"
                          type="password"
                          required
                          maxLength={200}
                        />
                      </label>
                      {page === "activate" && (
                        <label>
                          One-time verification code
                          <input
                            name="factor"
                            type="password"
                            required
                            autoComplete="one-time-code"
                            maxLength={128}
                          />
                        </label>
                      )}
                    </>
                  )}
                  <button disabled={busy}>
                    {busy ? "Please wait…" : action} <ArrowRight />
                  </button>
                </form>
              )
            )}
            <div className="access-links">
              {page === "forgot" && message && (
                <button className="light" onClick={() => setMessage("")}>
                  Request another link
                </button>
              )}
              {page === "reset" && error && (
                <a href="#forgot">Request a new reset link</a>
              )}
              {!review && <a href="#staff">Back to staff sign-in</a>}
            </div>
          </div>
          <section className="guidance">
            <ShieldCheck />
            <h2>{heading}</h2>
            <p>{guidance}</p>
            {["forgot", "reset", "activate"].includes(page) && (
              <a href="#help">Request sign-in help</a>
            )}
            {import.meta.env.MODE === "training" && (
              <p>
                Training only. Use fictional details. Delivery is simulated.
              </p>
            )}
          </section>
        </div>
      </main>
    </>
  );
}
