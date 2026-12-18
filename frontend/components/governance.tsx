import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { type Detail, type User, request, label } from "@/lib/client";
import { Button } from "@/components/ui/button";
import { Activity, ArrowRight, GitCompare, Workflow } from "lucide-react";

type Ref = {
  quote: string;
  version: string;
  start: number;
  end: number;
  source_id: string;
};
type Report = {
  configuration?: {
    policy: { version: string };
    model: string;
    prompt: string;
    embedding: string;
  };
  recommendation: string;
  flow?: Record<string, Ref[]>;
  controls: {
    control_id: string;
    status: string;
    citations: Ref[];
    risk_basis: string;
    score: number | null;
    question: string;
  }[];
};
type Versioned = Detail & {
  questions: Record<string, string>;
  revision: number;
  integrity: string;
  parent_id?: string;
  comparison: {
    id: string;
    before: string;
    after: string;
    previous: number | null;
    current: number | null;
    change: string;
  }[];
  snapshots?: {
    actor: string;
    stage: string;
    at: string;
    reason: string;
    report: Report;
  }[];
  report?: Report;
};
const statuses = [
  "Satisfied",
  "Partially Satisfied",
  "Not Satisfied",
  "Insufficient Evidence",
  "Not Applicable",
];
const decisions = [
  "Approve",
  "Approve with Conditions",
  "Additional Review Required",
  "Reject",
];
export function Governance({
  data,
  user,
  token,
  open,
}: {
  data: Detail;
  user: User;
  token: string;
  open: (key: string) => void;
}) {
  const item = data as Versioned;
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const client = useQueryClient();
  const report =
    item.report ??
    item.snapshots?.find((s) => s.stage === "awaiting_clarification")?.report;
  const version = report?.configuration;
  const analyst = user.role === "analyst";
  async function submit(e: FormEvent<HTMLFormElement>, action: string) {
    e.preventDefault();
    const form = e.currentTarget;
    const values = Object.fromEntries(new FormData(form)) as Record<
      string,
      string
    >;
    const payload =
      action === "answers"
        ? { answers: values }
        : action === "reassess"
          ? {
              title: item.title,
              scenario: values.scenario,
              ...(values.evidence
                ? { evidence: values.evidence, evidence_name: "updated.txt" }
                : {}),
            }
          : {
              revision: item.revision,
              ...Object.fromEntries(
                Object.entries(values).filter(([, v]) => v),
              ),
            };
    setPending(true);
    setError("");
    try {
      const result = await request<{ id: string }>(
        token,
        "assessments/" + item.id + "/" + action,
        payload,
      );
      form.reset();
      await client.invalidateQueries({ queryKey: ["case", item.id] });
      await client.invalidateQueries({ queryKey: ["cases"] });
      if (action === "reassess") open(result.id);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }
  return (
    <>
      {item.integrity === "invalid" && (
        <p role="alert" className="warn">
          Audit verification failed. Do not rely on this assessment.
        </p>
      )}
      {error && (
        <p role="alert" className="warn">
          {error}
        </p>
      )}
      {item.state === "awaiting_clarification" && (
        <section className="panel space-y-4">
          <h2>Clarification requested</h2>
          {analyst && item.author === user.actor ? (
            <form className="space-y-4" onSubmit={(e) => submit(e, "answers")}>
              <p className="muted">
                Answer from verified records. Enter “Unknown” where no evidence
                is available. Omit personal information.
              </p>
              {Object.entries(item.questions).map(([id, q]) => (
                <label key={id}>
                  {id} · {q}
                  <textarea
                    name={id}
                    rows={2}
                    required
                    minLength={2}
                    maxLength={800}
                  />
                </label>
              ))}
              <Button disabled={pending}>
                Resume assessment <ArrowRight />
              </Button>
            </form>
          ) : (
            <p>Waiting for the submitting analyst.</p>
          )}
        </section>
      )}
      {item.parent_id && (
        <section className="panel space-y-3">
          <h2 className="line">
            <GitCompare />
            Reassessment
          </h2>
          <button
            className="text-blue-700"
            onClick={() => open(item.parent_id!)}
          >
            Open previous assessment
          </button>
          <p className="muted">
            Scores are likelihood × impact. A dash indicates an unscored
            control.
          </p>
          {item.comparison.map((r) => (
            <div
              key={r.id}
              className="grid gap-2 border-t border-slate-100 pt-3 sm:grid-cols-[62px_1fr_70px_85px]"
            >
              <b>{r.id}</b>
              <span>
                {r.before} → {r.after}
              </span>
              <span>
                {r.previous ?? "–"} → {r.current ?? "–"}
              </span>
              <b
                className={
                  r.change === "resolved"
                    ? "text-teal-700"
                    : r.change === "new risk"
                      ? "text-rose-700"
                      : "text-slate-500"
                }
              >
                {r.change}
              </b>
            </div>
          ))}
        </section>
      )}
      {item.report?.controls && analyst && (
        <details className="panel">
          <summary className="font-semibold text-blue-700">
            Reassess after remediation
          </summary>
          <form
            onSubmit={(e) => submit(e, "reassess")}
            className="mt-4 space-y-3"
          >
            <label>
              Updated scenario
              <textarea
                name="scenario"
                defaultValue={item.payload.scenario}
                minLength={20}
                maxLength={6000}
                required
                rows={5}
              />
            </label>
            <label>
              Current evidence
              <textarea
                name="evidence"
                defaultValue={item.payload.evidence}
                minLength={10}
                maxLength={16000}
              />
            </label>
            <p className="muted">
              Include any prior clarifications that still apply. This creates a
              linked case.
            </p>
            <Button disabled={pending}>Start reassessment</Button>
          </form>
        </details>
      )}
      {version && report?.flow && (
        <section className="panel space-y-4">
          <h2 className="line">
            <Workflow />
            Data flow
          </h2>
          <p className="muted">
            Quoted statements are unverified until reviewed. Arrows show
            processing stages.
          </p>
          <div className="grid gap-2 md:grid-cols-[1fr_auto_1fr_auto_1fr]">
            {[
              ["categories", "sensitivity"],
              ["provider", "location", "storage", "retention"],
              ["human_decision"],
            ].map((group, i) => (
              <div key={i} className="contents">
                {i > 0 && (
                  <ArrowRight className="self-center text-slate-400 max-md:rotate-90" />
                )}
                <div className="min-w-0 space-y-3 rounded-xl bg-slate-50 p-3">
                  <h3>{["Inputs", "Processing", "Decision"][i]}</h3>
                  {group.map((name) => (
                    <div key={name}>
                      <p className="eyebrow">{label(name)}</p>
                      {report.flow?.[name]?.length ? (
                        report.flow[name].map((r, j) => (
                          <a
                            key={j}
                            className="block break-words text-blue-700"
                            href={"#source-" + r.source_id}
                          >
                            {r.quote}
                          </a>
                        ))
                      ) : (
                        <span className="text-amber-800">Unknown</span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <p className="muted">
            Unverified controls ·{" "}
            {report.controls
              .filter((r) => r.status === "Insufficient Evidence")
              .map((r) => r.control_id)
              .join(", ") || "None marked insufficient"}
          </p>
          <details>
            <summary>Evidence trace and versions</summary>
            <p className="my-3">
              {version.policy.version} · {version.model} · {version.prompt} ·{" "}
              {version.embedding}
            </p>
            {report.controls.map((row) => (
              <div key={row.control_id} className="mb-3">
                <b>{row.control_id}</b>
                {row.citations.map((c, j) => (
                  <a
                    key={j}
                    className="block break-all text-blue-700"
                    href={"#source-" + c.source_id}
                  >
                    {c.source_id} · {c.version} [{c.start}, {c.end}) · “
                    {c.quote}”
                  </a>
                ))}
                {row.risk_basis && <p>Inferred risk · {row.risk_basis}</p>}
                {row.question && <p>Missing evidence · {row.question}</p>}
              </div>
            ))}
          </details>
        </section>
      )}
      {version &&
        !analyst &&
        item.state === "awaiting_review" &&
        !item.review &&
        item.author !== user.actor && (
          <details className="panel">
            <summary className="font-semibold">
              Override a finding or recommendation
            </summary>
            <form
              className="mt-4 space-y-3"
              onSubmit={(e) => submit(e, "override")}
            >
              <p className="muted">
                Amended findings lose their automated score. Policy thresholds
                still apply.
              </p>
              <label>
                Control
                <select name="control_id">
                  <option value="">Recommendation only</option>
                  {report?.controls.map((r) => (
                    <option key={r.control_id}>{r.control_id}</option>
                  ))}
                </select>
              </label>
              <label>
                Amended status
                <select name="status">
                  <option value="">No status change</option>
                  {statuses.map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
              <label>
                Evidence source
                <select name="source_id">
                  {item.sources
                    ?.filter((s) => ["scenario", "evidence"].includes(s.kind))
                    .map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                </select>
              </label>
              <label>
                Exact excerpt for a supported finding
                <textarea name="quote" maxLength={400} />
              </label>
              <label>
                Remediation for unmet requirements
                <input name="remediation" maxLength={600} />
              </label>
              <label>
                Recommendation
                <select name="recommendation">
                  <option value="">Apply policy</option>
                  {decisions.map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
              <label>
                Justification
                <textarea
                  name="reason"
                  required
                  minLength={12}
                  maxLength={900}
                />
              </label>
              <Button disabled={pending}>Save amendment</Button>
            </form>
          </details>
        )}
      <section className="panel">
        <h2 className="line mb-4">
          <Activity />
          Execution timeline
        </h2>
        <ol
          aria-live="polite"
          className="space-y-2 border-l border-blue-200 pl-4"
        >
          {item.events.map((e) => {
            const d = e.details;
            return (
              <li key={e.seq} className="break-words">
                <span className="mr-3 text-xs text-slate-500">
                  {new Date(e.at).toLocaleTimeString()}
                </span>
                <b className="capitalize">{label(e.stage)}</b>
                <p className="muted">
                  {[
                    d.tool,
                    d.justification,
                    d.operation,
                    d.model_version,
                    d.semantic,
                    d.code,
                    d.attempt ? "Attempt " + d.attempt : "",
                    d.latency_ms != null ? d.latency_ms + " ms" : "",
                    d.duration_ms != null ? d.duration_ms + " ms active" : "",
                    d.tokens != null ? d.tokens + " tokens" : "",
                    Array.isArray(d.controls) ? d.controls.join(", ") : "",
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
                {Array.isArray(d.evidence) &&
                  d.evidence.map((id: string) => (
                    <a
                      className="mr-2 text-blue-700"
                      key={id}
                      href={"#source-" + id}
                    >
                      {item.sources?.find((s) => s.id === id)?.name ?? id}
                    </a>
                  ))}
              </li>
            );
          })}
        </ol>
        {item.snapshots?.map((s, i) => (
          <details className="mt-3 border-t pt-2" key={i}>
            <summary>
              {label(s.stage)} · {s.actor} · {new Date(s.at).toLocaleString()}
            </summary>
            <p>{s.reason}</p>
            <pre>{JSON.stringify(s, null, 2)}</pre>
          </details>
        ))}
      </section>
    </>
  );
}
