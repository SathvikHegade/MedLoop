import React from "react";
import { ArrowRight, X } from "lucide-react";
import { drugs } from "./Public";

// This module is only linked from the standalone Vite demo build.
// All names and case notes are fictional. No server connection is needed.
const people = [
  [
    "Anu Rao",
    "Kannada",
    "Verified",
    "The pharmacy has reviewed all three items. Each has its own refill schedule.",
  ],
  [
    "Dev Iyer",
    "English",
    "In review",
    "The clinic has uploaded a prescription. A pharmacist will compare it with the submitted details.",
  ],
  [
    "Nisha Bhat",
    "Kannada",
    "Clarification",
    "The pharmacist asked for a clearer copy of page two. The clinic can replace the document before review continues.",
  ],
  [
    "Rohan Das",
    "English",
    "Verified",
    "The pharmacy has reviewed this prescription. A reminder is scheduled for 11 July.",
  ],
  [
    "Kavya Jain",
    "English",
    "Needs upload",
    "Consent is recorded. The clinic needs to upload a prescription for the pharmacist to review.",
  ],
  [
    "Ajay Murthy",
    "Kannada",
    "Verified",
    "The last delivery was recorded on 1 June. The next reminder is scheduled for 26 June.",
  ],
];
export function sampleDirectory(choices: string[]) {
  return {
    user: { role: "preview", tenant: "MedLoop" },
    patients: people.map(([name, language, review, note], i) => ({
      id: 106 - i,
      name,
      language,
      review,
      note,
      reserved: i === 0 && choices.includes("confirmed"),
    })),
    orders: [],
  };
}

export function SampleDetails({ person, choices, close }) {
  const selected = person.id === 106;
  const remaining = drugs.filter((_, i) => !choices[i]).length;
  const verified = person.review === "Verified";
  const steps = [
    ["Invitation opened", "ML-" + String(person.id).padStart(4, "0"), true],
    ["Consent recorded", "Shared with the clinic", true],
    ["Pharmacist review", person.review, verified],
    [
      "Refill choices",
      selected
        ? remaining
          ? remaining + " to decide"
          : "All decided"
        : verified
          ? "Scheduled"
          : "Awaiting review",
      selected && remaining === 0,
    ],
  ] as const;
  return (
    <section className="panel exampleDetail">
      <button className="light exit" onClick={close}>
        Close <X />
      </button>
      <span className="kicker">Sample record</span>
      <h2>{person.name}</h2>
      <p>
        ML-{String(person.id).padStart(4, "0")} · {person.language}
      </p>
      <ol
        className="stepper"
        aria-label="Refill progress for this sample record"
      >
        {steps.map(([label, detail, done]) => (
          <li key={label} className={done ? "done" : ""}>
            <strong>{label}</strong>
            <span>{detail}</span>
          </li>
        ))}
      </ol>
      <article>
        <h3>Prescription</h3>
        <div
          className={
            "tag " +
            (verified
              ? "good"
              : person.review === "In review"
                ? "blue"
                : "warning")
          }
        >
          {person.review}
        </div>
        <p>{person.note}</p>
      </article>
      {selected && (
        <>
          <h3>Refill schedule</h3>
          <ul className="schedule-list">
            {drugs.map((item, i) => (
              <li
                key={item.name}
                className={choices[i] === "later" ? "deferred" : ""}
              >
                <div className="row">
                  <strong>{item.name}</strong>
                  <span className="tag">
                    {{
                      confirmed: "To pack",
                      later: "Deferred",
                      paused: "Paused",
                    }[choices[i]] || "Scheduled"}
                  </span>
                </div>
                <p>
                  {item.days} days · Estimated run-out on{" "}
                  <strong>{item.end}</strong>
                </p>
                <p className="next-reminder">
                  {choices[i] === "confirmed"
                    ? "Refill confirmed for this item only."
                    : choices[i] === "paused"
                      ? "Reminders are paused for this item."
                      : "Reminder on " +
                        (choices[i] === "later" ? item.later : item.reminder)}
                </p>
                {choices[i] === "later" && item.afterRunOut && (
                  <p className="problem" role="status">
                    Next reminder on {item.later} is {item.daysAfterRunOut} days
                    after estimated run-out on {item.end}. The patient may run
                    out before the next reminder.
                  </p>
                )}
              </li>
            ))}
          </ul>
          <a className="btn" href="#refill">
            Edit sample choices <ArrowRight />
          </a>
        </>
      )}
      <p className="note">
        Fictional record for this preview. No orders or messages are sent.
      </p>
    </section>
  );
}
