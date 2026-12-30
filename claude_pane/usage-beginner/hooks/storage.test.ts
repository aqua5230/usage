import { expect, test } from 'claude-code/testing'
import type { EngineInterface, FsReadOptions } from 'claude-code'
import { keyOf } from './glossary'
import { createStorage, readGlossary, updateGlossary } from './storage'
import { SHARDS, shardOf } from './storage-data'
import { DIR, LEGACY, LIMIT, MemoryFiles, savedGlossary, seed, STATE_PATH } from './storage-fixture'

const LOCK = DIR + '/lock'
const entry = (term: string) => ({ term, plain: 'A description', example: 'An example', first_seen: 10, seen_count: 1, known: false })
const fileOf = (key: string) => DIR + '/' + shardOf(key)
const quarantine = (files: MemoryFiles) => [...files].filter(([path]) => path.startsWith(DIR + '/quarantine/'))
const session = (files: MemoryFiles, logs: string[] = []) => ({
  fs: { ...files.fs }, ui: { log: async (text: string) => { logs.push(text) } },
}) as unknown as EngineInterface

function gate() {
  let open = () => {}
  const waiting = new Promise<void>(resolve => { open = resolve })
  return { open, waiting }
}

test('independent storage instances wait for the lock and merge writes to the same shard', async () => {
  const files = new MemoryFiles()
  seed(files, { terms: { a: entry('a') } })
  expect(fileOf('a')).toBe(fileOf('q'))
  const first = session(files), second = session(files)
  const changing = gate(), resume = gate(), missed = gate()
  first.fs.rename = async (from, to) => {
    if (to === fileOf('a')) { changing.open(); await resume.waiting }
    await files.rename(from, to)
  }
  second.fs.write = (async (path: string, text: string, condition?: { ifVersion: number }) => {
    const result = await files.write(path, text, condition)
    if (path === LOCK && result?.isSet === false) missed.open()
    return result
  }) as EngineInterface['fs']['write']
  const one = updateGlossary(first, DIR, data => { data.terms.a!.seen_count++; return true }, createStorage())
  await changing.waiting
  const two = updateGlossary(second, DIR, data => {
    data.terms.a!.seen_count++
    data.terms.q = entry('q')
    return true
  }, createStorage())
  await missed.waiting
  expect(savedGlossary(files).terms.a!.seen_count).toBe(1)
  resume.open()
  await Promise.all([one, two])
  expect(savedGlossary(files).terms).toEqual({ a: { ...entry('a'), seen_count: 3 }, q: entry('q') })
  expect(files.has(LOCK)).toBe(false)
})

test('a stale lock is stolen and its old holder cannot release the new claim', async () => {
  const files = new MemoryFiles()
  seed(files)
  const old = (await files.write(LOCK, JSON.stringify({ owner: 'old', expiresAt: Date.now() - 1 }), { ifVersion: 0 }))!
  const current = session(files), writing = gate(), resume = gate()
  current.fs.rename = async (from, to) => {
    if (to === STATE_PATH) { writing.open(); await resume.waiting }
    await files.rename(from, to)
  }
  const result = updateGlossary(current, DIR, data => { data.quizzed_at = 1; return true }, createStorage())
  await writing.waiting
  const claimed = await files.stat(LOCK)
  expect(claimed.version).not.toBe(old.version)
  expect((await files.remove(LOCK, { ifVersion: old.version }))?.isDeleted).toBe(false)
  expect((await files.stat(LOCK)).version).toBe(claimed.version)
  resume.open()
  expect(await result).toBe(true)
  expect(files.has(LOCK)).toBe(false)
})

test('an old empty lock is reclaimable and only expired temporary files are removed', async () => {
  const files = new MemoryFiles()
  seed(files)
  files.set(LOCK, '')
  files.stats.get(LOCK)!.mtimeMs -= 11_000
  const old = DIR + '/state.json.old.tmp', recent = DIR + '/state.json.recent.tmp'
  files.set(old, 'partial')
  files.stats.get(old)!.mtimeMs -= 61_000
  files.set(recent, 'partial')
  await updateGlossary(session(files), DIR, () => undefined)
  expect(files.has(old)).toBe(false)
  expect(files.has(recent)).toBe(true)
  expect(files.has(LOCK)).toBe(false)
})

test('unlocked reads stat all files, reread changed files, and retry a torn read', async () => {
  const files = new MemoryFiles(), api = fileOf('api'), local = session(files), storage = createStorage()
  seed(files, { terms: { api: entry('API') } })
  const reads: string[] = [], stats: string[] = []
  local.fs.stat = async path => { stats.push(path); return files.stat(path) }
  local.fs.read = (async (path: string) => { reads.push(path); return files.read(path) }) as EngineInterface['fs']['read']
  await readGlossary(local, DIR, storage)
  expect(reads.sort()).toEqual([STATE_PATH, api].sort())
  expect(stats).toHaveLength(17)
  reads.length = stats.length = 0
  expect((await readGlossary(local, DIR, storage)).terms.api).toEqual(entry('API'))
  expect(stats).toHaveLength(17)
  expect(reads).toEqual([])
  files.set(api, files.get(api)! + '}')
  let firstRead = true
  local.fs.read = (async (path: string) => {
    reads.push(path)
    const text = await files.read(path)
    if (firstRead) {
      firstRead = false
      files.set(api, JSON.stringify({ version: 2, terms: { api: { ...entry('API'), seen_count: 2 } } }))
    }
    return text
  }) as EngineInterface['fs']['read']
  expect((await readGlossary(local, DIR, storage)).terms.api?.seen_count).toBe(2)
  expect(reads).toEqual([api, api])
  expect(quarantine(files)).toEqual([])
  expect(files.has(LOCK)).toBe(false)
})

