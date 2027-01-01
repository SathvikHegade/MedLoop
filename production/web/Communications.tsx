import { useEffect, useState, type FormEvent } from "react";

type Template = {
  channel: string;
  language: string;
  event: string;
  content_sid: string;
};
type Settings = {
  account_sid: string;
  messaging_service: string;
  templates: Template[];
  revision: number;
  events: string[];
  email_configured: boolean;
  approved_channels: string[];
};
type API = (path: string, body?: object) => Promise<any>;
const labels: Record<string, string> = {
  verify: "Verification code",
  payment: "Virtual payment confirmed",
  refund: "Virtual refund credited",
  choice: "Communication preferences",
  reminder: "Refill reminder",
  confirmed: "Order confirmed",
  released: "Prescription reviewed",
  pack: "Order packed",
  dispatch: "Dispatched",
  retry: "Delivery retry",
  move: "Location update",
  delay: "Delivery delayed",
  fail: "Delivery failed",
  partial: "Partial delivery",
  deliver: "Delivered",
  cancel: "Delivery cancelled",
};

export function Communications({ api }: { api: API }) {
  const [data, update] = useState<Settings>();
  const [busy, saving] = useState(false);
  const [error, fail] = useState("");
  const [notice, inform] = useState("");
  async function load() {
    fail("");
    try {
      update(await api("organisation/communications"));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    void load();
  }, [api]);
  function edit(index: number, field: keyof Template, value: string) {
    if (!data) return;
    update({
      ...data,
      templates: data.templates.map((row, n) =>
        n === index ? { ...row, [field]: value } : row,
      ),
    });
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!data || busy) return;
    saving(true);
    fail("");
    inform("");
    try {
      const result = await api("organisation/communications", {
        account_sid: data.account_sid,
        messaging_service: data.messaging_service,
        templates: data.templates,
        revision: data.revision,
      });
      update({ ...data, revision: result.revision });
      inform(result.message);
    } catch (e) {
      fail(e.message);
    } finally {
      saving(false);
    }
  }
  return (
    <section className="panel">
      <div className="row">
        <h2>Communication settings</h2>
        <button
          className="light"
          disabled={busy}
          onClick={() => {
            if (confirm("Reload saved settings? Unsaved edits will be lost.")) {
              inform("");
              void load();
            }
          }}
        >
          Reload saved settings
        </button>
      </div>
      <p>
        {data?.approved_channels?.length
          ? "Operator-enabled channels: " +
            data.approved_channels
              .map((ch) => (ch === "sms" ? "SMS" : "WhatsApp"))
              .join(", ") +
            ". Only approved mappings can send."
          : "External SMS and WhatsApp delivery is disabled."}{" "}
        Save approved template references here. Saving sends no messages.
      </p>
      <p>
        Keep authentication secrets in the operator's private configuration. Do
        not enter passwords or patient details here.
      </p>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
      {!data && !error && (
        <p role="status">Loading communication settings...</p>
      )}
      {data && (
        <form onSubmit={submit} aria-busy={busy}>
          <p>
            Account email transport /{" "}
            {data.email_configured
              ? "Configured by the operator"
              : "Not configured"}
          </p>
          <fieldset disabled={busy}>
            <legend>Twilio template connection</legend>
            <label>
              Account SID
              <input
                name="account_sid"
                pattern="AC[0-9a-fA-F]{32}"
                maxLength={34}
                value={data.account_sid}
                onChange={(e) =>
                  update({ ...data, account_sid: e.target.value.trim() })
                }
                autoComplete="off"
              />
            </label>
            <label>
              Messaging Service SID
              <input
                name="messaging_service"
                pattern="MG[0-9a-fA-F]{32}"
                maxLength={34}
                value={data.messaging_service}
                onChange={(e) =>
                  update({ ...data, messaging_service: e.target.value.trim() })
                }
                autoComplete="off"
              />
            </label>
            {!data.templates.length && (
              <p>
                No template mappings yet. Add one after its content has been
                approved by your provider.
              </p>
            )}
            {data.templates.map((row, index) => (
              <fieldset key={index}>
                <legend>Template {index + 1}</legend>
                <label>
                  Channel
                  <select
                    value={row.channel}
                    onChange={(e) => edit(index, "channel", e.target.value)}
                  >
                    <option value="sms">SMS</option>
                    <option value="whatsapp">WhatsApp</option>
                  </select>
                </label>
                <label>
                  Language
                  <select
                    value={row.language}
                    onChange={(e) => edit(index, "language", e.target.value)}
                  >
                    <option>English</option>
                    <option>Kannada</option>
                  </select>
                </label>
                <label>
                  Notification event
                  <select
                    value={row.event}
                    onChange={(e) => edit(index, "event", e.target.value)}
                  >
                    {data.events.map((event) => (
                      <option key={event} value={event}>
                        {labels[event] || event}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Content SID
                  <input
                    required
                    pattern="HX[0-9a-fA-F]{32}"
                    maxLength={34}
                    value={row.content_sid}
                    onChange={(e) =>
                      edit(index, "content_sid", e.target.value.trim())
                    }
                    autoComplete="off"
                  />
                </label>
                <button
                  type="button"
                  className="light"
                  onClick={() =>
                    update({
                      ...data,
                      templates: data.templates.filter((_, n) => n !== index),
                    })
                  }
                >
                  Remove template {index + 1}
                </button>
              </fieldset>
            ))}
            <div className="actions">
              <button
                type="button"
                className="light"
                disabled={data.templates.length >= data.events.length * 4}
                onClick={() =>
                  update({
                    ...data,
                    templates: [
                      ...data.templates,
                      {
                        channel: "sms",
                        language: "English",
                        event: "confirmed",
                        content_sid: "",
                      },
                    ],
                  })
                }
              >
                Add template mapping
              </button>
              <button disabled={busy}>
                {busy ? "Saving..." : "Save communication settings"}
              </button>
            </div>
          </fieldset>
        </form>
      )}
    </section>
  );
}
