import { useMemo, useState } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi, type Bounds, type DeskResult, type FrontierPoint, type HistoryRow, type LimitResult, type Optimised, type Version } from '../api'
import { DESKS, DESK_NAME, deskColour, inDeskOrder, type Desk } from '../desks'
import { day, month, pct, signed, size, usd, usdM, type Row } from '../format'
import { Card } from '../parts/Card'
import { Tile } from '../parts/Tile'
import { TipBody, useTip } from '../parts/Tip'
import { DEFAULT_RANGE, MAX_SIZE, defaultBounds, headline, isDefault, moves } from './summary'

const INK = 'var(--ink)'
const AXIS = { tick: { fill: 'var(--ink-2)', fontSize: 12 }, tickLine: false } as const

// ---------- controls ----------
interface Settings { budget: number; version: Version; bounds: Bounds }

function Controls({ s, set, reset }: { s: Settings; set: (s: Settings) => void; reset: () => void }) {
  const changed = s.budget !== 100 || s.version !== 'diversified' || !isDefault(s.bounds)
  return (
    <section className="controls" aria-label="What-if settings">
      <div className="control-row">
        <label className="slider">
          <span>Tier 1 budget <output>{s.budget}% of today</output></span>
          <input type="range" min={80} max={120} step={1} value={s.budget}
            onChange={e => set({ ...s, budget: Number(e.target.value) })} />
        </label>
        <fieldset className="segmented">
          <legend>Market risk</legend>
          {(['diversified', 'linear'] as const).map(v => (
            <label key={v}>
              <input type="radio" name="version" checked={s.version === v} onChange={() => set({ ...s, version: v })} />
              <span>{v === 'diversified' ? 'Firm-wide' : 'Desk by desk'}</span>
            </label>
          ))}
        </fieldset>
        <button type="button" onClick={reset} disabled={!changed}>Reset</button>
      </div>
      <details>
        <summary>Desk limits <span>{isDefault(s.bounds) ? `every desk ${DEFAULT_RANGE[0]}× to ${DEFAULT_RANGE[1]}× of today` : 'changed'}</span></summary>
        <div className="bounds">
          {DESKS.map(d => <DeskBounds key={d} desk={d} value={s.bounds[d]}
            onChange={v => set({ ...s, bounds: { ...s.bounds, [d]: v } })} />)}
        </div>
      </details>
    </section>
  )
}

function DeskBounds({ desk, value: [lo, hi], onChange }: { desk: Desk; value: [number, number]; onChange: (v: [number, number]) => void }) {
  return (
    <fieldset>
      <legend><i className="swatch" style={{ background: deskColour(desk) }} />{DESK_NAME[desk]}</legend>
      <NumberBox label={`${DESK_NAME[desk]} smallest size`} value={lo} min={0} max={hi} onChange={v => onChange([v, hi])} />
      <span>to</span>
      <NumberBox label={`${DESK_NAME[desk]} largest size`} value={hi} min={lo} max={MAX_SIZE} onChange={v => onChange([lo, v])} />
    </fieldset>
  )
}

/** Typing is free; the value is applied, inside its range, on Enter or when leaving the box. */
function NumberBox({ label, value, min, max, onChange }: { label: string; value: number; min: number; max: number; onChange: (v: number) => void }) {
  const [draft, setDraft] = useState<string | null>(null)
  const apply = () => {
    if (draft === null) return
    const v = Number(draft)
    if (draft.trim() !== '' && Number.isFinite(v)) onChange(Math.min(max, Math.max(min, Math.round(v * 100) / 100)))
    setDraft(null)
  }
  return <input type="text" inputMode="decimal" aria-label={label} value={draft ?? String(value)}
    onChange={e => setDraft(e.target.value)} onBlur={apply} onKeyDown={e => { if (e.key === 'Enter') apply() }} />
}

