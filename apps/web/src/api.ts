// Thin client for the NORDGRID /v1 API. The UI uses exactly the same endpoints as agents.
import type { MarketScenario } from './experiment'

export type Interval = {
  index: number
  start_utc: string
  end_utc: string
  price_eur_mwh: number
  buy_eur_kwh: number
  sell_eur_kwh: number
  load_kw: number
  pv_available_kw: number
  pv_used_kw: number
  import_kw: number
  export_kw: number
  charge_kw: number
  discharge_kw: number
  soc_start_kwh: number
  soc_end_kwh: number
  cost_eur: number
}

export type PolicySummary = {
  label: string
  feasible: boolean
  cost_eur: number
  kpis: Record<string, number | null>
  ledger: Record<string, number | string[]>
  solver_status: string
}

export type Battery = {
  capacity_kwh: number
  max_charge_kw: number
  max_discharge_kw: number
  eta_charge: number
  eta_discharge: number
  reserve_kwh: number
  wear_eur_per_kwh: number
  initial_soc_kwh?: number | null
  allow_grid_charging: boolean
  allow_export_from_battery: boolean
}

export type Profile = {
  synthetic: boolean
  label: string
  consumption: { annual_kwh: number; heating: 'none' | 'electric' | 'heat_pump'; source: string }
  solar: { capacity_kwp: number; tilt_deg: number; azimuth_deg: number }
  battery: Battery | null
  grid: { import_limit_kw: number; export_limit_kw: number }
  tariff: Record<string, number | string | null>
}

export type OptimiseResult = {
  run_id: string
  feasible: boolean
  day_local: string
  interval_minutes: number
  schedule_policy: string
  cost_eur: number
  baseline_cost_eur: number
  savings_eur: number
  note?: string
  policies: Record<string, PolicySummary>
  intervals: Interval[]
  binding_constraints: { constraint: string; intervals: number[]; limit: number; unit: string }[]
  profile: Profile
  scene?: SceneManifest
  simulation_id: string
  market_scenario: MarketLink<{ cost_eur: number; baseline_cost_eur: number; savings_eur: number; price_eur_mwh: number[] }> | null
}

export type SceneManifest = {
  scene_id: string
  scenario_id: string
  revision: number
  run_id: string | null
  result_status: 'not_run' | 'current' | 'stale_needs_rerun'
  day_local: string | null
  interval_index: number
  assets: { id: string; type: string }[]
}

/** What a result under a changed market carries: its ids and the same day with nothing changed. */
export type MarketLink<B> = { scenario_id: string; mean_change_eur_mwh: number; coupling: { method: string; direction: string; status: string }; baseline: B }
type Ms = MarketScenario | null

export type Envelope<T> = {
  status: 'ok' | 'error'
  payload: T
  warnings: string[]
  assumptions: string[]
  sources: { id: string; name: string; licence: string; redistribution: string }[]
  freshness: Record<string, string | boolean | null>
  data_status?: string
  error?: { code: string; message: string; next_step?: string | null; details?: unknown }
}

export class ApiError extends Error {
  code: string
  nextStep?: string | null
  constructor(code: string, message: string, nextStep?: string | null) {
    super(message)
    this.code = code
    this.nextStep = nextStep
  }
}

/** Access token for private actions (alerts). Kept in memory only: it is gone when the tab closes. */
let accessToken = ''
export const setAccessToken = (t: string) => { accessToken = t.trim() }

/** The made-up demonstration data, chosen in the address with ?data=demo. Real data is the default. */
export const demoAsked = new URLSearchParams(location.search).get('data') === 'demo'
const at = (path: string) => (demoAsked ? `${path}${path.includes('?') ? '&' : '?'}data=demo` : path)

export type DataInfo = {
  kind: 'real' | 'demo'; last_grid_day: string | null; demo_available: boolean; withheld_prices: Record<string, string>
  sources: { id: string; name: string; url: string | null; licence: string; redistribution: string }[]
}
export type Health = { synthetic_prices: boolean; data: DataInfo; price_freshness: { stale: boolean; first_interval_start_utc: string | null; last_interval_end_utc: string | null } }
let asked: Promise<Health> | null = null
const health = () => (asked ??= fetch(at('/v1/health')).then((r) => r.json() as Promise<Health>).catch((e) => { asked = null; throw e }))

