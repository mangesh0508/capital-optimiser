import { useMemo, useState, type CSSProperties } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi } from '../api'
import { DESKS, DESK_NAME, deskColour, type Desk } from '../desks'
import { day, month, pct, usd, usdBig, usdM, type Row } from '../format'
import { Bars, Waterfall } from '../parts/Bars'
import { Card } from '../parts/Card'
import { Tile } from '../parts/Tile'
import { TipBody, useTip } from '../parts/Tip'
import {
  CREDIT_COLUMNS, MARKET_COLUMNS, clientKind, headline, heatRows, productName, shares,
  type Client, type HeatRow, type Kpis, type LeveragePart, type Margin, type MarketRwa, type MonthRow, type Scope,
  type SourceRwa, type Step, type TradeRow,
} from './capitalData'

const FOCUS = 'var(--focus)'                    // ink for the firm, the desk's own colour when one desk is chosen
const asRows = (x: unknown[]) => x as Row[]
const money = (x: number) => usd(x)
const named = <T extends { desk: Desk }>(xs: T[]) => asRows(xs.map(x => ({ ...x, desk: DESK_NAME[x.desk] })))

// ---------- from trade values to EAD ----------
const STAGE: Record<number, string> = {
  1: 'Trades worth more than zero', 2: 'Netting', 3: 'Collateral and margin terms', 4: 'Replacement cost',
  5: 'Potential future exposure', 6: 'Basel factor (× 1.4)', 7: 'Exposure at default',
}

// ---------- effect of margining: dumbbell ----------
function MarginEffect({ rows }: { rows: Margin[] }) {
  const tip = useTip()
  const hi = Math.max(...rows.map(r => Math.max(r.ead, r.ead_if_unmargined)), 1)
  const at = (x: number) => `${(100 * x) / hi}%`
  return (
    <div className="rows">
      <ul className="legend">
        <li><i className="dot hollow" />If nobody posted margin</li>
        <li><i className="dot" style={{ background: FOCUS }} />Actual</li>
      </ul>
      {rows.map(r => (
        <div className="row" key={r.agreement} {...tip(`${r.agreement} agreements`, [
          { label: 'actual', value: usd(r.ead) }, { label: 'if nobody posted margin', value: usd(r.ead_if_unmargined) },
          { label: 'agreements', value: String(r.netting_sets) }, { label: 'held at the unmargined figure by Basel’s cap', value: String(r.capped_sets) }])}>
          <span className="row-name">{r.agreement}</span>
          <span className="plot">
            <i className="grid" style={{ left: 0, width: '100%', height: 1, top: '50%' }} />
            <i className="link" style={{ left: at(Math.min(r.ead, r.ead_if_unmargined)), width: at(Math.abs(r.ead_if_unmargined - r.ead)), background: FOCUS }} />
            <i className="dot hollow" style={{ left: at(r.ead_if_unmargined) }} />
            <i className="dot small" style={{ left: at(r.ead), background: FOCUS }} />
          </span>
          <span className="row-value">{usd(r.ead)}</span>
        </div>
      ))}
    </div>
  )
}

