import { clean, cleanCodeLine } from './clean'
import { FOCUS_HISTORY_LIMIT, FOCUS_NOTE_LIMIT, USAGE_HISTORY_LIMIT } from './focus'
import { keyOf, termOf } from './glossary'
import type { Entry, Glossary } from './glossary'

export type LegacyStamp = { size: number; mtimeMs: number }
export type State = Omit<Glossary, 'version' | 'terms'> & { version: 2; legacy?: LegacyStamp }
export type Shard = { version: 2; terms: Record<string, Entry> }
export type StoredFile = State | Shard

export const emptyTerms = (): Shard['terms'] => Object.create(null)
export const STATE = 'state.json'
export const SHARDS = Array.from({ length: 16 }, (_, i) => 'terms-' + i.toString(16) + '.json')

const utf8 = new TextEncoder()
export function shardOf(key: string): string {
  let hash = 2166136261
  for (const byte of utf8.encode(key)) hash = Math.imul(hash ^ byte, 16777619)
  return SHARDS[hash & 15]!
}

const count = (value: unknown): value is number => Number.isSafeInteger(value) && (value as number) >= 0

function readFocusData(value: Record<string, unknown>, data: State): void {
  // Optional metadata can be repaired independently of the learner's existing terms.
  if (Array.isArray(value.focus_history)) {
    data.focus_history = value.focus_history.slice(-FOCUS_HISTORY_LIMIT).flatMap(row => {
      if (!row || !Number.isFinite(row.time) || row.time < 0 || row.time > 8.64e15 ||
          (row.kind !== 'note' && row.kind !== 'question') || typeof row.text !== 'string') return []
      const hasLocation = typeof row.file === 'string' && typeof row.lines === 'string'
      if (!hasLocation && (row.file !== undefined || row.lines !== undefined || row.kind === 'question')) return []
      const text = clean(row.text, row.kind === 'note' ? FOCUS_NOTE_LIMIT : 160)
      const file = hasLocation ? cleanCodeLine(row.file) : '', lines = hasLocation ? clean(row.lines, 20) : ''
      if (!text || (hasLocation && (!file || !lines))) return []
      return [{ time: row.time, kind: row.kind, text, ...(hasLocation && { file, lines }) }]
    })
  }
  const schedule = value.focus_schedule as Partial<NonNullable<Glossary['focus_schedule']>> | undefined
  if (schedule && count(schedule.turns) && count(schedule.unopened)) {
    data.focus_schedule = { turns: schedule.turns, unopened: Math.min(4, schedule.unopened) }
    if (count(schedule.last_question_turn) && schedule.last_question_turn <= schedule.turns) {
      data.focus_schedule.last_question_turn = schedule.last_question_turn
    }
  }
  if (Array.isArray(value.haiku_usage)) {
    data.haiku_usage = value.haiku_usage.slice(-USAGE_HISTORY_LIMIT).flatMap(row =>
      row && count(row.input_tokens) && count(row.output_tokens) && typeof row.has_changes === 'boolean'
        ? [{ input_tokens: row.input_tokens, output_tokens: row.output_tokens, has_changes: row.has_changes }]
        : [])
  }
}

const record = (value: unknown): value is Record<string, unknown> =>
  !!value && typeof value === 'object' && !Array.isArray(value)
const time = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value >= 0

function readEntry(key: string, raw: unknown): Entry | undefined {
  const row = raw as Entry, term = termOf(raw)
  if (!term || keyOf(term.term) !== key || typeof row.known !== 'boolean' ||
      !time(row.first_seen) || ![row.last_seen, row.review_at, row.user_typed_at].every(v => v === undefined || time(v)) ||
      (row.reviews !== undefined && (!Number.isInteger(row.reviews) || row.reviews < 0)) ||
      !Number.isInteger(row.seen_count) || row.seen_count < 1) return
  let aliases: string[] | undefined
  if (row.aliases !== undefined) {
    if (!Array.isArray(row.aliases)) return
    aliases = []
    for (const alias of row.aliases) {
      const cleaned = typeof alias === 'string' && clean(alias, 40)
      if (!cleaned) return
      aliases.push(cleaned)
    }
  }
  return {
    ...term, first_seen: row.first_seen, ...(row.last_seen === undefined ? {} : { last_seen: row.last_seen }),
    seen_count: row.seen_count, known: row.known,
    ...(row.review_at === undefined ? {} : { review_at: row.review_at }), ...(row.reviews === undefined ? {} : { reviews: row.reviews }),
    ...(row.user_typed_at === undefined ? {} : { user_typed_at: row.user_typed_at }),
    ...(aliases?.length ? { aliases } : {}),
  }
}

