import test from "node:test";
import assert from "node:assert/strict";
import {
  addDays,
  daysBetween,
  deferralRisk,
  demoRefills,
  formatDate,
  refillTimeline,
} from "./reminders.ts";

test("demo refills use UTC-safe dates and warn about run-out risk", () => {
  const expected = [
    {
      name: "Metformin",
      days: 30,
      reminder: "2026-06-26",
      runOut: "2026-07-01",
      nextReminder: "2026-07-03",
      labels: ["26 June", "1 July", "3 July"],
    },
    {
      name: "Amlodipine",
      days: 45,
      reminder: "2026-07-11",
      runOut: "2026-07-16",
      nextReminder: "2026-07-18",
      labels: ["11 July", "16 July", "18 July"],
    },
    {
      name: "Atorvastatin",
      days: 90,
      reminder: "2026-08-25",
      runOut: "2026-08-30",
      nextReminder: "2026-09-01",
      labels: ["25 August", "30 August", "1 September"],
    },
  ];
  const refills = demoRefills();
  assert.equal(refills.length, expected.length);
  refills.forEach((item, index) => {
    const want = expected[index];
    assert.equal(item.name, want.name);
    assert.equal(item.days, want.days);
    assert.equal(item.reminder, want.reminder);
    assert.equal(item.runOut, want.runOut);
    assert.equal(item.nextReminder, want.nextReminder);
    assert.equal(item.daysAfterRunOut, 2);
    assert.equal(item.afterRunOut, true);
    assert.deepEqual(
      [item.reminder, item.runOut, item.nextReminder].map(formatDate),
      want.labels,
    );
  });
});

test("date arithmetic handles month, year and leap-day boundaries", () => {
  assert.equal(addDays("2026-12-31", 1), "2027-01-01");
  assert.equal(addDays("2026-01-01", -1), "2025-12-31");
  assert.equal(addDays("2024-02-28", 1), "2024-02-29");
  assert.equal(addDays("2024-03-01", -1), "2024-02-29");
  assert.equal(addDays("2026-02-28", 1), "2026-03-01");
  assert.equal(addDays("2026-06-01", 90), "2026-08-30");
  assert.equal(daysBetween("2024-02-28", "2024-03-01"), 2);
  assert.equal(daysBetween("2026-06-26", "2026-07-01"), 5);
  assert.equal(daysBetween("2026-07-01", "2026-06-26"), -5);
});

test("invalid dates and invalid day counts are rejected", () => {
  for (const value of [
    "",
    "not-a-date",
    "2026-6-1",
    "2026-00-10",
    "2026-01-00",
    "2026-02-29",
    "2026-04-31",
    "2026-13-01",
    "0000-01-01",
  ]) {
    assert.throws(() => addDays(value, 1), /Invalid date/);
  }
  for (const days of [1.5, Number.NaN, Number.POSITIVE_INFINITY, "7"]) {
    assert.throws(() => addDays("2026-06-01", days), /whole number/);
  }
  for (const days of [0, -1, 1.5, Number.NaN]) {
    assert.throws(
      () => refillTimeline("2026-06-01", days),
      /positive whole number/,
    );
  }
  assert.throws(() => addDays("9999-12-31", 1), /out of range/);
  assert.throws(() => addDays("0001-01-01", -1), /out of range/);
});

test("deferral risk distinguishes before, on and after run-out", () => {
  assert.deepEqual(deferralRisk("2026-06-26", "2026-07-04"), {
    nextReminder: "2026-07-03",
    daysAfterRunOut: -1,
    afterRunOut: false,
  });
  assert.deepEqual(deferralRisk("2026-06-26", "2026-07-03"), {
    nextReminder: "2026-07-03",
    daysAfterRunOut: 0,
    afterRunOut: false,
  });
  assert.deepEqual(deferralRisk("2026-06-26", "2026-07-02"), {
    nextReminder: "2026-07-03",
    daysAfterRunOut: 1,
    afterRunOut: true,
  });
  assert.throws(
    () => deferralRisk("2026-06-26", "2026-07-01", -1),
    /non-negative whole number/,
  );
  assert.throws(
    () => deferralRisk("2026-06-26", "2026-07-01", 1.5),
    /non-negative whole number/,
  );
});

test("refill timelines can cross a year boundary with a safe gap", () => {
  assert.deepEqual(refillTimeline("2026-12-20", 30), {
    collectionDate: "2026-12-20",
    runOut: "2027-01-19",
    reminder: "2027-01-14",
    nextReminder: "2027-01-21",
    daysAfterRunOut: 2,
    afterRunOut: true,
  });
});
