import { useEffect, useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { toast } from "sonner";
import {
  ArrowRight,
  CheckCircle2,
  Circle,
  Cpu,
  Database,
  FileText,
  GitBranch,
  Layers,
  Loader2,
  Play,
  Radio,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { decideWorkflow, generatePlan, getLogs, getWorkflow, startWorkflow } from "@/api";
import type { ActionType, LogEntry, PlanResponse, Workflow, WorkflowState } from "@/types";

const EXAMPLE =
  "Create a new customer in Salesforce, verify the customer in SAP, and notify the sales team in Slack.";

const ACTION_COLOR: Record<ActionType, string> = {
  WRITE: "text-blue-400 bg-blue-500/10 border-blue-500/30",
  VALIDATE: "text-emerald-400 bg-emerald-500/10 border-emerald-500/30",
  NOTIFY: "text-amber-400 bg-amber-500/10 border-amber-500/30",
};

const STATE_COLOR: Record<WorkflowState, string> = {
  PLANNED: "text-zinc-300 bg-zinc-800 border-zinc-700",
  RUNNING: "text-blue-300 bg-blue-500/10 border-blue-500/30",
  WAITING_FOR_APPROVAL: "text-amber-300 bg-amber-500/10 border-amber-500/40",
  APPROVED: "text-emerald-300 bg-emerald-500/10 border-emerald-500/30",
  REJECTED: "text-red-300 bg-red-500/10 border-red-500/30",
  COMPLETED: "text-emerald-300 bg-emerald-500/10 border-emerald-500/30",
  FAILED: "text-red-300 bg-red-500/10 border-red-500/30",
};

function Badge({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium tracking-wide ${className}`}
    >
      {children}
    </span>
  );
}

function Kbd({ children }: { children: React.ReactNode }) {
  return <span className="font-mono text-[11px] text-zinc-400">{children}</span>;
}

function Section({
  eyebrow,
  title,
  right,
  children,
  testId,
}: {
  eyebrow: string;
  title: string;
  right?: React.ReactNode;
  children: React.ReactNode;
  testId?: string;
}) {
  return (
    <section data-testid={testId} className="border border-zinc-800 rounded-lg bg-zinc-900/40 backdrop-blur-sm">
      <header className="flex items-start justify-between gap-4 px-5 py-4 border-b border-zinc-800">
        <div>
          <div className="text-eyebrow">{eyebrow}</div>
          <h2 className="mt-1 text-xl font-medium tracking-tight text-zinc-50">{title}</h2>
        </div>
        {right}
      </header>
      <div className="p-5">{children}</div>
    </section>
  );
}

export default function App() {
  const [request, setRequest] = useState(EXAMPLE);
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [workflow, setWorkflow] = useState<Workflow | null>(null);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [busy, setBusy] = useState<"idle" | "planning" | "starting" | "approving">("idle");

  const workflowId = workflow?.id ?? plan?.workflow_id ?? null;
  const state: WorkflowState | null = workflow?.state ?? plan?.state ?? null;

  useEffect(() => {
    if (!workflowId) return;
    if (state === "COMPLETED" || state === "REJECTED" || state === "FAILED") {
      refresh();
      return;
    }
    if (state === "RUNNING") {
      const t = setInterval(refresh, 1500);
      return () => clearInterval(t);
    }
  }, [workflowId, state]);

  async function refresh() {
    if (!workflowId) return;
    try {
      const [wf, lg] = await Promise.all([getWorkflow(workflowId), getLogs(workflowId)]);
      setWorkflow(wf);
      setLogs(lg);
    } catch (e: any) {
      // silent
    }
  }

  async function onGenerate() {
    if (!request.trim()) return;
    setBusy("planning");
    setPlan(null);
    setWorkflow(null);
    setLogs([]);
    try {
      const p = await generatePlan(request.trim());
      setPlan(p);
      toast.success("Plan generated", { description: `${p.steps.length} grounded steps` });
    } catch (e: any) {
      toast.error("Failed to generate plan", { description: e?.response?.data?.detail || e.message });
    } finally {
      setBusy("idle");
    }
  }

  async function onStart() {
    if (!workflowId) return;
    setBusy("starting");
    try {
      const wf = await startWorkflow(workflowId);
      setWorkflow(wf);
      await refresh();
    } catch (e: any) {
      toast.error("Start failed", { description: e?.response?.data?.detail || e.message });
    } finally {
      setBusy("idle");
    }
  }

  async function onDecide(decision: "approve" | "reject") {
    if (!workflowId) return;
    setBusy("approving");
    try {
      const wf = await decideWorkflow(workflowId, decision);
      setWorkflow(wf);
      await refresh();
      toast[decision === "approve" ? "success" : "error"](
        decision === "approve" ? "Approved — resuming execution" : "Rejected — sensitive tools blocked",
      );
    } catch (e: any) {
      toast.error("Decision failed", { description: e?.response?.data?.detail || e.message });
    } finally {
      setBusy("idle");
    }
  }

  const displaySteps = workflow?.steps ?? plan?.steps ?? [];
  const nextApprovalIdx = useMemo(() => {
    if (!workflow) return -1;
    if (workflow.state !== "WAITING_FOR_APPROVAL") return -1;
    return workflow.steps.findIndex((s) => s.status === "PENDING" && s.requires_approval);
  }, [workflow]);

  return (
    <div className="min-h-screen text-zinc-100">
      {/* top nav */}
      <header className="sticky top-0 z-30 border-b border-zinc-800 bg-zinc-950/80 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-14 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-6 w-6 rounded-sm bg-zinc-50 text-zinc-950 grid place-items-center font-mono text-xs font-bold">
              A
            </div>
            <span className="font-mono text-sm tracking-tight">agent-platform</span>
            <span className="text-eyebrow ml-3 hidden sm:inline">Enterprise Orchestration Console</span>
          </div>
          <div className="flex items-center gap-3 text-xs text-zinc-400">
            <a
              className="hover:text-zinc-100 transition-colors duration-150"
              href="#architecture"
              data-testid="nav-architecture"
            >
              Architecture
            </a>
            <span className="text-zinc-700">/</span>
            <a
              className="hover:text-zinc-100 transition-colors duration-150"
              href={`${(process.env.REACT_APP_BACKEND_URL || "").replace(/\/$/, "")}/docs`}
              target="_blank"
              rel="noreferrer"
              data-testid="nav-api-docs"
            >
              API docs
            </a>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8">
        {/* Hero */}
        <section data-testid="hero-section" className="pt-6">
          <div className="text-eyebrow">Enterprise AI Agent Platform · v1.0</div>
          <h1 className="mt-3 text-4xl sm:text-5xl font-semibold tracking-tight text-zinc-50 max-w-4xl">
            AI proposes actions.{" "}
            <span className="text-zinc-500">Governance controls execution.</span>
          </h1>
          <p className="mt-4 max-w-3xl text-zinc-400 leading-relaxed">
            A grounded planner turns natural-language business requests into structured, executable
            workflows across Salesforce, SAP and Slack — retrieved from an enterprise capability
            knowledge base, paused for human approval on sensitive operations, and durably executed
            through LangGraph with a complete audit trail.
          </p>
          <div className="mt-5 flex flex-wrap gap-2 text-[11px] font-mono text-zinc-400">
            <Badge className="text-zinc-300 border-zinc-700 bg-zinc-800/60">FastAPI · Pydantic</Badge>
            <Badge className="text-zinc-300 border-zinc-700 bg-zinc-800/60">PostgreSQL · pgvector</Badge>
            <Badge className="text-zinc-300 border-zinc-700 bg-zinc-800/60">FastEmbed · bge-small</Badge>
            <Badge className="text-zinc-300 border-zinc-700 bg-zinc-800/60">LangGraph checkpoints</Badge>
            <Badge className="text-zinc-300 border-zinc-700 bg-zinc-800/60">GPT-5.4 planner</Badge>
          </div>
        </section>

        {/* Business request */}
        <Section eyebrow="1 · Input" title="Business request" testId="request-section">
          <label htmlFor="request-textarea" className="text-eyebrow">
            Natural-language enterprise request
          </label>
          <textarea
            id="request-textarea"
            data-testid="request-input"
            value={request}
            onChange={(e) => setRequest(e.target.value)}
            rows={3}
            className="mt-2 w-full rounded-md bg-zinc-950 border border-zinc-800 focus:border-zinc-500 focus:ring-0 focus:outline-none px-3 py-2 font-mono text-sm text-zinc-100 placeholder:text-zinc-600 transition-colors duration-150"
            placeholder="e.g. Create a new customer in Salesforce, verify in SAP, notify sales in Slack"
          />
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-zinc-500">
              <Kbd>POST /api/plans</Kbd> → grounded plan with retrieved sources
            </div>
            <button
              data-testid="generate-plan-btn"
              onClick={onGenerate}
              disabled={busy !== "idle" || !request.trim()}
              className="inline-flex items-center gap-2 rounded-md bg-zinc-50 text-zinc-950 hover:bg-zinc-200 disabled:opacity-40 disabled:cursor-not-allowed px-4 py-2 text-sm font-medium transition-colors duration-150"
            >
              {busy === "planning" ? <Loader2 className="h-4 w-4 animate-spin" /> : <GitBranch className="h-4 w-4" />}
              Generate Plan
            </button>
          </div>
        </Section>

        {/* Plan */}
        <AnimatePresence>
          {plan && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
              <Section
                eyebrow="2 · Grounded execution plan"
                title="Plan"
                testId="plan-section"
                right={
                  <div className="flex items-center gap-3">
                    <Badge className={STATE_COLOR[state ?? "PLANNED"]}>{state}</Badge>
                    <span className="font-mono text-[11px] text-zinc-500">
                      wf: {plan.workflow_id.slice(0, 8)}
                    </span>
                    {(!workflow || workflow.state === "PLANNED") && (
                      <button
                        data-testid="run-workflow-btn"
                        onClick={onStart}
                        disabled={busy !== "idle"}
                        className="inline-flex items-center gap-2 rounded-md bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 px-3 py-1.5 text-xs font-medium transition-colors duration-150"
                      >
                        {busy === "starting" ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Play className="h-3.5 w-3.5" />
                        )}
                        Run
                      </button>
                    )}
                  </div>
                }
              >
                <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
                  {/* Steps */}
                  <div className="lg:col-span-8 space-y-3" data-testid="plan-steps">
                    {displaySteps.map((s: any, i: number) => {
                      const status = s.status ?? "PENDING";
                      const done = status === "COMPLETED";
                      const failed = status === "FAILED";
                      return (
                        <div
                          key={s.step_number}
                          data-testid={`plan-step-${s.step_number}`}
                          className="rounded-md border border-zinc-800 bg-zinc-950/60 p-4"
                        >
                          <div className="flex items-start gap-4">
                            <div className="mt-0.5 font-mono text-xs text-zinc-500 w-6">{String(i + 1).padStart(2, "0")}</div>
                            <div className="flex-1 min-w-0">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-mono text-sm text-zinc-100">{s.tool_name}</span>
                                <Badge className={ACTION_COLOR[s.action_type as ActionType]}>{s.action_type}</Badge>
                                <Badge className="text-zinc-300 border-zinc-700 bg-zinc-800/60">{s.system}</Badge>
                                {s.requires_approval && (
                                  <Badge className="text-amber-300 border-amber-500/40 bg-amber-500/10">
                                    approval required
                                  </Badge>
                                )}
                                {done && (
                                  <Badge className="text-emerald-300 border-emerald-500/30 bg-emerald-500/10">
                                    ✓ completed
                                  </Badge>
                                )}
                                {failed && (
                                  <Badge className="text-red-300 border-red-500/30 bg-red-500/10">✗ failed</Badge>
                                )}
                              </div>
                              <div className="mt-1 text-xs text-zinc-500">
                                Evidence:{" "}
                                <span className="text-zinc-400">{s.source_title ?? "—"}</span>
                                {typeof s.similarity === "number" && (
                                  <span className="ml-2 font-mono text-zinc-500">
                                    sim={s.similarity.toFixed(3)}
                                  </span>
                                )}
                              </div>
                              <details className="mt-2 group">
                                <summary className="text-xs text-zinc-400 cursor-pointer hover:text-zinc-200">
                                  inputs & output
                                </summary>
                                <div className="mt-2 grid grid-cols-1 md:grid-cols-2 gap-2">
                                  <pre className="text-[11px] font-mono bg-zinc-950 border border-zinc-800 rounded-md p-3 overflow-x-auto text-zinc-300">
                                    {JSON.stringify(s.inputs, null, 2)}
                                  </pre>
                                  <pre className="text-[11px] font-mono bg-zinc-950 border border-zinc-800 rounded-md p-3 overflow-x-auto text-zinc-300">
                                    {JSON.stringify(s.output ?? { pending: true }, null, 2)}
                                  </pre>
                                </div>
                              </details>
                            </div>
                            {done && <CheckCircle2 className="h-4 w-4 text-emerald-400 mt-1" />}
                            {failed && <XCircle className="h-4 w-4 text-red-400 mt-1" />}
                            {!done && !failed && <Circle className="h-4 w-4 text-zinc-700 mt-1" />}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                  {/* Retrieved sources */}
                  <aside className="lg:col-span-4 space-y-3" data-testid="retrieved-sources">
                    <div className="text-eyebrow">Retrieved sources</div>
                    {plan.retrieved_sources.map((d) => (
                      <div key={d.id} className="rounded-md border border-zinc-800 bg-zinc-950/60 p-3">
                        <div className="flex items-center justify-between gap-2">
                          <div className="text-sm text-zinc-100">{d.title}</div>
                          {typeof d.similarity === "number" && (
                            <span className="font-mono text-[11px] text-zinc-500">{d.similarity.toFixed(3)}</span>
                          )}
                        </div>
                        <div className="mt-1 text-[11px] text-zinc-500 font-mono">{d.tool_name}</div>
                        <div className="mt-2 text-xs text-zinc-400 line-clamp-2">{d.content}</div>
                      </div>
                    ))}
                  </aside>
                </div>
              </Section>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Approval */}
        <AnimatePresence>
          {workflow?.state === "WAITING_FOR_APPROVAL" && nextApprovalIdx >= 0 && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
              <section
                data-testid="approval-panel"
                className="border border-amber-500/40 rounded-lg bg-amber-500/[0.03] p-5"
              >
                <div className="flex items-start gap-3">
                  <ShieldCheck className="h-5 w-5 text-amber-300 mt-1" />
                  <div className="flex-1">
                    <div className="text-eyebrow text-amber-300">Human approval required</div>
                    <div className="mt-1 text-lg text-zinc-50">
                      Governance is holding execution before a sensitive{" "}
                      <span className="font-mono text-amber-200">WRITE</span> operation.
                    </div>
                    <div className="mt-2 text-sm text-zinc-400">
                      Next step:{" "}
                      <span className="font-mono text-zinc-200">
                        {workflow.steps[nextApprovalIdx].tool_name}
                      </span>{" "}
                      on {workflow.steps[nextApprovalIdx].system}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      data-testid="reject-workflow-btn"
                      disabled={busy !== "idle"}
                      onClick={() => onDecide("reject")}
                      className="inline-flex items-center gap-2 rounded-md border border-red-500/40 bg-red-500/10 text-red-200 hover:bg-red-500/20 px-3 py-2 text-sm transition-colors duration-150 disabled:opacity-40"
                    >
                      <XCircle className="h-4 w-4" /> Reject
                    </button>
                    <button
                      data-testid="approve-workflow-btn"
                      disabled={busy !== "idle"}
                      onClick={() => onDecide("approve")}
                      className="inline-flex items-center gap-2 rounded-md bg-emerald-500 text-zinc-950 hover:bg-emerald-400 px-3 py-2 text-sm font-medium transition-colors duration-150 disabled:opacity-40"
                    >
                      {busy === "approving" ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
                      Approve & Resume
                    </button>
                  </div>
                </div>
              </section>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Timeline & Trace */}
        {workflow && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-7">
              <Section
                eyebrow="3 · Execution"
                title="Execution timeline"
                testId="execution-timeline"
                right={<Badge className={STATE_COLOR[workflow.state]}>{workflow.state}</Badge>}
              >
                <ol className="relative border-l border-zinc-800 ml-2 space-y-4" data-testid="timeline-list">
                  {workflow.steps.map((s) => {
                    const done = s.status === "COMPLETED";
                    const failed = s.status === "FAILED";
                    return (
                      <li key={s.step_number} className="ml-4">
                        <span
                          className={`absolute -left-1.5 flex h-3 w-3 items-center justify-center rounded-full border ${
                            done
                              ? "bg-emerald-400 border-emerald-300"
                              : failed
                                ? "bg-red-500 border-red-400"
                                : s.status === "PENDING"
                                  ? "bg-zinc-800 border-zinc-700"
                                  : "bg-blue-500 border-blue-400"
                          }`}
                        />
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-sm text-zinc-100">{s.tool_name}</span>
                          <Badge className={ACTION_COLOR[s.action_type]}>{s.action_type}</Badge>
                          <Badge className="text-zinc-300 border-zinc-700 bg-zinc-800/60">{s.system}</Badge>
                          <span className="text-xs text-zinc-500">
                            {s.status}
                            {s.duration_ms != null && <> · {s.duration_ms}ms</>}
                          </span>
                        </div>
                        {s.output && (
                          <pre className="mt-2 text-[11px] font-mono bg-zinc-950 border border-zinc-800 rounded-md p-3 overflow-x-auto text-zinc-300">
                            {JSON.stringify(s.output, null, 2)}
                          </pre>
                        )}
                      </li>
                    );
                  })}
                </ol>
                {workflow.validation_status && (
                  <div
                    data-testid="validation-status"
                    className={`mt-6 flex items-center gap-2 rounded-md border px-3 py-2 text-sm ${
                      workflow.validation_status === "PASSED"
                        ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
                        : "border-red-500/30 bg-red-500/10 text-red-200"
                    }`}
                  >
                    {workflow.validation_status === "PASSED" ? (
                      <CheckCircle2 className="h-4 w-4" />
                    ) : (
                      <XCircle className="h-4 w-4" />
                    )}
                    Validation: {workflow.validation_status}
                  </div>
                )}
              </Section>
            </div>
            <div className="lg:col-span-5">
              <Section eyebrow="4 · Observability" title="Agent trace" testId="agent-trace">
                <ol className="space-y-2" data-testid="trace-list">
                  {logs.map((l, i) => (
                    <li
                      key={i}
                      className="flex items-start gap-3 rounded-md border border-zinc-800 bg-zinc-950/60 p-2.5"
                    >
                      <Radio className="h-3.5 w-3.5 text-zinc-500 mt-0.5" />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs text-zinc-200">{l.event_type}</span>
                          {l.tool_name && <Badge className="text-zinc-300 border-zinc-700 bg-zinc-800/60">{l.tool_name}</Badge>}
                          {l.status && <span className="text-[11px] text-zinc-500">{l.status}</span>}
                        </div>
                        <div className="text-[11px] font-mono text-zinc-500">
                          {new Date(l.created_at).toLocaleTimeString()}
                        </div>
                      </div>
                    </li>
                  ))}
                  {logs.length === 0 && <li className="text-xs text-zinc-500">No trace events yet.</li>}
                </ol>
              </Section>
            </div>
          </div>
        )}

        {/* Architecture */}
        <section id="architecture" data-testid="architecture-section" className="pt-6">
          <div className="text-eyebrow">Architecture</div>
          <h2 className="mt-2 text-2xl font-medium tracking-tight">How it works</h2>
          <div className="mt-5 grid grid-cols-2 md:grid-cols-6 gap-3">
            {[
              { icon: FileText, label: "User Request" },
              { icon: Database, label: "Semantic Retrieval" },
              { icon: Cpu, label: "Grounded Planner" },
              { icon: GitBranch, label: "LangGraph" },
              { icon: ShieldCheck, label: "Human Approval" },
              { icon: Layers, label: "Tools · Validate · Audit" },
            ].map((n, i, arr) => (
              <div key={i} className="flex items-center gap-2">
                <div className="flex-1 rounded-md border border-zinc-800 bg-zinc-900/60 px-3 py-3">
                  <n.icon className="h-4 w-4 text-zinc-400" />
                  <div className="mt-2 text-xs text-zinc-200">{n.label}</div>
                </div>
                {i < arr.length - 1 && <ArrowRight className="h-3.5 w-3.5 text-zinc-600 shrink-0" />}
              </div>
            ))}
          </div>
          <p className="mt-4 max-w-3xl text-sm text-zinc-400 leading-relaxed">
            Requests are embedded with FastEmbed and searched over pgvector. The planner is grounded
            in the retrieved capability set — tools not in the enterprise registry are impossible to
            execute. LangGraph drives durable, checkpointed execution and pauses at every WRITE
            step; deterministic validation (not the LLM) certifies success.
          </p>
        </section>

        <footer className="pt-6 pb-10 text-xs text-zinc-500">
          <span className="font-mono">agent-platform</span> · Simulated Salesforce / SAP / Slack
          adapters. Replace registry entries with authenticated integrations in{" "}
          <span className="font-mono text-zinc-400">backend/tools.py</span>.
        </footer>
      </main>
    </div>
  );
}
