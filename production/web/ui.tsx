import React, { useEffect, useMemo, useRef, useState } from "react";
import { Upload, ZoomIn, ZoomOut } from "lucide-react";

export type ThemeChoice = "light" | "dark" | "system";
const THEME_KEY = "medloop:theme";

function prefersDark() {
  return (
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-color-scheme: dark)").matches
  );
}

/** Applies a saved theme choice to the document. "system" follows the OS. */
function applyTheme(choice: ThemeChoice) {
  const resolved =
    choice === "system" ? (prefersDark() ? "dark" : "light") : choice;
  document.documentElement.dataset.theme = resolved;
  document.documentElement.dataset.themeChoice = choice;
  try {
    localStorage.setItem(THEME_KEY, choice);
  } catch {
    /* storage can be unavailable in private windows */
  }
  return resolved;
}

function savedTheme(): ThemeChoice {
  try {
    const stored = localStorage.getItem(THEME_KEY);
    if (stored === "light" || stored === "dark" || stored === "system")
      return stored;
  } catch {
    /* fall through */
  }
  return "system";
}

/**
 * Changes the theme as a ripple that spreads outward from `origin`.
 * Uses the View Transitions API where supported; otherwise changes at once.
 */
export function spreadTheme(
  choice: ThemeChoice,
  origin?: { x: number; y: number },
  onApply?: () => void,
) {
  const doc = document as Document & {
    startViewTransition?: (update: () => void) => { ready: Promise<void> };
  };
  const reduce =
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  if (!doc.startViewTransition || reduce || !origin) {
    onApply?.();
    return;
  }
  // Distance from the origin to the farthest corner: the flow must cover it all.
  const reach = Math.hypot(
    Math.max(origin.x, window.innerWidth - origin.x),
    Math.max(origin.y, window.innerHeight - origin.y),
  );
  const transition = doc.startViewTransition(() => onApply?.());
  transition.ready.then(() => {
    document.documentElement.animate(
      {
        clipPath: [
          `circle(0px at ${origin.x}px ${origin.y}px)`,
          `circle(${reach}px at ${origin.x}px ${origin.y}px)`,
        ],
      },
      {
        duration: 1400,
        easing: "cubic-bezier(0.4, 0, 0.2, 1)",
        pseudoElement: "::view-transition-new(root)",
      },
    );
  });
}

/** Theme hook shared by the public landing, sign-in and workspace shells. */
export function useTheme() {
  const [choice, setChoice] = useState<ThemeChoice>(() => savedTheme());
  const [resolved, setResolved] = useState<"light" | "dark">(() =>
    typeof document !== "undefined" &&
    document.documentElement.dataset.theme === "dark"
      ? "dark"
      : "light",
  );
  React.useLayoutEffect(() => {
    setResolved(applyTheme(choice));
    if (choice !== "system" || !window.matchMedia) return undefined;
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const update = () => setResolved(applyTheme("system"));
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [choice]);
  /** Switches theme from a point on the page, spreading the change outward. */
  const spread = (next: ThemeChoice, origin?: { x: number; y: number }) =>
    spreadTheme(next, origin, () => setChoice(next));
  return { choice, resolved, setChoice, spread };
}

/** True when the visitor asked the operating system for less motion. */
export function useReducedMotion() {
  const [reduced, setReduced] = useState(
    () =>
      typeof window !== "undefined" &&
      !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    if (!window.matchMedia) return undefined;
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return reduced;
}

/**
 * Reveals elements the first time they scroll into view.
 * Falls back to "already visible" when IntersectionObserver is missing.
 */
export function useReveal<T extends HTMLElement>(threshold = 0.12) {
  const ref = useRef<T | null>(null);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const node = ref.current;
    if (!node || shown) return undefined;
    if (typeof IntersectionObserver === "undefined") {
      setShown(true);
      return undefined;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          setShown(true);
          observer.disconnect();
        }
      },
      { rootMargin: "0px 0px -8% 0px", threshold },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [shown, threshold]);
  return { ref, shown };
}

