export type ConfidenceLevel = "High" | "Medium" | "Low";
export type HiringOutlook = "Favourable" | "Competitive" | "Hard to fill";

export interface ClarificationQuestion {
  id: string;
  question: string;
  suggestions: string[];
}

export interface SearchPlan {
  primary_query: string;
  title_variants: string[];
  country_code: string;
  location_query: string;
  max_days_old: number;
  target_postings: number;
  exclude_terms: string[];
  distance_km: number | null;
  rationale: string;
}

export interface CompensationSummary {
  currency: string;
  period: "annual";
  disclosed_count: number;
  predicted_count: number;
  total_postings: number;
  disclosure_rate_pct: number;
  median: number | null;
  p25: number | null;
  p75: number | null;
  min_salary: number | null;
  max_salary: number | null;
  notes: string;
}

export interface MarketInsight {
  category: "demand" | "compensation" | "skills" | "market";
  finding: string;
  confidence: ConfidenceLevel;
  posting_count: number;
}

export interface HiringRecommendations {
  suggested_job_title: string;
  salary_band: string;
  top_skills: string[];
  rationale: string;
}

export interface SkillFrequency {
  skill: string;
  posting_count: number;
  share_pct: number;
}

export interface EmployerFrequency {
  employer: string;
  posting_count: number;
}

export interface RunNotes {
  questions_asked: string[];
  answers_given: Record<string, string>;
  total_market_count: number | null;
  postings_fetched: number;
  postings_deduped: number;
  postings_analyzed: number;
  broaden_retries: number;
  api_calls_made: number;
  assumptions: string[];
  warnings: string[];
}

export interface MarketBrief {
  role: string;
  location: string;
  summary: string;
  hiring_outlook: HiringOutlook;
  hiring_outlook_reason: string;
  insights: MarketInsight[];
  recommendations: HiringRecommendations;
  compensation: CompensationSummary;
  top_skills: SkillFrequency[];
  top_employers: EmployerFrequency[];
  run_notes: RunNotes;
}

export interface InterruptPayload {
  type: "clarification" | "search_plan_approval";
  reasoning?: string;
  questions?: ClarificationQuestion[];
  search_plan?: SearchPlan;
}

export interface JobPosting {
  id: string;
  title: string;
  company: string;
  location: string;
  location_area: string[];
  description: string;
  created: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_is_predicted: boolean;
  contract_time: string | null;
  contract_type: string | null;
  category: string | null;
  redirect_url: string | null;
  currency: string;
}

export interface RunResponse {
  thread_id: string;
  status: "interrupted" | "completed";
  current_step: string;
  interrupt: InterruptPayload | null;
  brief: MarketBrief | null;
  markdown: string | null;
  postings: JobPosting[];
}

export interface HealthResponse {
  status: string;
  version: string;
  mock_mode: boolean;
  vertex_model: string;
}
