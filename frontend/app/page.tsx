"use client";
import { Governance } from "@/components/governance";
import { Examples, Knowledge, Matrix } from "@/components/acme";
import { useState, useEffect, useRef, type FormEvent } from "react";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { PieChart, Pie, Cell } from "recharts";
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  BookOpenCheck,
  CheckCircle2,
  ChevronRight,
  CircleDashed,
  ClipboardList,
  ExternalLink,
  FileText,
  History,
  KeyRound,
  LockKeyhole,
  LogOut,
  Plus,
  Search,
  ShieldCheck,
  Upload,
  UserRound,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  active,
  label,
  listen,
  request,
  readEvidence,
  type User,
  type Row,
  type Detail,
  type Source,
} from "@/lib/client";

const date = (v: string) =>
  new Date(v).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const mark = (
  <span className="line text-xl font-semibold tracking-tight text-white">
    <ShieldCheck className="size-8 text-sky-300" />
    SentinelAI
  </span>
);
function Status({ value }: { value: string }) {
  return (
    <span className={"status " + value}>
      <span className="size-1.5 rounded-full bg-current" />
      {label(value)}
    </span>
  );
}
function ErrorBox({ error }: { error: Error | null }) {
  return error ? (
    <p role="alert" className="warn first-letter:uppercase">
      {error.message}
    </p>
  ) : null;
}

export default function Page() {
  const [session, setSession] = useState<{ token: string; user: User }>();
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: true } },
      }),
  );
  if (!session)
    return <SignIn enter={(token, user) => setSession({ token, user })} />;
  return (
    <QueryClientProvider client={client}>
      <Workspace
        {...session}
        exit={() => {
          client.clear();
          setSession(undefined);
        }}
      />
    </QueryClientProvider>
  );
}

function SignIn({ enter }: { enter: (token: string, user: User) => void }) {
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const token = String(new FormData(e.currentTarget).get("token")).trim();
    setBusy(true);
    setError(null);
    try {
      enter(token, await request<User>(token, "me"));
    } catch (err) {
      setError(
        new Error(
          err instanceof Error && err.message === "unauthorized"
            ? "That access token was not recognized."
            : "Workspace unavailable. Check the API connection.",
        ),
      );
      setBusy(false);
    }
  }
  return (
    <main className="gridfield flex min-h-screen flex-col text-white">
      <header className="mx-auto w-full max-w-6xl px-6 py-9">{mark}</header>
      <div className="mx-auto grid w-full max-w-6xl flex-1 items-center gap-10 px-6 py-12 md:grid-cols-[1.3fr_1fr] md:gap-20">
        <section>
          <div className="mb-8 flex size-24 items-center justify-center rounded-full border border-sky-300/20 bg-sky-300/5 ring-12 ring-sky-300/5">
            <ShieldCheck className="size-12 text-sky-300" strokeWidth={1.3} />
          </div>
          <p className="eyebrow mb-3 text-sky-300">
            Security &amp; compliance intelligence
          </p>
          <h1 className="max-w-lg text-4xl leading-tight tracking-tight sm:text-5xl">
            Trace every finding <br />
            to its evidence.
          </h1>
          <p className="mt-5 max-w-md text-base leading-relaxed text-slate-300">
            Assess security scenarios, inspect the controls behind each
            recommendation and record an independent review.
          </p>
        </section>
        <form
          className="panel grid gap-6 text-slate-900 sm:p-9"
          onSubmit={login}
        >
          <KeyRound className="size-10 rounded-xl bg-blue-50 p-2 text-blue-600" />
          <div>
            <h2 className="text-2xl">Access your workspace</h2>
            <p className="muted mt-2">
              Use the token issued by your administrator.
            </p>
          </div>
          <label>
            Access token
            <input
              type="password"
              name="token"
              placeholder="Enter your access token"
              autoComplete="off"
              required
            />
          </label>
          <ErrorBox error={error} />
          <Button disabled={busy}>
            {busy ? "Connecting…" : "Continue"}
            <ArrowRight />
          </Button>
          <p className="line muted text-xs">
            <LockKeyhole size={14} />
            Your token stays in memory until sign-out or reload.
          </p>
        </form>
      </div>
    </main>
  );
}

