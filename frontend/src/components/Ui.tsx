import type { ReactNode } from "react";
import type { ClaimStatus } from "../api/types";

export function Card({ title, subtitle, children, action }: { title: string; subtitle?: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="card">
      <header className="card-head">
        <div><h2>{title}</h2>{subtitle && <p className="muted">{subtitle}</p>}</div>{action}
      </header>
      {children}
    </section>
  );
}

export function KpiCard({ label, value, hint, tone = "navy" }: { label: string; value: string; hint?: string; tone?: "navy" | "teal" | "slate" | "alert" }) {
  return (
    <div className={`kpi kpi-${tone}`}>
      <span className="kpi-label">{label}</span>
      <span className="kpi-value">{value}</span>
      {hint && <span className="kpi-hint">{hint}</span>}
    </div>
  );
}

export function StatusBadge({ status }: { status: ClaimStatus }) {
  return <span className={`badge badge-${status.toLowerCase()}`}>{status.charAt(0) + status.slice(1).toLowerCase()}</span>;
}