async function call<T>(path: string, init?: RequestInit): Promise<Envelope<T>> {
  let res: Response
  try {
    res = await fetch(at(path), { ...init, headers: { 'Content-Type': 'application/json', ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}), ...init?.headers } })
  } catch {
    throw new ApiError('UNAVAILABLE', 'The NORDGRID API is not reachable.', 'Start it with: uv run nordgrid-api')
  }
  const body = await res.json().catch(() => null)
  if (!res.ok || !body || body.status === 'error') {
    const e = body?.error
    throw new ApiError(e?.code ?? 'UNAVAILABLE', e?.message ?? `HTTP ${res.status}`, e?.next_step)
  }
  return body as Envelope<T>
}

const replays = new Map<string, ReturnType<typeof call<InvestResult>>>()

export const api = {
  gridForecast: (task: 'demand' | 'solar', day?: string) =>
    call<GridForecast>(`/v1/grid/forecast?task=${task}${day ? `&day=${day}` : ''}`),
  shared: (token: string) => call<SharedResult>(`/v1/shared/${encodeURIComponent(token)}`),
  /** Last Helsinki day with a full set of published prices in the archive, or null if unknown. */
  lastPriceDay: (): Promise<string | null> => health().then((h) => h.price_freshness?.last_interval_end_utc?.slice(0, 10) ?? null).catch(() => null),
  /** Last day whose demand, generation and flows this server can have, or null if it cannot tell. */
  lastGridDay: (): Promise<string | null> => health().then((h) => h.data?.last_grid_day ?? null).catch(() => null),
  health,
  prices: (start: string, end: string) => call<{ intervals: { start_utc: string; end_utc: string; value: number }[] }>(`/v1/market/prices?start=${start}&end=${end}`),
  createScene: (profile: Partial<Profile>, day: string, market_scenario: Ms = null) =>
    call<OptimiseResult>('/v1/scenes', { method: 'POST', body: JSON.stringify({ profile, day, run: true, market_scenario }) }),
  configureAsset: (sceneId: string, assetId: string, parameters: object | null, expectedRevision: number) =>
    call<{ scene: SceneManifest }>(`/v1/scenes/${sceneId}/assets/${assetId}`, {
      method: 'PATCH',
      body: JSON.stringify({ parameters, expected_revision: expectedRevision }),
    }),
  runScene: (sceneId: string, day: string, market_scenario: Ms = null) =>
    call<OptimiseResult>(`/v1/scenes/${sceneId}/run?day=${day}`, { method: 'POST', body: JSON.stringify({ market_scenario }) }),
  explain: (runId: string, index: number) =>
    call<{ explanations: { action: string; reason: string; binding_constraints: string[] }[] }>(
      `/v1/runs/${runId}/explain?interval_index=${index}`,
    ),
  // a year's replay is slow, and the tour and the Investment page ask the same question: one answer serves both
  investments: (profile: Partial<Profile>, options: object[], terms: object = {}) => {
    const body = JSON.stringify({ profile, options, ...terms })
    let asked = replays.get(body)
    if (!asked) {
      asked = call<InvestResult>('/v1/home/investments', { method: 'POST', body })
      replays.set(body, asked)
      asked.catch(() => replays.delete(body))
    }
    return asked
  },
  benchmarks: () => call<BenchResult>('/v1/benchmarks'),
  marketScene: (day?: string) => call<MarketScene>(`/v1/market/scene${day ? `?day=${day}` : ''}`),
  simulate: (body: SimulateBody) => call<SimResult>('/v1/market/simulate', { method: 'POST', body: JSON.stringify(body) }),
  householdImpact: (body: SimulateBody & { profile: Partial<Profile> }) =>
    call<HouseholdImpact>('/v1/market/household-impact', { method: 'POST', body: JSON.stringify(body) }),
  briefing: (day?: string) => call<Briefing>(`/v1/market/briefing${day ? `?day=${day}` : ''}`),
  lab: () => call<LabResult>('/v1/lab'),
  compare: (day: string, scenarios: ScenarioIn[], profile: Partial<Profile>) =>
    call<CompareResult>('/v1/market/compare', { method: 'POST', body: JSON.stringify({ day, scenarios, profile }) }),
  drivers: (day: string) => call<DriversResult>(`/v1/market/drivers?day=${day}`),
  everydayPresets: () => call<{ flexible_loads: FlexLoad[] }>('/v1/everyday/presets'),
  everydayPlan: (day: string, loads: FlexLoad[], market_scenario: Ms = null) => call<DayPlan>('/v1/everyday/plan', { method: 'POST', body: JSON.stringify({ day, loads, market_scenario }) }),
  contracts: (body: { annual_kwh: number; heating: string; loads: FlexLoad[]; fixed_c_per_kwh: number | null }) =>
    call<ContractResult>('/v1/everyday/contracts', { method: 'POST', body: JSON.stringify(body) }),
  communityPresets: () => call<{ homes: { id: string; label: string; profile: Partial<Profile> }[]; members: [number, number]; car: object }>('/v1/community/presets'),
  community: (body: { day: string; members: { preset?: string; label?: string; profile?: object }[]; shared_battery: object | null; shared_solar_kwp: number; shared_chargers?: number; series?: boolean; market_scenario?: Ms }) =>
    call<CommunityResult>('/v1/community/simulate', { method: 'POST', body: JSON.stringify(body) }),
  costCarbon: (profile: Partial<Profile>, day: string) =>
    call<Frontier>('/v1/home/cost-carbon', { method: 'POST', body: JSON.stringify({ profile, day }) }),
  alerts: (key?: string) => call<{ alerts: AlertRow[]; messages: AlertMessage[]; email_available: boolean }>('/v1/alerts', key ? { headers: { Authorization: `Bearer ${key.trim()}` } } : undefined),
  alertPreview: (b: AlertIn) => call<AlertPreview>('/v1/alerts/preview', { method: 'POST', body: JSON.stringify(b) }),
  alertCreate: (b: AlertIn & { consent: boolean; confirmation_token: string }, key: string) =>
    call<{ alert_id: string }>('/v1/alerts', { method: 'POST', body: JSON.stringify(b), headers: { 'Idempotency-Key': key } }),
  alertDelete: (id: string) => call<{ deleted: boolean }>(`/v1/alerts/${id}`, { method: 'DELETE' }),
}

