import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Button } from "./ui/button";
import { request, type Detail } from "@/lib/client";
import examples from "@/lib/scenarios.json";
import { Headphones, ShieldCheck, Users, LibraryBig } from "lucide-react";

export function Examples() {
  const [choice, set] = useState(-1);
  return (
    <section className="space-y-3">
      <p className="eyebrow">Acme use cases · Select to edit</p>
      <div className="grid gap-2 sm:grid-cols-3">
        {examples.map((e, i) => {
          const Icon = [Headphones, ShieldCheck, Users][i];
          return (
            <button
              type="button"
              key={i}
              onClick={() => set(i)}
              aria-pressed={choice === i}
              className="rounded-xl border border-slate-200 p-3 text-left text-sm font-semibold hover:bg-blue-50 aria-pressed:border-blue-600 aria-pressed:bg-blue-50"
            >
              <Icon className="mb-2 text-blue-600" />
              {e.title}
            </button>
          );
        })}
      </div>
      <button
        type="button"
        className="font-semibold text-blue-700"
        onClick={() => set(-1)}
      >
        + Custom use case
      </button>
      <div key={choice} className="grid gap-4">
        <label>
          Case title
          <input
            name="title"
            required
            minLength={3}
            maxLength={120}
            defaultValue={examples[choice]?.title}
          />
        </label>
        <label>
          Security scenario
          <textarea
            name="scenario"
            required
            minLength={20}
            maxLength={6000}
            rows={5}
            defaultValue={examples[choice]?.scenario}
          />
        </label>
      </div>
    </section>
  );
}

type Library = {
  controls: { id: string; text: string }[];
  documents: {
    name: string;
    domain: string;
    active: boolean;
    version: string;
  }[];
};
export function Knowledge({
  token,
  editor,
}: {
  token: string;
  editor: boolean;
}) {
  const q = useQuery({
    queryKey: ["knowledge"],
    queryFn: () => request<Library>(token, "knowledge"),
  });
  const upload = useMutation({
    mutationFn: async (data: FormData) => {
      const file = data.get("pdf") as File;
      if (file.size > 3000000) throw Error("Maximum PDF size is 3 MB");
      const content = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result).split(",")[1]);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      return request<{ chunks: number }>(token, "knowledge", {
        name: file.name,
        domain: data.get("domain"),
        content,
      });
    },
    onSuccess: () => q.refetch(),
  });
  return (
    <details className="panel">
      <summary className="line font-semibold">
        <LibraryBig size={19} />
        Acme policy library · 8 mandatory controls
      </summary>
      <div className="my-5 grid gap-3 md:grid-cols-2">
        {q.data?.controls.map((c) => (
          <p key={c.id}>
            <b className="text-blue-700">{c.id}</b> {c.text}
          </p>
        ))}
      </div>
      {editor && (
        <form
          className="grid gap-3 md:grid-cols-3"
          onSubmit={(e) => {
            e.preventDefault();
            upload.mutate(new FormData(e.currentTarget));
          }}
        >
          <input
            name="pdf"
            type="file"
            required
            accept=".pdf"
            aria-label="Policy PDF"
          />
          <select aria-label="Policy domain" name="domain">
            {[
              "governance",
              "identity",
              "data",
              "network",
              "monitoring",
              "resilience",
            ].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
          <Button disabled={upload.isPending}>
            {upload.isPending ? "Indexing…" : "Index policy PDF"}
          </Button>
          <p className="muted col-span-full">
            Up to 16 pages and 3 MB. Text goes to the embedding provider.
            Reusing the filename replaces its active version.
          </p>
        </form>
      )}
      <p role="status">
        {q.error?.message ||
          upload.error?.message ||
          (upload.data && upload.data.chunks + " chunks indexed")}
      </p>
      {q.data?.documents.map((d, i) => (
        <p key={i} className="mt-2 border-t border-slate-100 pt-2">
          {d.name} · {d.domain} · {d.active ? "Active" : "Archived"} ·{" "}
          {d.version.slice(0, 12)}
        </p>
      ))}
    </details>
  );
}

