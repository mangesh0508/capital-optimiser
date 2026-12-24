import { useMemo, useState, type CSSProperties } from 'react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { OFFLINE, useApi } from '../api'
import { DESKS, DESK_NAME, deskColour, type Desk } from '../desks'
import { day, month, pct, signed, usd, whole, type Row } from '../format'
import { Bars } from '../parts/Bars'
import { Card } from '../parts/Card'
import { Tile } from '../parts/Tile'
import { TipBody, useTip } from '../parts/Tip'
import { productName, type Scope } from './capitalData'
import {
  CURRENCIES, SERIES, curveTicks, headline, ladder, seriesName, shareTicks, tenorName, tracks, yieldMoves,
  type BookMonth, type BookRow, type Bucket, type CurvePoint, type MarketPoint,
} from './marketData'

const FOCUS = 'var(--focus)', OTHERS = 'var(--quiet)'
const AXIS = { tick: { fill: 'var(--ink-2)', fontSize: 12 }, tickLine: false } as const
const asRows = (x: unknown[]) => x as Row[]
const money = (x: number) => usd(x)
const DeskKeys = ({ desks }: { desks: Desk[] }) => (
  <ul className="legend">{desks.map(d => <li key={d}><i className="swatch" style={{ background: deskColour(d), margin: 0 }} />{DESK_NAME[d]}</li>)}</ul>
)

// ---------- the book by product: notional, and net value either side of zero ----------
function Book({ rows, desks }: { rows: BookRow[]; desks: Desk[] }) {
  const tip = useTip()
  const top = Math.max(...rows.map(r => r.notional_usd), 1)
  const lo = Math.min(0, ...rows.map(r => r.value_usd)), hi = Math.max(1, ...rows.map(r => r.value_usd))
  const at = (x: number) => (100 * (x - lo)) / (hi - lo)
  return (
    <div className="rows book">
      <DeskKeys desks={desks} />
      <div className="row head" aria-hidden="true"><span className="row-name" /><span>Notional</span><span /><span>Net value</span><span /></div>
      {rows.map(r => (
        <div className="row" key={r.product} {...tip(`${productName(r.product)}, ${DESK_NAME[r.desk]}`, [
          { label: 'notional', value: usd(r.notional_usd) }, { label: 'net value', value: usd(r.value_usd) },
          { label: 'trades', value: whole(r.trades) }, { label: 'revenue a year', value: usd(r.annual_revenue_usd) }])}>
          <span className="row-name">{productName(r.product)}</span>
          <span className="plot"><i className="bar" style={{ left: 0, width: `${(100 * r.notional_usd) / top}%`, background: deskColour(r.desk) }} /><i className="zero" style={{ left: 0 }} /></span>
          <span className="row-value">{usd(r.notional_usd)}</span>
          <span className="plot">
            <i className={`bar ${r.value_usd < 0 ? 'neg' : ''}`} style={{ left: `${at(Math.min(0, r.value_usd))}%`, width: `${at(Math.abs(r.value_usd)) - at(0)}%`, background: deskColour(r.desk) }} />
            <i className="zero" style={{ left: `${at(0)}%` }} />
          </span>
          <span className="row-value">{usd(r.value_usd)}</span>
        </div>
      ))}
    </div>
  )
}