export type FinanceRow = {
  label: string
  annual_savings_eur: number
  /** the two parts of annual_savings_eur */
  bill_savings_eur: number
  balancing_income_eur: number
  payback_years_if_balancing_paid_nothing: number | null
  payback_years_if_balancing_paid_as_in_2025: number | null
  npv_eur: number
  simple_payback_years: number | null
  break_even_capex_eur: number
  monthly_savings_eur: Record<string, number>
}

export type InvestResult = {
  options: { label: string; capex_eur: number; own_use_w: number; own_use_eur_per_year: number; upkeep_eur_per_year: number; solar: { produced_kwh_per_year: number; used_at_home: number | null }; by_policy: Record<string, FinanceRow> }[]
  method: { id: string; description: string; sample_period: string[]; days: number; skipped_days_missing_prices: string[] }
  balancing: { counted: boolean; household_share: number; availability: number; hours_with_prices: number; paid_eur_per_kw_year: number }
  disclaimer: string
  finance: { lifetime_years: number; discount_rate: number; annual_savings_degradation?: number; price_escalation?: number }
}

export type BoardRow = {
  model: string
  model_version: string
  n: number
  origins: number
  mae: number
  rmse: number
  bias: number
  skill_vs_naive_7d: number | null
  first_target: string
  last_target: string
}

export type Board = { models: BoardRow[]; pending_predictions: number; missed_origins: number }
export type BenchResult = {
  benchmarks: Record<string, { title: string; status: string }>
  B01: Record<'prospective' | 'backtest', Board>
  B03?: Record<'prospective' | 'backtest', Board>
  chain: { ok: boolean; checked: number }
}

export type BriefFact = { id: string; label: string; value: number | string; unit: string; status: string; source: string }
export type Briefing = { delivery_day: string; prices_published: boolean; facts: BriefFact[]; notes: string[]; text_markdown: string; fact_check: string }

