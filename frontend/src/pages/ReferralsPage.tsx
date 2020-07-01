import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { useReferrals, useSpecialties } from "../api/hooks";
import { useAuth } from "../auth/AuthContext";
import { Empty, ErrorAlert, Pagination, PriorityBadge, SlaBadge, Spinner, StatusBadge } from "../components/ui";
import { formatDateTime } from "../lib/format";

const PAGE_SIZE = 25;

export function ReferralsPage() {
  const { can, user } = useAuth();
  const [params, setParams] = useSearchParams();
  const { data: specialties } = useSpecialties();
  const [search, setSearch] = useState(params.get("q") ?? "");

  const page = Number(params.get("page") ?? "1") || 1;
  const query = {
    status: params.getAll("status"),
    priority: params.get("priority") ?? undefined,
    specialty: params.get("specialty") ?? undefined,
    sla: params.get("sla") ?? undefined,
    q: params.get("q") ?? undefined,
    mine: params.get("mine") === "true" ? true : undefined,
    sort: params.get("sort") ?? "sla",
    page,
    page_size: PAGE_SIZE,
  };
  const { data, isLoading, isFetching, error } = useReferrals(query);

  function update(key: string, value: string | null) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next, { replace: true });
  }

  // Debounce free-text search into the URL.
  useEffect(() => {
    const current = params.get("q") ?? "";
    if (search === current) return;
    const t = setTimeout(() => update("q", search.trim() || null), 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Referrals</h1>
          <p>Worklist ordered by SLA due time — most urgent first.</p>
        </div>
        {can("referral:create") && (
          <Link className="button primary" to="/referrals/new">
            New referral
          </Link>
        )}
      </div>

      <div className="card">
        <div className="filters" role="search">
          <label>
            Search
            <input
              type="search"
              placeholder="Patient, MRN or REF-…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label="Search referrals"
            />
          </label>
          <label>
            Status
            <select value={params.get("status") ?? ""} onChange={(e) => update("status", e.target.value || null)}>
              <option value="">Any</option>
              {["received", "triaged", "scheduled", "completed", "declined", "cancelled"].map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
          <label>
            Priority
            <select value={params.get("priority") ?? ""} onChange={(e) => update("priority", e.target.value || null)}>
              <option value="">Any</option>
              <option value="emergent">emergent</option>
              <option value="urgent">urgent</option>
              <option value="routine">routine</option>
            </select>
          </label>
          <label>
            Specialty
            <select value={params.get("specialty") ?? ""} onChange={(e) => update("specialty", e.target.value || null)}>
              <option value="">Any</option>
              {specialties?.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
          <label>
            SLA
            <select value={params.get("sla") ?? ""} onChange={(e) => update("sla", e.target.value || null)}>
              <option value="">Any</option>
              <option value="breached">Breached</option>
              <option value="at_risk">At risk</option>
              <option value="on_track">On track</option>
              <option value="met">Met</option>
            </select>
          </label>
          <label>
            Sort
            <select value={params.get("sort") ?? "sla"} onChange={(e) => update("sort", e.target.value)}>
              <option value="sla">SLA due</option>
              <option value="priority">Priority</option>
              <option value="received_desc">Newest</option>
            </select>
          </label>
          {user?.role === "clinician" && (
            <label style={{ flexDirection: "row", alignItems: "center" }}>
              <input
                type="checkbox"
                checked={params.get("mine") === "true"}
                onChange={(e) => update("mine", e.target.checked ? "true" : null)}
              />
              Assigned to me
            </label>
          )}
          {isFetching && !isLoading && <Spinner label="Updating" />}
        </div>

        <ErrorAlert error={error} />
        {isLoading ? (
          <Spinner />
        ) : data && data.items.length === 0 ? (
          <Empty>No referrals match these filters.</Empty>
        ) : (
          data && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Reference</th>
                    <th>Patient</th>
                    <th>Specialty</th>
                    <th>Priority</th>
                    <th>Status</th>
                    <th>SLA</th>
                    <th>Clinician</th>
                    <th className="nowrap">Received</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((r) => (
                    <tr key={r.id}>
                      <td className="nowrap">
                        <Link to={`/referrals/${r.id}`}>{r.reference}</Link>
                      </td>
                      <td>
                        {r.patient.last_name}, {r.patient.first_name}
                        <div className="muted small">{r.patient.mrn}</div>
                      </td>
                      <td>{r.specialty}</td>
                      <td>
                        <PriorityBadge priority={r.priority} />
                      </td>
                      <td>
                        <StatusBadge status={r.status} />
                      </td>
                      <td>
                        <SlaBadge state={r.sla.state} remaining={r.sla.remaining_seconds} />
                      </td>
                      <td>{r.assigned_clinician?.full_name ?? <span className="muted">Unassigned</span>}</td>
                      <td className="nowrap">{formatDateTime(r.received_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        )}
        {data && data.total > 0 && (
          <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onPage={(p) => update("page", String(p))} />
        )}
      </div>
    </>
  );
}
