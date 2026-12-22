import type { ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../api/useApi";
import type { ClaimDetail } from "../api/types";
import { ErrorState, Loading } from "../components/StateViews";
import { Card, StatusBadge } from "../components/Ui";
import { fmtDate, titleCase, usd } from "../lib";

const Field = ({ label, children }: { label: string; children: ReactNode }) => (
  <div className="dl-row"><dt>{label}</dt><dd>{children}</dd></div>
);

export function ClaimDetailPage() {
  const { claimId = "" } = useParams();
  const { data, loading, error, reload } = useApi<ClaimDetail>(`/api/v1/claims/${encodeURIComponent(claimId)}`);

  return (
    <>
      <div className="crumbs"><Link to="/claims">← Back to claims</Link></div>
      {loading && !data && <Loading label="Loading claim…" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && (() => {
        const f = data.submission_features, o = data.outcome;
        return (
          <>
            <div className="page-head">
              <div><h1>{data.claim_id} <StatusBadge status={o.claim_status} /></h1>
                <p className="muted">{f.procedure_description} · {f.hospital_name}</p></div>
              <span className="pill pill-synthetic">Synthetic record</span>
            </div>

            {o.claim_status === "DENIED" && (
              <div className="callout" role="note"><strong>Denied: {o.denial_reason}</strong>
                <span>Category: {o.denial_category} · Authorization at submission: {titleCase(f.authorization_status)}</span></div>
            )}

            <div className="grid-2">
              <Card title="Known at submission" subtitle="Pre-submission features (safe for future ML use)">
                <dl className="dl">
                  <Field label="Hospital">{f.hospital_name}</Field>
                  <Field label="Payer">{f.payer_name} <span className="muted">({f.payer_type})</span></Field>
                  <Field label="Timely filing limit">{f.timely_filing_days} days</Field>
                  <Field label="Procedure">{f.procedure_code} · {f.procedure_description}</Field>
                  <Field label="Service category">{f.service_category}</Field>
                  <Field label="Authorization">{f.requires_authorization ? "Required" : "Not required"} · {titleCase(f.authorization_status)}</Field>
                  <Field label="Diagnosis code">{f.diagnosis_code}</Field>
                  <Field label="Place of service">{f.place_of_service}</Field>
                  <Field label="Synthetic patient">{f.patient_id} · age {f.patient_age_band}</Field>
                  <Field label="Billed amount">{usd(f.billed_amount_usd)}</Field>
                  <Field label="Date of service">{fmtDate(f.date_of_service)}</Field>
                  <Field label="Submitted">{fmtDate(f.submission_date)} ({f.submission_lag_days} days after service)</Field>
                </dl>
              </Card>
              <Card title="Outcome" subtitle="Learned after adjudication (labels, not features)">
                <dl className="dl">
                  <Field label="Status"><StatusBadge status={o.claim_status} /></Field>
                  <Field label="Adjudicated">{fmtDate(o.adjudication_date)}</Field>
                  <Field label="Paid amount">{o.paid_amount_usd === null ? "Not yet adjudicated" : usd(o.paid_amount_usd)}</Field>
                  <Field label="Denial reason">{o.denial_reason ?? "—"}</Field>
                  <Field label="Reason code">{o.denial_reason_code ?? "—"}</Field>
                  <Field label="Denial category">{o.denial_category ?? "—"}</Field>
                </dl>
              </Card>
            </div>
          </>
        );
      })()}
    </>
  );
}