// ---------- book size month by month ----------
function BookHistory({ rows, desks, asOf }: { rows: BookMonth[]; desks: Desk[]; asOf: string }) {
  const data = useMemo(() => {
    const months = new Map<string, Record<string, string | number>>()
    for (const r of rows) months.set(r.as_of, { ...(months.get(r.as_of) ?? { as_of: r.as_of }), [r.desk]: r.notional_usd })
    return [...months.values()]
  }, [rows])
  return (
    <>
      <DeskKeys desks={desks} />
      <ResponsiveContainer width="100%" height={250}>
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: 0 }} accessibilityLayer>
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis {...AXIS} dataKey="as_of" tickFormatter={month} axisLine={{ stroke: 'var(--axis)' }} minTickGap={28} />
          <YAxis {...AXIS} tickFormatter={y => (y ? `$${+(y / 1e9).toFixed(1)}bn` : '0')} axisLine={false} width={58} />
          <Tooltip isAnimationActive={false} cursor={{ fill: 'var(--wash)' }} content={({ active, payload }) => {
            const p = active && payload?.[0]?.payload as Record<string, number & string> | undefined
            if (!p) return null
            const lines = desks.map(d => ({ label: DESK_NAME[d], value: usd(p[d]), colour: deskColour(d) }))
            const total = { label: 'in total', value: usd(desks.reduce((s, d) => s + p[d], 0)) }
            return <TipBody title={`${day(p.as_of)}${p.as_of === asOf ? ', the chosen date' : ''}`} lines={desks.length > 1 ? [...lines, total] : lines} />
          }} />
          {desks.map((d, i) => <Bar key={d} dataKey={d} stackId="book" fill={deskColour(d)} stroke="var(--surface)" strokeWidth={1} maxBarSize={24}
            radius={i === desks.length - 1 ? [4, 4, 0, 0] : 0} isAnimationActive={false} />)}
        </BarChart>
      </ResponsiveContainer>
    </>
  )
}

// ---------- yield curves: one small chart per currency, same axes ----------
const CURVE_NAME = { USD: 'US dollar', EUR: 'Euro', JPY: 'Japanese yen' }
function Curves({ rows }: { rows: CurvePoint[] }) {
  const ticks = curveTicks(rows)
  return (
    <>
      <ul className="legend"><li><i className="line-key" />Chosen date</li><li><i className="line-key" style={{ background: OTHERS }} />A year earlier</li></ul>
      <div className="multiples three">
        {CURRENCIES.map(c => {
          const own = rows.filter(r => r.currency === c), ten = own.find(r => r.tenor_years === 10)
          return (
            <figure key={c}>
              <figcaption>{CURVE_NAME[c]}<strong>{ten?.rate != null ? `${pct(ten.rate, 2)} at 10 years` : ''}</strong></figcaption>
              <ResponsiveContainer width="100%" height={210}>
                <LineChart data={own} margin={{ top: 10, right: 10, bottom: 0, left: 0 }} accessibilityLayer>
                  <CartesianGrid vertical={false} stroke="var(--grid)" />
                  <XAxis {...AXIS} dataKey="tenor_years" type="number" domain={[0, 40]} ticks={[0, 10, 20, 30, 40]} tickFormatter={x => (x ? `${x}y` : '0')} axisLine={{ stroke: 'var(--axis)' }} />
                  <YAxis {...AXIS} domain={[ticks[0], ticks.at(-1)!]} ticks={ticks} tickFormatter={y => pct(y, 0)} axisLine={false} width={40} />
                  <Tooltip isAnimationActive={false} cursor={{ stroke: 'var(--ink-2)' }} content={({ active, payload }) => {
                    const p = active && payload?.[0]?.payload as CurvePoint | undefined
                    if (!p) return null
                    const show = (x: number | null) => (x === null ? 'no value' : pct(x, 2))
                    return <TipBody title={`${c}, ${tenorName(p.tenor_years)}`} lines={[
                      { label: day(p.date), value: show(p.rate), colour: 'var(--ink)' }, { label: day(p.date_year_ago), value: show(p.rate_year_ago), colour: OTHERS }]} />
                  }} />
                  <Line dataKey="rate_year_ago" stroke={OTHERS} strokeWidth={2} dot={false} isAnimationActive={false} activeDot={{ r: 4, fill: OTHERS, stroke: 'var(--surface)', strokeWidth: 2 }} />
                  <Line dataKey="rate" stroke="var(--ink)" strokeWidth={2} dot={false} isAnimationActive={false} activeDot={{ r: 4, fill: 'var(--ink)', stroke: 'var(--surface)', strokeWidth: 2 }} />
                </LineChart>
              </ResponsiveContainer>
            </figure>
          )
        })}
      </div>
    </>
  )
}

