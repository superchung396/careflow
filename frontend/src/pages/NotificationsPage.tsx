import { useState } from "react";
import { Link } from "react-router";

import { useNotifications, useRetryNotification } from "../api/hooks";
import { useAuth } from "../auth/AuthContext";
import { Empty, ErrorAlert, Pagination, Spinner } from "../components/ui";
import { formatDateTime } from "../lib/format";

const PAGE_SIZE = 25;
const TONE = { pending: "warn", sent: "ok", dead: "danger" } as const;

export function NotificationsPage() {
  const { can } = useAuth();
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const { data, isLoading, error } = useNotifications({ status: status || undefined, page, page_size: PAGE_SIZE });
  const retry = useRetryNotification();

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Notifications</h1>
          <p>Outbound messages queued by the workflow and delivered by the background worker.</p>
        </div>
      </div>
      <div className="card">
        <div className="filters">
          <label>
            Status
            <select
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Any</option>
              <option value="pending">Pending</option>
              <option value="sent">Sent</option>
              <option value="dead">Failed (dead-lettered)</option>
            </select>
          </label>
        </div>
        <ErrorAlert error={error ?? retry.error} />
        {isLoading ? (
          <Spinner />
        ) : data && data.items.length === 0 ? (
          <Empty>No notifications.</Empty>
        ) : (
          data && (
            <table>
              <thead>
                <tr>
                  <th>Created</th>
                  <th>Event</th>
                  <th>Channel</th>
                  <th>Recipient</th>
                  <th>Message</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.items.map((n) => (
                  <tr key={n.id}>
                    <td className="nowrap">{formatDateTime(n.created_at)}</td>
                    <td>
                      {n.event}
                      {n.referral_id && (
                        <div className="small">
                          <Link to={`/referrals/${n.referral_id}`}>referral</Link>
                        </div>
                      )}
                    </td>
                    <td>{n.channel.toUpperCase()}</td>
                    <td>{n.recipient}</td>
                    <td style={{ maxWidth: "28rem" }}>
                      {n.subject && <strong>{n.subject}</strong>}
                      <div className="small">{n.body}</div>
                    </td>
                    <td>
                      <span className={`badge ${TONE[n.status]}`}>{n.status}</span>
                      <div className="muted small">
                        {n.attempts} attempt{n.attempts === 1 ? "" : "s"}
                      </div>
                      {n.last_error && <div className="field-error">{n.last_error}</div>}
                    </td>
                    <td>
                      {n.status === "dead" && can("notification:manage") && (
                        <button type="button" onClick={() => retry.mutate(n.id)} disabled={retry.isPending}>
                          Retry
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        )}
        {data && data.total > 0 && <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onPage={setPage} />}
      </div>
    </>
  );
}
