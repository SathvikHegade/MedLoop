import { useEffect, useRef, useState } from "react";
import { Check, ChevronUp, Copy } from "lucide-react";

export type BetaCredentials = {
  staff: {
    role: string;
    label: string;
    login: string;
    password: string;
    code: string;
  }[];
  patient: { label: string; code: string };
};

export type BetaInfo = { public_demo: boolean; credentials?: BetaCredentials };

const STORE = "medloop.beta.bar";
const NOTE =
  "Beta version. Shared test accounts. Use sample data only. Payments are turned off.";
const STRIP = "Beta version · Show sign-in details";

function remembered(): boolean | null {
  try {
    const value = localStorage.getItem(STORE);
    return value === "open" ? true : value === "min" ? false : null;
  } catch {
    return null;
  }
}

function remember(open: boolean) {
  try {
    localStorage.setItem(STORE, open ? "open" : "min");
  } catch {
    /* storage can be unavailable; the choice still applies to this page */
  }
}

async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    let done = false;
    try {
      done = document.execCommand("copy");
    } catch {
      done = false;
    }
    area.remove();
    return done;
  }
}

function CopyButton({ value, label }: { value: string; label: string }) {
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (!done) return undefined;
    const timer = window.setTimeout(() => setDone(false), 1600);
    return () => window.clearTimeout(timer);
  }, [done]);
  return (
    <button
      type="button"
      className="beta-copy"
      aria-label={"Copy " + label}
      onClick={async () => setDone(await copyText(value))}
    >
      {done ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
      <span>{done ? "Copied" : "Copy"}</span>
    </button>
  );
}

export function BetaBar({ info }: { info: BetaInfo }) {
  const credentials = info.credentials!;
  const [open, setOpen] = useState(() => remembered() ?? true);
  const bar = useRef<HTMLElement>(null);

  useEffect(() => {
    document.body.classList.add("beta-on");
    return () => document.body.classList.remove("beta-on");
  }, []);

  useEffect(() => {
    const el = bar.current;
    if (!el) return undefined;
    const measure = () =>
      document.documentElement.style.setProperty(
        "--beta-height",
        el.offsetHeight + "px",
      );
    measure();
    const observer =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(measure)
        : null;
    observer?.observe(el);
    window.addEventListener("resize", measure);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [open]);

  function toggle(next: boolean) {
    setOpen(next);
    remember(next);
  }

  if (!open)
    return (
      <section className="beta-bar beta-min" ref={bar} aria-label="Beta bar">
        <button
          type="button"
          className="beta-strip"
          aria-expanded="false"
          onClick={() => toggle(true)}
        >
          {STRIP}
        </button>
      </section>
    );

  return (
    <section className="beta-bar" ref={bar} aria-label="Beta information">
      <div className="beta-head">
        <p className="beta-note">{NOTE}</p>
        <button
          type="button"
          className="beta-toggle"
          aria-expanded="true"
          onClick={() => toggle(false)}
        >
          Hide sign-in details <ChevronUp aria-hidden="true" />
        </button>
      </div>
      <ul className="beta-creds">
        {credentials.staff.map((account) => (
          <li key={account.role}>
            <strong>{account.label}</strong>
            <span className="beta-pair">
              <span className="beta-key">Username</span>
              <code>{account.login}</code>
              <CopyButton
                value={account.login}
                label={account.label + " username"}
              />
            </span>
            <span className="beta-pair">
              <span className="beta-key">Password</span>
              <code>{account.password}</code>
              <CopyButton
                value={account.password}
                label={account.label + " password"}
              />
            </span>
            <span className="beta-pair">
              <span className="beta-key">Sign-in code</span>
              <code>{account.code}</code>
              <CopyButton
                value={account.code}
                label={account.label + " sign-in code"}
              />
            </span>
          </li>
        ))}
        <li>
          <strong>{credentials.patient.label}</strong>
          <span className="beta-pair">
            <span className="beta-key">Patient code</span>
            <code>{credentials.patient.code}</code>
            <CopyButton
              value={credentials.patient.code}
              label="sample patient code"
            />
          </span>
        </li>
      </ul>
    </section>
  );
}
