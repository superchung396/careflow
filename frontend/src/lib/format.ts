// Formatting helpers. All timestamps from the API are ISO-8601 with offsets.

const dateTimeFmt = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});
const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeZone: "UTC" });

export function formatDateTime(iso: string | null | undefined): string {
  return iso ? dateTimeFmt.format(new Date(iso)) : "—";
}

/** Calendar dates (e.g. date of birth) are timezone-less; format them in UTC. */
export function formatDate(isoDate: string | null | undefined): string {
  return isoDate ? dateFmt.format(new Date(`${isoDate}T00:00:00Z`)) : "—";
}

export function age(isoDate: string, today: Date = new Date()): number {
  const [y, m, d] = isoDate.split("-").map(Number) as [number, number, number];
  let years = today.getFullYear() - y;
  if (today.getMonth() + 1 < m || (today.getMonth() + 1 === m && today.getDate() < d)) years -= 1;
  return years;
}

/** Human duration such as "3d 4h" or "45m" for a number of seconds (sign ignored). */
export function humanDuration(seconds: number): string {
  const s = Math.abs(Math.round(seconds));
  const days = Math.floor(s / 86400);
  const hours = Math.floor((s % 86400) / 3600);
  const minutes = Math.floor((s % 3600) / 60);
  if (days > 0) return hours ? `${days}d ${hours}h` : `${days}d`;
  if (hours > 0) return minutes ? `${hours}h ${minutes}m` : `${hours}h`;
  return `${Math.max(minutes, 1)}m`;
}

export function slaLabel(state: string, remaining: number | null): string {
  switch (state) {
    case "breached":
      return remaining !== null ? `Overdue ${humanDuration(remaining)}` : "Breached";
    case "at_risk":
      return remaining !== null ? `Due in ${humanDuration(remaining)}` : "At risk";
    case "on_track":
      return remaining !== null ? `${humanDuration(remaining)} left` : "On track";
    case "met":
      return "Met";
    default:
      return "N/A";
  }
}

export function titleCase(value: string): string {
  return value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/** Convert a `<input type="datetime-local">` value (local wall time) to ISO with offset. */
export function localInputToIso(value: string): string {
  return new Date(value).toISOString();
}

/** Inverse of localInputToIso, for default values. */
export function isoToLocalInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function nextHalfHour(from: Date = new Date()): Date {
  const d = new Date(from);
  d.setSeconds(0, 0);
  d.setMinutes(d.getMinutes() < 30 ? 30 : 60);
  return d;
}