export function readTerms(raw: Record<string, unknown>) {
  const terms = emptyTerms(), bad: Record<string, unknown> = Object.create(null)
  for (const [key, value] of Object.entries(raw)) {
    const row = readEntry(key, value)
    if (row) terms[key] = row
    else bad[key] = value
  }
  return { terms, bad: Object.keys(bad).length ? bad : undefined }
}

export function readState(value: Record<string, unknown>): State {
  const state: State = { version: 2 }
  if (time(value.quizzed_at)) state.quizzed_at = value.quizzed_at
  readFocusData(value, state)
  const legacy = value.legacy
  if (record(legacy) && count(legacy.size) && Number.isFinite(legacy.mtimeMs)) {
    state.legacy = { size: legacy.size, mtimeMs: legacy.mtimeMs as number }
  }
  return state
}

function objectJSON(text: string): Record<string, unknown> | undefined {
  try {
    const value: unknown = JSON.parse(text)
    if (record(value)) return value
  } catch { /* a torn write or trailing junk may still be recoverable */ }
}

export function parseObject(text: string, salvage: boolean): Record<string, unknown> | undefined {
  const value = objectJSON(text)
  if (value || !salvage) return value
  const start = text.length - [...text.slice(-128)].slice(-64).join('').length
  let checked = text.length
  for (let end = text.length - 1; end >= start; end--) {
    let boundary = end
    while (boundary > 0 && /[ \t\r\n]/.test(text[boundary - 1]!)) boundary--
    if (boundary === checked || text[boundary - 1] !== '}') continue
    checked = boundary
    const prefix = objectJSON(text.slice(0, boundary))
    if (prefix) return prefix
  }
}

function sameJson(a: unknown, b: unknown): boolean {
  if (a === b) return true
  if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((value, i) => sameJson(value, b[i]))
  if (!record(a) || !record(b)) return false
  const keys = Object.keys(a)
  return keys.length === Object.keys(b).length && keys.every(key => Object.hasOwn(b, key) && sameJson(a[key], b[key]))
}

export function decode(value: Record<string, unknown> | undefined, file: string) {
  if (value?.version !== 2) return
  if (file === STATE) {
    const state = readState(value)
    const dirty = !sameJson(value, state)
    return { data: state, dirty, bad: undefined }
  }
  if (!record(value.terms)) return
  const { terms, bad } = readTerms(value.terms)
  return { data: { version: 2, terms } satisfies Shard, dirty: !!bad, bad }
}

function max(a: number | undefined, b: number | undefined): number | undefined {
  return a === undefined ? b : b === undefined ? a : Math.max(a, b)
}

function mergeEntry(current: Entry, legacy: Entry): Entry {
  const reviews = (legacy.reviews ?? 0) - (current.reviews ?? 0)
  const review = reviews > 0 || (reviews === 0 && (legacy.review_at ?? -1) > (current.review_at ?? -1)) ? legacy : current
  const { term, plain, example, last_seen, user_typed_at, aliases } = current
  const last = max(last_seen, legacy.last_seen), typed = max(user_typed_at, legacy.user_typed_at)
  const names = [...new Set([...(aliases ?? []), ...(legacy.aliases ?? [])])]
  return {
    term, plain, example, first_seen: Math.min(current.first_seen, legacy.first_seen),
    ...(last !== undefined && { last_seen: last }), seen_count: Math.max(current.seen_count, legacy.seen_count),
    known: review.known, ...(review.review_at !== undefined && { review_at: review.review_at }),
    ...(review.reviews !== undefined && { reviews: review.reviews }),
    ...(typed !== undefined && { user_typed_at: typed }), ...(names.length && { aliases: names }),
  }
}

function unionRows<T>(current: T[], legacy: T[]): T[] {
  return [...new Map([...current, ...legacy].map(row => [JSON.stringify(row), row])).values()]
}

export function mergeLegacy(data: Glossary, state: State, terms: Shard['terms']): void {
  for (const [key, row] of Object.entries(terms)) {
    const current = data.terms[key]
    data.terms[key] = current ? mergeEntry(current, row) : row
  }
  const quizzed = max(data.quizzed_at, state.quizzed_at)
  if (quizzed !== undefined) data.quizzed_at = quizzed
  if (state.focus_schedule) {
    if (!data.focus_schedule) data.focus_schedule = state.focus_schedule
    else data.focus_schedule.turns = Math.max(data.focus_schedule.turns, state.focus_schedule.turns)
  }
  if (state.focus_history) {
    data.focus_history = (data.focus_history ? unionRows(data.focus_history, state.focus_history)
      .sort((a, b) => a.time - b.time).slice(-FOCUS_HISTORY_LIMIT) : state.focus_history)
  }
  if (state.haiku_usage) {
    data.haiku_usage = data.haiku_usage ? unionRows(data.haiku_usage, state.haiku_usage).slice(-USAGE_HISTORY_LIMIT) : state.haiku_usage
  }
}