test('trailing junk is quarantined and the valid JSON prefix is salvaged', async () => {
  const files = new MemoryFiles(), logs: string[] = []
  seed(files, { terms: { api: entry('API') } })
  const path = fileOf('api'), broken = files.get(path)! + '}'
  files.set(path, broken)
  await updateGlossary(session(files, logs), DIR, () => undefined)
  expect(savedGlossary(files).terms.api).toEqual(entry('API'))
  expect(quarantine(files).map(([, value]) => value)).toEqual([broken])
  expect(logs).toHaveLength(1)
  expect(logs[0]).toContain('salvaged')
})

test('a garbage shard restores from its backup and other shards keep working', async () => {
  const files = new MemoryFiles(), local = session(files)
  seed(files)
  await updateGlossary(local, DIR, data => { data.terms.api = entry('API'); data.terms.other = entry('other'); return true })
  const path = fileOf('api'), backup = files.get(path + '.bak')
  expect(backup).toBe(files.get(path))
  files.set(path, 'garbage')
  expect((await readGlossary(local, DIR)).terms.other).toEqual(entry('other'))
  await updateGlossary(local, DIR, () => undefined)
  expect(files.get(path)).toBe(backup)
  expect(quarantine(files).map(([, value]) => value)).toEqual(['garbage'])
  expect(savedGlossary(files).terms).toEqual({ api: entry('API'), other: entry('other') })
})

test('a bad entry is quarantined without losing good neighbors or valid state', async () => {
  const files = new MemoryFiles(), local = session(files)
  seed(files, { quizzed_at: -1, focus_schedule: { turns: 9, unopened: 2 }, terms: { a: entry('a') } })
  const invalid = { ...entry('q'), seen_count: 0 }
  files.set(fileOf('a'), JSON.stringify({ version: 2, terms: { a: entry('a'), q: invalid } }))
  const read = await readGlossary(local, DIR)
  expect(read.terms).toEqual({ a: entry('a') })
  expect(read.quizzed_at).toBeUndefined()
  await updateGlossary(local, DIR, () => undefined)
  expect(quarantine(files).map(([, value]) => JSON.parse(value))).toEqual([{ q: invalid }])
  expect(JSON.parse(files.get(fileOf('a'))!).terms).toEqual({ a: entry('a') })
  expect(JSON.parse(files.get(STATE_PATH)!)).toEqual({ version: 2, focus_schedule: { turns: 9, unopened: 2 } })
})

function legacyGlossary(count: number, wide: boolean) {
  const rows = Array.from({ length: count }, (_, i) => {
    const row = { ...entry('術語-' + i), plain: (wide ? '詞'.repeat(60) : 'p'.repeat(60)), example: '例'.repeat(45) }
    return [keyOf(row.term), row] as const
  })
  return JSON.stringify({ version: 1, terms: Object.fromEntries(rows) })
}

async function verifyMigration(wide: boolean) {
  const files = new MemoryFiles(), logs: string[] = [], local = session(files, logs), storage = createStorage()
  const legacy = legacyGlossary(12_000, wide) + (wide ? '}' : '')
  files.set(LEGACY, legacy)
  const original = await files.stat(LEGACY)
  expect(original.size).toBeGreaterThan(3 * 1024 * 1024)
  if (wide) expect(original.size).toBeGreaterThan(LIMIT)
  else expect(original.size).toBeLessThan(LIMIT)
  const ranges: FsReadOptions[] = [], writes: string[] = []
  local.fs.read = (async (path: string, options?: FsReadOptions) => {
    if (path === LEGACY) ranges.push(options!)
    return files.read(path, options)
  }) as EngineInterface['fs']['read']
  local.fs.rename = async (from, to) => { writes.push(to); await files.rename(from, to) }
  await updateGlossary(local, DIR, () => undefined, storage)

  const migrated = await readGlossary(local, DIR, storage)
  expect(Object.keys(migrated.terms)).toHaveLength(12_000)
  expect(migrated.terms['術語-11999']?.example).toBe('例'.repeat(45))
  expect(logs[0]).toContain('imported 12000 terms')
  expect(JSON.parse(files.get(STATE_PATH)!).legacy).toEqual({ size: original.size, mtimeMs: original.mtimeMs })
  expect(files.get(LEGACY) === legacy).toBe(true)
  expect(await files.stat(LEGACY)).toEqual(original)
  expect(ranges.length).toBeGreaterThan(1)
  expect(ranges.every(range => range.as === 'bytes' && range.length! <= LIMIT)).toBe(true)
  expect(ranges.some(range => range.offset! >= LIMIT)).toBe(wide)
  expect(writes.filter(path => !path.endsWith('.bak')).at(-1)).toBe(STATE_PATH)
  for (const shard of SHARDS) expect((await files.stat(DIR + '/' + shard)).size).toBeLessThan(LIMIT)
}