// ---------- where RWA comes from: heat table ----------
const HEAT_NAME = { FIRM: 'Whole firm', OFFSET: 'Desks offset each other' }
function HeatTable({ rows }: { rows: HeatRow[] }) {
  const desks = rows.filter(r => r.desk !== 'FIRM' && r.desk !== 'OFFSET')
  const top = Math.max(...desks.flatMap(r => r.cells), 1), widest = Math.max(...desks.map(r => r.total), 1)
  const whole = (x: number) => (Math.abs(x) < 5e5 ? '–' : Math.round(x / 1e6).toLocaleString('en-US').replace('-', '−'))
  return (
    <div className="table-scroll heat" tabIndex={0} role="region" aria-label="RWA by desk and source, table">
      <table>
        <thead>
          <tr><td /><th colSpan={3} scope="colgroup">Credit RWA</th><th colSpan={4} scope="colgroup">Market RWA</th><td /></tr>
          <tr><th scope="col">Desk</th>{[...CREDIT_COLUMNS, ...MARKET_COLUMNS].map(([k, label], i) => <th scope="col" className="num" key={`${k}${i}`}>{label}</th>)}<th scope="col" className="num">Total</th></tr>
        </thead>
        <tbody>
          {rows.map(r => {
            const desk = r.desk === 'FIRM' || r.desk === 'OFFSET' ? null : r.desk
            return (
              <tr key={r.desk} className={desk ? '' : r.desk.toLowerCase()}>
                <th scope="row">{desk && <i className="swatch" style={{ background: deskColour(desk) }} />}{desk ? DESK_NAME[desk] : HEAT_NAME[r.desk as 'FIRM']}</th>
                {r.cells.map((x, i) => (
                  <td key={i} className="num" style={desk && x > 5e5 ? { background: `color-mix(in srgb, var(--ink) ${(4 + (32 * x) / top).toFixed(1)}%, var(--surface))` } : undefined}>{whole(x)}</td>
                ))}
                <td className="num heat-total">
                  {desk && <i style={{ width: `${(70 * r.total) / widest}%`, background: deskColour(desk) }} />}
                  <strong>{whole(r.total)}</strong>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

// ---------- top clients: click one to see its trades ----------
function Clients({ rows, chosen, choose }: { rows: Client[]; chosen: string | null; choose: (id: string | null) => void }) {
  const tip = useTip()
  const hi = Math.max(...rows.map(r => r.ead), 1)
  return (
    <div className="rows bars clients">
      {rows.map(r => {
        const on = chosen === r.counterparty_id
        return (
          <button type="button" className="row" key={r.counterparty_id} {...tip(`${r.counterparty_id}, ${clientKind(r)}`, [
            { label: 'EAD', value: usd(r.ead) }, { label: 'replacement cost', value: usd(r.replacement_cost) },
            { label: 'of the total, with the clients above', value: pct(r.cumulative_share, 0) }])}
            role={undefined} tabIndex={undefined} aria-pressed={on} onClick={() => choose(on ? null : r.counterparty_id)}>
            <span className="row-name">{r.counterparty_id} <small>{r.rating === 'NR' ? 'not rated' : r.rating}</small></span>
            <span className="plot"><i className="bar" style={{ left: 0, width: `${(100 * r.ead) / hi}%`, background: FOCUS }} /><i className="zero" style={{ left: 0 }} /></span>
            <span className="row-value">{usd(r.ead)}</span>
          </button>
        )
      })}
    </div>
  )
}

function ClientDetail({ id, scope, asOf, today, close }: { id: string; scope: Scope; asOf: string; today: string; close: () => void }) {
  const q = useApi<{ rows: TradeRow[] }>(`/api/page3/p3_client_trades?counterparty_id=${id}`)
  const trades = useMemo(() => (q.data?.rows ?? []).filter(t => scope === 'ALL' || t.desk === scope)
    .sort((a, b) => Math.abs(b.effective_notional) - Math.abs(a.effective_notional)), [q.data, scope])
  const sets = useMemo(() => DESKS.flatMap(d => {
    const own = trades.filter(t => t.desk === d)
    return own.length ? [{ ...own[0], count: own.length, net: own.reduce((s, t) => s + t.value, 0) }] : []
  }), [trades])
  const file = trades.map(t => ({ ...t, is_margined: String(t.is_margined) }))
  return (
    <Card title={`${id}: agreements and trades`} file={`${id}_trades`} rows={asRows(file)} columns={[]} stale={q.loading} close={close}
      subtitle={asOf === today ? `As SA-CCR sees them on ${day(today)}`
        : `Trade detail is kept only for ${day(today)}, so these figures differ from the ${day(asOf)} charts`}>
      {q.error ? <p className="empty">{q.error === 'offline' ? 'The data server is not answering.' : q.error}</p>
        : !q.loading && !trades.length ? <p className="empty">{id} has no {scope === 'ALL' ? '' : `${DESK_NAME[scope]} `}derivatives on {day(today)}.</p>
        : trades.length > 0 && <>
          <div className="table-scroll">
            <table>
              <thead><tr><th scope="col">Agreement</th><th scope="col">Margined</th>{['Trades', 'Net value', 'Replacement cost', 'Future exposure', 'EAD'].map(h => <th scope="col" className="num" key={h}>{h}</th>)}</tr></thead>
              <tbody>{sets.map(s => (
                <tr key={s.netting_set_id}>
                  <th scope="row"><i className="swatch" style={{ background: deskColour(s.desk) }} />{DESK_NAME[s.desk]}</th><td>{s.is_margined ? 'Yes' : 'No'}</td>
                  <td className="num">{s.count}</td>{[s.net, s.set_replacement_cost, s.set_pfe, s.set_ead].map((x, i) => <td className="num" key={i}>{usd(x)}</td>)}
                </tr>))}
              </tbody>
            </table>
          </div>
          <h3>{trades.length} trades, largest effective notional first</h3>
          <div className="table-scroll" tabIndex={0} role="region" aria-label={`${id} trades`}>
            <table>
              <thead><tr><th scope="col">Trade</th><th scope="col">Product</th>{['Notional', 'Value', 'Delta', 'Maturity factor', 'Effective notional'].map(h => <th scope="col" className="num" key={h}>{h}</th>)}</tr></thead>
              <tbody>{trades.map(t => (
                <tr key={t.trade_id}>
                  <td>{t.trade_id}</td><td>{productName(t.product)}</td><td className="num">{usd(t.notional)}</td><td className="num">{usd(t.value, 2)}</td>
                  <td className="num">{t.delta.toFixed(2).replace('-', '−')}</td><td className="num">{t.maturity_factor.toFixed(2)}</td><td className="num">{usd(t.effective_notional)}</td>
                </tr>))}
              </tbody>
            </table>
          </div>
        </>}
    </Card>
  )
}

// ---------- month by month ----------
const AXIS = { tick: { fill: 'var(--ink-2)', fontSize: 12 }, tickLine: false } as const
function Trend({ rows, field, desks, asOf }: { rows: MonthRow[]; field: 'rwa' | 'leverage_exposure'; desks: Desk[]; asOf: string }) {
  const data = useMemo(() => {
    const months = new Map<string, Record<string, string | number>>()
    for (const r of rows) months.set(r.as_of, { ...(months.get(r.as_of) ?? { as_of: r.as_of }), [r.desk]: r[field] })
    return [...months.values()]
  }, [rows, field])
  return (
    <>
      <ul className="legend">{desks.map(d => <li key={d}><i className="line-key" style={{ background: deskColour(d) }} />{DESK_NAME[d]}</li>)}</ul>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data} syncId="capital" margin={{ top: 8, right: 16, bottom: 4, left: 0 }} accessibilityLayer>
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis {...AXIS} dataKey="as_of" tickFormatter={month} axisLine={{ stroke: 'var(--axis)' }} minTickGap={28} padding={{ left: 8, right: 8 }} />
          <YAxis {...AXIS} domain={[0, 'auto']} tickFormatter={y => (y ? `$${+(y / 1e9).toFixed(2)}bn` : '0')} axisLine={false} width={58} />
          {asOf && <ReferenceLine x={asOf} stroke="var(--axis)" />}
          <Tooltip isAnimationActive={false} cursor={{ stroke: 'var(--ink-2)' }} content={({ active, payload }) => {
            const p = active && payload?.[0]?.payload as Record<string, number & string> | undefined
            return p ? <TipBody title={day(p.as_of)} lines={desks.map(d => ({ label: DESK_NAME[d], value: usdBig(p[d]), colour: deskColour(d) }))} /> : null
          }} />
          {desks.map(d => <Line key={d} dataKey={d} stroke={deskColour(d)} strokeWidth={2} dot={false} isAnimationActive={false}
            activeDot={{ r: 4, fill: deskColour(d), stroke: 'var(--surface)', strokeWidth: 2 }} />)}
        </LineChart>
      </ResponsiveContainer>
    </>
  )
}

// ---------- the page ----------
export default function Capital() {
  const [scope, setScope] = useState<Scope>('ALL')
  const [picked, setPicked] = useState<string | null>(null)
  const [client, setClient] = useState<string | null>(null)
  const meta = useApi<{ as_of: string; dates: string[] }>('/api/meta')
  const today = meta.data?.as_of ?? '', asOf = picked ?? today
  const at = `${picked ? `as_of=${picked}` : ''}`
  const both = `?desk=${scope}${at && `&${at}`}`

  const kpis = useApi<{ rows: Kpis[] }>(`/api/page3/p3_kpis${both}`)
  const steps = useApi<{ rows: Step[] }>(`/api/page3/p3_waterfall${both}`)
  const margin = useApi<{ rows: Margin[] }>(`/api/page3/p3_margin${both}`)
  const clients = useApi<{ rows: Client[] }>(`/api/page3/p3_top_clients${both}`)
  const credit = useApi<{ rows: SourceRwa[] }>(`/api/page3/p3_rwa_by_desk${both}`)
  const market = useApi<{ rows: MarketRwa[] }>(`/api/page3/p3_market_heatmap${at && `?${at}`}`)
  const lev = useApi<{ rows: LeveragePart[] }>(`/api/page3/p3_leverage${both}`)
  const history = useApi<{ rows: MonthRow[] }>('/api/page3/p3_history')

  const all = [meta, kpis, steps, margin, clients, credit, market, lev, history]
  const stale = all.some(q => q.loading)                          // one flag, so the page changes as a whole
  const failed = all.some(q => q.error)
  const ready = all.every(q => q.data)
  const k = kpis.data?.rows[0]
  const desks = DESKS.filter(d => scope === 'ALL' || d === scope)
  const months = history.data?.rows ?? []
  const heat = useMemo(() => (credit.data && market.data ? heatRows(credit.data.rows, market.data.rows, scope) : []), [credit.data, market.data, scope])
  const parts = lev.data?.rows ?? [], top = clients.data?.rows ?? []
  const noDerivatives = <p className="empty">Repo has no derivatives, so there is nothing to show here. Its exposure is in the RWA and leverage charts.</p>
  const partName = (p: LeveragePart) => (p.component.startsWith('Repo') || scope !== 'ALL' ? p.component : `${p.component}, ${DESK_NAME[p.desk]}`)
  const needs = k ? [
    { limit: 'RWA', exposure: k.rwa, ratio: 0.085, tier1: k.tier1_for_rwa },
    { limit: 'Leverage', exposure: k.leverage_exposure, ratio: 0.03, tier1: k.tier1_for_leverage }] : []

  return (
    <div className="page" style={{ '--focus': scope === 'ALL' ? 'var(--ink)' : deskColour(scope) } as CSSProperties}>
      <div className={`intro ${k && stale ? 'stale' : ''}`} aria-live="polite">
        <h1>{k ? headline(k) : 'Exposure and capital'}</h1>
        <p>{ready ? shares(scope, months.filter(r => r.as_of === asOf)) : ' '}</p>
      </div>
      <section className="controls filters" aria-label="Filters">
        <label>Date
          <select value={asOf} onChange={e => setPicked(e.target.value)}>
            {[...(meta.data?.dates ?? [])].reverse().map(d => <option key={d} value={d}>{day(d)}</option>)}
          </select>
        </label>
        <label>Desk
          <select value={scope} onChange={e => setScope(e.target.value as Scope)}>
            <option value="ALL">Whole firm</option>
            {DESKS.map(d => <option key={d} value={d}>{DESK_NAME[d]}</option>)}
          </select>
        </label>
      </section>
      {failed && <p className="message" role="alert">The data server is not answering. Start it with <code>python run_api.py</code>, then reload this page.</p>}

      {ready && k && <>
        <dl className={`tiles ${stale ? 'stale' : ''}`}>
          <Tile label="Tier 1 needed" value={usdM(Math.max(k.tier1_for_rwa, k.tier1_for_leverage))} note={`set by ${k.binding_limit === 'RWA' ? 'RWA' : 'leverage'}`} />
          <Tile label="Risk-weighted assets" value={usdBig(k.rwa)} note={`${usdBig(k.credit_rwa)} credit, ${usdBig(k.market_rwa)} market`} />
          <Tile label="Leverage exposure" value={usdBig(k.leverage_exposure)} note={`${(k.leverage_exposure / k.rwa).toFixed(1)} times RWA`} />
          <Tile label="Exposure at default" value={usdBig(k.ead)} note={k.ead ? 'derivatives, all clients' : 'no derivatives'} />
        </dl>

        <div className="grid-2 wide-left">
          <Card title="From trade values to exposure" subtitle="What clients could owe if they defaulted, under SA-CCR" stale={stale} file="exposure_waterfall"
            rows={asRows(steps.data!.rows)} columns={[{ key: 'stage', label: 'Step' }, { key: 'amount', label: 'Amount', show: money }, { key: 'running_total', label: 'Running total', show: money }]}>
            {steps.data!.rows.length ? <Waterfall steps={steps.data!.rows.map(s => ({ ...s, stage: STAGE[s.step] }))} show={money} /> : noDerivatives}
          </Card>
          <div className="stack">
            <Card title="Tier 1 each limit needs" subtitle="The larger one sets the capital" stale={stale} file="tier1_needs" rows={asRows(needs)} columns={[
              { key: 'limit', label: 'Limit' }, { key: 'exposure', label: 'Exposure', show: (x: number) => usdBig(x) },
              { key: 'ratio', label: 'Minimum', show: (x: number) => pct(x) }, { key: 'tier1', label: 'Tier 1', show: usdM }]}>
              <Bars rows={needs.map(n => ({ key: n.limit, name: n.limit, value: n.tier1, colour: FOCUS, show: usdM,
                tip: [{ label: 'Tier 1 needed', value: usdM(n.tier1) }, { label: `of ${usdBig(n.exposure)}`, value: pct(n.ratio) }] }))} />
            </Card>
            <Card title="What margining saves" subtitle="Exposure by type of client agreement" stale={stale} file="margin_effect" rows={asRows(margin.data!.rows)} columns={[
              { key: 'agreement', label: 'Agreement' }, { key: 'netting_sets', label: 'Count' }, { key: 'ead_if_unmargined', label: 'If no margin', show: money },
              { key: 'ead', label: 'Actual', show: money }, { key: 'capped_sets', label: 'Capped' }]}>
              {margin.data!.rows.length ? <MarginEffect rows={margin.data!.rows} /> : noDerivatives}
            </Card>
          </div>
        </div>

        <Card title="Where RWA comes from" file="rwa_by_desk_and_source" stale={stale} columns={[]}
          subtitle={scope === 'ALL' ? 'USD m. Stronger shading means more RWA. The firm needs less than its desks added up, because some of their market risks cancel out' : 'USD m. Stronger shading means more RWA'}
          rows={asRows(heat.map(r => ({ desk: r.desk, ...Object.fromEntries([...CREDIT_COLUMNS, ...MARKET_COLUMNS].map(([key], i) => [i < 3 ? `credit_${key.toLowerCase()}` : `market_${key.toLowerCase()}`, r.cells[i]])), total: r.total })))}>
          <HeatTable rows={heat} />
        </Card>

        <div className="grid-2">
          <Card title="Leverage exposure" subtitle="By component, largest first" stale={stale} file="leverage_components" rows={named(parts)} columns={[
            { key: 'component', label: 'Component' }, { key: 'desk', label: 'Desk' }, { key: 'exposure', label: 'Exposure', show: (x: number) => usdBig(x) },
            { key: 'share_of_total', label: 'Share', show: (x: number) => pct(x) }, { key: 'rule', label: 'Basel rule' }]}>
            <Bars rows={parts.map(p => ({ key: p.component + p.desk, name: partName(p), value: p.exposure, colour: deskColour(p.desk), show: x => usdBig(x),
              tip: [{ label: 'exposure', value: usdBig(p.exposure) }, { label: scope === 'ALL' ? 'of the firm' : 'of the desk', value: pct(p.share_of_total) }, { label: 'Basel rule', value: p.rule }] }))} />
          </Card>
          <Card title="Largest client exposures" stale={stale} file="top_clients" rows={asRows(top)}
            subtitle={top.length ? `These ${top.length} hold ${pct(top.at(-1)!.cumulative_share, 0)} of ${scope === 'ALL' ? 'all' : 'the desk’s'} exposure. Select one to see its trades` : 'Exposure at default by client'} columns={[
              { key: 'rank', label: 'Rank' }, { key: 'counterparty_id', label: 'Client' }, { key: 'counterparty_type', label: 'Type' }, { key: 'rating', label: 'Rating' },
              { key: 'ead', label: 'EAD', show: money }, { key: 'cumulative_share', label: 'Cumulative', show: (x: number) => pct(x) }]}>
            {top.length ? <Clients rows={top} chosen={client} choose={setClient} /> : noDerivatives}
          </Card>
        </div>
        {client && <ClientDetail key={client} id={client} scope={scope} asOf={asOf} today={today} close={() => setClient(null)} />}

        <div className="grid-2">
          {([['rwa', 'RWA by desk, month by month', 'Each desk’s own charge, before desks offset each other'],
            ['leverage_exposure', 'Leverage exposure by desk, month by month', 'The grey line marks the chosen date']] as const).map(([field, title, subtitle]) => (
            <Card key={field} title={title} subtitle={subtitle} file={`${field}_history`} rows={named(months.filter(r => desks.includes(r.desk)).map(r => ({ as_of: r.as_of, desk: r.desk, [field]: r[field] })))}
              columns={[{ key: 'as_of', label: 'Date', show: day }, { key: 'desk', label: 'Desk' }, { key: field, label: field === 'rwa' ? 'RWA' : 'Leverage', show: (x: number) => usdBig(x) }]}>
              <Trend rows={months} field={field} desks={desks} asOf={asOf} />
            </Card>
          ))}
        </div>
      </>}
      <footer>
        Simulated bank, real market data. Exposure at default covers derivatives; repo and loan commitments enter through RWA and leverage. Market risk covers FRTB delta only, and the FX desk is unhedged, which overstates its share.
      </footer>
    </div>
  )
}