// ---------- KPI row ----------
function Kpis({ r }: { r: Optimised }) {
  return (
    <dl className="tiles">
      <Tile label="Revenue, best mix" value={usd(r.revenue)}
        note={`${signed(r.revenue / r.revenue_today - 1, x => pct(x))} on today’s ${usd(r.revenue_today)}`} />
      <Tile label="Return on Tier 1" value={pct(r.return_on_tier1)} note={`${pct(r.return_on_tier1_today)} today`} />
      <Tile label="Tier 1 budget" value={usdM(r.tier1_budget)} note={`${usdM(r.tier1_today)} needed today`} />
      <Tile label="One more $ of Tier 1 earns" value={`${(100 * r.tier1_shadow_price).toFixed(1)}¢`} note="a year, at the best mix" />
    </dl>
  )
}

// ---------- desk sizes: dumbbell ----------
function DeskSizes({ desks }: { desks: DeskResult[] }) {
  const tip = useTip()
  const top = Math.max(1.5, ...desks.map(d => d.upper))
  const step = top > 2 ? 1 : 0.5
  const ticks = Array.from({ length: Math.floor(top / step + 1e-9) + 1 }, (_, i) => i * step)
  const at = (x: number) => `${(100 * x) / top}%`
  return (
    <div className="rows">
      <ul className="legend">
        <li><i className="dot hollow" />Today</li>
        <li><i className="dot" />Best mix (desk’s colour)</li>
        <li><i className="range-key" />Allowed range</li>
      </ul>
      {desks.map(d => (
        <div className="row" key={d.desk} {...tip(DESK_NAME[d.desk], [
          { label: 'best mix', value: size(d.scale), colour: deskColour(d.desk) },
          { label: 'allowed', value: `${size(d.lower)} to ${size(d.upper)}` },
          { label: 'revenue', value: usd(d.revenue) },
          { label: 'revenue today', value: usd(d.revenue_today) },
        ])}>
          <span className="row-name">{DESK_NAME[d.desk]}</span>
          <span className="plot">
            {ticks.map(t => <i key={t} className="grid" style={{ left: at(t) }} />)}
            <i className="range" style={{ left: at(d.lower), width: at(d.upper - d.lower) }} />
            <i className="link" style={{ left: at(Math.min(1, d.scale)), width: at(Math.abs(d.scale - 1)), background: deskColour(d.desk) }} />
            <i className="dot hollow" style={{ left: at(1) }} />
            <i className="dot" style={{ left: at(d.scale), background: deskColour(d.desk) }} />
          </span>
          <span className="row-value">{size(d.scale)}</span>
        </div>
      ))}
      <div className="row axis" aria-hidden="true">
        <span className="row-name" />
        <span className="plot">{ticks.map(t => <span key={t} style={{ left: at(t) }}>{t}×</span>)}</span>
        <span className="row-value" />
      </div>
    </div>
  )
}

// ---------- limits: meters ----------
function Limits({ limits }: { limits: LimitResult[] }) {
  const tip = useTip()
  return (
    <div className="meters">
      {limits.map(l => {
        const today = l.used_today / l.limit_value
        const span = Math.max(1, today)                       // today's book can be over a smaller budget's limit
        const name = l.limit_name === 'RWA' ? 'Risk-weighted assets' : 'Leverage exposure'
        const perMillion = l.shadow_price * 1e6
        return (
          <div className="meter" key={l.limit_name} {...tip(name, [
            { label: 'used by the best mix', value: usd(l.used, 2), colour: INK },
            { label: 'used today', value: usd(l.used_today, 2) },
            { label: 'limit', value: usd(l.limit_value, 2) },
          ])}>
            <div className="meter-head"><span>{name}</span><strong>{pct(l.share_used, l.share_used > 0.9995 ? 0 : 1)}</strong></div>
            <div className="meter-track">
              <i className="meter-room" style={{ width: `${100 / span}%` }} />
              <i className="meter-fill" style={{ width: `${(100 * l.share_used) / span}%` }} />
              <i className="meter-today" style={{ left: `${(100 * today) / span}%` }} />
            </div>
            <p>{usd(l.used)} of {usd(l.limit_value)}. Today’s book: {pct(today)}{today > 1.0005 ? ', over the limit' : ''}.</p>
            <p>{perMillion > 0.5 ? <><strong>{usd(perMillion)}</strong> a year from $1m more room.</> : 'More room would earn nothing: this limit is not full.'}</p>
          </div>
        )
      })}
      <ul className="legend">
        <li><i className="bar-key" />Best mix</li>
        <li><i className="tick-key" />Today’s book</li>
      </ul>
    </div>
  )
}

