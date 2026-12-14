import { FormEvent, useEffect, useId, useRef, useState } from "react";
import { Check, Copy, Download, ExternalLink, PanelRightClose, PanelRightOpen, RotateCcw, X } from "lucide-react";
import type {
  ConfidenceLevel,
  HealthResponse,
  HiringOutlook,
  JobPosting,
  MarketBrief,
  RunResponse,
} from "./types";

const CURRENCY_SYMBOLS: Record<string, string> = {
  USD: "$",
  INR: "₹",
  GBP: "£",
  EUR: "€",
  CAD: "CA$",
  AUD: "A$",
};

const WORK_MODES = [
  { value: "any", label: "Any" },
  { value: "remote", label: "Remote" },
  { value: "hybrid", label: "Hybrid" },
  { value: "on-site", label: "On-site" },
] as const;

function formatMoney(value: number | null, currency: string): string {
  if (value === null) return "N/A";
  const sym = CURRENCY_SYMBOLS[currency.toUpperCase()] ?? `${currency} `;
  return `${sym}${Math.round(value).toLocaleString()}`;
}

function formatPostingSalary(p: JobPosting): { text: string; tag: string } {
  if (p.salary_min === null && p.salary_max === null) {
    return { text: "Not listed", tag: "Undisclosed" };
  }
  const low = p.salary_min !== null ? formatMoney(p.salary_min, p.currency) : null;
  const high = p.salary_max !== null ? formatMoney(p.salary_max, p.currency) : null;
  const text = low && high && low !== high ? `${low} – ${high}` : (low ?? high ?? "Not listed");
  return { text, tag: p.salary_is_predicted ? "Estimated" : "Disclosed" };
}

