import React, { useState, useRef, useEffect } from "react";
import { Truck, CheckCircle, MessageSquare } from "lucide-react";
const channels = ["sms", "whatsapp"];
const title = (v) => (v === "sms" ? "SMS" : "WhatsApp");
const defaultAreas = [
  "Indiranagar",
  "Domlur",
  "Ulsoor",
  "Koramangala",
  "Jayanagar",
];

export function Contact({ initial, patient, api }) {
  const [contact, setContact] = useState(initial),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [message, setMessage] = useState("");
  const feedback = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (message || error) feedback.current?.focus();
  }, [message, error]);
  async function save(op, data, form) {
    if (busy) return;
    setBusy(true);
    setMessage("");
    setError("");
    try {
      const result = await api("parcel/contacts/" + patient + "/" + op, {
        ...data,
        revision: contact.revision,
      });
      setContact(result);
      if (op !== "start") form.reset();
      setMessage(
        op === "start"
          ? result.simulated
            ? "Verification code sent to the private test inbox. It expires in five minutes."
            : "The provider accepted the code request. The code expires in five minutes."
          : op === "verify"
            ? "Channel verified. Record the patient’s choices below."
            : "Delivery choices saved.",
      );
    } catch (e) {
      setError(
        e instanceof TypeError
          ? "Check the connection and refresh."
          : e.message,
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="parcel-contact">
      <summary>
        <MessageSquare />
        Delivery updates
      </summary>
      <p>
        Ask the patient for permission to send refill, virtual payment and
        delivery updates. Verify each requested channel. No app or patient login
        is needed.
      </p>
      <p>
        <strong>
          {contact.suffix
            ? "Mobile ending in " + contact.suffix
            : "No verified mobile"}
        </strong>
      </p>
      <div className="row">
        {channels.map((ch) => (
          <span key={ch}>
            {title(ch)} ·{" "}
            {contact[ch]
              ? "On"
              : contact[ch + "_at"]
                ? "Verified, off"
                : "Unverified"}
          </span>
        ))}
      </div>
      <div ref={feedback} tabIndex={-1}>
        {message && <p role="status">{message}</p>}
        {error && (
          <p role="alert" className="problem">
            {error}
          </p>
        )}
      </div>
      {!contact.available?.length && (
        <p>Messaging is paused. You can still turn off existing permissions.</p>
      )}
      {contact.available?.length > 0 && (
        <form
          aria-busy={busy}
          onSubmit={(e) => {
            e.preventDefault();
            const form = e.currentTarget;
            const f = new FormData(form);
            if (
              !contact.version ||
              confirm(
                "If the mobile number changes, both permissions and all pending delivery updates for the old number will be cancelled. Continue?",
              )
            )
              save(
                "start",
                {
                  mobile: f.get("mobile"),
                  channel: f.get("channel"),
                  requested: true,
                },
                form,
              );
          }}
        >
          <label>
            {contact.simulated
              ? "Fictional mobile number"
              : "Indian mobile number"}
            <input
              type="tel"
              name="mobile"
              autoComplete="off"
              pattern={
                contact.simulated ? "[+]91000000[0-9]{4}" : "[+]91[6-9][0-9]{9}"
              }
              placeholder={
                contact.simulated ? "+91000000XXXX" : "+91XXXXXXXXXX"
              }
              required
            />
            <small>
              {contact.simulated
                ? "Use +91000000 followed by four test digits."
                : "Use +91 followed by ten digits."}
            </small>
          </label>
          <label>
            Verify by
            <select name="channel">
              {contact.available.map((ch) => (
                <option key={ch} value={ch}>
                  {title(ch)}
                </option>
              ))}
            </select>
          </label>
          <label className="choice">
            <input type="checkbox" required name="requested" />
            The patient requested a code on this channel
          </label>
          <button disabled={busy}>
            {contact.channel ? "Send code again" : "Send verification code"}
          </button>
        </form>
      )}
      {contact.channel && contact.available?.includes(contact.channel) && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            save(
              "verify",
              { code: new FormData(e.currentTarget).get("code") },
              e.currentTarget,
            );
          }}
        >
          <label>
            {title(contact.channel)} verification code
            <input
              type="password"
              name="code"
              inputMode="numeric"
              autoComplete="off"
              pattern="[0-9]{6}"
              required
            />
          </label>
          <button disabled={busy}>Verify code</button>
        </form>
      )}
      <form
        key={contact.revision}
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          save(
            "choices",
            {
              language: f.get("language"),
              sms: f.has("sms"),
              whatsapp: f.has("whatsapp"),
            },
            e.currentTarget,
          );
        }}
      >
        <label>
          Delivery language
          <select name="language" defaultValue={contact.language}>
            <option>English</option>
            <option>Kannada</option>
          </select>
        </label>
        <fieldset>
          <legend>Patient’s delivery permissions</legend>
          {channels.map((ch) => (
            <label className="choice" key={ch}>
              <input
                type="checkbox"
                disabled={
                  !contact[ch + "_at"] ||
                  (!contact[ch] && !contact.available?.includes(ch))
                }
                name={ch}
                defaultChecked={contact[ch]}
              />
              Allow {title(ch)} updates
            </label>
          ))}
        </fieldset>
        <small>
          Uncheck and save to opt out. A STOP reply also turns off that channel
          for this handset.
        </small>
        <button disabled={busy || !contact.version}>
          Save delivery choices
        </button>
      </form>
    </details>
  );
}