type Control = {
  control_id: string;
  status: string;
  requirement: string;
  justification: string;
  gap: string;
  score: number | null;
  likelihood: number;
  impact: number;
  severity: string;
  priority: number;
  remediation: string;
  question: string;
  risk_basis: string;
  citations: { quote: string; source_id: string }[];
};
export function Matrix({ item, token }: { item: Detail; token: string }) {
  const [cell, choose] = useState("");
  const [error, setError] = useState("");
  const report = item.report as Detail["report"] & {
    controls?: Control[];
    high_risk: boolean;
    assumptions: string[];
    recommendation: string;
  };
  const rows = report?.controls;
  if (!rows) return null;
  async function download(format: string) {
    try {
      const res = await fetch(
        "/api/assessments/" + item.id + (format === "pdf" ? "/pdf" : ""),
        { headers: { Authorization: "Bearer " + token } },
      );
      if (!res.ok) throw Error("Report unavailable");
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await res.blob());
      link.download = item.id + "." + format;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 2000);
    } catch {
      setError("Export failed");
    }
  }
  return (
    <section className="panel space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2>{report.recommendation}</h2>
        <div className="line">
          {["pdf", "json"].map((x) => (
            <Button variant="outline" key={x} onClick={() => download(x)}>
              {x.toUpperCase()}
            </Button>
          ))}
        </div>
      </div>
      {error && <p role="alert">{error}</p>}
      {report.high_risk && (
        <p className="warn">
          High risk · Two independent approvals required before deployment.
        </p>
      )}
      <p>Assumptions · {report.assumptions.join(" • ") || "None recorded"}</p>
      <div className="rounded-xl bg-slate-50 p-4">
        <h3>Risk matrix</h3>
        <p className="muted mb-3">
          Likelihood ↑ × Impact → · Select a count to filter
        </p>
        <div className="grid grid-cols-6 gap-1 text-center">
          {[5, 4, 3, 2, 1].map((l) => (
            <div className="contents" key={l}>
              <b className="self-center">{l}</b>
              {[1, 2, 3, 4, 5].map((i) => {
                const count = rows.filter(
                  (r) => r.likelihood === l && r.impact === i,
                ).length;
                const key = l + "-" + i,
                  s = l * i;
                return (
                  <button
                    key={i}
                    title={"Risk " + s}
                    aria-pressed={key === cell}
                    disabled={!count}
                    onClick={() => choose(key === cell ? "" : key)}
                    className={
                      "rounded py-2 font-bold aria-pressed:ring-2 ring-blue-600 " +
                      (s >= 20
                        ? "bg-rose-200"
                        : s >= 12
                          ? "bg-orange-200"
                          : s >= 5
                            ? "bg-amber-100"
                            : "bg-teal-100")
                    }
                  >
                    {count || "–"}
                  </button>
                );
              })}
            </div>
          ))}
          <span />
          {[1, 2, 3, 4, 5].map((i) => (
            <b key={i}>{i}</b>
          ))}
        </div>
      </div>
      <div className="flex justify-between">
        <h2>Control assessment</h2>
        <button className="text-blue-700" onClick={() => choose("")}>
          Show all eight
        </button>
      </div>
      {rows
        .filter((r) => !cell || cell === r.likelihood + "-" + r.impact)
        .map((r) => (
          <details
            key={r.control_id}
            className="border-t border-slate-200 pt-3"
          >
            <summary className="font-semibold">
              {r.control_id} · {r.status}{" "}
              {r.score && (
                <span className={"status " + r.severity}>
                  {r.score} {r.severity}
                </span>
              )}
              <p className="muted mt-1">{r.requirement}</p>
            </summary>
            <div className="my-3 grid gap-3">
              <p>{r.justification}</p>
              <p>
                {r.gap} {r.risk_basis}
              </p>
              {r.remediation && (
                <p>
                  <b>Priority {r.priority}</b> · {r.remediation}
                </p>
              )}
              {r.question && <p className="warn">{r.question}</p>}
              {r.citations.map((c, i) => (
                <a
                  key={i}
                  className="text-blue-700 hover:underline"
                  href={"#source-" + c.source_id}
                >
                  {c.source_id} · “{c.quote}”
                </a>
              ))}
            </div>
          </details>
        ))}
    </section>
  );
}
