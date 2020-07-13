import { useState } from "react";

import { useAudit } from "../api/hooks";
import { Empty, ErrorAlert, Spinner } from "../components/ui";
import { formatDateTime } from "../lib/format";

export function AuditPage() {
  const [action, setAction] = useState("");
  const [entityId, setEntityId] = useState("");
  // Keyset pagination: a stack of cursors lets us page back as well as forward.
  const [cursors, setCursors] = useState<(number | undefined)[]>([undefined]);
  const before = cursors[cursors.length - 1];
  const { data, isLoading, error } = useAudit({
    action: action || undefined,
    entity_id: entityId.trim() || undefined,
    before_id: before,
    limit: 50,
  });

  function resetPaging() {
    setCursors([undefined]);
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Audit log</h1>
          <p>Append-only record of sign-ins, record access and every change.</p>
        </div>
      </div>
      <div className="card">
        <div className="filters">
          <label>
            Action
            <select
              value={action}
              onChange={(e) => {
                setAction(e.target.value);
                resetPaging();
              }}
            >
              <option value="">Any</option>
              <option value="auth.*">Authentication</option>
              <option value="patient.*">Patient access</option>
              <option value="referral.*">Referral changes</option>
              <option value="appointment.*">Appointments</option>
              <option value="task.*">Tasks</option>
              <option value="user.*">User management</option>
            </select>
          </label>
          <label>
            Entity id
            <input
              value={entityId}
              placeholder="UUID"
              onChange={(e) => {
                setEntityId(e.target.value);
                resetPaging();
              }}
            />
          </label>
        </div>
        <ErrorAlert error={error} />
        {isLoading ? (
          <Spinner />
        ) : data && data.items.length === 0 ? (
          <Empty>No audit entries.</Empty>
        ) : (
          data && (
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>When</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Entity</th>
                  <th>Details</th>
                  <th>Source</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((e) => (
                  <tr key={e.id}>
                    <td className="muted">{e.id}</td>
                    <td className="nowrap">{formatDateTime(e.created_at)}</td>
                    <td>{e.actor_name ?? <span className="muted">anonymous</span>}</td>
                    <td>
                      <code>{e.action}</code>
                    </td>
                    <td className="small">
                      {e.entity_type}
                      {e.entity_id && <div className="muted">{e.entity_id}</div>}
                    </td>
                    <td className="small">
                      <code>{Object.keys(e.details).length ? JSON.stringify(e.details) : ""}</code>
                    </td>
                    <td className="small muted">
                      {e.ip_address}
                      {e.request_id && <div title="Request id">{e.request_id.slice(0, 12)}</div>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        )}
        <div className="row" style={{ justifyContent: "flex-end", marginTop: ".75rem" }}>
          <button type="button" disabled={cursors.length <= 1} onClick={() => setCursors((c) => c.slice(0, -1))}>
            Newer
          </button>
          <button
            type="button"
            disabled={!data?.next_before_id}
            onClick={() => data?.next_before_id && setCursors((c) => [...c, data.next_before_id ?? undefined])}
          >
            Older
          </button>
        </div>
      </div>
    </>
  );
}
