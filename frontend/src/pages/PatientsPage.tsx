import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";

import { usePatients } from "../api/hooks";
import { useAuth } from "../auth/AuthContext";
import { Empty, ErrorAlert, Pagination, Spinner } from "../components/ui";
import { age, formatDate, titleCase } from "../lib/format";
import { PatientForm } from "./PatientForm";

const PAGE_SIZE = 20;

export function PatientsPage() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [showForm, setShowForm] = useState(false);
  const { data, isLoading, error } = usePatients({ q, page, page_size: PAGE_SIZE });

  useEffect(() => {
    const t = setTimeout(() => {
      setQ(search.trim());
      setPage(1);
    }, 250);
    return () => clearTimeout(t);
  }, [search]);

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Patients</h1>
          <p>Searches are recorded in the audit log.</p>
        </div>
        {can("patient:write") && (
          <button type="button" className="primary" onClick={() => setShowForm((v) => !v)}>
            {showForm ? "Close form" : "Register patient"}
          </button>
        )}
      </div>
      {showForm && (
        <section className="card" style={{ marginBottom: "1rem" }}>
          <h2>Register patient</h2>
          <PatientForm onCreated={(p) => navigate(`/patients/${p.id}`)} onUseExisting={(id) => navigate(`/patients/${id}`)} />
        </section>
      )}
      <div className="card">
        <div className="filters">
          <label>
            Search
            <input
              type="search"
              aria-label="Search patients"
              placeholder="Name or MRN"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
        </div>
        <ErrorAlert error={error} />
        {isLoading ? (
          <Spinner />
        ) : data && data.items.length === 0 ? (
          <Empty>No patients found.</Empty>
        ) : (
          data && (
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>MRN</th>
                  <th>Date of birth</th>
                  <th>Sex</th>
                  <th>Phone</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <Link to={`/patients/${p.id}`}>
                        {p.last_name}, {p.first_name}
                      </Link>
                    </td>
                    <td>{p.mrn}</td>
                    <td>
                      {formatDate(p.date_of_birth)} <span className="muted">({age(p.date_of_birth)}y)</span>
                    </td>
                    <td>{titleCase(p.sex)}</td>
                    <td>{p.phone ?? "—"}</td>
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