// ---------- one market series against the others of its kind ----------
const YEARS = Array.from({ length: 7 }, (_, i) => Date.UTC(2020 + i, 0, 1))
function Market({ rows, chosen, field, asOf }: { rows: MarketPoint[]; chosen: string; field: 'index_level' | 'volatility'; asOf: string }) {
  const { kind, keys, data } = useMemo(() => tracks(rows, chosen, field), [rows, chosen, field])
  const show = (x: number) => (field === 'volatility' ? pct(x) : x.toFixed(1)), top = keys.at(-1)!
  const ticks = useMemo(() => (field === 'volatility' ? shareTicks(Math.max(0, ...data.flatMap(p => keys.map(k => Number(p[k] ?? 0))))) : undefined), [data, keys, field])
  return (
    <>
      <ul className="legend">
        <li><i className="line-key" />{seriesName(chosen)}</li>
        <li><i className="line-key" style={{ background: OTHERS }} />{kind === 'FX' ? 'The other exchange rates' : 'The other shares and indices'}</li>
      </ul>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data} syncId="market" syncMethod="value" margin={{ top: 8, right: 12, bottom: 4, left: 0 }} accessibilityLayer>
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis {...AXIS} dataKey="t" type="number" domain={[YEARS[0], Date.parse(asOf)]} ticks={YEARS} tickFormatter={t => String(new Date(t).getUTCFullYear())} axisLine={{ stroke: 'var(--axis)' }} />
          <YAxis {...AXIS} domain={ticks ? [0, ticks.at(-1)!] : ['auto', 'auto']} ticks={ticks} tickFormatter={y => (field === 'volatility' ? pct(y, 0) : String(y))} axisLine={false} width={44} />
          {field === 'index_level' && <ReferenceLine y={100} stroke="var(--ink-2)" strokeDasharray="6 4" />}
          <Tooltip isAnimationActive={false} cursor={{ stroke: 'var(--ink-2)' }} content={({ active, payload }) => {
            const p = active && payload?.[0]?.payload as Record<string, number & string> | undefined
            if (!p || p[top] === undefined) return null
            return <TipBody title={day(p.date)} lines={[{ label: seriesName(chosen), value: show(p[top]), colour: 'var(--ink)' },
              ...(field === 'index_level' ? [{ label: 'since January 2020', value: signed(p[top] / 100 - 1, pct) }] : [])]} />
          }} />
          {keys.map(k => <Line key={k} dataKey={k} stroke={k === top ? 'var(--ink)' : OTHERS} strokeWidth={k === top ? 2 : 1} dot={false} connectNulls isAnimationActive={false}
            activeDot={k === top ? { r: 4, fill: 'var(--ink)', stroke: 'var(--surface)', strokeWidth: 2 } : false} />)}
        </LineChart>
      </ResponsiveContainer>
    </>
  )
}

