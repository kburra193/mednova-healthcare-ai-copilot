import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api/useApi";
import type { DashboardSummary, HospitalDenial, MonthlyDenial, ReasonDenial } from "../api/types";
import { Empty, ErrorState, Loading } from "../components/StateViews";
import { Card, KpiCard } from "../components/Ui";
import { num, pct, usd } from "../lib";

const NAVY = "#0b2545", TEAL = "#0e9aa7", SLATE = "#64748b", GRID = "#e2e8f0";

function Section<T>({ state, children }: { state: ReturnType<typeof useApi<T>>; children: (d: T) => React.ReactNode }) {
  if (state.loading && !state.data) return <Loading />;
  if (state.error) return <ErrorState error={state.error} onRetry={state.reload} />;
  if (!state.data) return <Empty />;
  return <>{children(state.data)}</>;
}

export function DashboardPage() {
  const summary = useApi<DashboardSummary>("/api/v1/dashboard/summary");
  const hospitals = useApi<HospitalDenial[]>("/api/v1/dashboard/denials-by-hospital");
  const reasons = useApi<ReasonDenial[]>("/api/v1/dashboard/denials-by-reason");
  const months = useApi<MonthlyDenial[]>("/api/v1/dashboard/denials-by-month");

  return (
    <>
      <div className="page-head">
        <div><h1>Denials Dashboard</h1><p className="muted">Claims and denials across five fictional MedNova hospitals. All figures come from the API and are computed from synthetic data.</p></div>
      </div>

      <Section state={summary}>
        {(s) => (
          <div className="kpi-grid">
            <KpiCard label="Total claims" value={num(s.total_claims)} hint={`${num(s.pending_claims)} pending adjudication`} />
            <KpiCard label="Denied claims" value={num(s.denied_claims)} hint={`${pct(s.denial_rate)} of all claims`} tone="alert" />
            <KpiCard label="Denial rate (adjudicated)" value={pct(s.adjudicated_denial_rate)} hint="denied ÷ (paid + denied)" tone="teal" />
            <KpiCard label="Billed amount denied" value={usd(s.denied_billed_usd, true)} hint={`of ${usd(s.total_billed_usd, true)} billed`} tone="alert" />
            <KpiCard label="Paid amount" value={usd(s.paid_amount_usd, true)} hint={`${num(s.paid_claims)} paid claims`} tone="teal" />
            <KpiCard label="Avg billed per claim" value={usd(s.average_billed_usd)} tone="slate" />
            <KpiCard label="Denied: no authorization" value={num(s.denied_missing_authorization)} hint={`${pct(s.denied_claims ? s.denied_missing_authorization / s.denied_claims : 0)} of denials`} tone="slate" />
          </div>
        )}
      </Section>

      <div className="grid-2">
        <Card title="Denial rate by hospital" subtitle="Denied claims ÷ total claims">
          <Section state={hospitals}>
            {(rows) => rows.length === 0 ? <Empty /> : (
              <>
                <div className="chart" role="img" aria-label="Bar chart of denial rate by hospital">
                  <ResponsiveContainer width="100%" height={260}>
                    <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                      <CartesianGrid stroke={GRID} vertical={false} />
                      <XAxis dataKey="hospital_id" tick={{ fill: SLATE, fontSize: 12 }} />
                      <YAxis tickFormatter={(v: number) => pct(v, 0)} tick={{ fill: SLATE, fontSize: 12 }} />
                      <Tooltip formatter={(v) => pct(Number(v))} labelFormatter={(id) => rows.find((r) => r.hospital_id === id)?.hospital_name ?? String(id)} />
                      <Bar dataKey="denial_rate" name="Denial rate" fill={TEAL} isAnimationActive={false} radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div className="table-wrap">
                  <table className="table compact">
                    <thead><tr><th>Hospital</th><th className="r">Claims</th><th className="r">Denied</th><th className="r">Rate</th><th className="r">Denied $</th></tr></thead>
                    <tbody>{rows.map((r) => (
                      <tr key={r.hospital_id}>
                        <td><Link to={`/claims?hospital_id=${r.hospital_id}&status=DENIED`}>{r.hospital_name}</Link></td>
                        <td className="r">{num(r.total_claims)}</td><td className="r">{num(r.denied_claims)}</td>
                        <td className="r">{pct(r.denial_rate)}</td><td className="r">{usd(r.denied_billed_usd, true)}</td>
                      </tr>))}</tbody>
                  </table>
                </div>
              </>
            )}
          </Section>
        </Card>

        <Card title="Denials by reason" subtitle="Share of all denied claims">
          <Section state={reasons}>
            {(rows) => rows.length === 0 ? <Empty /> : (
              <>
                <div className="chart" role="img" aria-label="Bar chart of denied claims by reason">
                  <ResponsiveContainer width="100%" height={300}>
                    <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 0 }}>
                      <CartesianGrid stroke={GRID} horizontal={false} />
                      <XAxis type="number" tick={{ fill: SLATE, fontSize: 12 }} />
                      <YAxis type="category" dataKey="reason_code" width={120} tick={{ fill: SLATE, fontSize: 11 }} />
                      <Tooltip formatter={(v) => num(Number(v))} labelFormatter={(c) => rows.find((r) => r.reason_code === c)?.description ?? String(c)} />
                      <Bar dataKey="denied_claims" name="Denied claims" isAnimationActive={false} radius={[0, 4, 4, 0]}>
                        {rows.map((r, i) => <Cell key={r.reason_code} fill={i === 0 ? NAVY : TEAL} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div className="table-wrap">
                  <table className="table compact">
                    <thead><tr><th>Reason</th><th className="r">Denied</th><th className="r">Share</th><th className="r">Denied $</th></tr></thead>
                    <tbody>{rows.map((r) => (
                      <tr key={r.reason_code}>
                        <td><Link to={`/claims?denial_reason=${r.reason_code}&status=DENIED`} title={r.description}>{r.description}</Link></td>
                        <td className="r">{num(r.denied_claims)}</td><td className="r">{pct(r.share_of_denials)}</td><td className="r">{usd(r.denied_billed_usd, true)}</td>
                      </tr>))}</tbody>
                  </table>
                </div>
              </>
            )}
          </Section>
        </Card>
      </div>

      <Card title="Monthly denial rate" subtitle="By submission month. Recent months include claims still pending.">
        <Section state={months}>
          {(rows) => rows.length === 0 ? <Empty /> : (
            <div className="chart" role="img" aria-label="Line chart of monthly denial rate">
              <ResponsiveContainer width="100%" height={240}>
                <LineChart data={rows} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="month" tick={{ fill: SLATE, fontSize: 12 }} />
                  <YAxis tickFormatter={(v: number) => pct(v, 0)} domain={[0, "auto"]} tick={{ fill: SLATE, fontSize: 12 }} />
                  <Tooltip formatter={(v) => pct(Number(v))} />
                  <Line type="monotone" dataKey="denial_rate" name="Denial rate" stroke={NAVY} strokeWidth={2.5} isAnimationActive={false} dot={{ r: 3, fill: TEAL }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </Section>
      </Card>
    </>
  );
}