// ---------- efficient frontier ----------
function Frontier({ points, r }: { points: FrontierPoint[]; r: Optimised }) {
  const values = [...points.map(p => p.revenue), r.revenue, r.revenue_today].map(v => v / 1e6)
  const lo = Math.floor((Math.min(...values) - 4) / 10) * 10, hi = Math.ceil((Math.max(...values) + 4) / 10) * 10
  const ticks = Array.from({ length: Math.floor((hi - lo) / 10) + 1 }, (_, i) => lo + 10 * i)
  const data = points.map(p => ({ x: 100 * p.budget_vs_today, y: p.revenue / 1e6, tier1: p.tier1_budget }))
  const chosen = 100 * r.budget_vs_today
  return (
    <>
      <ul className="legend">
        <li><i className="line-key" />Best possible</li>
        <li><i className="dot" style={{ background: INK }} />Your budget: {usd(r.revenue)}</li>
        <li><i className="dot hollow" />Today’s book: {usd(r.revenue_today)}</li>
      </ul>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data} margin={{ top: 12, right: 16, bottom: 4, left: 0 }} accessibilityLayer>
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis {...AXIS} dataKey="x" type="number" domain={[80, 120]} ticks={[80, 90, 100, 110, 120]}
            tickFormatter={x => `${x}%`} axisLine={{ stroke: 'var(--axis)' }} />
          <YAxis {...AXIS} domain={[lo, hi]} ticks={ticks} tickFormatter={y => `$${y}m`} axisLine={false} width={54} />
          <Tooltip isAnimationActive={false} cursor={{ stroke: 'var(--axis)' }} content={({ active, payload }) => {
            const p = active && payload?.[0]?.payload as (typeof data)[number] | undefined
            return p ? <TipBody title={`Budget ${p.x.toFixed(0)}% of today`} lines={[
              { label: 'best revenue', value: usd(p.y * 1e6), colour: INK },
              { label: 'Tier 1', value: usdM(p.tier1) }]} /> : null
          }} />
          <Line dataKey="y" stroke={INK} strokeWidth={2} dot={false} activeDot={{ r: 4, fill: INK, stroke: 'var(--surface)', strokeWidth: 2 }} isAnimationActive={false} />
          <ReferenceDot x={100} y={r.revenue_today / 1e6} r={5} fill="var(--surface)" stroke="var(--ink-2)" strokeWidth={2} />
          <ReferenceDot x={chosen} y={r.revenue / 1e6} r={6} fill={INK} stroke="var(--surface)" strokeWidth={2} />
        </LineChart>
      </ResponsiveContainer>
    </>
  )
}

// ---------- share of market RWA: bars either side of zero ----------
function MarketShares({ desks }: { desks: DeskResult[] }) {
  const tip = useTip()
  const lo = Math.min(0, ...desks.map(d => d.market_rwa)), hi = Math.max(0, ...desks.map(d => d.market_rwa))
  const span = hi - lo || 1
  const at = (x: number) => `${(100 * (x - lo)) / span}%`
  return (
    <div className="rows shares">
      {desks.map(d => (
        <div className="row" key={d.desk} {...tip(DESK_NAME[d.desk], [
          { label: 'best mix', value: usd(d.market_rwa, 2), colour: deskColour(d.desk) },
          { label: 'today', value: usd(d.market_rwa_today, 2) },
        ])}>
          <span className="row-name">{DESK_NAME[d.desk]}</span>
          <span className="plot">
            <i className={`bar ${d.market_rwa < 0 ? 'neg' : ''}`} style={{
              left: at(Math.min(0, d.market_rwa)), width: `${(100 * Math.abs(d.market_rwa)) / span}%`, background: deskColour(d.desk) }} />
            <i className="zero" style={{ left: at(0) }} />
          </span>
          <span className="row-value">{usd(d.market_rwa, 2)}</span>
        </div>
      ))}
    </div>
  )
}