type Session = { token: string; user: User };
function Workspace({ user, token, exit }: Session & { exit: () => void }) {
  const [id, select] = useState("");
  const [term, filter] = useState("");
  const [state, setState] = useState("");
  const modal = useRef<HTMLDialogElement>(null);
  const rows = useQuery({
    queryKey: ["cases"],
    queryFn: () => request<Row[]>(token, "assessments"),
    refetchInterval: 15000,
  });
  const me = useQuery({
    queryKey: ["me"],
    queryFn: () => request<User>(token, "me"),
    refetchInterval: 20000,
    initialData: user,
  });
  const list = rows.data ?? [];
  const pending = list.filter((x) => x.state === "awaiting_review").length;
  const running = list.filter((x) => active(x.state)).length;
  const approved = list.filter((x) => x.state === "approved").length;
  const series = [
    { value: pending, color: "#eba51a" },
    { value: running, color: "#2563eb" },
    { value: approved, color: "#059669" },
    { value: list.length - running - pending - approved, color: "#e05464" },
  ];
  const visible = list.filter(
    (x) =>
      (!state || state === x.state) &&
      x.title.toLowerCase().includes(term.toLowerCase()),
  );
  return (
    <>
      <header className="bg-[#0a1b36] text-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-4 sm:px-8">
          {mark}
          <div className="line">
            <span className="hidden text-slate-300 sm:block">{user.org} /</span>
            <UserRound size={16} />
            <span className="max-w-32 truncate">{user.actor}</span>
            <span className="hidden rounded bg-white/10 px-2 py-1 text-xs capitalize sm:block">
              {user.role}
            </span>
            <Button variant="ghost" aria-label="Sign out" onClick={exit}>
              <LogOut />
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl space-y-6 px-5 py-9 sm:px-8">
        {!me.data.configured && (
          <p className="warn">
            New assessments are unavailable. Configure the AI provider and index
            the knowledge base.
          </p>
        )}
        <ErrorBox error={rows.error || me.error} />
        {id ? (
          <CaseView
            key={id}
            open={select}
            id={id}
            token={token}
            user={user}
            back={() => {
              select("");
              void rows.refetch();
            }}
          />
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="eyebrow mb-2">Acme Financial Services</p>
                <h1>AI governance assessments</h1>
                <p className="muted mt-1">
                  Security and compliance activity across your organization
                </p>
              </div>
              {user.role === "analyst" && (
                <Button
                  disabled={!me.data.configured}
                  onClick={() => modal.current?.showModal()}
                >
                  <Plus />
                  New assessment
                </Button>
              )}
            </div>
            <Knowledge token={token} editor={user.role === "reviewer"} />
            <button
              className="text-blue-700 font-semibold"
              onClick={() =>
                setState(state === "awaiting_review" ? "" : "awaiting_review")
              }
            >
              {state === "awaiting_review"
                ? "All assessments"
                : "Review queue / " + pending}
            </button>
            <section className="panel grid grid-cols-2 items-center gap-6 sm:grid-cols-4">
              <div className="line">
                <div className="relative">
                  <PieChart width={64} height={64}>
                    <Pie
                      data={
                        list.length ? series : [{ value: 1, color: "#e2e8f0" }]
                      }
                      innerRadius={23}
                      outerRadius={31}
                      dataKey="value"
                      stroke="none"
                      isAnimationActive={false}
                    >
                      {(list.length ? series : [{ color: "#e2e8f0" }]).map(
                        (d) => (
                          <Cell key={d.color} fill={d.color} />
                        ),
                      )}
                    </Pie>
                  </PieChart>
                </div>
                <div>
                  <p className="muted">Recent</p>
                  <b className="text-2xl">{list.length}</b>
                </div>
              </div>
              {[
                {
                  name: "In progress",
                  value: running,
                  icon: <Activity className="text-blue-600" />,
                },
                {
                  name: "Awaiting review",
                  value: pending,
                  icon: <ClipboardList className="text-amber-600" />,
                },
                {
                  name: "Approved",
                  value: approved,
                  icon: <CheckCircle2 className="text-emerald-600" />,
                },
              ].map((x) => (
                <div
                  key={x.name}
                  className="line gap-3 border-slate-200 sm:border-l sm:pl-6"
                >
                  {x.icon}
                  <div>
                    <p className="muted">{x.name}</p>
                    <b className="text-2xl">{x.value}</b>
                  </div>
                </div>
              ))}
            </section>
            <section className="panel overflow-hidden p-0 sm:p-0">
              <div className="flex flex-wrap items-center justify-between gap-3 p-5">
                <h2>Latest 100 cases</h2>
                <div className="line flex-wrap">
                  <label className="relative">
                    <Search
                      className="absolute top-3 left-3 text-slate-400"
                      size={17}
                    />
                    <input
                      aria-label="Search cases"
                      value={term}
                      onChange={(e) => filter(e.target.value)}
                      placeholder="Search cases"
                      className="pl-10"
                    />
                  </label>
                  <select
                    className="w-auto"
                    aria-label="Filter status"
                    value={state}
                    onChange={(e) => setState(e.target.value)}
                  >
                    <option value="">All statuses</option>
                    {[
                      "queued",
                      "running",
                      "awaiting_clarification",
                      "awaiting_review",
                      "approved",
                      "rejected",
                      "failed",
                    ].map((s) => (
                      <option key={s} value={s}>
                        {label(s)}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              {visible.map((x) => (
                <button
                  key={x.id}
                  className="grid w-full grid-cols-[1fr_auto_auto] items-center gap-4 border-t border-slate-100 px-5 py-4 text-left hover:bg-blue-50/50 md:grid-cols-[1fr_170px_160px_auto]"
                  onClick={() => select(x.id)}
                >
                  <div className="min-w-0">
                    <h3>{x.title}</h3>
                    <span className="muted">By {x.author}</span>
                  </div>
                  <div>
                    <Status value={x.state} />
                  </div>
                  <span className="muted hidden md:block">
                    {date(x.created)}
                  </span>
                  <ChevronRight size={17} />
                </button>
              ))}
              {!visible.length && !rows.error && (
                <div className="grid justify-items-center gap-3 border-t border-slate-100 px-6 py-20 text-center">
                  <FileText className="size-12 rounded-xl bg-blue-50 p-3 text-blue-600" />
                  <h2>
                    {rows.isPending
                      ? "Loading cases…"
                      : list.length
                        ? "No matching cases"
                        : "No assessments yet"}
                  </h2>
                  <p className="muted">
                    {list.length
                      ? "Adjust your search or filter."
                      : "Submitted scenarios and review decisions will appear here."}
                  </p>
                </div>
              )}
            </section>
          </>
        )}
        <dialog
          ref={modal}
          className="m-auto w-[min(94vw,600px)] rounded-2xl backdrop:bg-slate-950/50"
        >
          <NewCase
            token={token}
            close={(key) => {
              modal.current?.close();
              if (key) {
                select(key);
                void rows.refetch();
              }
            }}
          />
        </dialog>
      </main>
    </>
  );
}

function NewCase({
  token,
  close,
}: {
  token: string;
  close: (key?: string) => void;
}) {
  const mutation = useMutation({
    mutationFn: async (form: FormData) => {
      const file = form.get("file") as File;
      return request<{ id: string }>(token, "assessments", {
        title: form.get("title"),
        scenario: form.get("scenario"),
        ...(file.name ? await readEvidence(file, token) : {}),
      });
    },
  });
  return (
    <form
      className="grid gap-5 p-6 sm:p-8"
      onSubmit={(e) => {
        e.preventDefault();
        const form = e.currentTarget;
        mutation.mutate(new FormData(form), {
          onSuccess: (r) => {
            form.reset();
            close(r.id);
          },
        });
      }}
    >
      <div className="flex items-center justify-between">
        <h2 className="text-xl">New assessment</h2>
        <Button
          type="button"
          variant="ghost"
          aria-label="Close"
          onClick={() => close()}
        >
          <X />
        </Button>
      </div>
      <Examples />
      <label>
        <span className="line">
          <Upload size={16} />
          Supporting evidence (optional)
        </span>
        <input
          type="file"
          name="file"
          accept=".txt,.md,.pdf"
          className="file:mr-3 file:font-medium file:text-blue-600"
        />
        <span className="muted">
          Text, Markdown or PDF (3 MB max). Up to 16,000 extracted characters.
        </span>
      </label>
      <p className="warn">
        Remove secrets and personal information. Submitted text is stored and
        sent to the configured AI provider.
      </p>
      <ErrorBox error={mutation.error} />
      <Button disabled={mutation.isPending}>
        {mutation.isPending ? "Submitting…" : "Start assessment"}
        <ArrowRight />
      </Button>
    </form>
  );
}

function CaseView({
  open,
  user,
  token,
  id,
  back,
}: Session & { open: (id: string) => void; id: string; back: () => void }) {
  const client = useQueryClient();
  const path = "assessments/" + id;
  const query = useQuery({
    queryKey: ["case", id],
    queryFn: () => request<Detail>(token, path),
    refetchInterval: (q) => (active(q.state.data?.state ?? "") ? 5000 : 15000),
  });
  const item = query.data;
  const review = useMutation({
    mutationFn: (body: { decision: string; reason: string }) =>
      request(token, path + "/review", body),
    onSuccess: () => {
      void query.refetch();
      void client.invalidateQueries({ queryKey: ["cases"] });
    },
  });
  const running = active(item?.state ?? "");
  const cursor = item?.events.at(-1)?.seq ?? 0;
  useEffect(() => {
    if (!running) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    function connect() {
      void listen(
        token,
        id,
        cursor,
        () => {
          void client.invalidateQueries({ queryKey: ["case", id] });
        },
        controller.signal,
      )
        .catch(() => undefined)
        .finally(() => {
          if (!controller.signal.aborted) timer = setTimeout(connect, 3000);
        });
    }
    connect();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [running, token, id, cursor, client]);
  const report = item?.report;
  return (
    <>
      <Button variant="ghost" className="px-0 text-blue-700" onClick={back}>
        <ArrowLeft />
        All assessments
      </Button>
      <ErrorBox error={query.error} />
      {query.isPending && <p>Loading assessment…</p>}
      {item && (
        <>
          <div className="flex flex-wrap items-center gap-4">
            <h1 className="break-all">{item.title}</h1>
            <Status value={item.state} />
          </div>
          <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
            <div className="min-w-0 space-y-5">
              {running && (
                <p className="line panel">
                  <CircleDashed className="animate-spin text-blue-600" />
                  Processing · {label(item.events.at(-1)?.stage ?? item.state)}
                </p>
              )}
              {item.failure && (
                <p role="alert" className="warn">
                  Assessment failed · {label(item.failure)}. Check the audit
                  trail before resubmitting.
                </p>
              )}
              <Governance data={item} user={user} token={token} open={open} />
              <Matrix item={item} token={token} />
              {report && (
                <>
                  <section className="panel space-y-4">
                    <h2 className="line">
                      <BookOpenCheck size={20} />
                      Assessment summary
                    </h2>
                    <p>{report.summary}</p>
                    <div className="line flex-wrap">
                      {item.plan?.domains.map((d) => (
                        <span className="status" key={d}>
                          {d}
                        </span>
                      ))}
                    </div>
                    <p className="muted">
                      AI-generated assessment · {report.findings.length}{" "}
                      findings · Verify source applicability before relying on
                      these conclusions.
                    </p>
                  </section>
                  {report.findings.map((f, i) => (
                    <article className="panel space-y-4" key={i}>
                      <div className="line">
                        <span className="eyebrow">Priority {i + 1}</span>
                        <Status value={f.severity} />
                      </div>
                      <h2>{f.risk}</h2>
                      <p>
                        <b>Gap</b> · {f.gap}
                      </p>
                      <p>{f.rationale}</p>
                      <div className="rounded-lg bg-blue-50 p-4 text-blue-950">
                        <h3 className="mb-1">Recommended action</h3>
                        <p>{f.remediation}</p>
                      </div>
                      {f.citations.map((c, j) => (
                        <a
                          key={j}
                          href={"#source-" + c.source_id}
                          className="block border-l-2 border-blue-300 pl-3 hover:bg-slate-50"
                        >
                          <blockquote>“{c.quote}”</blockquote>
                          <span className="text-xs font-semibold text-blue-700">
                            {
                              item.sources?.find((s) => s.id === c.source_id)
                                ?.name
                            }{" "}
                            ↗
                          </span>
                        </a>
                      ))}
                    </article>
                  ))}
                  <section className="panel space-y-3">
                    <h2>Uncertainty and missing information</h2>
                    <p>{report.uncertainty}</p>
                    <ul className="list-disc pl-5">
                      {report.missing_information.map((x, i) => (
                        <li key={i}>{x}</li>
                      ))}
                    </ul>
                  </section>
                </>
              )}
              <section className="panel space-y-4">
                <h2>Evidence and sources</h2>
                {item.plan && <p className="muted">{item.plan.rationale}</p>}
                {item.sources?.map((s) => (
                  <SourceCard key={s.id} source={s} />
                )) ?? (
                  <>
                    <p className="whitespace-pre-wrap">
                      {item.payload.scenario}
                    </p>
                    <pre>{item.payload.evidence}</pre>
                  </>
                )}
              </section>
            </div>
            <aside className="min-w-0 space-y-5">
              {item.review && (
                <section className="panel space-y-3">
                  <h2>Review decision</h2>
                  <Status value={item.state} />
                  <p>{item.review.reason}</p>
                  <p className="muted">
                    {item.review.actor} · {date(item.review.at)}
                  </p>
                </section>
              )}
              {item.state === "awaiting_review" &&
                (user.role === "reviewer" &&
                item.author !== user.actor &&
                item.review?.actor !== user.actor ? (
                  <form
                    className="panel grid gap-4"
                    onSubmit={(e) => {
                      e.preventDefault();
                      const data = new FormData(e.currentTarget);
                      review.mutate({
                        reason: String(data.get("reason")),
                        decision: String(data.get("decision")),
                      });
                    }}
                  >
                    <h2>Independent review</h2>
                    <label>
                      Decision
                      <select name="decision" required defaultValue="">
                        <option disabled value="">
                          Choose decision
                        </option>
                        <option value="approved">Approve</option>
                        <option value="rejected">Reject</option>
                      </select>
                    </label>
                    <label>
                      Reason
                      <textarea
                        name="reason"
                        rows={4}
                        required
                        minLength={10}
                        maxLength={1000}
                      />
                    </label>
                    <p className="muted">The decision is final.</p>
                    <ErrorBox error={review.error} />
                    <Button disabled={review.isPending}>Record decision</Button>
                  </form>
                ) : (
                  <p className="warn">
                    An independent reviewer must approve or reject this draft.
                  </p>
                ))}
              <section className="panel space-y-5">
                <h2 className="line">
                  <History size={18} />
                  Audit trail /{" "}
                  {(item as Detail & { integrity: string }).integrity}
                </h2>
                {item.events.map((e) => (
                  <details key={e.seq}>
                    <summary className="font-semibold capitalize">
                      {label(e.stage)}
                    </summary>
                    <p className="muted">
                      {e.actor} · {date(e.at)}
                    </p>
                    <pre className="mt-2">
                      {JSON.stringify(e.details, null, 2)}
                    </pre>
                  </details>
                ))}
                <p className="muted text-xs break-all">Case ID · {id}</p>
              </section>
            </aside>
          </div>
        </>
      )}
    </>
  );
}
function SourceCard({ source: s }: { source: Source }) {
  return (
    <article
      className="scroll-m-6 space-y-2 rounded-lg border border-slate-200 p-4 target:border-blue-500 target:bg-blue-50"
      id={"source-" + s.id}
    >
      <p className="eyebrow">{s.kind}</p>
      <h3>{s.name}</h3>
      <p className="whitespace-pre-wrap">{s.text}</p>
      <p className="muted break-all">{s.version}</p>
      {s.uri?.startsWith("https://") && (
        <a
          className="line text-blue-700"
          target="_blank"
          rel="noreferrer"
          href={s.uri}
        >
          Open publication <ExternalLink size={14} />
        </a>
      )}
    </article>
  );
}
