/** Shapes of page 3's data, and the sums and sentences built from it. No drawing here, so it can be tested. */
import { DESK_NAME, DESKS, type Desk } from '../desks'
import { pct, usdM } from '../format'
import type { WaterfallStep } from '../parts/Bars'

export type Scope = Desk | 'ALL'

export interface Kpis {
  scope: Scope; ead: number; credit_rwa: number; market_rwa: number; rwa: number; leverage_exposure: number
  tier1_for_rwa: number; tier1_for_leverage: number; binding_limit: 'RWA' | 'LEVERAGE'
}
export type Step = WaterfallStep
export interface Margin { agreement: string; netting_sets: number; ead_if_unmargined: number; ead: number; capped_sets: number }
export interface Client {
  rank: number; counterparty_id: string; counterparty_type: string; rating: string
  ead: number; replacement_cost: number; netting_sets: number; cumulative_share: number
}
export type CreditSource = 'DERIVATIVES' | 'REPO' | 'COMMITMENTS'
export interface SourceRwa { desk: Desk; source: CreditSource | 'MARKET'; rwa: number }
export type RiskClass = 'GIRR' | 'CSR' | 'EQUITY' | 'FX'
export interface MarketRwa { scope: Desk | 'FIRM'; risk_class: RiskClass; scenario: string; rwa: number }
export interface LeveragePart { component: string; desk: Desk; rule: string; exposure: number; share_of_total: number }
export interface MonthRow { as_of: string; desk: Desk; rwa: number; leverage_exposure: number }
export interface TradeRow {
  netting_set_id: string; desk: Desk; is_margined: boolean; trade_id: string; product: string
  notional: number; value: number; delta: number; maturity_factor: number; effective_notional: number
  set_replacement_cost: number; set_pfe: number; set_ead: number
}

export function headline(k: Kpis): string {
  const who = k.scope === 'ALL' ? 'the bank' : DESK_NAME[k.scope]
  const lev = k.binding_limit === 'LEVERAGE'
  const [need, other] = lev ? [k.tier1_for_leverage, k.tier1_for_rwa] : [k.tier1_for_rwa, k.tier1_for_leverage]
  return `${lev ? 'Leverage' : 'RWA'} sets how much capital ${who} needs: ${usdM(need)} of Tier 1, against ${usdM(other)} for ${lev ? 'RWA' : 'leverage'}`
}

/** Compares a desk's share of the two resources. RWA shares are of the desks added up, before they offset each other. */
export function shares(scope: Scope, month: MonthRow[]): string {
  const total = (f: 'rwa' | 'leverage_exposure') => month.reduce((s, r) => s + r[f], 0)
  const biggest = [...month].sort((a, b) => b.leverage_exposure - a.leverage_exposure)[0]
  const row = scope === 'ALL' ? biggest : month.find(r => r.desk === scope)
  if (!row) return ''
  const lev = row.leverage_exposure / total('leverage_exposure'), rwa = row.rwa / total('rwa')
  const join = Math.max(lev, rwa) > 2 * Math.min(lev, rwa) ? 'but' : 'and'
  return `${DESK_NAME[row.desk]} is ${pct(lev, 0)} of the firm’s leverage exposure ${join} ${pct(rwa, 0)} of the desks’ RWA.`
}

export const CREDIT_COLUMNS: [CreditSource, string][] = [['DERIVATIVES', 'Derivatives'], ['REPO', 'Repo'], ['COMMITMENTS', 'Loan commitments']]
export const MARKET_COLUMNS: [RiskClass, string][] = [['GIRR', 'Interest rates'], ['CSR', 'Credit spreads'], ['EQUITY', 'Equity'], ['FX', 'FX']]

export interface HeatRow { desk: Desk | 'FIRM' | 'OFFSET'; cells: number[]; total: number }

/** One table from two sources: credit RWA by source, market RWA by risk class. For the whole firm it ends with the
 *  market charge the firm saves because its desks offset each other, and the firm's own total. */
export function heatRows(credit: SourceRwa[], market: MarketRwa[], scope: Scope): HeatRow[] {
  const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0)
  const row = (desk: HeatRow['desk'], cells: number[]): HeatRow => ({ desk, cells, total: sum(cells) })
  const find = (d: Desk | 'FIRM', c: RiskClass) => market.find(m => m.scope === d && m.risk_class === c)?.rwa ?? 0
  const desks = DESKS.filter(d => scope === 'ALL' || d === scope).map(d => row(d, [
    ...CREDIT_COLUMNS.map(([s]) => credit.find(c => c.desk === d && c.source === s)?.rwa ?? 0),
    ...MARKET_COLUMNS.map(([c]) => find(d, c))]))
  if (scope !== 'ALL') return desks
  const added = desks[0].cells.map((_, i) => sum(desks.map(d => d.cells[i])))
  const firm = added.map((x, i) => (i < CREDIT_COLUMNS.length ? x : find('FIRM', MARKET_COLUMNS[i - CREDIT_COLUMNS.length][0])))
  return [...desks, row('OFFSET', firm.map((x, i) => x - added[i])), row('FIRM', firm)]
}

const PRODUCT: Record<string, string> = {
  IRS: 'Interest rate swap', SWAPTION: 'Swaption', FX_FORWARD: 'FX forward', FX_OPTION: 'FX option',
  EQ_FORWARD: 'Equity forward', EQ_OPTION: 'Equity option', CDS_SINGLE: 'Single-name CDS', CDS_INDEX: 'Index CDS',
  REPO: 'Repo', REVERSE_REPO: 'Reverse repo', GOVT_BOND: 'Government bond', CORP_BOND: 'Corporate bond',
  CASH_EQUITY: 'Shares', LOAN_COMMITMENT: 'Loan commitment',
}
export const productName = (p: string) => PRODUCT[p] ?? p

export const clientKind = (c: Client) =>
  `${c.counterparty_type.toLowerCase()}, ${c.rating === 'NR' ? 'not rated' : `rated ${c.rating}`}`
