import { Link, useSearchParams } from "react-router";

import { useTasks, useUpdateTask } from "../api/hooks";
import { Empty, ErrorAlert, Pagination, Spinner } from "../components/ui";
import { formatDateTime } from "../lib/format";

const PAGE_SIZE = 25;

export function TasksPage() {
  const [params, setParams] = useSearchParams();
  const overdue = params.get("overdue") === "true";
  const scope = params.get("scope") ?? "mine";
  const page = Number(params.get("page") ?? "1") || 1;
  const { data, isLoading, error } = useTasks({
    mine: scope === "mine",
    overdue: overdue || undefined,
    status: "open",
    page,
    page_size: PAGE_SIZE,
  });
  const update = useUpdateTask();

  function set(key: string, value: string | null) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next, { replace: true });
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Tasks</h1>
          <p>Open follow-up work, soonest due first.</p>
        </div>
      </div>
      <div className="card">
        <div className="filters">
          <label>
            Scope
            <select value={scope} onChange={(e) => set("scope", e.target.value === "mine" ? null : e.target.value)}>
              <option value="mine">Assigned to me</option>
              <option value="all">Everyone</option>
            </select>
          </label>
          <label style={{ flexDirection: "row", alignItems: "center" }}>
            <input type="checkbox" checked={overdue} onChange={(e) => set("overdue", e.target.checked ? "true" : null)} />
            Overdue only
          </label>
        </div>
        <ErrorAlert error={error ?? update.error} />
        {isLoading ? (
          <Spinner />
        ) : data && data.items.length === 0 ? (
          <Empty>Nothing to do here. 🎉</Empty>
        ) : (
          data && (
            <table>
              <thead>
                <tr>
                  <th>Task</th>
                  <th>Referral</th>
                  <th>Patient</th>
                  <th>Assignee</th>
                  <th>Due</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.items.map((t) => (
                  <tr key={t.id}>
                    <td>{t.title}</td>
                    <td>
                      <Link to={`/referrals/${t.referral_id}`}>{t.referral_reference}</Link>
                    </td>
                    <td>{t.patient_name}</td>
                    <td>{t.assignee?.full_name ?? "—"}</td>
                    <td className="nowrap">
                      {t.due_at ? (
                        <span className={`badge ${t.overdue ? "danger" : ""}`}>{formatDateTime(t.due_at)}</span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td>
                      <button type="button" disabled={update.isPending} onClick={() => update.mutate({ id: t.id, status: "done" })}>
                        Done
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        )}
        {data && data.total > 0 && (
          <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onPage={(p) => set("page", String(p))} />
        )}
      </div>
    </>
  );
}