export type MarketScene = {
  day: string
  hours_utc: string[]
  hours_local: string[]
  zones: { FI: { price: (number | null)[]; model_price: (number | null)[]; demand_mw: (number | null)[]; mix_mw: Record<string, (number | null)[]> } } & Record<string, { price: (number | null)[] }>
  flows_mw: Record<string, (number | null)[]>
  capacity_basis: Record<string, string>
  withheld_prices?: Record<string, string>
}
export type SimulateBody = { day: string; wind_scale: number; demand_scale: number; nuclear_outage_mw: number; capacity_scale: Record<string, number> }
export type SimResult = {
  day: string; scenario_id: string; baseline_id: string
  scenario_basis: { dataset: string; model: string; model_settings: string; solver: string }
  base: { fi_price: number[]; net_import_mw: number[]; unserved_mw: number[] }
  scenario_result: { fi_price: number[]; net_import_mw: number[]; unserved_mw: number[] }
  summary: Record<string, number>
}

type DayCost = { no_battery: number; optimised?: number }
export type HouseholdImpact = { day: string; scenario_id: string; summary: Record<string, number>; household: { base_cost_eur: DayCost; scenario_cost_eur: DayCost; change_eur: DayCost } }

export type SharedSnapshot = {
  kind: string
  day_local: string
  interval_minutes: number
  household: string
  equipment: { battery: { capacity_kwh: number; max_charge_kw: number; max_discharge_kw: number } | null; solar_kwp: number }
  savings_pct_of_baseline: number | null
  binding_constraints: string[]
  highlights: { asset_id: string }[]
  highlight_note: string | null
  metric: string | null
  prices_eur_mwh: number[] | null
  price_sources: { name: string; licence: string }[]
  notices: string[]
  savings_are: string
  detail?: { cost_eur: number; baseline_cost_eur: number; savings_eur: number; intervals: { index: number; start_utc: string; load_kw: number; charge_kw: number; discharge_kw: number; soc_end_kwh: number }[] }
}
export type SharedResult = { shared: SharedSnapshot; expires_at: string; redacted: boolean }

export type GridForecast = {
  task: 'demand' | 'solar'
  title: string
  unit: string
  delivery_day: string
  origin_utc: string
  inputs_as_of_utc: string
  early: boolean
  model: string
  hours_utc: string[]
  hours_local: string[]
  p50: (number | null)[]
  p10: (number | null)[]
  p90: (number | null)[]
  naive: (number | null)[]
  fingrid_forecast: (number | null)[] | null
  drivers: { temp_c: (number | null)[]; ghi_wm2: (number | null)[]; cloud_pct: (number | null)[] }
  inputs_missing: string[]
  test_record: null | { test_period: string[]; scope: string; reference: string; deployed: string | null; mae: Record<string, number>; mae_vs_reference_ci95?: [number, number] | null; coverage_80: Record<string, number | null> }
}

