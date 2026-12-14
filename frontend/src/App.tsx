import { useEffect, useState } from "react";
import { Sparkles, Search, ShieldCheck, ArrowRight } from "lucide-react";

interface HealthResponse {
  status: string;
  version: string;
  mock_mode: boolean;
  vertex_model: string;
}

const PIPELINE_STEPS = [
  "Intake",
  "Clarity Check",
  "Plan Search",
  "Fetch & Dedupe",
  "Batch Analysis",
  "Market Brief",
];

export default function App() {
  const [role, setRole] = useState("");
  const [location, setLocation] = useState("");
  const [seniority, setSeniority] = useState("");
  const [workMode, setWorkMode] = useState<"any" | "remote" | "hybrid" | "on-site">("any");
  const [currency, setCurrency] = useState("USD");
  const [approvePlan, setApprovePlan] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);

  useEffect(() => {
    fetch("/api/health")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: HealthResponse | null) => setHealth(data))
      .catch(() => setHealth(null));
  }, []);

  const fillPreset = (preset: "clear" | "ambiguous") => {
    if (preset === "clear") {
      setRole("Data Analyst");
      setLocation("Bangalore, India");
      setSeniority("Mid-level");
      setCurrency("INR");
    } else {
      setRole("Engineer");
      setLocation("Texas");
      setSeniority("");
      setCurrency("USD");
    }
  };

  return (
    <div className="min-h-screen bg-[#FAF9FC] text-[#18182B] font-sans">
      {/* Joveo-inspired Navigation Bar */}
      <header className="sticky top-0 z-20 bg-white/90 backdrop-blur border-b border-slate-200/80">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg joveo-gradient flex items-center justify-center text-white font-bold text-sm shadow-sm">
              TS
            </div>
            <span className="font-bold text-lg tracking-tight text-[#18182B]">
              Talent<span className="text-[#6E65D6]">Scout</span>
            </span>
            <span className="hidden sm:inline-flex items-center gap-1.5 ml-2 px-2.5 py-0.5 rounded-full text-xs font-medium bg-indigo-50 text-[#4F5BD5] border border-indigo-100">
              <Sparkles className="w-3 h-3" />
              LangGraph HITL Agent
            </span>
          </div>

          <div className="flex items-center gap-3 text-xs">
            {health ? (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-medium">
                <ShieldCheck className="w-3.5 h-3.5" />
                {health.mock_mode ? "Mock Mode (0 API calls)" : "Live Adzuna"} · {health.vertex_model}
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-slate-100 text-slate-600 border border-slate-200 font-medium">
                API offline (start FastAPI on :8080)
              </span>
            )}
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <main className="max-w-5xl mx-auto px-6 py-12">
        <div className="text-center max-w-2xl mx-auto mb-10">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white border border-slate-200 shadow-xs text-xs font-semibold text-[#6E65D6] mb-5">
            <Sparkles className="w-3.5 h-3.5" />
            MEET TALENT SCOUT · YOUR MARKET INTELLIGENCE AGENT
          </div>
          <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight leading-tight text-[#18182B]">
            Evidence-backed hiring briefs{" "}
            <span className="joveo-gradient-text">built alongside you</span>
          </h1>
          <p className="mt-4 text-slate-600 text-base leading-relaxed">
            Turn any hiring request into a traceable talent market brief: live demand, normalized
            salary bands, top skills, and hiring difficulty—paused for your input whenever
            clarification is needed.
          </p>
        </div>

        {/* Intake Card */}
        <section className="bg-white rounded-2xl border border-slate-200/90 shadow-sm p-6 sm:p-8">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
            <h2 className="text-base font-bold text-[#18182B]">New Market Scout Request</h2>
            <div className="flex items-center gap-2 text-xs">
              <span className="text-slate-500">Quick fill:</span>
              <button
                type="button"
                onClick={() => fillPreset("clear")}
                className="px-2.5 py-1 rounded-md border border-slate-200 hover:border-indigo-300 hover:bg-indigo-50/50 text-slate-700 font-medium transition cursor-pointer"
              >
                Data Analyst, Bangalore
              </button>
              <button
                type="button"
                onClick={() => fillPreset("ambiguous")}
                className="px-2.5 py-1 rounded-md border border-slate-200 hover:border-indigo-300 hover:bg-indigo-50/50 text-slate-700 font-medium transition cursor-pointer"
              >
                Engineer, Texas (HITL)
              </button>
            </div>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
            }}
            className="space-y-5"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
                  Role / Job Title *
                </label>
                <input
                  type="text"
                  required
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  placeholder="e.g., Senior Data Analyst or Engineer"
                  className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#6E65D6]/30 focus:border-[#4F5BD5]"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
                  Location *
                </label>
                <input
                  type="text"
                  required
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                  placeholder="e.g., Bangalore, India or Austin, Texas"
                  className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#6E65D6]/30 focus:border-[#4F5BD5]"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
                  Seniority (Optional)
                </label>
                <input
                  type="text"
                  value={seniority}
                  onChange={(e) => setSeniority(e.target.value)}
                  placeholder="Junior, Mid, Senior, Lead"
                  className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#6E65D6]/30 focus:border-[#4F5BD5]"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
                  Work Mode
                </label>
                <select
                  value={workMode}
                  onChange={(e) =>
                    setWorkMode(e.target.value as "any" | "remote" | "hybrid" | "on-site")
                  }
                  className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-[#6E65D6]/30 focus:border-[#4F5BD5]"
                >
                  <option value="any">Any</option>
                  <option value="remote">Remote</option>
                  <option value="hybrid">Hybrid</option>
                  <option value="on-site">On-site</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
                  Currency
                </label>
                <select
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-[#6E65D6]/30 focus:border-[#4F5BD5]"
                >
                  <option value="USD">USD ($)</option>
                  <option value="INR">INR (₹)</option>
                  <option value="GBP">GBP (£)</option>
                  <option value="EUR">EUR (€)</option>
                  <option value="CAD">CAD ($)</option>
                  <option value="AUD">AUD ($)</option>
                </select>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 pt-2">
              <label className="inline-flex items-center gap-2.5 text-sm text-slate-600 cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={approvePlan}
                  onChange={(e) => setApprovePlan(e.target.checked)}
                  className="rounded border-slate-300 text-[#4F5BD5] focus:ring-[#4F5BD5]"
                />
                Pause to approve/edit search plan before fetching postings
              </label>

              <button
                type="submit"
                className="inline-flex items-center gap-2 px-6 py-2.5 rounded-lg joveo-gradient text-white text-sm font-semibold shadow-sm hover:opacity-95 transition cursor-pointer"
              >
                <Search className="w-4 h-4" />
                Run Market Scout
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </form>
        </section>

        {/* Agent Pipeline Stepper Preview */}
        <section className="mt-8 bg-white rounded-2xl border border-slate-200/80 p-5">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              LangGraph Execution Pipeline
            </span>
            <span className="text-xs text-slate-400">Ready</span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-6 gap-2">
            {PIPELINE_STEPS.map((step, idx) => (
              <div
                key={step}
                className="flex items-center gap-2 px-3 py-2 rounded-lg bg-slate-50 border border-slate-200/80 text-xs font-medium text-slate-600"
              >
                <span className="w-5 h-5 rounded-full bg-white border border-slate-300 flex items-center justify-center text-[10px] font-bold text-slate-500">
                  {idx + 1}
                </span>
                <span className="truncate">{step}</span>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