export function Parcel({ parcel, ops, quantity, send, areas = defaultAreas }) {
  const [area, setArea] = useState("");
  const moving = parcel.state === "In transit";
  const ready = parcel.state === "Packed";
  const retry = parcel.state === "Failed";
  const when = (date) =>
    new Date(date).toLocaleString("en-GB", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: "Asia/Kolkata",
    }) + " IST";
  return (
    <div className="parcel">
      {!ops && (
        <b>
          <Truck /> {parcel.ref}
        </b>
      )}
      {parcel.state === "Partial" && (
        <p>
          Partial delivery. {parcel.outstanding} outstanding ·{" "}
          {parcel.remainder} · {parcel.remainder_state}
        </p>
      )}
      {parcel.state === "Cancelled" && (
        <p>Cancelled. Reconcile released packs.</p>
      )}
      {moving && (
        <p>
          {parcel.seen
            ? "Last report near " + parcel.area + ", " + when(parcel.seen)
            : "Location unavailable."}
        </p>
      )}
      <div className="parcel-channels">
        {channels.map((ch) => (
          <span key={ch}>
            {title(ch)} ·{" "}
            {parcel.channels.find((x) => x.channel === ch)?.state || "Off"}
          </span>
        ))}
      </div>
      {ops && (ready || retry || moving) && (
        <>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              const date = (key) =>
                f.get(key) ? String(f.get(key)) + ":00+05:30" : null;
              const report = area
                ? {
                    area,
                    observed: date("observed"),
                    eta: date("eta"),
                    delayed: f.has("delayed"),
                  }
                : null;
              send(moving ? "report" : retry ? "retry" : "dispatch", {
                report,
              });
            }}
          >
            <label>
              Courier-reported area
              <select
                value={area}
                onChange={(e) => setArea(e.target.value)}
                required={moving}
              >
                <option value="">
                  {moving ? "Choose an area" : "Location unavailable"}
                </option>
                {areas.map((a) => (
                  <option key={a}>{a}</option>
                ))}
              </select>
            </label>
            {area && (
              <>
                <label>
                  Observed at (IST)
                  <input name="observed" type="datetime-local" required />
                </label>
                <label>
                  Estimated arrival (IST, optional)
                  <input name="eta" type="datetime-local" />
                </label>
                {moving && (
                  <label className="choice">
                    <input type="checkbox" name="delayed" />
                    Courier confirmed a delay
                  </label>
                )}
                <label className="choice">
                  <input type="checkbox" required name="confirmed" />I confirmed
                  this report with the courier
                </label>
              </>
            )}
            <button className={moving ? "light" : ""}>
              {moving ? "Record report" : retry ? "Retry" : "Dispatch"}
            </button>
          </form>
          {moving && (
            <>
              <button onClick={() => send("deliver", {})}>
                <CheckCircle /> Mark delivered
              </button>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget);
                  send(String(f.get("result")), { reason: f.get("reason") });
                }}
              >
                <label>
                  Exception
                  <select name="result">
                    <option value="fail">Failed delivery</option>
                    {quantity > 1 && (
                      <option value="partial">One pack delivered</option>
                    )}
                  </select>
                </label>
                <label>
                  Reason
                  <select name="reason" required defaultValue="">
                    <option value="" disabled>
                      Choose a reason
                    </option>
                    <option value="unavailable">Recipient unavailable</option>
                    <option value="returned">Returned to pharmacy</option>
                    <option value="refused">Recipient refused</option>
                  </select>
                </label>
                <button className="light">Record exception</button>
              </form>
            </>
          )}
          <button className="light" onClick={() => send("cancel_parcel", {})}>
            Cancel delivery
          </button>
        </>
      )}
    </div>
  );
}

export function ReviewQueue({ items }) {
  if (!items?.length) return null;
  return (
    <details className="parcel-review">
      <summary>Delivery follow-up ({items.length})</summary>
      <p>
        Check the contact or provider outcome. Never substitute another channel
        without permission.
      </p>
      {items.map((x) => (
        <div className="row" key={x.ref + x.channel}>
          <strong>{x.ref}</strong>
          <span>
            {title(x.channel)} · {x.issue}
          </span>
        </div>
      ))}
    </details>
  );
}
