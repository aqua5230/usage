// The host has no file locks or atomic replacement, so new terms are verified right after
// saving and once more a second later, when another host's older copy has surely landed.
// A malformed file is left alone.
import type { EngineInterface } from 'claude-code'
import { clean, cleanCodeLine } from './clean'
import { FOCUS_HISTORY_LIMIT, FOCUS_NOTE_LIMIT, USAGE_HISTORY_LIMIT } from './focus'
import { keyOf, termOf } from './glossary'
import type { Entry, Glossary } from './glossary'

const emptyGlossary = (): Glossary => ({ version: 1, terms: Object.create(null) })
const invalid = new Map<string, { length: number; hash: number; error: unknown }>()
const valid = new Map<string, { text: string; data: Glossary }>()
const pending = new Map<string, Promise<unknown>>()
const RECHECK_MS = 1000

function cloneGlossary(data: Glossary): Glossary {
  const terms: Record<string, Entry> = Object.create(null)
  for (const [key, row] of Object.entries(data.terms)) {
    terms[key] = row.aliases ? { ...row, aliases: [...row.aliases] } : { ...row }
  }
  return {
    ...data, terms,
    ...(data.focus_history && { focus_history: data.focus_history.map(row => ({ ...row })) }),
    ...(data.focus_schedule && { focus_schedule: { ...data.focus_schedule } }),
    ...(data.haiku_usage && { haiku_usage: data.haiku_usage.map(row => ({ ...row })) }),
  }
}

const count = (value: unknown): value is number => Number.isSafeInteger(value) && (value as number) >= 0

function readFocusData(value: Record<string, unknown>, data: Glossary): void {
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

function contentHash(text: string): number {
  let hash = 2166136261
  for (let i = 0; i < text.length; i++) hash = Math.imul(hash ^ text.charCodeAt(i), 16777619)
  return hash
}

function parseGlossary(path: string, text: string): Glossary {
  const cached = valid.get(path)
  if (cached?.text === text) return cloneGlossary(cached.data)
  const previous = invalid.get(path)
  if (previous?.length === text.length && previous.hash === contentHash(text)) throw previous.error
  try {
    const value = JSON.parse(text)
    // Optional fields are absent or non-negative numbers (integers for counts).
    const bad = (field: unknown, integer = false) =>
      field !== undefined && (!(integer ? Number.isInteger(field) : Number.isFinite(field)) || (field as number) < 0)
    if (value?.version !== 1 || !value.terms || typeof value.terms !== 'object' || Array.isArray(value.terms) || bad(value.quizzed_at)) {
      throw new Error('Invalid glossary.json')
    }
    const data = emptyGlossary()
    for (const [key, raw] of Object.entries(value.terms)) {
      const row = raw as Entry, term = termOf(raw)
      if (!term || keyOf(term.term) !== key || typeof row.known !== 'boolean' ||
          !Number.isFinite(row.first_seen) || row.first_seen < 0 || bad(row.last_seen) || bad(row.review_at) || bad(row.reviews, true) || bad(row.user_typed_at) ||
          !Number.isInteger(row.seen_count) || row.seen_count < 1) throw new Error('Invalid glossary entry')
      let aliases: string[] | undefined
      if (row.aliases !== undefined) {
        if (!Array.isArray(row.aliases)) throw new Error('Invalid glossary entry')
        aliases = []
        for (const alias of row.aliases) {
          if (typeof alias !== 'string') throw new Error('Invalid glossary entry')
          const cleaned = clean(alias, 40)
          if (!cleaned) throw new Error('Invalid glossary entry')
          aliases.push(cleaned)
        }
      }
      data.terms[key] = {
        ...term, first_seen: row.first_seen, ...(row.last_seen === undefined ? {} : { last_seen: row.last_seen }),
        seen_count: row.seen_count, known: row.known,
        ...(row.review_at === undefined ? {} : { review_at: row.review_at }), ...(row.reviews === undefined ? {} : { reviews: row.reviews }),
        ...(row.user_typed_at === undefined ? {} : { user_typed_at: row.user_typed_at }),
        ...(aliases?.length ? { aliases } : {}),
      }
    }
    if (value.quizzed_at !== undefined) data.quizzed_at = value.quizzed_at
    readFocusData(value, data)
    invalid.delete(path)
    valid.set(path, { text, data: cloneGlossary(data) })
    return data
  } catch (error) {
    valid.delete(path)
    invalid.set(path, { length: text.length, hash: contentHash(text), error })
    throw error
  }
}

export async function readGlossary($: EngineInterface, path: string): Promise<Glossary> {
  if (await $.fs.exists(path)) return parseGlossary(path, await $.fs.read(path))
  invalid.delete(path)
  valid.delete(path)
  return emptyGlossary()
}

// Mutations are synchronous. Return undefined when there is no change to save.
export async function updateGlossary<T>($: EngineInterface, path: string, mutate: (data: Glossary) => T | undefined): Promise<T | undefined> {
  // Detached extraction, rendering and key presses can write through the same host at once.
  const write = (pending.get(path) ?? Promise.resolve()).catch(() => {}).then(() => writeGlossary($, path, mutate))
  pending.set(path, write)
  try {
    return await write
  } finally {
    if (pending.get(path) === write) pending.delete(path)
  }
}

function recheck($: EngineInterface, path: string, rows: Record<string, Entry>): void {
  setTimeout(() => {
    updateGlossary($, path, data => {
      const missing = Object.keys(rows).filter(key => !(key in data.terms))
      for (const key of missing) data.terms[key] = rows[key]!
      return missing.length ? true : undefined
    }).catch(() => {})
  }, RECHECK_MS)
}

async function writeGlossary<T>($: EngineInterface, path: string, mutate: (data: Glossary) => T | undefined): Promise<T | undefined> {
  let data = await readGlossary($, path)
  const originalKeys = new Set(Object.keys(data.terms))
  let result = mutate(data)
  if (result === undefined) return undefined
  let added = Object.keys(data.terms).filter(key => !originalKeys.has(key))

  for (let attempt = 0; attempt < 3; attempt++) {
    if (added.length) {
      // Reapply the mutation to the latest snapshot, preserving unrelated changes.
      data = await readGlossary($, path)
      const latestKeys = new Set(Object.keys(data.terms))
      result = mutate(data)
      if (result === undefined) return undefined
      added = Object.keys(data.terms).filter(key => !latestKeys.has(key))
    }

    const written = JSON.stringify(data)
    // A plain write is not atomic across sessions; two at once left a stray trailing byte.
    const temp = `${path}.${Math.random().toString(36).slice(2)}.tmp`
    await $.fs.write(temp, written)
    await $.fs.rename(temp, path)
    if (!added.length) {
      invalid.delete(path)
      valid.set(path, { text: written, data: cloneGlossary(data) })
      return result
    }
    const rows = Object.fromEntries(added.map(key => [key, data.terms[key]!]))
    if (attempt === 0) recheck($, path, rows)
    const saved = await readGlossary($, path)
    if (added.every(key => key in saved.terms)) return result
    if (attempt < 2) await new Promise(resolve => setTimeout(resolve, 20 + Math.random() * 40))
  }
  return result
}
