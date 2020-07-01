import { Link } from "react-router";

import { useDashboard } from "../api/hooks";
import type { Priority, ReferralStatus } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorAlert, Spinner } from "../components/ui";
import { formatDateTime, titleCase } from "../lib/format";

const STATUSES: ReferralStatus[] = ["received", "triaged", "scheduled", "completed", "declined", "cancelled"];
const PRIORITIES: Priority[] = ["emergent", "urgent", "routine"];

export function DashboardPage() {
  const { user } = useAuth();
  const { data, isLoading, error } = useDashboard();

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Welcome, {user?.full_name}</h1>
          <p>Referral operations at a glance</p>
        </div>
        {data && <span className="muted small">Updated {formatDateTime(data.generated_at)}</span>}
      </div>
      <ErrorAlert error={error} />
      {isLoading && <Spinner />}
      {data && (
        <div className="stack">
          <div className="grid cols-4">
            <Link to="/referrals?sla=breached" className="card kpi alert" style={{ color: "inherit" }}>
              <div className="label">SLA breached (open)</div>
              <div className="value" data-testid="kpi-breached">
                {data.sla.breached_open}
              </div>
            </Link>
            <Link to="/referrals?sla=at_risk" className="card kpi warn" style={{ color: "inherit" }}>
              <div className="label">At risk</div>
              <div className="value">{data.sla.at_risk}</div>
            </Link>
            <div className="card kpi">
              <div className="label">SLA met (30d)</div>
              <div className="value">
                {data.sla.met_rate_last_30d === null ? "—" : `${Math.round(data.sla.met_rate_last_30d * 100)}%`}
              </div>
              <div className="muted small">{data.sla.scheduled_last_30d} scheduled</div>
            </div>
            <div className="card kpi">
              <div className="label">Median time to schedule</div>
              <div className="value">
                {data.sla.median_hours_to_schedule === null ? "—" : `${data.sla.median_hours_to_schedule}h`}
              </div>
              <div className="muted small">
                p90 {data.sla.p90_hours_to_schedule === null ? "—" : `${data.sla.p90_hours_to_schedule}h`}
              </div>
            </div>
          </div>

          <div className="grid cols-2">
            <section className="card" aria-labelledby="pipeline">
              <h2 id="pipeline">Pipeline</h2>
              <table>
                <tbody>
                  {STATUSES.map((s) => (
                    <tr key={s}>
                      <td>
                        <Link to={`/referrals?status=${s}`}>{titleCase(s)}</Link>
                      </td>
                      <td style={{ textAlign: "right" }} data-testid={`count-${s}`}>
                        {data.by_status[s] ?? 0}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>

            <section className="card" aria-labelledby="open-priority">
              <h2 id="open-priority">Open referrals by priority</h2>
              {PRIORITIES.map((p) => (
                <HBar key={p} label={titleCase(p)} value={data.open_by_priority[p] ?? 0} max={maxOf(data.open_by_priority)} />
              ))}
              <h3 style={{ marginTop: "1rem" }}>By specialty</h3>
              {Object.entries(data.open_by_specialty).map(([spec, n]) => (
                <HBar key={spec} label={spec} value={n} max={maxOf(data.open_by_specialty)} />
              ))}
            </section>

            <section className="card" aria-labelledby="intake">
              <h2 id="intake">Referral intake — last 14 days</h2>
              <div className="bars" role="img" aria-label="Daily referral intake">
                {data.intake_last_14d.map((d) => (
                  <div
                    key={d.day}
                    className="bar"
                    title={`${d.day}: ${d.count}`}
                    style={{ height: `${(d.count / Math.max(1, ...data.intake_last_14d.map((x) => x.count))) * 100}%` }}
                  />
                ))}
              </div>
              <div className="row muted small" style={{ justifyContent: "space-between" }}>
                <span>{data.intake_last_14d[0]?.day}</span>
                <span>{data.intake_last_14d[data.intake_last_14d.length - 1]?.day}</span>
              </div>
            </section>

            <section className="card" aria-labelledby="ops">
              <h2 id="ops">Operations</h2>
              <dl className="facts">
                <dt>Overdue tasks</dt>
                <dd>
                  <Link to="/tasks?overdue=true">{data.overdue_tasks}</Link>
                </dd>
                <dt>Notifications queued</dt>
                <dd>{data.notifications_pending}</dd>
                <dt>Notifications failed</dt>
                <dd className={data.notifications_dead ? "field-error" : ""}>{data.notifications_dead}</dd>
              </dl>
            </section>
          </div>
        </div>
      )}
    </>
  );
}

function maxOf(rec: Record<string, number | undefined>): number {
  return Math.max(1, ...Object.values(rec).map((v) => v ?? 0));
}

function HBar({ label, value, max }: { label: string; value: number; max: number }) {
  return (
    <div className="hbar">
      <span>{label}</span>
      <span className="track">
        <span className="fill" style={{ width: `${(value / max) * 100}%`, display: "block" }} />
      </span>
      <span style={{ textAlign: "right" }}>{value}</span>
    </div>
  );
}
