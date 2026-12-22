import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { ClaimsPage } from "./pages/ClaimsPage";
import { ClaimDetailPage } from "./pages/ClaimDetailPage";
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const lz = (f: () => Promise<any>, k: string) => lazy(() => f().then((m) => ({ default: m[k] as React.ComponentType })));
const RiskLayout = lz(() => import("./pages/risk/RiskLayout"), "RiskLayout");
const PredictionTab = lz(() => import("./pages/risk/PredictionTab"), "PredictionTab");
const ComparisonTab = lz(() => import("./pages/risk/ComparisonTab"), "ComparisonTab");
const ExplainTab = lz(() => import("./pages/risk/ExplainTab"), "ExplainTab");
const EvaluationTab = lz(() => import("./pages/risk/EvaluationTab"), "EvaluationTab");
const HistoryPage = lz(() => import("./pages/HistoryPage"), "HistoryPage");
const PoliciesPage = lz(() => import("./pages/PoliciesPage"), "PoliciesPage");
const McpPage = lz(() => import("./pages/McpPage"), "McpPage");
const AgentPage = lz(() => import("./pages/AgentPage"), "AgentPage");
const CopilotPage = lz(() => import("./pages/CopilotPage"), "CopilotPage");
const ReviewsPage = lz(() => import("./pages/ReviewsPage"), "ReviewsPage");
import { Loading } from "./components/StateViews";
import "./styles/global.css";

// Recharts is only needed on the dashboard, so load it on demand.
const DashboardPage = lazy(() => import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Suspense fallback={<Loading />}><DashboardPage /></Suspense>} />
          <Route path="claims" element={<ClaimsPage />} />
          <Route path="claims/:claimId" element={<ClaimDetailPage />} />
          <Route path="risk" element={<Suspense fallback={<Loading />}><RiskLayout /></Suspense>}>
            <Route index element={<Suspense fallback={<Loading />}><PredictionTab /></Suspense>} />
            <Route path="comparison" element={<Suspense fallback={<Loading />}><ComparisonTab /></Suspense>} />
            <Route path="explain" element={<Suspense fallback={<Loading />}><ExplainTab /></Suspense>} />
            <Route path="evaluation" element={<Suspense fallback={<Loading />}><EvaluationTab /></Suspense>} />
          </Route>
          <Route path="history" element={<Suspense fallback={<Loading />}><HistoryPage /></Suspense>} />
          <Route path="policies" element={<Suspense fallback={<Loading />}><PoliciesPage /></Suspense>} />
          <Route path="copilot" element={<Suspense fallback={<Loading />}><CopilotPage /></Suspense>} />
          <Route path="agent" element={<Suspense fallback={<Loading />}><AgentPage /></Suspense>} />
          <Route path="mcp" element={<Suspense fallback={<Loading />}><McpPage /></Suspense>} />
          <Route path="reviews" element={<Suspense fallback={<Loading />}><ReviewsPage /></Suspense>} />
          <Route path="*" element={<div className="state"><strong>Page not found</strong></div>} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
