export interface Trace { node: string; decision_by: string; detail: string }
export interface ToolCall { tool: string; access: string; status: string; latency_ms: number; error: { code: string; message: string } | null; node?: string; input?: unknown; output?: string; mode?: string; server_latency_ms?: number | null }
export interface Cite { policy_id: string; section: string; title: string; similarity: number }
export interface Rec {
  summary: string; investigation_steps: string[]; missing_information: string[]; citations: Cite[]; source: string; validation_issues: string[];
  verified_facts: Record<string, string | number>; proposed_action: string; proposed_action_source: string; claim_stage?: string; pre_submission_rule_action?: string;
  predicted_risk: { xgboost?: { probability: number; risk_level: string }; logistic_regression?: { probability: number; risk_level: string }; model_version?: string; note: string };
  recorded_outcome: { claim_status: string; denial_reason: string | null; note: string };
  policy_requirements: { policy_id: string; section: string; text: string }[];
}
export interface NodeDetail { status: string; events: { decision_by: string; detail: string }[]; tool_calls: ToolCall[]; latency_ms: number | null }
export interface Execution { node_status: Record<string, string>; path: string[]; node_details: Record<string, NodeDetail>; mode: string }
export interface StateItem { available: boolean; value: unknown }
export interface Run {
  run_id: string; status: string; paused: boolean; question?: string; intent: string | null; intent_source: string | null; claim_id: string | null;
  pending_interrupt: { review_id: number; proposed_action: string; message: string; options: string[] } | null;
  approval: { status: string; review_id?: number; reason?: string; action_taken?: { item_id: number; text: string } } | null;
  trace: Trace[]; tool_calls: ToolCall[]; errors: { code: string; message: string }[];
  final: { message: string; recommendation: Rec | null; policy_answer?: { answer: string } | null } | null;
  recommendation: Rec | null; work_items?: { item_id: number; action: string; status: string }[];
  execution: Execution; state: Record<string, StateItem>; created_at: string;
}
export interface RunRow { run_id: string; question: string; intent: string | null; claim_id: string | null; status: string; review_id: number | null; created_at: string }
export interface Topology { nodes: { id: string; kind: string; label: string; purpose: string; decision_source: string }[]; edges: { source: string; target: string; conditional: boolean }[]; source: string }
export interface StateEvent { step: number | null; node: string | null; changed_keys: string[]; preview: Record<string, string> }