// ---------- history: small multiples ----------
function History({ rows }: { rows: HistoryRow[] }) {
  return (
    <div className="multiples">
      {DESKS.map(d => {
        const data = rows.filter(r => r.desk === d)
        const last = data.at(-1)
        return (
          <figure key={d}>
            <figcaption><i className="swatch" style={{ background: deskColour(d) }} />{DESK_NAME[d]}<strong>{last ? size(last.scale) : ''}</strong></figcaption>
            <ResponsiveContainer width="100%" height={130}>
              <LineChart data={data} syncId="history" margin={{ top: 8, right: 8, bottom: 0, left: 0 }} accessibilityLayer>
                <CartesianGrid vertical={false} stroke="var(--grid)" />
                <XAxis {...AXIS} dataKey="as_of" tickFormatter={month} interval={0} axisLine={{ stroke: 'var(--axis)' }}
                  ticks={data.length ? [data[0].as_of, data.at(-1)!.as_of] : []} padding={{ left: 12, right: 12 }} />
                <YAxis {...AXIS} domain={[0.5, 1.5]} ticks={[0.5, 1, 1.5]} tickFormatter={y => `${y}×`} axisLine={false} width={36} />
                <ReferenceLine y={1} stroke="var(--ink-2)" strokeDasharray="6 4" strokeWidth={1.5} />
                <Tooltip isAnimationActive={false} cursor={{ stroke: 'var(--axis)' }} content={({ active, payload }) => {
                  const p = active && payload?.[0]?.payload as HistoryRow | undefined
                  return p ? <TipBody title={day(p.as_of)} lines={[
                    { label: 'best size', value: size(p.scale), colour: deskColour(d) },
                    { label: 'revenue', value: usd(p.revenue) }]} /> : null
                }} />
                <Line dataKey="scale" stroke={deskColour(d)} strokeWidth={2} dot={false} isAnimationActive={false}
                  activeDot={{ r: 4, fill: deskColour(d), stroke: 'var(--surface)', strokeWidth: 2 }} />
              </LineChart>
            </ResponsiveContainer>
          </figure>
        )
      })}
    </div>
  )
}

