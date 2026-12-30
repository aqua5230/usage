import type { EngineInterface, FsStat } from 'claude-code'
import type { Glossary } from './glossary'
import { decode, emptyTerms, mergeLegacy, parseObject, readState, readTerms, SHARDS, shardOf, STATE } from './storage-data'
import type { LegacyStamp, Shard, State, StoredFile } from './storage-data'

const FILES = [...SHARDS, STATE]
const RANGE = 2 * 1024 * 1024
const WRITE_LIMIT = 4 * 1024 * 1024
const LOCK_TTL = 10_000
const BACKUP_AGE = 86_400_000
const delay = (ms: number) => new Promise(resolve => setTimeout(resolve, ms))
const randomId = () => Math.random().toString(36).slice(2)
const missing = (error: unknown) => /\bENOENT$/.test(String(error))

type Decoded = NonNullable<ReturnType<typeof decode>>
type Loaded = { stat?: FsStat; decoded?: Decoded; broken?: string }
type Lease = { version: number; expiresAt: number }

async function stat($: EngineInterface, path: string): Promise<FsStat | undefined> {
  try { return await $.fs.stat(path) } catch (error) {
    if (!missing(error) && await $.fs.exists(path)) throw error
  }
}

function sameStat(a: FsStat, b: FsStat): boolean {
  return a.version === b.version && a.size === b.size && a.mtimeMs === b.mtimeMs
}

async function readRanges($: EngineInterface, path: string, size: number): Promise<string> {
  const bytes = new Uint8Array(size)
  let offset = 0
  while (offset < size) {
    const { base64 } = await $.fs.read(path, { as: 'bytes', offset, length: Math.min(RANGE, size - offset) })
    const chunk = Uint8Array.fromBase64(base64)
    if (!chunk.length) break
    bytes.set(chunk, offset)
    offset += chunk.length
  }
  return new TextDecoder().decode(bytes.subarray(0, offset))
}

async function readText($: EngineInterface, path: string, info: FsStat): Promise<string> {
  return info.size > WRITE_LIMIT ? readRanges($, path, info.size) : $.fs.read(path)
}

async function load($: EngineInterface, dir: string, file: string, cached?: Loaded, schema = file): Promise<Loaded> {
  const path = `${dir}/${file}`
  let info = await stat($, path)
  if (!info) return {}
  if (cached?.stat && sameStat(info, cached.stat)) return cached
  for (let attempt = 0; ; attempt++) {
    try {
      const text = await readText($, path, info)
      const value = parseObject(text, false)
      if (value) {
        const decoded = decode(value, schema)
        return decoded ? { stat: info, decoded } : { stat: info, broken: text }
      }
      if (attempt) return { stat: info, broken: text }
    } catch (error) {
      if (!missing(error)) throw error
    }
    if (attempt) return {}
    await delay(50)
    info = await stat($, path)
    if (!info) return {}
  }
}

async function claimLock($: EngineInterface, path: string): Promise<Lease> {
  const owner = randomId(), deadline = Date.now() + 3_000
  do {
    try {
      const expiresAt = Date.now() + LOCK_TTL
      const claim = await $.fs.write(path, JSON.stringify({ owner, expiresAt }), { ifVersion: 0 })
      if (claim.isSet) return { version: claim.version, expiresAt }

      const info = await stat($, path)
      if (info?.version) {
        const text = await $.fs.read(path).catch(() => '')
        const lock = parseObject(text, false)
        const expiry = typeof lock?.owner === 'string' && typeof lock.expiresAt === 'number' && Number.isFinite(lock.expiresAt)
          ? lock.expiresAt : info.mtimeMs + LOCK_TTL
        if (expiry <= Date.now()) {
          const expiresAt = Date.now() + LOCK_TTL
          const stolen = await $.fs.write(path, JSON.stringify({ owner, expiresAt }), { ifVersion: info.version })
          if (stolen.isSet) return { version: stolen.version, expiresAt }
        }
      }
    } catch (error) {
      if (!/\b(ELOCKED|EBUSY)$/.test(String(error))) throw error
    }
    await delay(20 + Math.random() * 40)
  } while (Date.now() < deadline)
  throw new Error(`Timed out acquiring beginner storage lock: ${path}`)
}

function checkLease(lease: Lease): void {
  if (Date.now() >= lease.expiresAt) throw new Error('Beginner storage lock expired during a write')
}

async function atomicWrite($: EngineInterface, path: string, text: string, lease: Lease): Promise<void> {
  checkLease(lease)
  const temp = `${path}.${randomId()}.tmp`
  await $.fs.write(temp, text)
  checkLease(lease)
  await $.fs.rename(temp, path)
}