/** Counts from 0 to a value on mount, in short steps that respect reduced motion. */
export function useCountUp(target: number, duration = 550) {
  const reduce = useReducedMotion();
  const [value, setValue] = useState(reduce ? target : 0);
  useEffect(() => {
    if (reduce) {
      setValue(target);
      return undefined;
    }
    let frame = 0;
    const begun = performance.now();
    const tick = (now: number) => {
      const progress = Math.min(1, (now - begun) / duration);
      setValue(Math.round(target * (1 - Math.pow(1 - progress, 3))));
      if (progress < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target, duration, reduce]);
  return value;
}

type Tone = "brand" | "transit" | "success" | "warning" | "error";

export function StatusBar({
  label,
  segments,
}: {
  label: string;
  segments: [string, number, Tone][];
}) {
  const total = segments.reduce((sum, [, count]) => sum + count, 0);
  if (!total) return null;
  return (
    <>
      <div
        className="status-bar"
        role="img"
        aria-label={
          label +
          ". " +
          segments.map(([title, count]) => title + " " + count).join(", ")
        }
      >
        {segments.map(([title, count, tone]) => (
          <i
            key={title}
            title={title + " - " + count}
            style={{
              width: (count / total) * 100 + "%",
              background: "var(--chart-" + tone + ")",
            }}
          />
        ))}
      </div>
      <ul className="legend" aria-hidden="true">
        {segments.map(([title, count, tone]) => (
          <li key={title}>
            <i style={{ background: "var(--chart-" + tone + ")" }} />
            {title} - {count}
          </li>
        ))}
      </ul>
    </>
  );
}

export type Entry = {
  title: string;
  hint: string;
  group: string;
} & ({ href: string } | { run: () => void });

export function CommandPalette({
  onClose,
  entries,
}: {
  onClose: () => void;
  entries: Entry[];
}) {
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const list = useMemo(() => {
    const term = query.trim().toLowerCase();
    return term
      ? entries.filter((entry) =>
          (entry.title + " " + entry.hint + " " + (entry.group || ""))
            .toLowerCase()
            .includes(term),
        )
      : entries;
  }, [entries, query]);
  React.useLayoutEffect(() => {
    const el = dialog.current!;
    el.showModal();
    input.current?.focus();
    return () => el.close();
  }, []);
  useEffect(() => {
    document
      .getElementById("command-" + active)
      ?.scrollIntoView({ block: "nearest", behavior: "instant" });
  }, [active, query]);
  function choose(entry: Entry | undefined) {
    if (!entry) return;
    onClose();
    if ("run" in entry) entry.run();
    else if (location.hash === entry.href) {
      document.getElementById(entry.href.slice(1))?.scrollIntoView();
    } else location.hash = entry.href;
  }
  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((current) => (list.length ? (current + 1) % list.length : 0));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((current) =>
        list.length ? (current - 1 + list.length) % list.length : 0,
      );
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(list[active]);
    }
  };
  return (
    <dialog
      ref={dialog}
      className="command"
      aria-label="Command menu"
      onCancel={onClose}
      onClick={(event) => {
        if (event.target === dialog.current) onClose();
      }}
    >
      <div className="command-input">
        <input
          ref={input}
          type="search"
          value={query}
          autoComplete="off"
          spellCheck={false}
          aria-label="Search MedLoop views and actions"
          placeholder="Search views and actions..."
          role="combobox"
          aria-expanded="true"
          aria-controls="command-results"
          aria-activedescendant={list[active] ? "command-" + active : undefined}
          onChange={(event) => {
            setQuery(event.target.value);
            setActive(0);
          }}
          onKeyDown={onKeyDown}
        />
        <button
          type="button"
          className="light command-close"
          onClick={onClose}
          aria-label="Close command menu"
        >
          Close
        </button>
      </div>
      <ul
        id="command-results"
        role="listbox"
        aria-label="Results"
        className="command-list"
      >
        {list.map((entry, index) => (
          <li
            key={entry.title + index}
            id={"command-" + index}
            role="option"
            aria-selected={index === active}
            onMouseMove={() => setActive(index)}
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => choose(entry)}
          >
            <span>
              <strong>{entry.title}</strong>
              <small>{entry.hint}</small>
            </span>
            {entry.group && <em>{entry.group}</em>}
          </li>
        ))}
        {!list.length && (
          <li className="command-empty" role="presentation">
            <span role="status">No views or actions match "{query}".</span>
          </li>
        )}
      </ul>
      <p className="command-foot">
        <span>
          <kbd>Up</kbd>
          <kbd>Down</kbd> move
        </span>
        <span>
          <kbd>Enter</kbd> open
        </span>
        <span>
          <kbd>Esc</kbd> close
        </span>
      </p>
    </dialog>
  );
}

// Keep the native file input as the drop target so keyboard, touch and mouse
// users submit the same FormData. The server verifies the image on upload.
export function PrescriptionFile({ label }: { label: string }) {
  const [dragging, setDragging] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  return (
    <label className="file-field">
      {label}
      <span className="file-target" data-dragging={dragging}>
        <Upload aria-hidden="true" />
        <strong>{name || "Choose a file or drop it here"}</strong>
        <span id="file-help">PNG or JPEG - Up to 4 MB and 8 megapixels</span>
        <input
          type="file"
          name="file"
          accept="image/png,image/jpeg"
          required
          aria-label={label}
          aria-invalid={!!error}
          aria-describedby={error ? "file-help file-error" : "file-help"}
          onDragEnter={() => setDragging(true)}
          onDragLeave={() => setDragging(false)}
          onDrop={() => setDragging(false)}
          onChange={(event) => {
            const input = event.currentTarget;
            const file = input.files?.[0];
            const issue =
              file && file.size > 4000000
                ? "Choose a file of 4 MB or less."
                : file?.type && !["image/jpeg", "image/png"].includes(file.type)
                  ? "Choose a PNG or JPEG image."
                  : "";
            input.setCustomValidity(issue);
            setName(file?.name || "");
            setError(issue);
          }}
        />
      </span>
      {error && (
        <span role="alert" className="problem" id="file-error">
          {error}
        </span>
      )}
    </label>
  );
}

export function DocumentImage({ src, alt }: { src: string; alt: string }) {
  const [zoomed, setZoomed] = useState(false);
  const [failed, setFailed] = useState(false);
  if (failed)
    return (
      <div className="problem" role="alert">
        Could not load the image.
        <button
          type="button"
          className="light"
          onClick={() => setFailed(false)}
        >
          Retry image
        </button>
      </div>
    );
  return (
    <>
      <button
        className="light zoom-toggle"
        type="button"
        onClick={() => setZoomed((v) => !v)}
      >
        {zoomed ? (
          <>
            <ZoomOut aria-hidden="true" />
            Fit image
          </>
        ) : (
          <>
            <ZoomIn aria-hidden="true" />
            Zoom in
          </>
        )}
      </button>
      <div
        className="document-image"
        data-zoomed={zoomed}
        tabIndex={0}
        role="region"
        aria-label="Prescription image"
      >
        <img src={src} alt={alt} onError={() => setFailed(true)} />
      </div>
    </>
  );
}
