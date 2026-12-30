import type { EngineInterface, FsReadOptions, FsStat, On } from 'claude-code'
import type { Glossary } from './glossary'
import { SHARDS, shardOf, STATE } from './storage-data'

export const DIR = '/test/.usage/beginner'
export const STATE_PATH = `${DIR}/${STATE}`
export const LEGACY = '/test/.usage/glossary.json'
export const LIMIT = 4 * 1024 * 1024
export const normalizePath = (path: string) => path.replaceAll('\\', '/').replace(/^[a-z]:/i, '')

let revision = 0
export class MemoryFiles extends Map<string, string> {
  readonly stats = new Map<string, FsStat>()

  set(path: string, text: string): this {
    this.stats.set(path, { kind: 'file', size: new TextEncoder().encode(text).length, mtimeMs: Date.now(), isLink: false, version: ++revision })
    return super.set(path, text)
  }

  delete(path: string): boolean {
    this.stats.delete(path)
    return super.delete(path)
  }

  stat = async (path: string): Promise<FsStat> => {
    const info = this.stats.get(path)
    if (!info) throw new Error(`${path} failed: ENOENT`)
    return { ...info }
  }

  read = async (path: string, options?: FsReadOptions) => {
    const text = this.get(path)
    if (text === undefined) throw new Error(`${path} failed: ENOENT`)
    const bytes = new TextEncoder().encode(text)
    const offset = options?.offset ?? 0
    const chunk = bytes.subarray(offset, options?.length === undefined ? undefined : offset + options.length)
    if (chunk.length > LIMIT) throw new Error('read too large')
    return options?.as === 'bytes' ? { base64: chunk.toBase64() } : new TextDecoder().decode(chunk)
  }

  write = async (path: string, text: string, condition?: { ifVersion: number }) => {
    const version = this.stats.get(path)?.version ?? 0
    if (condition && condition.ifVersion !== version) return { isSet: false, version }
    if (new TextEncoder().encode(text).length > LIMIT) throw new Error('write too large')
    this.set(path, text)
    if (condition) return { isSet: true, version: this.stats.get(path)!.version! }
  }

  remove = async (path: string, condition?: { ifVersion: number }) => {
    const version = this.stats.get(path)?.version ?? 0
    if (condition && condition.ifVersion !== version) return { isDeleted: false, version }
    const isDeleted = this.delete(path)
    if (condition) return { isDeleted, version: 0 }
    if (!isDeleted) throw new Error(`${path} failed: ENOENT`)
  }

  rename = async (from: string, to: string) => {
    const text = this.get(from)
    if (text === undefined) throw new Error(`${from} failed: ENOENT`)
    this.set(to, text)
    this.delete(from)
  }

  copy = async (from: string, to: string) => {
    const text = this.get(from)
    if (text === undefined) throw new Error(`${from} failed: ENOENT`)
    this.set(to, text)
    this.stats.get(to)!.mtimeMs = this.stats.get(from)!.mtimeMs
  }

  list = async (path: string) => [...this.stats].flatMap(([file, info]) => {
    const name = file.startsWith(path + '/') ? file.slice(path.length + 1) : ''
    return name && !name.includes('/') ? [{ ...info, name }] : []
  })

  fs = {
    exists: async (path: string) => this.has(path), stat: this.stat, read: this.read,
    write: this.write, remove: this.remove, rename: this.rename, copy: this.copy, list: this.list,
  } as EngineInterface['fs']
}

export function seed(files: MemoryFiles, data: Partial<Glossary> = {}): void {
  const { terms = {}, version: _version, ...state } = data
  files.set(STATE_PATH, JSON.stringify({ version: 2, ...state }))
  const shards = new Map<string, Glossary['terms']>()
  for (const [key, row] of Object.entries(terms)) {
    const name = shardOf(key)
    const shard = shards.get(name) ?? Object.create(null)
    shard[key] = row
    shards.set(name, shard)
  }
  for (const file of SHARDS) {
    const path = `${DIR}/${file}`, shard = shards.get(file)
    if (shard) files.set(path, JSON.stringify({ version: 2, terms: shard }))
    else files.delete(path)
  }
}

export function savedGlossary(files: MemoryFiles): Glossary {
  const terms: Glossary['terms'] = {}
  for (const file of SHARDS) {
    const text = files.get(`${DIR}/${file}`)
    if (text) Object.assign(terms, JSON.parse(text).terms)
  }
  return { ...JSON.parse(files.get(STATE_PATH) ?? '{}'), version: 1, terms }
}

type StubOptions = {
  beforeRead?: (path: string) => void
  beforeWrite?: (path: string) => void
  beforeRename?: (path: string, text: string) => void | Promise<void>
  afterRename?: (path: string) => void
  log?: (message: string) => void
}

export function stubStorage(on: On, files: MemoryFiles, options: StubOptions = {}): void {
  const key = (path: string) => path.endsWith('/usage-beginner.json') ? 'usage-beginner.json' : normalizePath(path)
  on('fs.exists', (_$, e) => ({ value: files.has(key(e.path)) }))
  on('fs.stat', async (_$, e) => ({ value: await files.stat(key(e.path)) }))
  on('fs.read', (_$, e) => {
    const path = key(e.path)
    options.beforeRead?.(path)
    const value = files.get(path)
    if (value === undefined) throw new Error(`${path} failed: ENOENT`)
    return { value: e.as === 'bytes' ? { base64: new TextEncoder().encode(value).toBase64() } : value }
  })
  on('fs.write', async (_$, e) => {
    const path = key(e.path)
    options.beforeWrite?.(path)
    return { value: await files.write(path, e.text, e.ifVersion === undefined ? undefined : { ifVersion: e.ifVersion }) }
  })
  on('fs.remove', async (_$, e) => ({ value: await files.remove(key(e.path), e.ifVersion === undefined ? undefined : { ifVersion: e.ifVersion }) }))
  on('fs.rename', async (_$, e) => {
    const from = key(e.from), to = key(e.to)
    await options.beforeRename?.(to, files.get(from)!)
    await files.rename(from, to)
    options.afterRename?.(to)
    return { value: undefined }
  })
  on('fs.copy', async (_$, e) => { await files.copy(key(e.from), key(e.to)); return { value: undefined } })
  on('ui.log', (_$, e) => { options.log?.(e.text); return { value: undefined } })
  on('fs.list', async (_$, e) => ({ value: await files.list(key(e.path)) }))
}