async function saveFile($: EngineInterface, path: string, text: string, lease: Lease): Promise<void> {
  await atomicWrite($, path, text, lease)
  try {
    const backup = await stat($, path + '.bak')
    if (!backup || Date.now() - backup.mtimeMs >= BACKUP_AGE) await atomicWrite($, path + '.bak', text, lease)
  } catch (error) {
    await $.ui.log(`Beginner storage could not back up ${path}: ${String(error)}`)
  }
}

async function quarantine($: EngineInterface, dir: string, source: string, lease: Lease,
  bad?: Record<string, unknown>): Promise<void> {
  checkLease(lease)
  const folder = `${dir}/quarantine`, file = source.slice(source.lastIndexOf('/') + 1)
  const name = `${file}-${Date.now()}-${randomId()}`
  const target = `${folder}/${name}`
  const text = bad && JSON.stringify(bad)
  if (text && new TextEncoder().encode(text).length <= WRITE_LIMIT) await $.fs.write(target, text)
  else await $.fs.copy(source, target)
  const files = (await $.fs.list(folder)).filter(entry => entry.name !== name && entry.kind === 'file' && !entry.isLink)
  const timestamp = (name: string) => Number(name.match(/-(\d+)-[^-]+$/)?.[1] ?? 0)
  files.sort((a, b) => timestamp(b.name) - timestamp(a.name))
  for (const entry of files.slice(9)) {
    checkLease(lease)
    await $.fs.remove(`${folder}/${entry.name}`)
  }
}

async function repair($: EngineInterface, dir: string, file: string, loaded: Loaded, lease: Lease): Promise<StoredFile | undefined> {
  const path = `${dir}/${file}`
  let decoded = loaded.decoded, action = '', source = path
  if (loaded.broken !== undefined) {
    await quarantine($, dir, path, lease)
    decoded = decode(parseObject(loaded.broken, true), file)
    action = 'salvaged the JSON prefix'
    if (!decoded) {
      source = path + '.bak'
      decoded = (await load($, dir, file + '.bak', undefined, file)).decoded
      action = decoded ? 'restored the backup' : 'reset the file'
    }
  }
  if (decoded?.bad) {
    await quarantine($, dir, source, lease, decoded.bad)
    if (!action) action = 'removed invalid entries'
  }
  if (decoded?.dirty && !action) action = 'repaired optional metadata'
  if (!action) return decoded?.data
  const replacement: StoredFile = decoded?.data ?? (file === STATE ? { version: 2 } : { version: 2, terms: emptyTerms() })
  await saveFile($, path, JSON.stringify(replacement), lease)
  await $.ui.log(`Beginner storage ${file}: ${action}`)
  return replacement
}

function assemble(parts: (StoredFile | undefined)[], clone: boolean): { data: Glossary; legacy?: LegacyStamp } {
  const { legacy, version: _version, ...state } = (parts.at(-1) as State | undefined) ?? { version: 2 }
  const data: Glossary = { ...state, version: 1, terms: emptyTerms() }
  for (const part of parts) {
    if (!part || !('terms' in part)) continue
    for (const [key, row] of Object.entries(part.terms)) {
      data.terms[key] = clone ? { ...row, ...(row.aliases && { aliases: [...row.aliases] }) } : row
    }
  }
  if (clone) {
    if (data.focus_history) data.focus_history = data.focus_history.map(row => ({ ...row }))
    if (data.focus_schedule) data.focus_schedule = { ...data.focus_schedule }
    if (data.haiku_usage) data.haiku_usage = data.haiku_usage.map(row => ({ ...row }))
  }
  return { data, legacy }
}

function serialize(data: Glossary, legacy?: LegacyStamp): string[] {
  const { terms, version: _version, ...metadata } = data
  const byFile = new Map<string, Shard>(SHARDS.map(file => [file, { version: 2, terms: emptyTerms() }]))
  for (const [key, row] of Object.entries(terms)) byFile.get(shardOf(key))!.terms[key] = row
  return [...byFile.values(), { version: 2, ...metadata, ...(legacy && { legacy }) }].map(value => JSON.stringify(value))
}

async function saveChanges($: EngineInterface, dir: string, before: (string | undefined)[],
  after: string[], lease: Lease, expectedCount?: number): Promise<void> {
  for (let i = 0; i < SHARDS.length; i++) {
    if (before[i] !== after[i]) await saveFile($, `${dir}/${SHARDS[i]}`, after[i]!, lease)
  }
  if (expectedCount !== undefined) {
    const saved = await Promise.all(SHARDS.map(file => load($, dir, file)))
    const total = saved.reduce((sum, file) => sum + Object.keys((file.decoded?.data as Shard | undefined)?.terms ?? {}).length, 0)
    if (total !== expectedCount || saved.some(file => !file.decoded || file.decoded.bad)) {
      throw new Error(`Beginner storage migration verification failed: expected ${expectedCount} terms, found ${total}`)
    }
  }
  if (before.at(-1) !== after.at(-1)) await saveFile($, `${dir}/${STATE}`, after.at(-1)!, lease)
}

