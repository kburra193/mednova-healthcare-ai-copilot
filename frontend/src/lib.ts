export const usd = (n: number, compact = false) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: compact ? 1 : 2, notation: compact ? "compact" : "standard" }).format(n);
export const num = (n: number) => new Intl.NumberFormat("en-US").format(n);
export const pct = (r: number | null | undefined, digits = 1) => (r === null || r === undefined ? "n/a" : `${(r * 100).toFixed(digits)}%`);
export const fmtDate = (iso: string | null) => (iso ? new Date(`${iso}T00:00:00`).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" }) : "—");
export const titleCase = (s: string) => s.toLowerCase().replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
