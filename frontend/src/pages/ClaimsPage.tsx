import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../api/useApi";
import type { ClaimPage, FilterOptions } from "../api/types";
import { Pagination } from "../components/Pagination";
import { Empty, ErrorState, Loading } from "../components/StateViews";
import { Card, StatusBadge } from "../components/Ui";
import { fmtDate, titleCase, usd } from "../lib";

const FILTER_KEYS = ["hospital_id", "payer_id", "status", "denial_reason", "authorization_status", "date_from", "date_to"] as const;
const COLUMNS: { key: string; label: string; sort?: string; right?: boolean }[] = [
  { key: "claim_id", label: "Claim ID", sort: "claim_id" },
  { key: "hospital", label: "Hospital", sort: "hospital" },
  { key: "payer", label: "Payer", sort: "payer" },
  { key: "procedure", label: "Procedure" },
  { key: "amount", label: "Billed", sort: "billed_amount", right: true },
  { key: "date", label: "Submitted", sort: "submission_date" },
  { key: "status", label: "Status", sort: "status" },
  { key: "reason", label: "Denial reason" },
];

export function ClaimsPage() {
  const [sp, setSp] = useSearchParams();
  const get = (k: string, d = "") => sp.get(k) ?? d;
  const page = Math.max(1, Number(get("page", "1")) || 1);
  const pageSize = Number(get("page_size", "25")) || 25;
  const sortBy = get("sort_by", "submission_date");
  const sortDir = get("sort_dir", "desc");

  const urlSearch = get("search");
  const [searchText, setSearchText] = useState(urlSearch);
  useEffect(() => setSearchText(urlSearch), [urlSearch]);

  const update = (changes: Record<string, string | null>, resetPage = true) => {
    const next = new URLSearchParams(sp);
    Object.entries(changes).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    if (resetPage) next.delete("page");
    setSp(next, { replace: true });
  };

  // Debounce typing in the search box.
  useEffect(() => {
    if (searchText === urlSearch) return;
    const t = setTimeout(() => update({ search: searchText.trim() || null }), 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchText]);

  const options = useApi<FilterOptions>("/api/v1/reference/filters");
  const params: Record<string, string> = { page: String(page), page_size: String(pageSize), sort_by: sortBy, sort_dir: sortDir };
  if (urlSearch) params.search = urlSearch;
  FILTER_KEYS.forEach((k) => { const v = get(k); if (v) params[k] = v; });
  const claims = useApi<ClaimPage>("/api/v1/claims", params);

  const activeFilters = FILTER_KEYS.filter((k) => get(k)).length + (urlSearch ? 1 : 0);
  const clearAll = () => { setSearchText(""); setSp(new URLSearchParams(), { replace: true }); };
  const toggleSort = (field: string) =>
    update({ sort_by: field, sort_dir: sortBy === field && sortDir === "asc" ? "desc" : "asc" }, false);

  const select = (key: typeof FILTER_KEYS[number], label: string, opts: { value: string; label: string }[] | undefined) => (
    <label className="field">{label}
      <select value={get(key)} onChange={(e) => update({ [key]: e.target.value || null })} disabled={!opts}>
        <option value="">All</option>
        {opts?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  );

  return (
    <>
      <div className="page-head"><div><h1>Claims Explorer</h1><p className="muted">Search, filter and sort synthetic claims. Select a claim ID for details.</p></div></div>

      <Card title="Filters" action={activeFilters > 0 ? <button className="btn" onClick={clearAll}>Clear filters ({activeFilters})</button> : undefined}>
        {options.error && <ErrorState error={options.error} onRetry={options.reload} />}
        <div className="filters">
          <label className="field field-wide">Search
            <input type="search" placeholder="Claim ID, patient ID or procedure code" value={searchText} maxLength={50}
              onChange={(e) => setSearchText(e.target.value)} />
          </label>
          {select("hospital_id", "Hospital", options.data?.hospitals)}
          {select("payer_id", "Payer", options.data?.payers)}
          {select("status", "Status", options.data?.statuses)}
          {select("denial_reason", "Denial reason", options.data?.denial_reasons)}
          {select("authorization_status", "Authorization", options.data?.authorization_statuses)}
          <label className="field">Submitted from
            <input type="date" value={get("date_from")} min={options.data?.date_min ?? undefined} max={options.data?.date_max ?? undefined} onChange={(e) => update({ date_from: e.target.value || null })} />
          </label>
          <label className="field">Submitted to
            <input type="date" value={get("date_to")} min={options.data?.date_min ?? undefined} max={options.data?.date_max ?? undefined} onChange={(e) => update({ date_to: e.target.value || null })} />
          </label>
        </div>
      </Card>

      <Card title="Claims">
        {claims.loading && !claims.data && <Loading label="Loading claims…" />}
        {claims.error && <ErrorState error={claims.error} onRetry={claims.reload} />}
        {claims.data && !claims.error && (
          claims.data.items.length === 0 && claims.data.total_items === 0 ? (
            <Empty title="No claims match these filters" hint="Try removing a filter or widening the date range." />
          ) : (
            <div className={claims.loading ? "dim" : ""}>
              <div className="table-wrap">
                <table className="table">
                  <thead><tr>{COLUMNS.map((c) => (
                    <th key={c.key} className={c.right ? "r" : ""} aria-sort={c.sort && sortBy === c.sort ? (sortDir === "asc" ? "ascending" : "descending") : undefined}>
                      {c.sort ? <button className="sort" onClick={() => toggleSort(c.sort!)}>{c.label}{sortBy === c.sort ? (sortDir === "asc" ? " ▲" : " ▼") : ""}</button> : c.label}
                    </th>))}</tr></thead>
                  <tbody>{claims.data.items.map((c) => (
                    <tr key={c.claim_id}>
                      <td><Link to={`/claims/${c.claim_id}`}>{c.claim_id}</Link></td>
                      <td>{c.hospital_name.replace("MedNova ", "")}</td>
                      <td>{c.payer_name}</td>
                      <td title={c.procedure_description}>{c.procedure_code}<span className="muted block">{c.procedure_description}</span></td>
                      <td className="r">{usd(c.billed_amount_usd)}</td>
                      <td>{fmtDate(c.submission_date)}</td>
                      <td><StatusBadge status={c.claim_status} /></td>
                      <td>{c.denial_reason ?? <span className="muted">—</span>}{c.denial_reason && <span className="muted block">Auth: {titleCase(c.authorization_status)}</span>}</td>
                    </tr>))}</tbody>
                </table>
              </div>
              {claims.data.items.length === 0 && <Empty title="This page is empty" hint="Go back to an earlier page." />}
              <Pagination page={claims.data.page} pageSize={claims.data.page_size} totalItems={claims.data.total_items}
                totalPages={claims.data.total_pages} onPage={(p) => update({ page: String(p) }, false)}
                onPageSize={(s) => update({ page_size: String(s) })} />
            </div>
          )
        )}
      </Card>
    </>
  );
}
