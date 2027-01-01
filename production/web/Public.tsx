import React, { useState, useEffect, useLayoutEffect, useRef } from "react";
import {
  Menu,
  X,
  ArrowUpRight,
  ArrowRight,
  ArrowDown,
  ArrowUp,
  RotateCcw,
  Check,
  Clock3,
  CalendarDays,
  Plus,
  Minus,
  Pause,
  Sun,
  Moon,
  Search,
  ShieldCheck,
  PanelLeftClose,
  PanelLeftOpen,
} from "lucide-react";
import { demoRefills, formatDate } from "./reminders";
import {
  CommandPalette,
  type Entry,
  useReducedMotion,
  useReveal,
  useTheme,
} from "./ui";

const links = [
  ["How it works", "#workflow"],
  ["Refill example", "#refill"],
  ["FAQs", "#questions"],
];
const faq = [
  [
    "Do I need a MedLoop account as a patient?",
    "Your clinic can help you choose delivery updates by SMS or eligible WhatsApp messages. Read the update directly on your phone. This training example uses simulated messages.",
  ],
  [
    "Will a reminder automatically place an order?",
    "No. A reminder is an invitation to review one item. If you don’t confirm, no order is placed. You can ask for another reminder in seven days or pause the item. If seven days would fall after the estimated run-out, MedLoop warns you first and lets you keep the original reminder, pause instead or defer anyway.",
  ],
  [
    "What if my medicines run out on different days?",
    "Each medicine has its own estimated run-out date. A delivery changes the estimate for the item you received. The other dates stay the same.",
  ],
  [
    "Who checks my prescription?",
    "A pharmacist compares the details with the original prescription. If any instructions are unclear, the clinic receives a request for clarification.",
  ],
  [
    "What happens when my prescription expires?",
    "The example sends a follow-up notice ten days before the recorded expiry date. Once it expires, further refill requests are held for review.",
  ],
];
const steps = [
  [
    "At the clinic",
    "After you give consent, the clinic shares your prescription with a pharmacist for review.",
  ],
  [
    "Before you run out",
    "Five days before each medicine is due to run out, you can confirm, pause or delay its refill.",
  ],
  [
    "At your door",
    "The pharmacy packs the items you confirm. Once they arrive, MedLoop updates your next reminder.",
  ],
];
function Mark() {
  return (
    <svg
      className="mark"
      width="44"
      height="44"
      viewBox="0 0 44 44"
      fill="none"
      stroke="currentColor"
      strokeWidth="3.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M29 15V9a7 7 0 1 0-14 0v6H9a7 7 0 0 0 0 14h6v6a7 7 0 0 0 14 0v-6h6a7 7 0 0 0 0-14h-6C19 15 15 20 15 29m0-14c8 0 14 5 14 14" />
    </svg>
  );
}
function Brand() {
  return (
    <a className="brand" href="#home" aria-label="MedLoop home">
      <Mark />
      MedLoop
    </a>
  );
}
function Drawing({ n }) {
  return (
    <svg
      viewBox="0 0 104 80"
      className="sketch"
      stroke="currentColor"
      aria-hidden="true"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      fill="none"
    >
      {n === 0 ? (
        <>
          <path d="M3 70h96M15 70V18h47v52m0-39h22v39M12 18h53v-6H12zm50 13h25v-5H62" />
          <path
            d="M34 25h8v7h7v8h-7v7h-8v-7h-7v-8h7z"
            fill="currentColor"
            stroke="none"
          />
          <path d="M28 70V54h20v16m-10 0V54M23 54h30m16-14h8m-8 8h8m-8 8h8M9 70V58m0 7c-9-3-7-17 0-21 7 5 9 18 0 21zm82 5V59m0 5c-7-4-6-13 0-17 6 4 8 14 0 17Z" />
        </>
      ) : n === 1 ? (
        <>
          <rect x="23" y="6" width="39" height="65" rx="7" />
          <path d="M34 6l2 4h13l2-4M37 65h11M16 72h68" />
          <path
            d="M50 16h33a5 5 0 0 1 5 5v15a5 5 0 0 1-5 5H61l-9 7v-7h-2a5 5 0 0 1-5-5V21a5 5 0 0 1 5-5z"
            fill="var(--page)"
          />
          <path d="M55 25h23M55 32h15m23-16 5-4M87 9l2-5m4 19h7" />
          <circle cx="34" cy="48" r="13" fill="var(--accent)" />
          <path d="m28 48 4 4 8-9" stroke="var(--page)" strokeWidth="2.8" />
        </>
      ) : (
        <>
          <path d="M5 71h94M9 71V23l23-15 21 13m-49 0L32 3l24 15M16 70V32h19v33m-4-16v3M8 65h30m-16-41h8" />
          <path d="m42 38 25-11 26 11v23L68 72 42 61z" fill="var(--page)" />
          <path
            d="m42 38 26 11 25-11M68 49v23M54 33l26 11v10l6-3V41L60 30z"
            fill="var(--accent)"
          />
          <path d="m54 49 0 10m-5-7 10 4" strokeWidth="3.2" />
          <path d="M76 22v-8m6 10 6-7m1 12 8-3" />
        </>
      )}
    </svg>
  );
}
/* Light/Dark switch: one indicator glides between the options. */
function ThemeSwitch({
  choice,
  onChange,
}: {
  choice: "light" | "dark" | "system";
  onChange: (
    value: "light" | "dark",
    origin?: { x: number; y: number },
  ) => void;
}) {
  const group = useRef<HTMLSpanElement>(null);
  const [pill, setPill] = useState({ x: 0, w: 0 });
  const options = [
    ["light", "Light theme", Sun],
    ["dark", "Dark theme", Moon],
  ] as const;
  const active = choice === "dark" ? 1 : 0;
  useLayoutEffect(() => {
    const measure = () => {
      const el =
        group.current?.querySelectorAll<HTMLButtonElement>("button")[active];
      if (el) setPill({ x: el.offsetLeft, w: el.offsetWidth });
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [active]);
  return (
    <span className="switch" role="group" aria-label="Colour theme" ref={group}>
      <span
        className="switch-pill"
        aria-hidden="true"
        style={{ transform: `translateX(${pill.x}px)`, width: pill.w }}
      />
      {options.map(([value, label, Icon]) => (
        <button
          type="button"
          key={value}
          aria-label={label}
          title={label}
          aria-pressed={choice === value}
          onClick={(event) => {
            const box = event.currentTarget.getBoundingClientRect();
            onChange(value, {
              x: box.left + box.width / 2,
              y: box.top + box.height / 2,
            });
          }}
        >
          <Icon aria-hidden="true" />
        </button>
      ))}
    </span>
  );
}

export function Nav({
  children,
  action,
  demo = false,
  publicDemo = false,
  palette,
  collapsible = false,
}: {
  children?: React.ReactNode;
  action?: React.ReactNode;
  demo?: boolean;
  publicDemo?: boolean;
  palette?: Entry[];
  collapsible?: boolean;
}) {
  const [open, set] = useState(false),
    [finding, setFinding] = useState(false),
    [compact, setCompact] = useState(false),
    trigger = useRef<HTMLButtonElement>(null);
  const theme = useTheme();
  const shortcut =
    typeof navigator !== "undefined" &&
    /Mac|iPhone|iPad/.test(navigator.platform)
      ? "⌘K"
      : "Ctrl K";
  const togglePalette = () => {
    set(false);
    setFinding((v) => !v);
  };
  useEffect(() => {
    const toggle = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (!e.repeat && !document.querySelector("dialog[open]:not(.command)"))
          togglePalette();
      }
    };
    window.addEventListener("keydown", toggle);
    return () => window.removeEventListener("keydown", toggle);
  }, []);
  const entries: Entry[] = palette ?? [
    {
      title: "Overview",
      hint: "Medicine refills from clinic to doorstep",
      href: "#home",
      group: "MedLoop",
    },
    {
      title: "How it works",
      hint: "From prescription review to delivery",
      href: "#workflow",
      group: "MedLoop",
    },
    {
      title: "Refill example",
      hint: "Try a refill with three sample medicines",
      href: "#refill",
      group: "MedLoop",
    },
    {
      title: "Common questions",
      hint: "Patient guide and FAQs",
      href: "#questions",
      group: "MedLoop",
    },
    {
      title: demo ? "Staff preview" : "Staff sign in",
      hint: demo
        ? "Explore the sample patient directory"
        : "Open your workspace",
      href: demo ? "#directory" : "#staff",
      group: "Workspace",
    },
    ...(!demo && !publicDemo
      ? [
          {
            title: "Request access",
            hint: "Ask for a staff account",
            href: "#request",
            group: "Account",
          },
          {
            title: "Register an organisation",
            hint: "Add a clinic, pharmacy or delivery team",
            href: "#organisation",
            group: "Account",
          },
          {
            title: "Forgot password?",
            hint: "Request a password reset link",
            href: "#forgot",
            group: "Account",
          },
        ]
      : []),
  ];
  return (
    <>
      <nav
        className="nav wrap"
        aria-label="Main navigation"
        data-compact={compact}
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) set(false);
        }}
        onKeyDown={(e) => {
          if (open && e.key === "Escape") {
            set(false);
            trigger.current?.focus();
          }
        }}
        onClick={(e) => {
          if ((e.target as Element).closest("a")) set(false);
        }}
      >
        <Brand />
        {collapsible && (
          <button
            type="button"
            className="rail-toggle"
            aria-controls="navigation"
            aria-expanded={!compact}
            aria-label={compact ? "Expand sidebar" : "Collapse sidebar"}
            title={compact ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => setCompact((value) => !value)}
          >
            {compact ? <PanelLeftOpen /> : <PanelLeftClose />}
          </button>
        )}
        <span className="nav-tools">
          <button
            type="button"
            className="light icon-button nav-find"
            aria-label={"Jump to… " + shortcut}
            title="Search views and actions"
            aria-keyshortcuts="Control+K Meta+K"
            onClick={togglePalette}
          >
            <Search aria-hidden="true" />
            <span className="nav-find-label">Jump to…</span>
            <kbd aria-hidden="true">{shortcut}</kbd>
          </button>
          <ThemeSwitch choice={theme.resolved} onChange={theme.spread} />
        </span>
        <button
          ref={trigger}
          className="menu light"
          aria-label="Menu"
          aria-controls="navigation"
          aria-expanded={open}
          onClick={() => set(!open)}
        >
          {open ? <X /> : <Menu />} <span>Menu</span>
        </button>
        <div
          id="navigation"
          data-open={open}
          onClick={(e) => {
            if ((e.target as Element).closest("button,a") && open) {
              trigger.current?.focus();
              set(false);
            }
          }}
        >
          {children ||
            links.map(([t, u]) => (
              <a key={u} href={u}>
                {t}
              </a>
            ))}
          {action || (
            <a href={demo ? "#directory" : "#staff"} className="btn">
              {demo ? "Staff preview" : "Staff sign in"} <ArrowUpRight />
            </a>
          )}
        </div>
      </nav>
      {finding && (
        <CommandPalette
          onClose={() => setFinding(false)}
          entries={[
            ...entries,
            {
              title: "Switch theme",
              hint:
                theme.resolved === "dark" ? "Use light mode" : "Use dark mode",
              run: () =>
                theme.setChoice(theme.resolved === "dark" ? "light" : "dark"),
              group: "Appearance",
            },
            {
              title: "Back to top",
              hint: "Scroll to the start of this page",
              run: () => window.scrollTo(0, 0),
              group: "Page",
            },
          ]}
        />
      )}
    </>
  );
}

