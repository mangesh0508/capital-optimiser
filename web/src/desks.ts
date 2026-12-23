/** Desks in one fixed order. A desk keeps its colour (--desk-…) on every page and under every filter;
 *  anything about the whole firm is drawn in ink, so colour always means "a desk". */
export const DESKS = ['RATES', 'FX', 'EQD', 'CREDIT', 'REPO'] as const
export type Desk = (typeof DESKS)[number]

export const DESK_NAME: Record<Desk, string> = {
  RATES: 'Rates', FX: 'FX', EQD: 'Equity derivatives', CREDIT: 'Credit', REPO: 'Repo',
}
export const deskColour = (d: Desk) => `var(--desk-${d.toLowerCase()})`
export const inDeskOrder = <T extends { desk: Desk }>(rows: T[]) =>
  [...rows].sort((a, b) => DESKS.indexOf(a.desk) - DESKS.indexOf(b.desk))