export type LabRow = { model: string; value: number; rmse?: number | null; ci95?: [number, number] | null; seeds?: number[] | null; parameters?: number | null }
export type RangeRow = { model: string; raw: number; validation: number; rolling: number; width_raw: number; width_validation: number; width_rolling: number }
export type BatteryPolicy = { saving_eur: number; share_of_perfect: number; saving_ci95_eur: [number, number]; vs_daily_plan_eur_ci95: [number, number] | null; peak_import_kw: number; violations: number; ms_per_solve: number | null }
export type LabExperiment = {
  id: string; question: string; metric: string; period: string; protocol: string; caveats: string[]; file: string; command: string
  verdict?: 'better' | 'worse' | 'undecided' | 'unknown'
  rows?: (LabRow | RangeRow)[]
  difference?: { against: string; model?: string; mean: number; ci95: [number, number] }
  deployed?: string
  by_month?: Record<string, Record<string, number>>
  check?: Record<string, number>
  homes?: Record<string, { cost_without_battery_eur: number; policies: Record<string, BatteryPolicy> }>
  sensitivity?: { capacity_kwh: number; round_trip: number; wear_eur_per_kwh: number; saving_eur: number }[]
  days?: number
}
export type LabResult = {
  models: { id: string; name: string; task: string; role: 'in use' | 'tested' | 'baseline'; structure: string; inputs: string }[]
  coupling: { from: string; to: string; status: 'connected' | 'not connected' | 'not modelled'; how: string }[]
  experiments: LabExperiment[]; limits: string[]; rules: string[]
}
export type ScenarioIn = { label: string; wind_scale: number; demand_scale: number; nuclear_outage_mw: number; capacity_scale: Record<string, number> }
export type CompareColumn = {
  label: string; scenario: ScenarioIn | null; price_mean: number; price_max: number; price: number[]
  generation_gwh: Record<string, number>; imports_gwh: Record<string, number>; net_import_gwh: number; unserved_mwh: number
  co2_g_per_kwh_anchored: number | null; co2_t_change: number
  household_cost_eur: { no_battery: number; optimised?: number } | null; household_change_eur: { no_battery: number; optimised?: number } | null
}
export type CompareResult = { day: string; hours_local: string[]; columns: CompareColumn[]; measured_co2_g_per_kwh: number | null }
export type DriversResult = {
  day: string; reference_day: string; published_change_eur_mwh: number; model_change_eur_mwh: number; interaction_eur_mwh: number
  drivers: { driver: string; effect_eur_mwh: number; day_mean: number; reference_mean: number; unit: string }[]
}
export type FlexLoad = { id: string; label: string; kind: string; energy_kwh: number; power_kw?: number | null; duration_h?: number | null; earliest_hour: number; latest_hour: number; usual_hour?: number | null }
type PlanSlot = { windows: { start_utc: string; end_utc: string }[]; cost_eur: number }
export type DayPlan = {
  day: string; interval_minutes: number; intervals: { start_utc: string; price_c_per_kwh: number }[]
  loads: { id: string; label: string; energy_kwh: number; best: PlanSlot; usual: PlanSlot; worst: PlanSlot; saving_eur: number }[]
  usual_cost_eur: number; best_cost_eur: number; saving_eur: number
  simulation_id: string; market_scenario: MarketLink<{ usual_cost_eur: number; best_cost_eur: number; saving_eur: number; price_c_per_kwh: number[] }> | null
}
export type ContractResult = {
  period: [string, string]; days_used: number; kwh: number; spot_eur: number; spot_shifted_eur: number; shifting_saves_eur: number
  break_even_fixed_c_per_kwh: number; break_even_fixed_shifted_c_per_kwh: number; fixed_c_per_kwh: number | null; fixed_eur: number | null
  months: { month: string; spot_eur: number; spot_shifted_eur: number; fixed_eur: number | null; spot_c_per_kwh: number }[]
}
export type CommunityResult = {
  day: string
  homes: { label: string; load_kwh: number; solar_kwh: number; battery_kwh: number; cost_plain_eur: number; cost_alone_eur: number }[]
  cost_alone_eur: number; cost_together_eur: number; saving_eur: number; peak_import_kw: { alone: number; together: number }
  methods: Record<string, { label: string; saving_eur: number[]; worst_off: { home: number; saving_eur: number }; groups_better_apart: number[][] }>
  simulation_id: string; market_scenario: MarketLink<{ cost_alone_eur: number; cost_together_eur: number; saving_eur: number; price_eur_mwh: number[] }> | null
  intervals: { start_utc: string; price_eur_mwh: number; import_kw: number; export_kw: number; solar_kw: number; battery_kw: number; load_kw: number }[]
  shared: { battery_kwh: number; solar_kwp: number; chargers: number }
  series?: { alone: CommunityCase; together: CommunityCase }
}
/** Power per quarter-hour. net_kw > 0 takes, < 0 gives; battery_kw > 0 is discharging. */
export type UnitSeries = { load_kw: number[]; car_kw: number[]; solar_kw: number[]; battery_kw: number[]; soc_kwh: number[]; net_kw: number[] }
export type CommunityCase = { homes: (UnitSeries & { import_kw?: number[]; export_kw?: number[] })[]; common: UnitSeries; import_kw: number[]; export_kw: number[]; passed_on_kw: number[] }
export type Frontier = {
  day: string; unplanned: { cost_eur: number; co2_kg: number }
  points: { carbon_weight_eur_per_kg: number; label: string; cost_eur: number; co2_kg: number }[]; mean_intensity_g_per_kwh: number
}
export type AlertRule = { kind: 'price_below' | 'price_above' | 'cheapest_window'; limit_c_per_kwh?: number | null; window_hours?: number }
export type AlertIn = { rule: AlertRule; channel: 'inbox' | 'ntfy' | 'email'; target?: string | null }
export type AlertPreview = { consent_text: string; would_have_fired_days: number; of_days: number; example: { title: string; body: string } | null; confirmation_token: string }
export type AlertRow = { alert_id: string; rule: AlertRule; channel: string; target: string | null }
export type AlertMessage = { id: number; title: string; body: string; created_at: string; status: string }