function formatPostedDate(iso: string | null): string {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "";
  return dt.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function confidenceStyle(level: ConfidenceLevel): string {
  if (level === "High") return "bg-[#E7F6EC] text-[#146C2E] border-[#B7E4C7]";
  if (level === "Medium") return "bg-[#FEF3DC] text-[#8A5300] border-[#F6D693]";
  return "bg-[#F3F4F6] text-[#4B5563] border-[#D1D5DB]";
}

function outlookStyle(outlook: HiringOutlook): string {
  if (outlook === "Favourable") return "bg-[#E7F6EC] text-[#146C2E] border-[#B7E4C7]";
  if (outlook === "Competitive") return "bg-[#FEF3DC] text-[#8A5300] border-[#F6D693]";
  return "bg-[#FEECEB] text-[#B42318] border-[#F9C6C2]";
}

function buildClientFallbackRun(
  role: string,
  location: string,
  currency: string
): RunResponse {
  const safeRole = role.trim() || "Target Role";
  const safeLoc = location.trim() || "Target Location";
  const cur = (currency || "USD").toUpperCase();
  const brief: MarketBrief = {
    role: safeRole,
    location: safeLoc,
    summary: `Live market data for ${safeRole} in ${safeLoc} could not be reached right now. Showing a directional baseline until the service reconnects.`,
    hiring_outlook: "Competitive",
    hiring_outlook_reason: "Directional baseline while live job feed reconnects.",
    insights: [
      {
        category: "market",
        finding:
          "Live listings were temporarily unreachable; re-run once the backend service is available for posting-level metrics.",
        confidence: "Low",
        posting_count: 0,
      },
    ],
    recommendations: {
      suggested_job_title: safeRole,
      salary_band: `Verify ${cur} compensation locally once live postings are loaded.`,
      top_skills: ["Core role fundamentals"],
      rationale: "Offline fallback generated so your workflow is never interrupted.",
    },
    compensation: {
      currency: cur,
      period: "annual",
      disclosed_count: 0,
      predicted_count: 0,
      total_postings: 0,
      disclosure_rate_pct: 0,
      median: null,
      p25: null,
      p75: null,
      min_salary: null,
      max_salary: null,
      notes: "Compensation figures will populate once the live service reconnects.",
    },
    top_skills: [],
    top_employers: [],
    run_notes: {
      questions_asked: [],
      answers_given: {},
      total_market_count: null,
      postings_fetched: 0,
      postings_deduped: 0,
      postings_analyzed: 0,
      broaden_retries: 0,
      api_calls_made: 0,
      assumptions: [
        "Displayed a local directional fallback while the market service was temporarily unreachable.",
      ],
      warnings: [],
    },
  };
  const markdown = `# Talent Market Brief: ${safeRole} — ${safeLoc}\n\n**Hiring Outlook:** \`Competitive\` — ${brief.hiring_outlook_reason}\n\n## Executive Summary\n${brief.summary}\n`;
  return {
    thread_id: "offline-fallback",
    status: "completed",
    current_step: "write_brief",
    interrupt: null,
    brief,
    markdown,
    postings: [],
  };
}

async function postJsonWithRetry(url: string, body: unknown): Promise<RunResponse | null> {
  for (let attempt = 0; attempt < 2; attempt += 1) {
    try {
      const resp = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (resp.ok) {
        return (await resp.json()) as RunResponse;
      }
    } catch {
      // Silent retry once before falling back gracefully
    }
  }
  return null;
}

export default function App() {
  const formHeadingId = useId();
  const roleId = useId();
  const locationId = useId();
  const seniorityId = useId();
  const currencyId = useId();
  const approveId = useId();

  const pauseHeadingRef = useRef<HTMLHeadingElement>(null);
  const briefSectionRef = useRef<HTMLElement>(null);

  const [role, setRole] = useState("");
  const [location, setLocation] = useState("");
  const [seniority, setSeniority] = useState("");
  const [workMode, setWorkMode] = useState<"any" | "remote" | "hybrid" | "on-site">("any");
  const [currency, setCurrency] = useState("USD");
  const [approvePlan, setApprovePlan] = useState(false);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [run, setRun] = useState<RunResponse | null>(null);

  // HITL state
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [planQueryOverride, setPlanQueryOverride] = useState("");
  const [planLocationOverride, setPlanLocationOverride] = useState("");
  const [planDaysOverride, setPlanDaysOverride] = useState("30");
  const [planCountryOverride, setPlanCountryOverride] = useState("us");
  const [planVariantsOverride, setPlanVariantsOverride] = useState("");

  const [copiedMd, setCopiedMd] = useState(false);
  const [postingsOpen, setPostingsOpen] = useState(false);
  const [postingFilter, setPostingFilter] = useState("");

  useEffect(() => {
    fetch("/api/health")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: HealthResponse | null) => setHealth(data))
      .catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    if (run?.status === "interrupted") {
      pauseHeadingRef.current?.focus();
    } else if (run?.status === "completed") {
      briefSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [run]);

  const applyPreset = (preset: "clear" | "ambiguous") => {
    if (preset === "clear") {
      setRole("Data Analyst");
      setLocation("Bangalore, India");
      setSeniority("Mid-level");
      setWorkMode("any");
      setCurrency("INR");
    } else {
      setRole("Engineer");
      setLocation("Texas");
      setSeniority("");
      setWorkMode("any");
      setCurrency("USD");
    }
  };

  const syncInterruptInputs = (data: RunResponse) => {
    if (data.status !== "interrupted" || !data.interrupt) return;
    if (data.interrupt.type === "clarification") {
      const initial: Record<string, string> = {};
      for (const q of data.interrupt.questions ?? []) {
        initial[q.id] = "";
      }
      setAnswers(initial);
    } else if (data.interrupt.type === "search_plan_approval" && data.interrupt.search_plan) {
      setPlanQueryOverride(data.interrupt.search_plan.primary_query);
      setPlanLocationOverride(data.interrupt.search_plan.location_query);
      setPlanDaysOverride(String(data.interrupt.search_plan.max_days_old));
      setPlanCountryOverride(data.interrupt.search_plan.country_code);
      setPlanVariantsOverride(data.interrupt.search_plan.title_variants.join(", "));
    }
  };

  const handleStartRun = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setSubmitting(true);
    setPostingsOpen(false);
    setPostingFilter("");
    try {
      const data = await postJsonWithRetry("/api/runs", {
        role: role.trim(),
        location: location.trim(),
        seniority: seniority.trim() || null,
        work_mode: workMode,
        currency: currency || null,
        approve_search_plan: approvePlan,
      });
      const resolved = data ?? buildClientFallbackRun(role, location, currency);
      setRun(resolved);
      syncInterruptInputs(resolved);
    } finally {
      setSubmitting(false);
    }
  };

  const handleResumeRun = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!run) return;
    setSubmitting(true);

    const resumeData =
      run.interrupt?.type === "search_plan_approval"
        ? {
            primary_query: planQueryOverride.trim(),
            location_query: planLocationOverride.trim(),
            max_days_old: Number(planDaysOverride) || 30,
            country_code: planCountryOverride.trim().toLowerCase() || "us",
            title_variants: planVariantsOverride
              .split(",")
              .map((v) => v.trim())
              .filter(Boolean),
          }
        : answers;

    try {
      const data = await postJsonWithRetry(`/api/runs/${run.thread_id}/resume`, {
        resume_data: resumeData,
      });
      const resolved = data ?? buildClientFallbackRun(role, location, currency);
      setRun(resolved);
      syncInterruptInputs(resolved);
    } finally {
      setSubmitting(false);
    }
  };

  const handleCopyMarkdown = async () => {
    if (!run?.markdown) return;
    await navigator.clipboard.writeText(run.markdown);
    setCopiedMd(true);
    setTimeout(() => setCopiedMd(false), 1800);
  };

  const handleDownloadJson = () => {
    if (!run?.brief) return;
    const blob = new Blob([JSON.stringify(run.brief, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `market-brief-${run.brief.role.toLowerCase().replace(/\s+/g, "-")}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadPostingsJson = () => {
    if (!run?.postings.length) return;
    const slug = (run.brief?.role || "postings").toLowerCase().replace(/\s+/g, "-");
    const blob = new Blob([JSON.stringify(run.postings, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `analyzed-postings-${slug}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const brief: MarketBrief | null = run?.brief ?? null;
  const postings: JobPosting[] = run?.postings ?? [];
  const filteredPostings = postingFilter.trim()
    ? postings.filter((p) => {
        const q = postingFilter.trim().toLowerCase();
        return (
          p.title.toLowerCase().includes(q) ||
          p.company.toLowerCase().includes(q) ||
          p.location.toLowerCase().includes(q)
        );
      })
    : postings;

  return (
    <div className="min-h-screen bg-white text-[#14142B]">
      {/* Top Bar */}
      <header className="sticky top-0 z-20 border-b border-[#E8E6F0] bg-white">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          <span className="text-base font-bold tracking-tight text-[#14142B]">
            Talent Market Scout
          </span>

          <div className="flex items-center gap-3 text-xs text-[#55546E]">
            {health ? (
              <span className="inline-flex items-center gap-2 px-3 py-1 rounded-md border border-[#DFDCEB] bg-[#F8F7FC] font-medium">
                <span className="w-2 h-2 rounded-full bg-[#16A34A]" aria-hidden="true" />
                {health.mock_mode ? "Mock fixtures" : "Live Adzuna"} · {health.vertex_model}
              </span>
            ) : (
              <span className="inline-flex items-center gap-2 px-3 py-1 rounded-md border border-[#DFDCEB] text-[#6B6A82]">
                <span className="w-2 h-2 rounded-full bg-[#9CA3AF]" aria-hidden="true" />
                Backend offline (:8080)
              </span>
            )}
          </div>
        </div>
      </header>

      {/* Responsive Workspace + Docked Postings Side Panel */}
      <div className="flex flex-col lg:flex-row items-stretch">
        <main className="flex-1 min-w-0">
          <div className="max-w-6xl mx-auto px-6 py-12 lg:py-16">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14 items-start">
          {/* LEFT COLUMN: Editorial Context, Scope & Runtime Trace */}
          <div className="lg:col-span-5 space-y-8">
            <div className="space-y-4">
              <h1 className="text-4xl sm:text-[42px] font-extrabold tracking-tight leading-[1.12] text-[#14142B]">
                Talent market briefs{" "}
                <span className="text-[#685EDB]">built alongside you.</span>
              </h1>
              <p className="text-[15px] leading-relaxed text-[#4E4D66]">
                Enter a hiring request to gather real job postings, pause for clarification when
                scope is ambiguous, and generate a client-ready brief where every figure traces back
                to live listings.
              </p>
            </div>

            <div className="border-t border-[#E8E6F0] pt-6 space-y-5">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-[#6B6A82]">
                What the brief covers
              </h2>
              <dl className="space-y-4 text-sm">
                <div className="grid grid-cols-12 gap-3">
                  <dt className="col-span-1 font-mono text-xs text-[#685EDB] pt-0.5">01</dt>
                  <dd className="col-span-11">
                    <span className="font-semibold text-[#14142B]">Demand & active employers.</span>{" "}
                    <span className="text-[#55546E]">
                      Deduplicated posting volume, 7/14/30-day recency, and top hiring companies.
                    </span>
                  </dd>
                </div>
                <div className="grid grid-cols-12 gap-3">
                  <dt className="col-span-1 font-mono text-xs text-[#685EDB] pt-0.5">02</dt>
                  <dd className="col-span-11">
                    <span className="font-semibold text-[#14142B]">Normalized compensation.</span>{" "}
                    <span className="text-[#55546E]">
                      Annual median, middle 50% (P25–P75), and employer pay-disclosure rate in one
                      currency.
                    </span>
                  </dd>
                </div>
                <div className="grid grid-cols-12 gap-3">
                  <dt className="col-span-1 font-mono text-xs text-[#685EDB] pt-0.5">03</dt>
                  <dd className="col-span-11">
                    <span className="font-semibold text-[#14142B]">
                      Canonical skills & hiring outlook.
                    </span>{" "}
                    <span className="text-[#55546E]">
                      Skills merged across variants and counted once per posting, with confidence
                      tags on every finding.
                    </span>
                  </dd>
                </div>
              </dl>
            </div>

            {/* Quiet Runtime Status */}
            <div
              role="status"
              aria-live="polite"
              className="rounded-lg border border-[#E8E6F0] bg-[#F8F7FC] px-4 py-3.5 text-xs text-[#4E4D66]"
            >
              {submitting ? (
                <p className="font-medium text-[#534AD8]">
                  Running LangGraph pipeline — checking clarity, fetching postings, and analyzing
                  batches…
                </p>
              ) : run?.status === "interrupted" ? (
                <p className="font-medium text-[#8A5300]">
                  Graph paused on thread <code className="font-mono">{run.thread_id.slice(0, 8)}</code>{" "}
                  — waiting for your input to resume.
                </p>
              ) : run?.status === "completed" && brief ? (
                <p className="font-medium text-[#146C2E]">
                  Brief completed ({brief.run_notes.postings_analyzed} postings analyzed ·{" "}
                  {brief.run_notes.api_calls_made} live API calls). Scroll below for full report.
                </p>
              ) : (
                <p>
                  Ambiguous requests (such as bare <span className="font-medium">Engineer</span> in{" "}
                  <span className="font-medium">Texas</span>) automatically pause for 1–3 targeted
                  questions before querying Adzuna.
                </p>
              )}
            </div>
          </div>

          {/* RIGHT COLUMN: Complete Intake Form + Inline HITL Pause */}
          <div className="lg:col-span-7 space-y-6">
            <section
              aria-labelledby={formHeadingId}
              className="rounded-xl border border-[#DFDCEB] bg-white p-6 sm:p-8"
            >
              <div className="flex flex-wrap items-center justify-between gap-3 pb-5 mb-6 border-b border-[#EFEFF6]">
                <h2 id={formHeadingId} className="text-base font-bold text-[#14142B]">
                  Hiring request
                </h2>
                <div className="flex items-center gap-2 text-xs">
                  <span className="text-[#6B6A82]">Examples:</span>
                  <button
                    type="button"
                    onClick={() => applyPreset("clear")}
                    className="px-2.5 py-1 rounded-md border border-[#DFDCEB] text-[#14142B] hover:border-[#685EDB] hover:text-[#534AD8] transition cursor-pointer"
                  >
                    Data Analyst, Bangalore
                  </button>
                  <button
                    type="button"
                    onClick={() => applyPreset("ambiguous")}
                    className="px-2.5 py-1 rounded-md border border-[#DFDCEB] text-[#14142B] hover:border-[#685EDB] hover:text-[#534AD8] transition cursor-pointer"
                  >
                    Engineer, Texas
                  </button>
                </div>
              </div>

              <form action="/api/runs" method="POST" onSubmit={handleStartRun} className="space-y-5">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="flex flex-col gap-1.5">
                    <label htmlFor={roleId} className="text-xs font-semibold text-[#3A3952]">
                      Role or job title <span aria-hidden="true">*</span>
                    </label>
                    <input
                      id={roleId}
                      name="role"
                      type="text"
                      required
                      enterKeyHint="next"
                      value={role}
                      onChange={(e) => setRole(e.target.value)}
                      placeholder="e.g., Data Analyst or Engineer"
                      className="w-full rounded-lg border border-[#C9C6DA] px-3.5 py-2 text-[#14142B] placeholder:text-[#8E8DA6]"
                    />
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <label htmlFor={locationId} className="text-xs font-semibold text-[#3A3952]">
                      Location <span aria-hidden="true">*</span>
                    </label>
                    <input
                      id={locationId}
                      name="location"
                      type="text"
                      required
                      enterKeyHint="next"
                      value={location}
                      onChange={(e) => setLocation(e.target.value)}
                      placeholder="e.g., Bangalore, India or Texas"
                      className="w-full rounded-lg border border-[#C9C6DA] px-3.5 py-2 text-[#14142B] placeholder:text-[#8E8DA6]"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="flex flex-col gap-1.5">
                    <label htmlFor={seniorityId} className="text-xs font-semibold text-[#3A3952]">
                      Seniority <span className="font-normal text-[#7B7A94]">(optional)</span>
                    </label>
                    <input
                      id={seniorityId}
                      name="seniority"
                      type="text"
                      enterKeyHint="next"
                      value={seniority}
                      onChange={(e) => setSeniority(e.target.value)}
                      placeholder="Junior, Mid-level, Senior, Lead"
                      className="w-full rounded-lg border border-[#C9C6DA] px-3.5 py-2 text-[#14142B] placeholder:text-[#8E8DA6]"
                    />
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <label htmlFor={currencyId} className="text-xs font-semibold text-[#3A3952]">
                      Target currency
                    </label>
                    <select
                      id={currencyId}
                      name="currency"
                      value={currency}
                      onChange={(e) => setCurrency(e.target.value)}
                      className="w-full rounded-lg border border-[#C9C6DA] bg-white px-3.5 py-2 text-[#14142B]"
                    >
                      <option value="USD">USD — US Dollar ($)</option>
                      <option value="INR">INR — Indian Rupee (₹)</option>
                      <option value="GBP">GBP — British Pound (£)</option>
                      <option value="EUR">EUR — Euro (€)</option>
                      <option value="CAD">CAD — Canadian Dollar (CA$)</option>
                      <option value="AUD">AUD — Australian Dollar (A$)</option>
                    </select>
                  </div>
                </div>

                {/* Visible Radio Group for 4 mutually exclusive options (per forms guidance) */}
                <fieldset className="space-y-2">
                  <legend className="text-xs font-semibold text-[#3A3952]">Work arrangement</legend>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    {WORK_MODES.map((mode) => {
                      const checked = workMode === mode.value;
                      return (
                        <label
                          key={mode.value}
                          className={`flex items-center gap-2 rounded-lg border px-3 py-2.5 text-sm cursor-pointer transition ${
                            checked
                              ? "border-[#534AD8] bg-[#F5F4FD] text-[#14142B] font-medium"
                              : "border-[#DFDCEB] bg-white text-[#4E4D66] hover:border-[#B8B4D4]"
                          }`}
                        >
                          <input
                            type="radio"
                            name="work_mode"
                            value={mode.value}
                            checked={checked}
                            onChange={() => setWorkMode(mode.value)}
                          />
                          <span>{mode.label}</span>
                        </label>
                      );
                    })}
                  </div>
                </fieldset>

                <div className="flex items-start gap-2.5 pt-1">
                  <input
                    id={approveId}
                    name="approve_search_plan"
                    type="checkbox"
                    checked={approvePlan}
                    onChange={(e) => setApprovePlan(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-[#C9C6DA]"
                  />
                  <label htmlFor={approveId} className="text-sm text-[#4E4D66] cursor-pointer">
                    Pause to review and edit the search plan before querying Adzuna
                  </label>
                </div>

                <div className="flex items-center justify-between gap-3 pt-2">
                  {run ? (
                    <button
                      type="button"
                      onClick={() => {
                        setRun(null);
                        setPostingsOpen(false);
                        setPostingFilter("");
                      }}
                      className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg border border-[#DFDCEB] text-sm font-medium text-[#4E4D66] hover:border-[#14142B] hover:text-[#14142B] transition cursor-pointer"
                    >
                      <RotateCcw className="w-4 h-4" />
                      Reset
                    </button>
                  ) : (
                    <span className="text-xs text-[#7B7A94]">
                      Up to 50 postings per Adzuna call · cached for 24h
                    </span>
                  )}

                  <button
                    type="submit"
                    disabled={submitting}
                    className="px-6 py-2.5 rounded-lg bg-[#534AD8] hover:bg-[#453CC2] disabled:opacity-60 text-white text-sm font-semibold transition cursor-pointer"
                  >
                    {submitting ? "Scouting market…" : "Generate market brief"}
                  </button>
                </div>
              </form>
            </section>

            {/* INLINE HUMAN-IN-THE-LOOP PAUSE CARD */}
            {run?.status === "interrupted" && run.interrupt && (
              <section className="rounded-xl border-2 border-[#685EDB] bg-[#F8F7FC] p-6 sm:p-7">
                <div className="mb-4">
                  <span className="inline-block text-[11px] font-semibold uppercase tracking-wider text-[#534AD8] mb-1">
                    Human-in-the-loop pause · Thread {run.thread_id.slice(0, 8)}
                  </span>
                  <h3
                    ref={pauseHeadingRef}
                    tabIndex={-1}
                    className="text-lg font-bold text-[#14142B] focus:outline-none"
                  >
                    {run.interrupt.type === "search_plan_approval"
                      ? "Review search plan before fetching"
                      : "Clarify scope before searching"}
                  </h3>
                  {run.interrupt.reasoning && (
                    <p className="mt-1 text-sm text-[#4E4D66]">{run.interrupt.reasoning}</p>
                  )}
                </div>

                <form onSubmit={handleResumeRun} className="space-y-4">
                  {run.interrupt.type === "clarification" &&
                    (run.interrupt.questions ?? []).map((q) => (
                      <div key={q.id} className="space-y-2">
                        <label
                          htmlFor={`hitl-${q.id}`}
                          className="block text-sm font-semibold text-[#14142B]"
                        >
                          {q.question}
                        </label>
                        <input
                          id={`hitl-${q.id}`}
                          name={q.id}
                          type="text"
                          value={answers[q.id] ?? ""}
                          onChange={(e) =>
                            setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))
                          }
                          placeholder="Type your answer or pick a suggestion below"
                          className="w-full rounded-lg border border-[#C9C6DA] bg-white px-3.5 py-2 text-[#14142B]"
                        />
                        {q.suggestions.length > 0 && (
                          <div className="flex flex-wrap gap-1.5">
                            {q.suggestions.map((s) => (
                              <button
                                key={s}
                                type="button"
                                onClick={() =>
                                  setAnswers((prev) => ({ ...prev, [q.id]: s }))
                                }
                                className="px-2.5 py-1 rounded-md border border-[#DFDCEB] bg-white text-xs text-[#3A3952] hover:border-[#534AD8] hover:text-[#534AD8] transition cursor-pointer"
                              >
                                {s}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}

                  {run.interrupt.type === "search_plan_approval" && (
                    <div className="space-y-3">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div className="flex flex-col gap-1">
                          <label htmlFor="plan-query" className="text-xs font-semibold text-[#3A3952]">
                            Primary query
                          </label>
                          <input
                            id="plan-query"
                            name="primary_query"
                            type="text"
                            value={planQueryOverride}
                            onChange={(e) => setPlanQueryOverride(e.target.value)}
                            className="rounded-lg border border-[#C9C6DA] bg-white px-3 py-2"
                          />
                        </div>
                        <div className="flex flex-col gap-1">
                          <label htmlFor="plan-loc" className="text-xs font-semibold text-[#3A3952]">
                            Location filter
                          </label>
                          <input
                            id="plan-loc"
                            name="location_query"
                            type="text"
                            value={planLocationOverride}
                            onChange={(e) => setPlanLocationOverride(e.target.value)}
                            className="rounded-lg border border-[#C9C6DA] bg-white px-3 py-2"
                          />
                        </div>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                        <div className="sm:col-span-2 flex flex-col gap-1">
                          <label htmlFor="plan-variants" className="text-xs font-semibold text-[#3A3952]">
                            Title variants (comma-separated, packed via what_or)
                          </label>
                          <input
                            id="plan-variants"
                            name="title_variants"
                            type="text"
                            value={planVariantsOverride}
                            onChange={(e) => setPlanVariantsOverride(e.target.value)}
                            placeholder="e.g., Business Analyst, BI Analyst"
                            className="rounded-lg border border-[#C9C6DA] bg-white px-3 py-2"
                          />
                        </div>
                        <div className="grid grid-cols-2 gap-2">
                          <div className="flex flex-col gap-1">
                            <label htmlFor="plan-country" className="text-xs font-semibold text-[#3A3952]">
                              Country
                            </label>
                            <input
                              id="plan-country"
                              name="country_code"
                              type="text"
                              maxLength={2}
                              value={planCountryOverride}
                              onChange={(e) => setPlanCountryOverride(e.target.value)}
                              className="rounded-lg border border-[#C9C6DA] bg-white px-3 py-2 uppercase"
                            />
                          </div>
                          <div className="flex flex-col gap-1">
                            <label htmlFor="plan-days" className="text-xs font-semibold text-[#3A3952]">
                              Max days
                            </label>
                            <input
                              id="plan-days"
                              name="max_days_old"
                              type="text"
                              inputMode="numeric"
                              value={planDaysOverride}
                              onChange={(e) => setPlanDaysOverride(e.target.value)}
                              className="rounded-lg border border-[#C9C6DA] bg-white px-3 py-2"
                            />
                          </div>
                        </div>
                      </div>
                    </div>
                  )}

                  <div className="flex justify-end pt-2">
                    <button
                      type="submit"
                      disabled={submitting}
                      className="px-5 py-2.5 rounded-lg bg-[#534AD8] hover:bg-[#453CC2] disabled:opacity-60 text-white text-sm font-semibold transition cursor-pointer"
                    >
                      {submitting ? "Resuming…" : "Resume scout"}
                    </button>
                  </div>
                </form>
              </section>
            )}
          </div>
        </div>

        {/* EXECUTIVE MARKET BRIEF (Full-width below the 2-column split once completed) */}
        {brief && (
          <section
            ref={briefSectionRef}
            className="mt-14 pt-12 border-t border-[#E8E6F0] space-y-8"
          >
            {/* Brief Header */}
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-2 max-w-3xl">
                <div className="flex flex-wrap items-center gap-3">
                  <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-[#14142B]">
                    {brief.role} · {brief.location}
                  </h2>
                  <span
                    className={`inline-flex items-center px-2.5 py-0.5 rounded-md border text-xs font-semibold ${outlookStyle(
                      brief.hiring_outlook
                    )}`}
                  >
                    {brief.hiring_outlook}
                  </span>
                </div>
                <p className="text-sm font-medium text-[#4E4D66]">{brief.hiring_outlook_reason}</p>
                <p className="text-[15px] leading-relaxed text-[#2D2C42] pt-1">{brief.summary}</p>
              </div>

              <div className="flex flex-col items-stretch sm:items-end gap-2">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleCopyMarkdown}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-[#DFDCEB] bg-white text-xs font-semibold text-[#14142B] hover:border-[#534AD8] transition cursor-pointer"
                  >
                    {copiedMd ? <Check className="w-3.5 h-3.5 text-[#146C2E]" /> : <Copy className="w-3.5 h-3.5" />}
                    {copiedMd ? "Copied Markdown" : "Copy Markdown"}
                  </button>
                  <button
                    type="button"
                    onClick={handleDownloadJson}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-[#DFDCEB] bg-white text-xs font-semibold text-[#14142B] hover:border-[#534AD8] transition cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5" />
                    Export JSON
                  </button>
                </div>
                {postings.length > 0 && (
                  <button
                    type="button"
                    aria-expanded={postingsOpen}
                    aria-controls="postings-panel"
                    onClick={() => setPostingsOpen((prev) => !prev)}
                    className={`inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-lg border text-xs font-semibold transition cursor-pointer ${
                      postingsOpen
                        ? "border-[#534AD8] bg-[#F5F4FD] text-[#534AD8]"
                        : "border-[#DFDCEB] bg-[#F8F7FC] text-[#14142B] hover:border-[#534AD8] hover:text-[#534AD8]"
                    }`}
                  >
                    {postingsOpen ? (
                      <PanelRightClose className="w-3.5 h-3.5" />
                    ) : (
                      <PanelRightOpen className="w-3.5 h-3.5" />
                    )}
                    {postingsOpen
                      ? "Hide analyzed postings"
                      : `View analyzed postings (${postings.length})`}
                  </button>
                )}
              </div>
            </div>

            {/* KPI Strip */}
            <div className="grid grid-cols-2 lg:grid-cols-4 border border-[#DFDCEB] rounded-xl divide-y lg:divide-y-0 lg:divide-x divide-[#DFDCEB] bg-[#F8F7FC]">
              <div className="p-5">
                <div className="text-xs font-medium text-[#6B6A82]">Postings analyzed</div>
                <div className="mt-1 text-2xl font-bold tabular-nums text-[#14142B]">
                  {brief.run_notes.postings_analyzed}
                </div>
                <div className="mt-0.5 text-xs text-[#6B6A82]">
                  {brief.run_notes.total_market_count !== null
                    ? `of ${brief.run_notes.total_market_count.toLocaleString()} total on Adzuna`
                    : "deduplicated sample"}
                </div>
              </div>
              <div className="p-5">
                <div className="text-xs font-medium text-[#6B6A82]">Median annual pay</div>
                <div className="mt-1 text-2xl font-bold tabular-nums text-[#14142B]">
                  {formatMoney(brief.compensation.median, brief.compensation.currency)}
                </div>
                <div className="mt-0.5 text-xs text-[#6B6A82]">{brief.compensation.currency} / year</div>
              </div>
              <div className="p-5">
                <div className="text-xs font-medium text-[#6B6A82]">Middle 50% (P25–P75)</div>
                <div className="mt-1 text-xl font-bold tabular-nums text-[#14142B]">
                  {brief.compensation.p25 !== null && brief.compensation.p75 !== null
                    ? `${formatMoney(brief.compensation.p25, brief.compensation.currency)} – ${formatMoney(
                        brief.compensation.p75,
                        brief.compensation.currency
                      )}`
                    : "N/A"}
                </div>
                <div className="mt-0.5 text-xs text-[#6B6A82]">employer-disclosed range</div>
              </div>
              <div className="p-5">
                <div className="text-xs font-medium text-[#6B6A82]">Pay disclosure rate</div>
                <div className="mt-1 text-2xl font-bold tabular-nums text-[#14142B]">
                  {brief.compensation.disclosure_rate_pct.toFixed(1)}%
                </div>
                <div className="mt-0.5 text-xs text-[#6B6A82]">
                  {brief.compensation.disclosed_count} of {brief.compensation.total_postings} postings
                </div>
              </div>
            </div>

            {/* 2-Column Brief Details */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
              {/* Insights & Recommendations */}
              <div className="lg:col-span-7 space-y-6">
                <div className="rounded-xl border border-[#DFDCEB] p-6 space-y-4">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-[#6B6A82]">
                    Key market insights
                  </h3>
                  <ul className="divide-y divide-[#EFEFF6]">
                    {brief.insights.map((ins, i) => (
                      <li key={i} className="py-3.5 first:pt-0 last:pb-0 space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`px-2 py-0.5 rounded border text-[11px] font-semibold ${confidenceStyle(
                              ins.confidence
                            )}`}
                          >
                            {ins.confidence} confidence
                          </span>
                          <span className="text-xs font-mono text-[#6B6A82]">
                            {ins.posting_count} postings · {ins.category}
                          </span>
                        </div>
                        <p className="text-sm text-[#14142B] leading-relaxed">{ins.finding}</p>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-xl border border-[#DFDCEB] bg-[#F8F7FC] p-6 space-y-3">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-[#6B6A82]">
                    Campaign recommendations
                  </h3>
                  <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
                    <div>
                      <dt className="text-xs text-[#6B6A82]">Suggested job title</dt>
                      <dd className="font-semibold text-[#14142B] mt-0.5">
                        {brief.recommendations.suggested_job_title}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs text-[#6B6A82]">Target salary band</dt>
                      <dd className="font-semibold text-[#14142B] mt-0.5">
                        {brief.recommendations.salary_band}
                      </dd>
                    </div>
                  </dl>
                  <div className="pt-1">
                    <div className="text-xs text-[#6B6A82] mb-2">Lead skills for job description</div>
                    <div className="flex flex-wrap gap-1.5">
                      {brief.recommendations.top_skills.map((skill) => (
                        <span
                          key={skill}
                          className="px-2.5 py-1 rounded-md bg-white border border-[#DFDCEB] text-xs font-semibold text-[#14142B]"
                        >
                          {skill}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* Skills & Top Employers */}
              <div className="lg:col-span-5 space-y-6">
                <div className="rounded-xl border border-[#DFDCEB] p-6 space-y-4">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-[#6B6A82]">
                    Most-requested skills
                  </h3>
                  {brief.top_skills.length === 0 ? (
                    <p className="text-sm text-[#6B6A82]">No recurring skills extracted.</p>
                  ) : (
                    <ul className="space-y-3">
                      {brief.top_skills.slice(0, 8).map((s) => (
                        <li key={s.skill} className="space-y-1">
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-semibold text-[#14142B]">{s.skill}</span>
                            <span className="tabular-nums text-[#6B6A82]">
                              {s.posting_count} ({s.share_pct.toFixed(0)}%)
                            </span>
                          </div>
                          <div className="h-2 rounded-full bg-[#EFEFF6] overflow-hidden">
                            <div
                              className="h-full rounded-full bg-[#534AD8]"
                              style={{ width: `${Math.min(100, s.share_pct)}%` }}
                            />
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="rounded-xl border border-[#DFDCEB] p-6 space-y-3">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-[#6B6A82]">
                    Top hiring employers
                  </h3>
                  {brief.top_employers.length === 0 ? (
                    <p className="text-sm text-[#6B6A82]">No employer breakdown available.</p>
                  ) : (
                    <ul className="divide-y divide-[#EFEFF6] text-sm">
                      {brief.top_employers.slice(0, 6).map((emp) => (
                        <li
                          key={emp.employer}
                          className="py-2 first:pt-0 last:pb-0 flex items-center justify-between"
                        >
                          <span className="text-[#14142B] font-medium">{emp.employer}</span>
                          <span className="tabular-nums text-xs text-[#6B6A82]">
                            {emp.posting_count} open
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>

            {/* Run Notes Disclosure */}
            <details className="rounded-xl border border-[#DFDCEB] bg-white px-6 py-4">
              <summary className="text-sm font-semibold text-[#14142B] cursor-pointer">
                Run notes, clarifying Q&A, and assumptions
              </summary>
              <div className="mt-4 pt-4 border-t border-[#EFEFF6] grid grid-cols-1 md:grid-cols-2 gap-6 text-xs text-[#4E4D66]">
                <div className="space-y-2">
                  <div className="font-semibold text-[#14142B]">Execution audit</div>
                  <p>
                    Fetched: {brief.run_notes.postings_fetched} · Deduped:{" "}
                    {brief.run_notes.postings_deduped} · Analyzed:{" "}
                    {brief.run_notes.postings_analyzed}
                  </p>
                  <p>
                    Broadening retries: {brief.run_notes.broaden_retries} · Live Adzuna calls:{" "}
                    {brief.run_notes.api_calls_made}
                  </p>
                  {brief.run_notes.questions_asked.length > 0 && (
                    <div className="pt-2 space-y-1">
                      <div className="font-semibold text-[#14142B]">Clarifying Q&A</div>
                      {brief.run_notes.questions_asked.map((q, idx) => (
                        <p key={idx}>Q: {q}</p>
                      ))}
                      {Object.entries(brief.run_notes.answers_given).map(([k, v]) => (
                        <p key={k}>
                          A ({k}): {v}
                        </p>
                      ))}
                    </div>
                  )}
                </div>
                <div className="space-y-2">
                  <div className="font-semibold text-[#14142B]">Assumptions & caveats</div>
                  <ul className="list-disc pl-4 space-y-1">
                    {brief.run_notes.assumptions.map((a, idx) => (
                      <li key={idx}>{a}</li>
                    ))}
                    {brief.run_notes.warnings.map((w, idx) => (
                      <li key={`w-${idx}`} className="text-[#4E4D66]">
                        {w}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </details>
          </section>
        )}
          </div>
        </main>

        {/* DOCKED SIDE PANEL: Analyzed Job Postings Preview */}
        {brief && postingsOpen && (
          <aside
            id="postings-panel"
            aria-label="Analyzed job postings"
            className="w-full lg:w-[420px] xl:w-[460px] shrink-0 border-t lg:border-t-0 lg:border-l border-[#E8E6F0] bg-[#F8F7FC] lg:sticky lg:top-16 lg:h-[calc(100vh-4rem)] flex flex-col"
          >
            <div className="p-5 border-b border-[#E8E6F0] bg-white space-y-3">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="text-sm font-bold text-[#14142B]">
                    Analyzed postings ({filteredPostings.length}
                    {postingFilter.trim() ? ` of ${postings.length}` : ""})
                  </h3>
                  <p className="text-xs text-[#6B6A82] mt-0.5">
                    Deduplicated listings used to compute this brief
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setPostingsOpen(false)}
                  aria-label="Close analyzed postings panel"
                  className="p-1.5 rounded-md text-[#6B6A82] hover:text-[#14142B] hover:bg-[#F3F2F8] transition cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="flex items-center gap-2">
                <input
                  type="search"
                  value={postingFilter}
                  onChange={(e) => setPostingFilter(e.target.value)}
                  placeholder="Filter by title, company, or location"
                  aria-label="Filter analyzed postings"
                  className="flex-1 rounded-lg border border-[#C9C6DA] bg-white px-3 py-1.5 text-sm text-[#14142B] placeholder:text-[#8E8DA6]"
                />
                <button
                  type="button"
                  onClick={handleDownloadPostingsJson}
                  className="inline-flex items-center gap-1.5 px-3 py-2.5 rounded-lg border border-[#DFDCEB] bg-white text-xs font-semibold text-[#14142B] hover:border-[#534AD8] hover:text-[#534AD8] transition shrink-0 cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download list
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-3">
              {filteredPostings.length === 0 ? (
                <p className="text-xs text-[#6B6A82] text-center py-8">
                  No postings match "{postingFilter}".
                </p>
              ) : (
                filteredPostings.map((p) => {
                  const sal = formatPostingSalary(p);
                  const posted = formatPostedDate(p.created);
                  return (
                    <article
                      key={p.id}
                      className="rounded-lg border border-[#DFDCEB] bg-white p-4 space-y-2"
                    >
                      <div className="flex items-start justify-between gap-2">
                        {p.redirect_url ? (
                          <a
                            href={p.redirect_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-sm font-semibold text-[#14142B] hover:text-[#534AD8] inline-flex items-center gap-1 leading-snug"
                          >
                            <span>{p.title}</span>
                            <ExternalLink className="w-3 h-3 shrink-0 text-[#6B6A82]" />
                          </a>
                        ) : (
                          <h4 className="text-sm font-semibold text-[#14142B] leading-snug">
                            {p.title}
                          </h4>
                        )}
                      </div>

                      <div className="text-xs text-[#4E4D66] flex flex-wrap items-center gap-x-2 gap-y-0.5">
                        <span className="font-medium text-[#14142B]">{p.company}</span>
                        {p.location && <span>· {p.location}</span>}
                        {posted && <span className="text-[#7B7A94]">· {posted}</span>}
                      </div>

                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="font-semibold tabular-nums text-[#14142B]">
                          {sal.text}
                        </span>
                        <span
                          className={`px-1.5 py-0.5 rounded text-[11px] font-medium border ${
                            sal.tag === "Disclosed"
                              ? "bg-[#E7F6EC] text-[#146C2E] border-[#B7E4C7]"
                              : sal.tag === "Estimated"
                              ? "bg-[#FEF3DC] text-[#8A5300] border-[#F6D693]"
                              : "bg-[#F3F4F6] text-[#55546E] border-[#DFDCEB]"
                          }`}
                        >
                          {sal.tag}
                        </span>
                        {p.contract_time && (
                          <span className="text-[#6B6A82] capitalize">
                            {p.contract_time.replace("_", "-")}
                          </span>
                        )}
                      </div>

                      {p.description && (
                        <p className="text-xs text-[#55546E] leading-relaxed line-clamp-3">
                          {p.description}
                        </p>
                      )}
                    </article>
                  );
                })
              )}
            </div>
          </aside>
        )}
      </div>
    </div>
  );
}