export const drugs = demoRefills().map(
  ({ reminder, runOut, nextReminder, ...item }) => ({
    ...item,
    reminder: formatDate(reminder),
    end: formatDate(runOut),
    later: formatDate(nextReminder),
  }),
);
function Refill({ plan, setPlan, demo }) {
  const [index, select] = useState(0);
  const [confirming, setConfirming] = useState(false);
  const response = useRef<HTMLDivElement>(null);
  const d = drugs[index];
  const choice = plan[index] || "";
  const decided = plan.filter(Boolean).length;
  function focusResponse() {
    const box = response.current;
    if (!box) return;
    box.focus({ preventScroll: true });
    requestAnimationFrame(() => box.scrollIntoView({ block: "nearest" }));
  }
  function choose(next: string) {
    setConfirming(false);
    setPlan((previous) =>
      drugs.map((_, i) => (i === index ? next : previous[i])),
    );
    focusResponse();
  }
  function pick(next: number) {
    select(next);
    setConfirming(false);
  }
  function reset() {
    select(0);
    setConfirming(false);
    setPlan([]);
    focusResponse();
  }
  return (
    <section id="refill" tabIndex={-1} className="refill alt">
      <div className="wrap section spread">
        <div>
          <span className="sample-progress" role="status">
            <svg viewBox="0 0 32 32" aria-hidden="true">
              <circle cx="16" cy="16" r="13" />
              <circle
                cx="16"
                cy="16"
                r="13"
                pathLength="1"
                strokeDasharray="1"
                strokeDashoffset={1 - decided / drugs.length}
              />
            </svg>
            Sample refill · {decided} of {drugs.length} choices made
          </span>
          <h2>
            Three medicines.
            <br />
            Three refill dates.
          </h2>
          <p>
            Imagine you collected three medicines on 1 June. Choose one to see
            when its reminder arrives.
          </p>
          <p className="note">
            {demo ? (
              <>
                Try a choice, then find Anu Rao in the{" "}
                <a href="#directory">staff preview</a> to see what changes.
              </>
            ) : (
              "These examples are fictional. They do not provide medical advice. Your choices stay on this page."
            )}
          </p>
        </div>
        <div className="calendar">
          <div className="ruler">
            <span>Supply from 1 June</span>
            <span>Estimated run-out</span>
          </div>
          <div role="group" aria-label="Select an example medicine">
            {drugs.map((item, i) => (
              <button
                className="sample"
                key={i}
                aria-pressed={i === index}
                onClick={() => pick(i)}
              >
                <span>{item.name}</span>
                <span className={"track length" + i}>
                  <span>{item.days} days</span>
                </span>
                <span>{item.end}</span>
              </button>
            ))}
          </div>
          <div
            className="response"
            aria-live="polite"
            aria-atomic="true"
            ref={response}
            tabIndex={-1}
          >
            {choice === "" ? (
              confirming ? (
                <>
                  <div className="stamp">
                    <Clock3 />
                    Check before deferring
                  </div>
                  <h3>Defer {d.name}?</h3>
                  <p className="problem" role="status">
                    The next reminder would arrive on {d.later},{" "}
                    {d.daysAfterRunOut} days after the estimated run-out date of{" "}
                    {d.end}. You may run out before the next reminder. No order
                    will be placed now.
                  </p>
                  <div className="choices">
                    <button
                      onClick={() => {
                        setConfirming(false);
                        focusResponse();
                      }}
                    >
                      Keep reminder
                    </button>
                    <button className="light" onClick={() => choose("paused")}>
                      Pause instead
                    </button>
                    <button className="light" onClick={() => choose("later")}>
                      Defer anyway
                    </button>
                  </div>
                </>
              ) : (
                <>
                  <div className="stamp">
                    <CalendarDays />
                    {d.reminder} reminder
                  </div>
                  <h3>Refill {d.name}?</h3>
                  <p>
                    You have about five days of this medicine left. The other
                    two stay on their own schedules.
                  </p>
                  <div className="choices">
                    <button onClick={() => choose("confirmed")}>
                      Confirm refill <Check />
                    </button>
                    <button
                      className="light"
                      onClick={() => {
                        setConfirming(true);
                        focusResponse();
                      }}
                    >
                      Remind in 7 days
                    </button>
                    <button className="light" onClick={() => choose("paused")}>
                      Pause
                    </button>
                  </div>
                </>
              )
            ) : (
              <>
                <div className="stamp">
                  {choice === "confirmed" ? (
                    <Check />
                  ) : choice === "paused" ? (
                    <Pause />
                  ) : (
                    <Clock3 />
                  )}{" "}
                  {choice === "later" ? d.later : d.reminder} · Example only
                </div>
                <h3>
                  {d.name}{" "}
                  {choice === "confirmed"
                    ? "confirmed"
                    : choice === "paused"
                      ? "paused"
                      : "reminder deferred"}
                </h3>
                <p>
                  {choice === "confirmed"
                    ? "The pharmacy would now review this request and reserve a pack. No real order has been placed."
                    : choice === "paused"
                      ? "Reminders for this item would stop until you resume them. The other items are unchanged."
                      : `The next reminder would arrive on ${d.later}. No order has been placed.`}
                </p>
                {choice === "later" && (
                  <p className="problem" role="status">
                    That is {d.daysAfterRunOut} days after the estimated run-out
                    on {d.end}. You may run out before the next reminder.
                  </p>
                )}
                <div className="choices">
                  <button onClick={() => choose("")}>
                    {choice === "paused"
                      ? "Resume reminders"
                      : "Try another choice"}
                  </button>
                  <button className="light" onClick={reset}>
                    <RotateCcw />
                    Reset example
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
export function Landing({ hash, plan, setPlan, demo, publicDemo = false }) {
  const workflow = useReveal<HTMLElement>();
  const questions = useReveal<HTMLElement>();
  useEffect(() => {
    const el = document.getElementById(hash.slice(1));
    if (el) {
      el.focus({ preventScroll: true });
      el.scrollIntoView();
    } else window.scrollTo(0, 0);
  }, [hash]);
  const [active, setActive] = useState("overview");
  const [scrolled, setScrolled] = useState(false);
  const reduceMotion = useReducedMotion();
  useEffect(() => {
    const sections = ["overview", "workflow", "refill", "questions"];
    if (typeof IntersectionObserver === "undefined") return undefined;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries)
          if (entry.isIntersecting) setActive(entry.target.id);
      },
      { rootMargin: "-42% 0px -52% 0px" },
    );
    for (const id of sections) {
      const el = document.getElementById(id);
      if (el) observer.observe(el);
    }
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    const update = () => setScrolled(window.scrollY > 520);
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, []);
  return (
    <div className="site" id="home" tabIndex={-1}>
      <a href="#overview" className="skip">
        Skip to content
      </a>
      <Nav demo={demo} publicDemo={publicDemo} />
      <nav className="rail" aria-label="On this page">
        {[
          ["overview", "Overview"],
          ["workflow", "How it works"],
          ["refill", "Refill example"],
          ["questions", "Common questions"],
        ].map(([id, label]) => (
          <a
            key={id}
            href={"#" + id}
            data-label={label}
            aria-label={label}
            aria-current={active === id ? "true" : undefined}
          />
        ))}
      </nav>
      <main>
        <header id="overview" tabIndex={-1} className="band masthead">
          <div className="headline">
            <div className="kicker">For patients and care teams</div>
            <h1>
              Medicine refills, <br />
              from clinic to doorstep.
            </h1>
            <p>
              Get a reminder before you run out. Choose the items you need, and
              your pharmacy prepares them for delivery.
            </p>
            <div className="actions">
              <a className="btn" href="#refill">
                Try a sample refill <ArrowRight />
              </a>
              <a className="btn light" href="#workflow">
                How it works <ArrowDown />
              </a>
            </div>
          </div>
          <div className="imageFrame">
            <img
              src={new URL("./medloop-delivery.webp", import.meta.url).href}
              className="delivery-photo"
              alt="A MedLoop courier hands a medicine parcel to an older man at his front door."
              width="1536"
              height="2048"
              fetchPriority="high"
            />
            <div className="photo-note">
              <ShieldCheck aria-hidden="true" />
              <span>A pharmacist reviews each prescription</span>
            </div>
          </div>
        </header>
        <section
          ref={workflow.ref}
          className="wrap section steps"
          id="workflow"
          tabIndex={-1}
        >
          <h2>How it works</h2>
          <ol>
            {steps.map(([title, text], i) => (
              <li
                key={title}
                className={workflow.shown ? "reveal-in" : undefined}
                style={
                  { "--reveal-delay": i * 90 + "ms" } as React.CSSProperties
                }
              >
                <div className="art">
                  <Drawing n={i} />
                </div>
                <div>
                  <h3>{title}</h3>
                  <p>{text}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
        <Refill plan={plan} setPlan={setPlan} demo={demo} />
        <section
          ref={questions.ref}
          className="wrap section spread questions"
          id="questions"
          tabIndex={-1}
        >
          <div>
            <span className="kicker">Patient guide</span>
            <h2>Common questions</h2>
          </div>
          <div>
            {faq.map(([q, a], i) => (
              <details
                key={q}
                name="patient-question"
                className={questions.shown ? "reveal-in" : undefined}
                style={
                  { "--reveal-delay": i * 70 + "ms" } as React.CSSProperties
                }
              >
                <summary>
                  {q}
                  <Plus aria-hidden="true" />
                  <Minus aria-hidden="true" />
                </summary>
                <p>{a}</p>
              </details>
            ))}
          </div>
        </section>
        <section className="band team">
          <div className="wrap section call">
            <div>
              <span className="kicker">For staff</span>
              <h2>Follow a refill from the clinic desk to delivery.</h2>
              <p>
                {demo
                  ? "Explore the clinic directory with fictional records and your sample choices."
                  : "Practise with sample prescriptions and simulated orders."}
              </p>
            </div>
            <a className="btn" href={demo ? "#directory" : "#staff"}>
              {demo ? "Preview workspace" : "Open workspace"} <ArrowUpRight />
            </a>
          </div>
        </section>
      </main>
      <footer className="wrap bottom">
        <Brand />
        {links.map(([t, u]) => (
          <a key={u} href={u}>
            {t}
          </a>
        ))}
        <a href="#home">
          Back to top <ArrowUp />
        </a>
      </footer>
      <button
        type="button"
        className={"top-button" + (scrolled ? " shown" : "")}
        aria-label="Back to top"
        title="Back to top"
        tabIndex={scrolled ? 0 : -1}
        aria-hidden={!scrolled}
        onClick={() => {
          const target = document.getElementById("overview");
          if (reduceMotion) window.scrollTo(0, 0);
          else target?.scrollIntoView({ behavior: "smooth" });
          target?.focus({ preventScroll: true });
        }}
      >
        <ArrowUp aria-hidden="true" />
      </button>
    </div>
  );
}
