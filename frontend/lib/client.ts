export type User = {
  org: string;
  actor: string;
  role: "reviewer" | "analyst";
  configured: boolean;
};
export type Row = {
  id: string;
  state: string;
  created: string;
  title: string;
  author: string;
};
export type Audit = {
  seq: number;
  actor: string;
  stage: string;
  at: string;
  details: Record<string, unknown>;
};
export type Source = {
  name: string;
  id: string;
  text: string;
  kind: string;
  uri?: string;
  version: string;
};
export type Finding = {
  severity: string;
  risk: string;
  gap: string;
  rationale: string;
  remediation: string;
  citations: { source_id: string; quote: string }[];
};
export type Detail = Row & {
  payload: { scenario: string; evidence_name?: string; evidence?: string };
  plan?: { domains: string[]; query: string; rationale: string };
  sources?: Source[];
  report?: {
    summary: string;
    findings: Finding[];
    uncertainty: string;
    missing_information: string[];
  };
  review?: { actor: string; reason: string; at: string };
  failure?: string;
  events: Audit[];
};
export const label = (value: string) => value.replaceAll("_", " ");
export const active = (state: string) =>
  state === "running" || state === "queued";
export async function request<T>(
  token: string,
  path: string,
  data?: unknown,
): Promise<T> {
  const res = await fetch("/api/" + path, {
    method: data ? "POST" : "GET",
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: data ? JSON.stringify(data) : undefined,
    cache: "no-store",
  });
  if (!res.ok)
    throw new Error(
      label(
        (await res.json().catch(() => null))?.detail ?? "service_unavailable",
      ),
    );
  return res.json();
}
export function parseEvents(buffer: string) {
  const frames = buffer.split("\n\n");
  const rest = frames.pop() ?? "";
  const events = frames.flatMap((frame) =>
    frame
      .split("\n")
      .filter((line) => line.startsWith("data: "))
      .map((line) => JSON.parse(line.slice(6)) as Audit),
  );
  return { rest, events };
}
export async function listen(
  token: string,
  id: string,
  cursor: number,
  onEvent: (e: Audit) => void,
  signal: AbortSignal,
) {
  const res = await fetch(
    "/api/assessments/" + id + "/events?after=" + cursor,
    { signal, headers: { Authorization: "Bearer " + token } },
  );
  if (!res.ok || !res.body) throw new Error("Progress disconnected");
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  while (!signal.aborted) {
    const { done, value } = await reader.read();
    if (done) return;
    const { rest, events } = parseEvents(pending + value);
    pending = rest;
    for (const e of events) onEvent(e);
  }
}
export async function readEvidence(file: File, token?: string) {
  if (token && /\.pdf$/i.test(file.name)) {
    if (file.size > 3000000) throw Error("Maximum PDF size is 3 MB");
    const content = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1]);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
    return request<{ evidence: string; evidence_name: string }>(
      token,
      "extract",
      { content, name: file.name, domain: "governance" },
    );
  }
  if (!/\.(txt|md)$/i.test(file.name) || file.size > 64000)
    throw new Error("Select a UTF-8 .txt or .md file under 64 KB.");
  const text = new TextDecoder("utf-8", { fatal: true }).decode(
    await file.arrayBuffer(),
  );
  if (text.trim().length < 10 || text.length > 16000)
    throw new Error("Evidence must contain 10 to 16,000 characters.");
  return { evidence_name: file.name, evidence: text };
}
