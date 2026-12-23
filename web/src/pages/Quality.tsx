import { Fragment, useState, type CSSProperties } from 'react'
import { useApi } from '../api'
import { bytes, day, pct, utc, whole, type Row } from '../format'
import { Bars, Waterfall } from '../parts/Bars'
import { Card } from '../parts/Card'
import { Tile } from '../parts/Tile'
import { useTip } from '../parts/Tip'
import { productName } from './capitalData'
import {
  account, eventOn, flow, headline, sentence, seriesRows, sourceName,
  type Check, type FlagDay, type Kpis, type RejectedTrade, type Rejection, type Repair, type SeriesYear, type Source,
} from './qualityData'

const asRows = (x: unknown[]) => x as Row[]
const INK = 'var(--ink)'

function Checks({ rows }: { rows: Check[] }) {
  return (
    <div className="table-scroll checks" tabIndex={0} role="region" aria-label="Data checks, table">
      <table>
        <thead><tr><th scope="col">Result</th><th scope="col">Check</th><th scope="col" className="num">Tested</th></tr></thead>
        <tbody>{rows.map(c => (
          <tr key={c.step}>
            <td className={c.failed ? 'fail' : 'pass'}><i aria-hidden="true">{c.failed ? '✕' : '✓'}</i>{c.failed ? `${whole(c.failed)} fail` : 'Pass'}</td>
            <td className="wrap">{c.rule}</td>
            <td className="num">{whole(c.tested)} {c.unit}</td>
          </tr>))}
        </tbody>
      </table>
    </div>
  )
}