test('migrates 12,000 terms over 3 MiB and keeps all shards below 4 MiB', async () => { await verifyMigration(false) })
test('migrates 12,000 terms over 4 MiB using byte ranges and salvages trailing junk', async () => { await verifyMigration(true) })

test('a failed migration count check leaves state absent so another session can retry', async () => {
  const files = new MemoryFiles(), local = session(files)
  files.set(LEGACY, JSON.stringify({ version: 1, terms: { api: entry('API') } }))
  local.fs.rename = async (from, to) => {
    if (to === fileOf('api')) files.set(from, '{"version":2,"terms":{}}')
    await files.rename(from, to)
  }
  await expect(updateGlossary(local, DIR, () => undefined)).rejects.toThrow('expected 1 terms, found 0')
  expect(files.has(STATE_PATH)).toBe(false)
  await updateGlossary(session(files), DIR, () => undefined)
  expect(savedGlossary(files).terms.api).toEqual(entry('API'))
})

test('legacy changes merge entry fields and retain new-session data', async () => {
  const files = new MemoryFiles(), local = session(files)
  const note = (time: number) => ({ time, kind: 'note' as const, text: 'Note ' + time })
  const usage = (input_tokens: number) => ({ input_tokens, output_tokens: 1, has_changes: false })
  files.set(LEGACY, JSON.stringify({
    version: 1, terms: { api: entry('API') }, quizzed_at: 10,
    focus_schedule: { turns: 4, unopened: 1 }, focus_history: [note(1)], haiku_usage: [usage(1)],
  }))
  await updateGlossary(local, DIR, data => {
    data.terms.api = { ...entry('API'), first_seen: 8, last_seen: 30, user_typed_at: 11, known: true, reviews: 2, review_at: 50, aliases: ['Program interface'] }
    data.terms.local = entry('local')
    data.focus_history!.push(note(3))
    data.haiku_usage!.push(usage(2))
    data.quizzed_at = 12
    return true
  })
  const newLegacy = JSON.stringify({
    version: 1, terms: { api: { ...entry('API'), first_seen: 6, last_seen: 22, user_typed_at: 15, known: false, reviews: 2, review_at: 60, aliases: ['Program interface', 'API call'], seen_count: 4 }, old: entry('old') },
    quizzed_at: 11, focus_schedule: { turns: 6, unopened: 3 }, focus_history: [note(1), note(2)], haiku_usage: [usage(1), usage(3)],
  })
  files.set(LEGACY, newLegacy)
  await updateGlossary(local, DIR, () => undefined)
  const saved = savedGlossary(files)
  expect(saved.terms).toEqual({ old: entry('old'), local: entry('local'), api: {
    ...entry('API'), first_seen: 6, last_seen: 30, user_typed_at: 15, known: false, reviews: 2, review_at: 60, aliases: ['Program interface', 'API call'], seen_count: 4,
  } })
  expect(saved.quizzed_at).toBe(12)
  expect(saved.focus_schedule).toEqual({ turns: 6, unopened: 1 })
  expect(saved.focus_history).toEqual([note(1), note(2), note(3)])
  expect(saved.haiku_usage).toEqual([usage(1), usage(2), usage(3)])
  expect(files.get(LEGACY)).toBe(newLegacy)
})

test('quarantine retains the ten newest files and a stale backup refreshes only after a write', async () => {
  const files = new MemoryFiles(), local = session(files), stateBackup = STATE_PATH + '.bak'
  seed(files, { terms: { api: entry('API') } })
  for (let index = 0; index < 10; index++) files.set(`${DIR}/quarantine/terms-0.json-${100 + index}-previous`, String(index))
  files.set(STATE_PATH, '{"version":2}}')
  await updateGlossary(local, DIR, () => undefined)
  expect(quarantine(files)).toHaveLength(10)
  expect(files.has(`${DIR}/quarantine/terms-0.json-100-previous`)).toBe(false)
  expect(files.get(stateBackup)).toBe('{"version":2}')
  await updateGlossary(local, DIR, data => { data.quizzed_at = 1; return true })
  expect(files.get(stateBackup)).toBe('{"version":2}')
  files.stats.get(stateBackup)!.mtimeMs -= 86_400_001
  await updateGlossary(local, DIR, () => undefined)
  expect(files.get(stateBackup)).toBe('{"version":2}')
  await updateGlossary(local, DIR, data => { data.quizzed_at = 2; return true })
  expect(files.get(stateBackup)).toBe(files.get(STATE_PATH))
  expect(savedGlossary(files).terms.api).toEqual(entry('API'))
})
