import axios from "axios";
import type { LogEntry, PlanResponse, Workflow } from "@/types";

const BACKEND = (process.env.REACT_APP_BACKEND_URL || "").replace(/\/$/, "");
const API = `${BACKEND}/api`;

const client = axios.create({ baseURL: API, timeout: 60_000 });

export async function generatePlan(request: string): Promise<PlanResponse> {
  const { data } = await client.post<PlanResponse>("/plans", { request });
  return data;
}

export async function startWorkflow(id: string): Promise<Workflow> {
  const { data } = await client.post<Workflow>(`/workflows/${id}/start`);
  return data;
}

export async function decideWorkflow(
  id: string,
  decision: "approve" | "reject",
  reason?: string,
): Promise<Workflow> {
  const { data } = await client.post<Workflow>(`/workflows/${id}/approve`, { decision, reason });
  return data;
}

export async function getWorkflow(id: string): Promise<Workflow> {
  const { data } = await client.get<Workflow>(`/workflows/${id}`);
  return data;
}

export async function getLogs(id: string): Promise<LogEntry[]> {
  const { data } = await client.get<LogEntry[]>(`/workflows/${id}/logs`);
  return data;
}