// ---------- the page ----------
export default function Optimiser() {
  const [s, set] = useState<Settings>(() => ({ budget: 100, version: 'diversified', bounds: defaultBounds() }))
  const limits = { version: s.version, desk_bounds: s.bounds }
  const best = useApi<Optimised>('/api/optimise', { ...limits, tier1_budget_vs_today: s.budget / 100 }, 120)
  const front = useApi<{ version: Version; points: FrontierPoint[] }>('/api/frontier', limits, 120)
  const past = useApi<{ rows: HistoryRow[] }>('/api/page4/p4_history')

  const r = best.data
  const desks = useMemo(() => (r ? inDeskOrder(r.desks) : []), [r])
  const history = useMemo(() => (past.data?.rows ?? []).filter(x => x.version === s.version), [past.data, s.version])
  const stale = best.loading || !!best.error
  const offline = best.error === 'offline' || past.error === 'offline'
  const named = (rows: { desk: Desk }[]) => rows.map(x => ({ ...x, desk: DESK_NAME[x.desk] })) as unknown as Row[]

  return (
    <>
      <div className={`intro ${r && stale ? 'stale' : ''}`} aria-live="polite">
        <h1>{r ? headline(r) : 'Finding the best mix of desks'}</h1>
        <p>{r ? moves(r) : ' '}</p>
      </div>
      <Controls s={s} set={set} reset={() => set({ budget: 100, version: 'diversified', bounds: defaultBounds() })} />
      {offline ? <p className="message" role="alert">The data server is not answering. Start it with <code>python run_api.py</code>, then reload this page.</p>
        : best.error && <p className="message" role="alert">{best.error} Raise the budget or lower a desk’s smallest size. The figures on this page are still for the last settings that worked.</p>}

      {r && (
        <>
          <div className={stale ? 'stale' : ''}><Kpis r={r} /></div>
          <div className="grid-2 wide-left">
            <Card title="Desk sizes" subtitle="Multiple of today’s size" stale={stale} file="desk_sizes" rows={named(desks)} columns={[
              { key: 'desk', label: 'Desk' }, { key: 'scale', label: 'Best size', show: size },
              { key: 'lower', label: 'Smallest', show: size }, { key: 'upper', label: 'Largest', show: size },
              { key: 'revenue_today', label: 'Revenue today', show: (x: number) => usd(x) }, { key: 'revenue', label: 'Revenue', show: (x: number) => usd(x) },
              { key: 'leverage_exposure', label: 'Leverage', show: (x: number) => usd(x) }]}>
              <DeskSizes desks={desks} />
            </Card>
            <Card title="Limits used" subtitle="Share of what the Tier 1 budget allows" stale={stale} file="limits" rows={r.limits as unknown as Row[]} columns={[
              { key: 'limit_name', label: 'Limit' }, { key: 'used_today', label: 'Used today', show: (x: number) => usd(x, 2) },
              { key: 'used', label: 'Best mix', show: (x: number) => usd(x, 2) }, { key: 'limit_value', label: 'Limit value', show: (x: number) => usd(x, 2) },
              { key: 'shadow_price', label: '$1m more earns', show: (x: number) => usd(x * 1e6) }]}>
              <Limits limits={r.limits} />
            </Card>
          </div>
          <div className="grid-2">
            <Card title="Efficient frontier" subtitle="Most revenue a year at each Tier 1 budget" stale={front.loading || stale} file="efficient_frontier"
              rows={(front.data?.points ?? []) as unknown as Row[]} columns={[
                { key: 'budget_vs_today', label: 'Budget', show: (x: number) => pct(x, 0) },
                { key: 'tier1_budget', label: 'Tier 1', show: usdM }, { key: 'revenue', label: 'Best revenue', show: (x: number) => usd(x) }]}>
              <Frontier points={front.data?.points ?? []} r={r} />
            </Card>
            <Card title="Share of market RWA" stale={stale} file="market_rwa_shares"
              subtitle={r.version === 'linear' ? 'Each desk’s own charge, at the best mix' : 'Each desk’s part of the firm-wide charge, at the best mix'}
              rows={named(desks)} columns={[{ key: 'desk', label: 'Desk' },
                { key: 'market_rwa_today', label: 'Today', show: (x: number) => usd(x, 2) }, { key: 'market_rwa', label: 'Best mix', show: (x: number) => usd(x, 2) }]}>
              <MarketShares desks={desks} />
            </Card>
          </div>
        </>
      )}
      {past.data && (
        <Card title="Best desk sizes, month by month" file="best_sizes_history" rows={named(history)}
          subtitle="Multiple of each month’s own size, with that month’s capital and the standard 0.5× to 1.5× desk limits. Only the market risk setting above changes this chart."
          columns={[{ key: 'as_of', label: 'Date', show: day }, { key: 'desk', label: 'Desk' },
            { key: 'scale', label: 'Best size', show: size }, { key: 'revenue', label: 'Revenue', show: (x: number) => usd(x) }]}>
          <History rows={history} />
        </Card>
      )}
      <footer>
        Simulated bank, real market data. Desk revenues are assumed and grow in line with size. The FX desk is unhedged, which overstates its market risk. Market risk covers FRTB delta only.
      </footer>
    </>
  )
}