function FlagTable({ rows }: { rows: SeriesYear[] }) {
  const tip = useTip()
  const { years, series } = seriesRows(rows)
  const top = Math.max(...rows.map(r => r.flagged), 1)
  return (
    <div className="table-scroll heat" tabIndex={0} role="region" aria-label="Flagged moves by series and year, table">
      <table>
        <thead><tr><th scope="col">Series</th>{years.map(y => <th scope="col" className="num" key={y}>{y}</th>)}
          <th scope="col" className="num">All years</th><th scope="col" className="num">Values</th><th scope="col" className="num">Carried over</th></tr></thead>
        <tbody>
          {series.map((s, i) => (
            <Fragment key={s.series}>
              {s.group !== series[i - 1]?.group && <tr className="group"><th scope="rowgroup" colSpan={years.length + 4}>{s.group}</th></tr>}
              <tr>
                <th scope="row">{s.name}</th>
                {years.map(y => {
                  const c = s.years.find(x => x.year === y)
                  return (
                    <td key={y} className="num" {...(c ? tip(`${s.name}, ${y}`, [
                      { label: 'flagged', value: whole(c.flagged) }, { label: 'values', value: whole(c.observations) },
                      { label: 'of values flagged', value: pct(c.flagged / c.observations) }]) : {})} role={undefined} tabIndex={undefined}
                      style={c?.flagged ? { background: `color-mix(in srgb, var(--ink) ${(4 + (32 * c.flagged) / top).toFixed(1)}%, var(--surface))` } : undefined}>
                      {c?.flagged ? c.flagged : '–'}
                    </td>
                  )
                })}
                <td className="num"><strong>{whole(s.flagged)}</strong></td>
                <td className="num">{whole(s.observations)}</td>
                <td className="num">{pct(s.filled / s.observations)}</td>
              </tr>
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Rejected({ reason, rows, close }: { reason: string; rows: RejectedTrade[]; close: () => void }) {
  return (
    <Card title={`Rejected: ${reason}`} subtitle={`${rows.length} trades, as received after format repairs. Amounts are in the trade’s own currency`}
      file={`rejected_${reason.replaceAll(' ', '_')}`} rows={asRows(rows)} columns={[]} close={close}>
      <div className="table-scroll" tabIndex={0} role="region" aria-label={`Trades rejected: ${reason}`}>
        <table>
          <thead><tr>{['Trade', 'Product', 'Client', 'Trade date', 'Maturity'].map(h => <th scope="col" key={h}>{h}</th>)}<th scope="col" className="num">Notional</th><th scope="col">Currency</th></tr></thead>
          <tbody>{rows.map(t => (
            <tr key={t.trade_id}>
              <td>{t.trade_id}</td><td>{productName(t.product)}</td><td>{t.counterparty_id ?? '–'}</td><td>{day(t.trade_date)}</td>
              <td>{t.maturity_date ? day(t.maturity_date) : '–'}</td><td className="num">{t.notional === null ? 'missing' : whole(t.notional)}</td><td>{t.currency}</td>
            </tr>))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

export default function Quality() {
  const [reason, setReason] = useState<string | null>(null)
  const meta = useApi<{ as_of: string }>('/api/meta')
  const kpis = useApi<{ rows: Kpis[] }>('/api/page1/p1_kpis')
  const checks = useApi<{ rows: Check[] }>('/api/page1/p1_checks')
  const rejections = useApi<{ rows: Rejection[] }>('/api/page1/p1_rejections')
  const rejected = useApi<{ rows: RejectedTrade[] }>('/api/page1/p1_rejected_trades')
  const repairs = useApi<{ rows: Repair[] }>('/api/page1/p1_repairs')
  const flags = useApi<{ rows: SeriesYear[] }>('/api/page1/p1_outliers')
  const days = useApi<{ rows: FlagDay[] }>('/api/page1/p1_flag_days')
  const sources = useApi<{ rows: Source[] }>('/api/page1/p1_sources')

  const all = [meta, kpis, checks, rejections, rejected, repairs, flags, days, sources]
  const ready = all.every(q => q.data)
  const k = kpis.data?.rows[0], tests = checks.data?.rows ?? []
  const passed = tests.filter(c => !c.failed).length

  return (
    <div className="page" style={{ '--focus': INK } as CSSProperties}>
      <div className="intro" aria-live="polite">
        <h1>{ready ? headline(tests) : 'Data quality'}</h1>
        <p>{ready && k ? account(k) : ' '}</p>
      </div>
      {all.some(q => q.error) && <p className="message" role="alert">The data server is not answering. Start it with <code>python run_api.py</code>, then reload this page.</p>}

      {ready && k && <>
        <dl className="tiles">
          <Tile label="Checks passed" value={`${passed} of ${tests.length}`} note="run when this page loads" />
          <Tile label="Trades accepted" value={whole(k.trades_accepted)} note={`${pct(k.trades_accepted / k.records_received)} of records received`} />
          <Tile label="Market values" value={whole(k.market_values)} note={`${pct(k.market_values_filled / k.market_values)} carried over holidays`} />
          <Tile label="Data as of" value={day(meta.data!.as_of)} note={`downloaded ${utc(k.last_refresh_utc)}`} />
        </dl>

        <div className="grid-2">
          <Card title="Data checks" subtitle="What must be true before any number is used" file="data_checks" rows={asRows(tests)} columns={[]}>
            <Checks rows={tests} />
          </Card>
          <div className="stack">
          <Card title="From records to trades" subtitle="Every record received ends in one place" file="trade_pipeline" rows={asRows(flow(k))}
            columns={[{ key: 'stage', label: 'Step' }, { key: 'amount', label: 'Records', show: whole }, { key: 'running_total', label: 'Left', show: whole }]}>
            <Waterfall steps={flow(k)} show={whole} />
          </Card>
          <Card title="Rejected trades" subtitle="By the first rule broken. Select one to see its trades" file="rejections" rows={asRows(rejections.data!.rows)}
            columns={[{ key: 'reason', label: 'Reason', show: sentence }, { key: 'trades', label: 'Trades' }]}>
            <Bars chosen={reason} choose={setReason} rows={rejections.data!.rows.map(r => ({ key: r.reason, name: sentence(r.reason), value: r.trades, colour: INK, show: whole,
              tip: [{ label: 'trades', value: whole(r.trades) }, { label: 'of all rejections', value: pct(r.trades / k.trades_rejected) }] }))} />
          </Card>
          </div>
        </div>
        {reason && <Rejected key={reason} reason={reason} rows={rejected.data!.rows.filter(t => t.reason === reason)} close={() => setReason(null)} />}



        <div className="grid-2">
          <Card title="Repaired, not rejected" subtitle="Records whose format was fixed. One record can need two fixes" file="repairs" rows={asRows(repairs.data!.rows)}
            columns={[{ key: 'repair', label: 'Repair' }, { key: 'records', label: 'Records', show: whole }, { key: 'feed', label: 'Feed' }]}>
            <Bars rows={repairs.data!.rows.map(r => ({ key: r.repair, name: r.repair, value: r.records, colour: INK, show: whole,
              tip: [{ label: `records in the ${r.feed} feed`, value: whole(r.records) }] }))} />
          </Card>
          <Card title="Days with the most flags" subtitle="Real shocks move many values on the same day" file="flag_days"
            rows={asRows(days.data!.rows.map(d => ({ ...d, event: eventOn(d.date) })))} columns={[
              { key: 'date', label: 'Date', show: day }, { key: 'flagged', label: 'Values flagged' }, { key: 'series', label: 'Series' }, { key: 'event', label: 'In the news' }]}>
            <ol className="days">{days.data!.rows.map(d => (
              <li key={d.date}><strong>{day(d.date)}</strong><span>{eventOn(d.date)}</span><span className="num">{d.flagged} values</span></li>))}
            </ol>
          </Card>
        </div>

        <Card title="Large market moves" file="flagged_moves" rows={asRows(flags.data!.rows)} columns={[]}
          subtitle={`${whole(k.market_moves_flagged)} daily moves were more than 8 times the usual size. They are flagged for a person to judge, never deleted. A yield curve holds many values a day, so it collects more flags`}>
          <FlagTable rows={flags.data!.rows} />
        </Card>

          <Card title="Where the data came from" subtitle={`${k.source_files} public files, ${bytes(k.source_bytes)}. The fingerprint shows if a file has changed`} file="sources"
            rows={asRows(sources.data!.rows)} columns={[]}>
            <div className="table-scroll" tabIndex={0} role="region" aria-label="Source files, table">
              <table>
                <thead><tr><th scope="col">Source</th><th scope="col">File</th><th scope="col" className="num">Size</th><th scope="col">Fingerprint</th></tr></thead>
                <tbody>{sources.data!.rows.map(s => (
                  <tr key={s.file}><td>{sourceName(s.source_host)}</td><td>{s.file}</td><td className="num">{bytes(s.bytes)}</td><td><code title={s.sha256}>{s.sha256.slice(0, 10)}</code></td></tr>))}
                </tbody>
              </table>
            </div>
          </Card>
      </>}
      <footer>
        Market data is real and public. The bank’s trades are simulated, and the errors in them were planted on purpose to test the cleaning. News notes are background knowledge, not part of the data.
      </footer>
    </div>
  )
}
