import { num } from "../lib";

interface Props { page: number; pageSize: number; totalItems: number; totalPages: number; onPage: (p: number) => void; onPageSize: (s: number) => void }

export function Pagination({ page, pageSize, totalItems, totalPages, onPage, onPageSize }: Props) {
  const from = totalItems === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(page * pageSize, totalItems);
  return (
    <nav className="pagination" aria-label="Pagination">
      <span className="muted">{num(from)}–{num(to)} of {num(totalItems)}</span>
      <div className="pager">
        <label className="muted">Rows
          <select value={pageSize} onChange={(e) => onPageSize(Number(e.target.value))}>
            {[10, 25, 50, 100].map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <button className="btn" disabled={page <= 1} onClick={() => onPage(1)} aria-label="First page">«</button>
        <button className="btn" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
        <span>Page {num(page)} of {num(Math.max(totalPages, 1))}</span>
        <button className="btn" disabled={page >= totalPages} onClick={() => onPage(page + 1)}>Next</button>
        <button className="btn" disabled={page >= totalPages} onClick={() => onPage(totalPages)} aria-label="Last page">»</button>
      </div>
    </nav>
  );
}
