import { useMemo, useState } from "react";
import { Link } from "react-router";

import { useCalendar, useDirectory } from "../api/hooks";
import type { CalendarEntry } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Empty, ErrorAlert, Spinner } from "../components/ui";
import { titleCase } from "../lib/format";

function startOfDay(d: Date): Date {
  const x = new Date(d);
  x.setHours(0, 0, 0, 0);
  return x;
}

const dayFmt = new Intl.DateTimeFormat(undefined, { weekday: "long", month: "short", day: "numeric" });
const timeFmt = new Intl.DateTimeFormat(undefined, { timeStyle: "short" });

export function SchedulePage() {
  const { user } = useAuth();
  const [offset, setOffset] = useState(0);
  const [clinicianId, setClinicianId] = useState(user?.role === "clinician" ? user.id : "");
  const clinicians = useDirectory({ role: "clinician" });

  const { start, end } = useMemo(() => {
    const s = startOfDay(new Date());
    s.setDate(s.getDate() + offset * 7);
    const e = new Date(s);
    e.setDate(e.getDate() + 7);
    return { start: s, end: e };
  }, [offset]);

  const { data, isLoading, error } = useCalendar({
    start: start.toISOString(),
    end: end.toISOString(),
    clinician_id: clinicianId || undefined,
  });

  const byDay = useMemo(() => {
    const groups = new Map<string, CalendarEntry[]>();
    for (const a of data ?? []) {
      const key = startOfDay(new Date(a.starts_at)).toISOString();
      groups.set(key, [...(groups.get(key) ?? []), a]);
    }
    return [...groups.entries()];
  }, [data]);

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Schedule</h1>
          <p>
            {dayFmt.format(start)} – {dayFmt.format(new Date(end.getTime() - 1))}
          </p>
        </div>
        <div className="row">
          <button type="button" onClick={() => setOffset((o) => o - 1)}>
            ← Previous week
          </button>
          <button type="button" onClick={() => setOffset(0)} disabled={offset === 0}>
            This week
          </button>
          <button type="button" onClick={() => setOffset((o) => o + 1)}>
            Next week →
          </button>
        </div>
      </div>
      <div className="card">
        <div className="filters">
          <label>
            Clinician
            <select value={clinicianId} onChange={(e) => setClinicianId(e.target.value)}>
              <option value="">All clinicians</option>
              {clinicians.data?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.full_name} ({c.specialty})
                </option>
              ))}
            </select>
          </label>
        </div>
        <ErrorAlert error={error} />
        {isLoading && <Spinner />}
        {data && data.length === 0 && <Empty>No appointments this week.</Empty>}
        <div className="stack">
          {byDay.map(([day, entries]) => (
            <section key={day}>
              <h3>{dayFmt.format(new Date(day))}</h3>
              <table>
                <tbody>
                  {entries.map((a) => (
                    <tr key={a.id}>
                      <td className="nowrap" style={{ width: "9rem" }}>
                        {timeFmt.format(new Date(a.starts_at))}–{timeFmt.format(new Date(a.ends_at))}
                      </td>
                      <td>
                        <Link to={`/referrals/${a.referral_id}`}>{a.referral_reference}</Link> · {a.patient_name}
                      </td>
                      <td>{a.clinician.full_name}</td>
                      <td>{a.location}</td>
                      <td>
                        <span className="badge">{titleCase(a.status)}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          ))}
        </div>
      </div>
    </>
  );
}