async function refreshLegacy($: EngineInterface, dir: string, data: Glossary, legacy: LegacyStamp | undefined,
  needsState: boolean, lease: Lease): Promise<LegacyStamp | undefined> {
  const path = `${dir.slice(0, dir.lastIndexOf('/'))}/glossary.json`
  const info = await stat($, path)
  if (!info || (legacy?.size === info.size && legacy.mtimeMs === info.mtimeMs)) {
    if (needsState) await saveFile($, `${dir}/${STATE}`, '{"version":2}', lease)
    return legacy
  }

  const before = needsState ? [] : serialize(data, legacy)
  let current = info, text = await readRanges($, path, current.size), value = parseObject(text, false)
  let afterRead = await stat($, path)
  if (!value || !afterRead || !sameStat(current, afterRead)) {
    await delay(50)
    const retry = await stat($, path)
    if (!retry) throw new Error('Legacy glossary disappeared during migration')
    current = retry
    text = await readRanges($, path, current.size)
    value = parseObject(text, false)
    afterRead = await stat($, path)
    if (!afterRead || !sameStat(current, afterRead)) throw new Error('Legacy glossary changed during migration')
  }
  const wasBroken = !value
  value ??= parseObject(text, true)
  const usable = value?.version === 1 && value.terms && typeof value.terms === 'object' && !Array.isArray(value.terms)
  if (wasBroken || !usable) await quarantine($, dir, path, lease)
  let imported = 0, expected = needsState ? Object.keys(data.terms).length : undefined
  if (usable && value) {
    const { terms, bad } = readTerms(value.terms as Record<string, unknown>)
    if (bad) await quarantine($, dir, path, lease, bad)
    const keys = Object.keys(terms)
    imported = keys.length
    if (expected !== undefined) expected += keys.filter(key => !(key in data.terms)).length
    mergeLegacy(data, readState(value), terms)
  }
  const stamp = { size: current.size, mtimeMs: current.mtimeMs }
  await saveChanges($, dir, before, serialize(data, stamp), lease, expected)
  const action = usable ? `${needsState ? 'imported' : 'merged'} ${imported} terms${wasBroken ? ' from a salvaged JSON prefix' : ''}`
    : 'could not recover legacy data'
  await $.ui.log(`Beginner storage glossary.json: ${action}`)
  return stamp
}

export function createStorage() {
  return { cache: new Map<string, Loaded>(), pending: new Map<string, Promise<unknown>>() }
}

const storage = createStorage()

export async function readGlossary($: EngineInterface, dir: string, { cache } = storage): Promise<Glossary> {
  const files = await Promise.all(FILES.map(async file => {
    const path = `${dir}/${file}`
    const loaded = await load($, dir, file, cache.get(path))
    if (loaded.decoded) cache.set(path, loaded)
    else cache.delete(path)
    return loaded.decoded?.data
  }))
  return assemble(files, true).data
}

async function writeGlossary<T>($: EngineInterface, dir: string, mutate: (data: Glossary) => T | undefined): Promise<T | undefined> {
  const path = `${dir}/lock`, lease = await claimLock($, path)
  try {
    for (const entry of await $.fs.list(dir)) {
      if (entry.kind === 'file' && entry.name.endsWith('.tmp') && Date.now() - entry.mtimeMs > 60_000) {
        checkLease(lease)
        await $.fs.remove(`${dir}/${entry.name}`)
      }
    }
    const files = await Promise.all(FILES.map(file => load($, dir, file)))
    const parts = []
    for (const [i, file] of FILES.entries()) parts.push(await repair($, dir, file, files[i]!, lease))
    const { data, legacy } = assemble(parts, false)
    const stamp = await refreshLegacy($, dir, data, legacy, !parts.at(-1), lease)
    const before = serialize(data, stamp)
    checkLease(lease)
    const result = mutate(data)
    if (result !== undefined) await saveChanges($, dir, before, serialize(data, stamp), lease)
    return result
  } finally {
    try { await $.fs.remove(path, { ifVersion: lease.version }) } catch (error) {
      await $.ui.log(`Beginner storage could not release lock: ${String(error)}`)
    }
  }
}

// Mutations are synchronous. Return undefined when there is no change to save.
export async function updateGlossary<T>($: EngineInterface, dir: string, mutate: (data: Glossary) => T | undefined,
  { pending } = storage): Promise<T | undefined> {
  const write = (pending.get(dir) ?? Promise.resolve()).catch(() => {}).then(() => writeGlossary($, dir, mutate))
  pending.set(dir, write)
  try {
    return await write
  } finally {
    if (pending.get(dir) === write) pending.delete(dir)
  }
}
