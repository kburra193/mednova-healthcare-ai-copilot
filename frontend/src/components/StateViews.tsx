import type { ApiRequestError } from "../api/client";

export function Loading({ label = "Loading…" }: { label?: string }) {
  return <div className="state" role="status" aria-live="polite"><span className="spinner" aria-hidden /> {label}</div>;
}
export function Empty({ title = "No results", hint }: { title?: string; hint?: string }) {
  return <div className="state"><strong>{title}</strong>{hint && <span className="muted">{hint}</span>}</div>;
}
export function ErrorState({ error, onRetry }: { error: ApiRequestError; onRetry?: () => void }) {
  return (
    <div className="state state-error" role="alert">
      <strong>{error.status === 404 ? "Not found" : "Something went wrong"}</strong>
      <span>{error.message}</span>
      {onRetry && error.status !== 404 && <button className="btn" onClick={onRetry}>Retry</button>}
    </div>
  );
}