// ---------- the page ----------
export default function MarketAndBook() {
  const [scope, setScope] = useState<Scope>('ALL')
  const [picked, setPicked] = useState<string | null>(null)
  const [chosen, setChosen] = useState('USDJPY')
  const meta = useApi<{ as_of: string; dates: string[]; public: boolean }>('/api/meta')
  const today = meta.data?.as_of ?? '', asOf = picked ?? today
  const at = picked ? `as_of=${picked}` : ''

  const book = useApi<{ rows: BookRow[] }>(`/api/page2/p2_book?desk=${scope}${at && `&${at}`}`)
  const rungs = useApi<{ rows: Bucket[] }>(`/api/page2/p2_maturity?desk=${scope}`)
  const history = useApi<{ rows: BookMonth[] }>('/api/page2/p2_book_history')
  const curves = useApi<{ rows: CurvePoint[] }>(`/api/page2/p2_curves${at && `?${at}`}`)
  const index = useApi<{ rows: MarketPoint[] }>('/api/page2/p2_indexed')
  const vol = useApi<{ rows: MarketPoint[] }>('/api/page2/p2_volatility')

  const all = [meta, book, rungs, history, curves, index, vol]
  const stale = all.some(q => q.loading), ready = all.every(q => q.data)
  const desks = DESKS.filter(d => scope === 'ALL' || d === scope)
  const months = history.data?.rows ?? [], now = months.filter(r => r.as_of === asOf)
  const products = useMemo(() => [...(book.data?.rows ?? [])].sort((a, b) => DESKS.indexOf(a.desk) - DESKS.indexOf(b.desk) || b.notional_usd - a.notional_usd), [book.data])
  const steps = useMemo(() => ladder(rungs.data?.rows ?? []), [rungs.data])
  const total = (f: 'trades' | 'notional_usd' | 'value_usd' | 'annual_revenue_usd') => products.reduce((s, r) => s + r[f], 0)
  const ladderTotal = steps.reduce((s, r) => s + r.notional, 0)
  const first = months[0]?.as_of ?? ''
  const before = months.filter(r => r.as_of === first && desks.includes(r.desk)).reduce((s, r) => s + r.notional_usd, 0)
  const line = (rows: MarketPoint[], field: 'index_level' | 'volatility') => asRows(rows.filter(r => r.series === chosen).map(r => ({ date: r.date, series: seriesName(r.series), [field]: r[field] })))

  return (
    <div className="page" style={{ '--focus': scope === 'ALL' ? 'var(--ink)' : deskColour(scope) } as CSSProperties}>
      <div className={`intro ${ready && stale ? 'stale' : ''}`} aria-live="polite">
        <h1>{ready ? headline(scope, now) : 'Market and book'}</h1>
        <p>{ready ? yieldMoves(curves.data!.rows) : ' '}</p>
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
        <label>Market
          <select value={chosen} onChange={e => setChosen(e.target.value)}>
            <optgroup label="Exchange rates">{SERIES.slice(0, 3).map(s => <option key={s} value={s}>{seriesName(s)}</option>)}</optgroup>
            <optgroup label="Shares and indices">{SERIES.slice(3).map(s => <option key={s} value={s}>{seriesName(s)}</option>)}</optgroup>
          </select>
        </label>
      </section>
      {all.some(q => q.error) && <p className="message" role="alert">{OFFLINE}</p>}

      {ready && <>
        <dl className={`tiles ${stale ? 'stale' : ''}`}>
          <Tile label="Notional" value={usd(total('notional_usd'))} note={asOf === first ? 'face amount of the trades' : `${signed(total('notional_usd') / before - 1, pct)} since ${day(first)}`} />
          <Tile label="Net value" value={usd(total('value_usd'))} note="at market prices" />
          <Tile label="Trades" value={whole(total('trades'))} note={`in ${products.length} products`} />
          <Tile label="Revenue a year" value={usd(total('annual_revenue_usd'))} note="from assumed margins" />
        </dl>

        <Card title="What the bank holds" stale={stale} file="book_by_product" rows={asRows(products.map(r => ({ ...r, desk: DESK_NAME[r.desk], product: productName(r.product) })))}
          subtitle="Notional is the face amount, not money at risk. Net value is what the trades are worth, bought less sold. For repo, it is the cash lent or borrowed" columns={[
            { key: 'desk', label: 'Desk' }, { key: 'product', label: 'Product' }, { key: 'trades', label: 'Trades', show: whole }, { key: 'notional_usd', label: 'Notional', show: money },
            { key: 'value_usd', label: 'Net value', show: money }, { key: 'annual_revenue_usd', label: 'Revenue a year', show: money }]}>
          <Book rows={products} desks={desks} />
        </Card>

        <div className="grid-2">
          <Card title="Book size, month by month" subtitle="Notional at each month-end" file="book_history" rows={asRows(months.filter(r => desks.includes(r.desk)).map(r => ({ ...r, desk: DESK_NAME[r.desk] })))}
            columns={[{ key: 'as_of', label: 'Date', show: day }, { key: 'desk', label: 'Desk' }, { key: 'trades', label: 'Trades', show: whole }, { key: 'notional_usd', label: 'Notional', show: money }]}>
            <BookHistory rows={months} desks={desks} asOf={asOf} />
          </Card>
          <Card title="When the trades end" stale={stale} file="maturity_ladder" rows={asRows(steps.map(r => ({ bucket: r.bucket, trades: r.trades, notional: r.notional, share: r.notional / ladderTotal })))}
            subtitle={asOf === today ? 'Notional by time left' : `Notional by time left. Kept only for ${day(today)}, not the chosen date`} columns={[
              { key: 'bucket', label: 'Time left' }, { key: 'trades', label: 'Trades', show: whole }, { key: 'notional', label: 'Notional', show: money }, { key: 'share', label: 'Share', show: (x: number) => pct(x) }]}>
            <Bars rows={steps.map(r => ({ key: r.bucket, name: r.bucket, value: r.notional, colour: FOCUS, show: money, tip: [
              { label: `notional, ${pct(r.notional / ladderTotal, 0)} of the ${scope === 'ALL' ? 'book' : 'desk'}`, value: usd(r.notional) }, { label: 'trades', value: whole(r.trades) },
              ...(scope === 'ALL' ? r.desks.map(d => ({ label: DESK_NAME[d.desk], value: usd(d.notional), colour: deskColour(d.desk) })) : [])] }))} />
          </Card>
        </div>

        <Card title="Yield curves" subtitle="Yearly yield by years to maturity. US and Japan: government par yields. Euro: AAA government zero-coupon yields" stale={stale} file="yield_curves" rows={asRows(curves.data!.rows)} columns={[
          { key: 'currency', label: 'Currency' }, { key: 'tenor_years', label: 'Maturity', show: tenorName }, { key: 'rate', label: 'Chosen date', show: (x: number) => pct(x, 2) }, { key: 'rate_year_ago', label: 'A year earlier', show: (x: number) => pct(x, 2) }]}>
          <Curves rows={curves.data!.rows} />
        </Card>

        <div className="grid-2">
          {!index.data!.rows.some(r => r.series === chosen) ? (
            <section className="card"><header className="card-head"><div><h2>{seriesName(chosen)} since 2020</h2>
              <p>Not shown online. Share prices come from Yahoo Finance, whose terms do not allow publishing them again. The volatility calculated from them is shown instead. Exchange rates are shown in full.</p></div></header></section>
          ) : <Card title={`${seriesName(chosen)} since 2020`} subtitle="Weekly, first week = 100" file={`${seriesName(chosen).replace(/\W+/g, '_')}_index`} rows={line(index.data!.rows, 'index_level')}
            columns={[{ key: 'date', label: 'Week ending', show: day }, { key: 'index_level', label: 'Index', show: (x: number) => x.toFixed(1) }]}>
            <Market rows={index.data!.rows} chosen={chosen} field="index_level" asOf={today} />
          </Card>}
          <Card title={`${seriesName(chosen)} volatility`} subtitle="How much it moved over the past 60 trading days, as a yearly rate" file={`${seriesName(chosen).replace(/\W+/g, '_')}_volatility`} rows={line(vol.data!.rows, 'volatility')}
            columns={[{ key: 'date', label: 'Week ending', show: day }, { key: 'volatility', label: 'Volatility', show: (x: number) => pct(x) }]}>
            <Market rows={vol.data!.rows} chosen={chosen} field="volatility" asOf={today} />
          </Card>
        </div>
      </>}
      <footer>
        Simulated bank, real market data. Revenue uses assumed margins. The two market line charts always run to the latest date. Sources: US Treasury, ECB, Japan Ministry of Finance, and Yahoo Finance for shares and indices.
      </footer>
    </div>
  )
}
