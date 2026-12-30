export const REMINDER_LEAD_DAYS = 5;
export const DEFER_DAYS = 7;
export const DEMO_START = "2026-06-01";

const DAY_MS = 86_400_000;
const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;
const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

export type DemoMedicine = { name: string; days: number };
export const DEMO_MEDICINES: readonly DemoMedicine[] = [
  { name: "Metformin", days: 30 },
  { name: "Amlodipine", days: 45 },
  { name: "Atorvastatin", days: 90 },
];

function utcDate(value: string): Date {
  const match = ISO_DATE.exec(value);
  if (!match) throw new Error("Invalid date");
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (year < 1) throw new Error("Invalid date");
  const date = new Date(0);
  date.setUTCHours(0, 0, 0, 0);
  date.setUTCFullYear(year, month - 1, day);
  if (
    date.getUTCFullYear() !== year ||
    date.getUTCMonth() !== month - 1 ||
    date.getUTCDate() !== day
  ) {
    throw new Error("Invalid date");
  }
  return date;
}

export function addDays(value: string, days: number): string {
  if (!Number.isSafeInteger(days)) {
    throw new Error("Days must be a whole number");
  }
  const time = utcDate(value).getTime() + days * DAY_MS;
  if (!Number.isSafeInteger(time)) throw new Error("Date out of range");
  const next = new Date(time);
  const year = next.getUTCFullYear();
  if (year < 1 || year > 9999) throw new Error("Date out of range");
  return next.toISOString().slice(0, 10);
}

export function daysBetween(start: string, end: string): number {
  return Math.round(
    (utcDate(end).getTime() - utcDate(start).getTime()) / DAY_MS,
  );
}

export function formatDate(value: string): string {
  const date = utcDate(value);
  return `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]}`;
}

export function deferralRisk(
  fromDate: string,
  runOut: string,
  days = DEFER_DAYS,
): {
  nextReminder: string;
  daysAfterRunOut: number;
  afterRunOut: boolean;
} {
  if (!Number.isSafeInteger(days) || days < 0) {
    throw new Error("Days must be a non-negative whole number");
  }
  const nextReminder = addDays(fromDate, days);
  const daysAfterRunOut = daysBetween(runOut, nextReminder);
  return {
    nextReminder,
    daysAfterRunOut,
    afterRunOut: daysAfterRunOut > 0,
  };
}

export function refillTimeline(collectionDate: string, days: number) {
  if (!Number.isSafeInteger(days) || days < 1) {
    throw new Error("Days must be a positive whole number");
  }
  const runOut = addDays(collectionDate, days);
  const reminder = addDays(runOut, -REMINDER_LEAD_DAYS);
  const risk = deferralRisk(reminder, runOut);
  return {
    collectionDate,
    runOut,
    reminder,
    nextReminder: risk.nextReminder,
    daysAfterRunOut: risk.daysAfterRunOut,
    afterRunOut: risk.afterRunOut,
  };
}

export function demoRefills() {
  return DEMO_MEDICINES.map((item) => ({
    ...item,
    ...refillTimeline(DEMO_START, item.days),
  }));
}
