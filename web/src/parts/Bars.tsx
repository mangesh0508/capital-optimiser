import { signed } from '../format'
import { useTip, type TipLine } from './Tip'

export interface BarRow { key: string; name: string; value: number; colour: string; show: (x: number) => string; tip: TipLine[] }

/** Ranked bars from zero. With `choose`, each row is a button that opens its detail. */
export function Bars({ rows, chosen, choose }: { rows: BarRow[]; chosen?: string | null; choose?: (key: string | null) => void }) {
  const tip = useTip()
  const hi = Math.max(...rows.map(r => r.value), 1)
  return (
    <div className={`rows bars ${choose ? 'pick' : ''}`}>
      {rows.map(r => {
        const inside = <>
          <span className="row-name">{r.name}</span>
          <span className="plot"><i className="bar" style={{ left: 0, width: `${(100 * r.value) / hi}%`, background: r.colour }} /><i className="zero" style={{ left: 0 }} /></span>
          <span className="row-value">{r.show(r.value)}</span>
        </>
        if (!choose) return <div className="row" key={r.key} {...tip(r.name, r.tip)}>{inside}</div>
        const on = chosen === r.key
        return (
          <button type="button" className="row" key={r.key} {...tip(r.name, r.tip)} role={undefined} tabIndex={undefined}
            aria-pressed={on} onClick={() => choose(on ? null : r.key)}>{inside}</button>
        )
      })}
    </div>
  )
}

export interface WaterfallStep { step: number; stage: string; kind: 'total' | 'change'; amount: number; running_total: number }

/** Totals start at zero; changes hang between the totals either side. Laid on its side so the names have room. */
export function Waterfall({ steps, show }: { steps: WaterfallStep[]; show: (x: number) => string }) {
  const tip = useTip()
  const hi = Math.max(...steps.map(s => Math.max(s.running_total, s.running_total - (s.kind === 'change' ? s.amount : 0))), 1)
  return (
    <div className="rows waterfall">
      {steps.map(s => {
        const total = s.kind === 'total'
        const from = total ? 0 : Math.min(s.running_total, s.running_total - s.amount)
        const value = total ? show(s.amount) : signed(s.amount, show)
        return (
          <div className={`row ${total ? 'total' : ''}`} key={s.step}
            {...tip(s.stage, [{ label: total ? 'in total' : 'change', value }, { label: 'running total', value: show(s.running_total) }])}>
            <span className="row-name">{s.stage}</span>
            <span className="plot">
              <i className={`bar ${total ? '' : s.amount < 0 ? 'down' : 'up'}`}
                style={{ left: `${(100 * from) / hi}%`, width: `${(100 * Math.abs(s.amount)) / hi}%` }} />
              <i className="zero" style={{ left: 0 }} />
            </span>
            <span className="row-value">{value}</span>
          </div>
        )
      })}
    </div>
  )
}
