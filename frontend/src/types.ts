export type ActionType = "WRITE" | "VALIDATE" | "NOTIFY";
export type WorkflowState =
  | "PLANNED"
  | "RUNNING"
  | "WAITING_FOR_APPROVAL"
  | "APPROVED"
  | "REJECTED"
  | "COMPLETED"
  | "FAILED";

export interface KnowledgeDoc {
  id: string;
  source_type: string;
  source_name: string;
  title: string;
  content: string;
  tool_name: string;
  system: string;
  action: string;
  action_type: ActionType;
  requires_approval: boolean;
  similarity?: number;
}

export interface PlanStep {
  step_number: number;
  system: string;
  tool_name: string;
  action: string;
  action_type: ActionType;
  requires_approval: boolean;
  inputs: Record<string, any>;
  source_doc_id: string;
  source_title: string;
  similarity: number;
}

export interface PlanResponse {
  workflow_id: string;
  request: string;
  state: WorkflowState;
  steps: PlanStep[];
  retrieved_sources: KnowledgeDoc[];
}

export interface StepDetail {
  step_number: number;
  system: string;
  tool_name: string;
  action: string;
  action_type: ActionType;
  requires_approval: boolean;
  inputs: Record<string, any>;
  output: Record<string, any> | null;
  status: string;
  source_doc_id: string | null;
  similarity: number | null;
  duration_ms: number | null;
}

export interface Workflow {
  id: string;
  request: string;
  state: WorkflowState;
  validation_status: string | null;
  steps: StepDetail[];
  result: Record<string, any>;
  created_at: string;
  updated_at: string;
}

export interface LogEntry {
  event_type: string;
  step_number: number | null;
  system: string | null;
  tool_name: string | null;
  status: string | null;
  payload: Record<string, any>;
  created_at: string;
}
