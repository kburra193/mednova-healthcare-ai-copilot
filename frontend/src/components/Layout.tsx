import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useApi } from "../api/useApi";
import type { HealthResponse } from "../api/types";

const NAV = [
  { to: "/", label: "Dashboard", icon: "▦", end: true },
  { to: "/claims", label: "Claims Explorer", icon: "☰", end: false },
  { to: "/risk", label: "Denial Risk", icon: "◈", end: false },
  { to: "/history", label: "Prediction History", icon: "◷", end: false },
  { to: "/reviews", label: "Claims Review", icon: "✓", end: false },
  { to: "/policies", label: "Policy Knowledge Base", icon: "▤", end: false },
  { to: "/copilot", label: "AI Copilot", icon: "✦", end: false },
  { to: "/agent", label: "Agent Workflow", icon: "⇄", end: false },
  { to: "/mcp", label: "MCP Integrations", icon: "⌘", end: false },
];
const PLANNED = ["Appeals", "Approvals"];

export function Layout() {
  const [open, setOpen] = useState(false);
  const health = useApi<HealthResponse>("/health");
  const ok = health.data?.status === "ok";

  return (
    <div className="shell">
      <aside className={`sidebar ${open ? "open" : ""}`} aria-label="Primary">
        <div className="brand"><span className="brand-mark">M</span><div><strong>MedNova</strong><span>Revenue Cycle Copilot</span></div></div>
        <nav>
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.end} onClick={() => setOpen(false)} className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}>
              <span aria-hidden>{n.icon}</span>{n.label}
            </NavLink>
          ))}
          <p className="nav-group">Planned (not built)</p>
          {PLANNED.map((p) => <span key={p} className="nav-item disabled" aria-disabled="true">{p}</span>)}
        </nav>
        <div className="sidebar-foot">Phase 5 · MCP integrations<br />Synthetic data only</div>
      </aside>
      {open && <div className="scrim" onClick={() => setOpen(false)} />}
      <div className="main">
        <header className="topbar">
          <button className="btn menu-btn" onClick={() => setOpen(true)} aria-label="Open navigation">☰</button>
          <div className="topbar-title">MedNova Health · Revenue Cycle Operations</div>
          <div className="topbar-right">
            <span className="pill pill-synthetic" title="No real patient information is used">Synthetic data</span>
            <span className={`pill ${health.loading ? "" : ok ? "pill-ok" : "pill-bad"}`} title={health.error?.message}>
              <span className="dot" /> API {health.loading ? "checking…" : ok ? "connected" : "unavailable"}
            </span>
          </div>
        </header>
        <main className="content"><Outlet /></main>
      </div>
    </div>
  );
}
