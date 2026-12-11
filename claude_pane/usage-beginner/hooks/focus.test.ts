import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'
import type { ModelCompleteRequest, On, ToolResultOf } from 'claude-code'
import { changeOf, changesExcerpt, commandsExcerpt, focusKind, keptCommand, parseTurnReply } from './focus'

const path = '/test/main.ts'
const glossaryPath = '/test/.usage/glossary.json'
const patch = { oldStart: 39, oldLines: 2, newStart: 39, newLines: 2, lines: [' const x = 1', '-return x', '+return x + 1'] }
const edit: ToolResultOf<'Edit'> = {
  filePath: path, originalFile: 'return x', oldString: 'return x', newString: 'return x + 1',
  structuredPatch: [patch], userModified: false, replaceAll: false,
}
const term = { term: 'API', plain: 'Lets programs talk', example: 'Get the weather' }
const focus = {
  note: 'It now adds one before giving the answer.',
  question: 'What will the function return when x is 2?',
  file: path, lines: '40-40', risky: false,
}
const usage = { input_tokens: 11, output_tokens: 7, cache_creation_input_tokens: 3, cache_read_input_tokens: 9 }
const readPath = (file: string) => file.replaceAll('\\', '/').replace(/^[a-z]:/i, '')
const configPath = 'usage-beginner.json'
const fileKey = (file: string) => file.endsWith(configPath) ? configPath : readPath(file)
const settle = () => new Promise(resolve => setTimeout(resolve, 10))

test('Edit and Write results become unified diffs, skipping unwritten and unchanged files', () => {
  expect(changeOf(edit)).toEqual({
    file: path, diff: '--- /test/main.ts\n+++ /test/main.ts\n@@ -39,2 +39,2 @@\n const x = 1\n-return x\n+return x + 1',
  })
  const write: ToolResultOf<'Write'> = { type: 'create', filePath: '/test/new.ts', content: 'a\nb\n', originalFile: null, structuredPatch: [] }
  expect(changeOf(write)?.diff).toBe('--- /dev/null\n+++ /test/new.ts\n@@ -0,0 +1,2 @@\n+a\n+b')
  expect(changeOf({ ...write, structuredPatch: [{ oldStart: 0, oldLines: 0, newStart: 1, newLines: 1, lines: ['+from patch'] }] })?.diff).toContain('+from patch')
  const empty = changeOf({ ...write, content: '' })!
  const created = { ...focus, file: write.filePath, lines: '1', note: 'Claude created an empty file.' }
  expect(parseTurnReply(JSON.stringify({ terms: [], focus: created }), [empty]).focus?.preview).toEqual([])
  expect(changeOf({ ...write, type: 'update', originalFile: write.content })).toBeUndefined()
  expect(changeOf({ ...edit, staged: true })).toBeUndefined()
  expect(changeOf({ ...edit, structuredPatch: [] })).toBeUndefined()
})

test('changes excerpt includes its truncation marker within 4000 characters', () => {
  expect(changesExcerpt([{ file: path, diff: 'x'.repeat(4000) }])).toBe('x'.repeat(4000))
  const long = changesExcerpt([{ file: path, diff: 'x'.repeat(2000) }, { file: path, diff: 'x'.repeat(2100) }])
  expect(long).toHaveLength(4000)
  expect(long).toBe('x'.repeat(2000) + '\n' + 'x'.repeat(1987) + '…(truncated)')
  expect(changesExcerpt([{ file: path, diff: 'x'.repeat(3987) + '😀'.repeat(10) }])).toBe('x'.repeat(3987) + '…(truncated)')
})

test('filters listed read-only commands, including quoted shell separators', () => {
  const commands = ['ls', 'cat', 'head', 'tail', 'wc', 'grep', 'rg', 'find', 'pwd', 'echo',
    'which', 'file', 'stat', 'du', 'df', 'git status', 'git log', 'git diff', 'git show', 'sed -n']
  for (const command of commands) expect(keptCommand(`  ${command} /test/file`)).toBeUndefined()
  expect(keptCommand('git status && cat /test/file; sed -n \'1;2p\' /test/file | head')).toBeUndefined()
  expect(keptCommand('echo "a && b; c | d" && echo \\;')).toBeUndefined()
  expect(keptCommand('cd /test/dir && ls')).toBeUndefined()
  expect(keptCommand('cd /test/dir && rm old.txt')).toBe('cd /test/dir && rm old.txt')
  expect(keptCommand('  \n')).toBeUndefined()
})

test('retains a whole compound command if any segment can change something', () => {
  for (const command of [
    'ls && rm /test/old.txt', 'git status; git push', 'cat /test/input | tee /test/output',
    'git status || npm install', 'ls\npython /test/update.py', 'sed -i s/a/b/ /test/file',
    'echo "{}" > /test/config.json', 'git diff --output=/test/changes.patch', 'find /test -delete',
    'sed -n -i s/a/b/p /test/file', 'echo "$(python /test/write.py)"',
  ]) expect(keptCommand(command)).toBe(command)
  const long = 'echo ' + 'x'.repeat(300) + '; git push'
  expect(keptCommand(long)).toBe(long.slice(0, 300))
  expect(keptCommand('python ' + 'x'.repeat(292) + '😀')).toBe('python ' + 'x'.repeat(292))
})

test('command excerpts cap the joined text including the truncation marker', () => {
  const commands = Array.from({ length: 5 }, () => 'x'.repeat(299))
  expect(commandsExcerpt(commands)).toBe(commands.join('\n'))
  const long = commandsExcerpt([...commands, 'other'])
  expect(long).toHaveLength(1500)
  expect(long).toBe(commands.join('\n').slice(0, 1488) + '…(truncated)')
  expect(commandsExcerpt(['x'.repeat(1487) + '😀'.repeat(10)])).toBe('x'.repeat(1487) + '…(truncated)')
})

test('focus reply accepts an object, fenced object and legacy term array', () => {
  const changes = [changeOf(edit)!]
  const text = JSON.stringify({ terms: [term], focus })
  const terms = [{ ...term, sourceTerm: term.term }]
  const expected = { terms, focus: { ...focus, preview: ['-return x', '+return x + 1'] } }
  expect(parseTurnReply(text, changes)).toEqual(expected)
  expect(parseTurnReply('Here you go:\n```json\n' + text + '\n```', changes)).toEqual(expected)
  expect(parseTurnReply(JSON.stringify([term]), changes)).toEqual({ terms, focus: undefined })
})

test('a file written then edited previews the newest change', () => {
  const lines = ['+import time', '+    time.sleep(1)']
  const written = { file: path, diff: `--- /dev/null\n+++ ${path}\n@@ -0,0 +1,2 @@\n${lines.join('\n')}` }
  const edited = { file: path, diff: `--- ${path}\n+++ ${path}\n@@ -2,1 +2,1 @@\n-    time.sleep(1)\n+    time.sleep(2 ** attempt)` }
  const reply = JSON.stringify({ terms: [], focus: { ...focus, file: path, lines: '2' } })
  expect(parseTurnReply(reply, [written, edited]).focus?.preview).toEqual(['-    time.sleep(1)', '+    time.sleep(2 ** attempt)'])
})

test('explanations match the operation and original code in the selected file', () => {
  const other = { file: '/test/other.ts', diff: '--- /test/other.ts\n+++ /test/other.ts\n@@ -0,0 +1,1 @@\n+other()' }
  const earlier = { file: path, diff: '--- /dev/null\n+++ /test/main.ts\n@@ -0,0 +1,1 @@\n+	setup()' }
  const explain = [
    { op: 'add', code: '  return x + 1\t', plain: 'Give one more' },
    { op: 'del', code: '\treturn x  ', plain: 'Stop giving the same number' },
    { op: 'del', code: 'return x + 1', plain: 'Wrong operation' },
    { op: 'add', code: 'return x+1', plain: 'Changed inner spacing' },
    { op: 'add', code: 'const x = 1', plain: 'Unchanged line' },
    { op: 'add', code: 'other()', plain: 'Other file' },
    { op: 'add', code: '++ /test/main.ts', plain: 'File heading' },
    { op: 'add', code: 'setup()', plain: 'Get ready first' },
  ]
  const reply = JSON.stringify({ terms: [], focus: { ...focus, explain } })
  expect(parseTurnReply(reply, [earlier, changeOf(edit)!, other]).focus?.explain).toEqual([
    { op: 'add', code: 'return x + 1', plain: 'Give one more' },
    { op: 'del', code: 'return x', plain: 'Stop giving the same number' },
    explain[7],
  ])
})

test('explanations clean and cap plain text and drop judgments or empty descriptions', () => {
  const add = { op: 'add', code: 'return x + 1' }
  const explain = [
    { ...add, plain: 'It fixed a bug.' },
    { ...add, plain: 'It fixed a b\u200bug.' },
    { ...add, plain: '\u200b' },
    { ...add, plain: '\u{E0001}Give one more' },
    { ...add, plain: '  Give \u001b[31mone   more\n' },
    { ...add, plain: '字'.repeat(31) },
  ]
  const reply = JSON.stringify({ terms: [], focus: { ...focus, explain } })
  expect(parseTurnReply(reply, [changeOf(edit)!]).focus?.explain).toEqual([
    { ...add, plain: 'Give one more' },
    { ...add, plain: '字'.repeat(29) + '…' },
  ])
})

test('only the first four valid explanations are kept', () => {
  const lines = ['one()', 'two()', 'three()', 'four()', 'five()']
  const change = changeOf({ ...edit, structuredPatch: [{ ...patch, newLines: 5, lines: lines.map(line => '+' + line) }] })!
  const explain = lines.map(code => ({ op: 'add', code, plain: 'Do this next' }))
  const reply = JSON.stringify({
    terms: [], focus: { ...focus, lines: '39-43',
      explain: [null, { op: 'edit', code: 'one()', plain: 'Do this next' }, ...explain],
    },
  })
  expect(parseTurnReply(reply, [change]).focus?.explain).toEqual(explain.slice(0, 4))
})

test('invalid focus leaves grounded terms available', () => {
  for (const bad of [
    { file: '/unknown' }, { lines: '39' }, { lines: '42-40' }, { lines: '1:2' },
    { risky: 'false' }, { question: '' }, { note: 'It fixed a bug.' }, { note: '這裡可能有問題。' },
  ]) {
    const result = parseTurnReply(JSON.stringify({ terms: [term], focus: { ...focus, ...bad } }), [changeOf(edit)!])
    expect(result.focus).toBeUndefined()
    expect(result.terms).toHaveLength(1)
  }
})

test('unrequested accepts only exact changed basenames, up to three distinct files', () => {
  const changes = [changeOf(edit)!, ...['C:\\work\\config.json', '/test/settings.yml', '/test/notes.md'].map(file => ({ file, diff: '' }))]
  const reply = JSON.stringify({ terms: [], focus: { ...focus, unrequested: [
    '/test/main.ts', null, 'absent.ts', 'Config.json', 'config.json', 'config.json', 'notes.md', 'settings.yml', 'main.ts',
  ] } })
  expect(parseTurnReply(reply, changes).focus?.unrequested).toEqual(['config.json', 'notes.md', 'settings.yml'])
})

test('actions require retained commands and are cleaned and capped independently', () => {
  const reply = JSON.stringify({ terms: [], focus: {
    ...focus, before: '  Give the same   number ', after: '字'.repeat(31),
    actions: [null, 'Fixed a b\u200bug', '\u200b', '  Installed   a tool  ', '字'.repeat(31), 'Removed old files'],
  } })
  const changes = [changeOf(edit)!]
  expect(parseTurnReply(reply, changes).focus?.actions).toBeUndefined()
  const card = parseTurnReply(reply, changes, true).focus
  expect(card?.actions).toEqual(['Installed a tool', '字'.repeat(29) + '…'])
  expect(card?.before).toBe('Give the same number')
  expect(card?.after).toBe('字'.repeat(29) + '…')
})

test('focus note is capped and the preview keeps at most four changed lines at the requested range', () => {
  const lines = ['-last old line', ...Array.from({ length: 11 }, (_, i) => `+    line ${i}`)]
  const change = changeOf({ ...edit, structuredPatch: [{ ...patch, oldLines: 1, newLines: 11, lines }] })!
  const result = parseTurnReply(JSON.stringify({
    terms: [], focus: { ...focus, note: '字'.repeat(61), lines: '39-49' },
  }), [change])
  expect(result.focus?.note).toBe('字'.repeat(59) + '…')
  expect(result.focus?.preview).toEqual(lines.slice(0, 4))
})

test('risky changes always show notes and the persisted skip count gives the 4/12 turn intervals', () => {
  expect([1, 2, 3, 4, 8].map(turn => focusKind(false, turn))).toEqual(['note', 'note', 'note', 'question', 'question'])
  const reduced = { turns: 28, unopened: 4, last_question_turn: 16 }
  expect([20, 24, 28].map(turn => focusKind(false, turn, reduced))).toEqual(['note', 'note', 'question'])
  expect(focusKind(true, 4)).toBe('note')
  expect(focusKind(true, 28, reduced)).toBe('note')
})

function setup($: Engine, on: On, beforeEdit?: () => Promise<void>, bashDiff?: ToolResultOf<'Bash'>['bashEditDiff']) {
  let replyText = JSON.stringify({ terms: [term], focus })
  let now = 1_000_000
  const files = new Map([[glossaryPath, '{"version":1,"terms":{}}']])
  const calls: ModelCompleteRequest[] = []
  on('env.get', () => ({ value: '/test' }))
  on('clock.now', () => ({ value: now }))
  on('fs.exists', (_$, e) => ({ value: files.has(fileKey(e.path)) }))
  on('fs.read', (_$, e) => ({ value: files.get(fileKey(e.path)) ?? '{}' }))
  on('fs.write', (_$, e) => { files.set(readPath(e.path), e.text); return { value: undefined } })
  on('turn.start', (_$, e) => ({ turnId: e.turnId }))
  on('turn.complete', (_$, e) => ({ text: e.answer }))
  on('tool.call', { tool: 'Edit' }, async (_$, e) => {
    await beforeEdit?.()
    if (e.file_path === '/denied') return { deny: 'denied' }
    if (e.file_path === '/error') return { isError: true, result: 'failed' }
    return { result: { ...edit, filePath: e.file_path } }
  })
  on('tool.call', { tool: 'Write' }, (_$, e) => ({ result: {
    type: 'create', filePath: e.file_path, content: e.content, originalFile: null, structuredPatch: [],
  } }))
  on('tool.call', { tool: 'Bash' }, (_$, e) => {
    if (e.command === 'rm /test/denied') return { deny: 'denied' }
    if (e.command.endsWith('/test/missing')) return { isError: true, result: 'file missing' }
    return { result: { stdout: '', stderr: '', interrupted: false, ...(bashDiff && { bashEditDiff: bashDiff }) } }
  })
  on('model.complete', (_$, e) => {
    calls.push(e)
    return { value: { isAnswered: true, text: replyText, usage } }
  })
  on('command.register', (_$, e) => ({ value: { command: e.name } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_$, e) => ({ cwd: e.cwd }))
  on('ui.render', () => ({ type: 'Box', props: {}, children: [] }))
  const band = {
    isWorking: false, hasSurvey: false, maxRows: 20, bodyColumns: 100,
    scroll: { offset: 0, bodyRows: 20 }, view: {},
  }
  const start = (turnId: string, text = '') => $.turn.start({ text, turnId })
  const complete = (turnId: string, answer = 'API', agentId?: string) =>
    $.turn.complete({ reason: 'answer', answer, durationMs: 1, isAborted: false, turnId, agentId })
  const callEdit = (file_path = path, agentId?: string) => {
    const input = { tool: 'Edit' as const, file_path, old_string: 'return x', new_string: 'return x + 1', agentId }
    return $.tool.call(input)
  }
  const callBash = (command: string, agentId?: string) => {
    const input = { tool: 'Bash' as const, command, agentId }
    return $.tool.call(input)
  }
  return {
    files, calls, start, complete, callEdit, callBash, band,
    saved: () => JSON.parse(files.get(glossaryPath)!),
    reply: (text: object) => { replyText = JSON.stringify(text) },
    tick: () => { now++ },
    mount: (props = band) => $.ui.mount({ plugin: 'usage-beginner', surface: 'terminal', component: 'AbovePrompt', props }),
    mountHistory: async () => {
      await $.command.run({ command: 'terms', args: '', origin: { kind: 'composer' }, presentation: { isFullscreen: true, columns: 100 } })
      return $.ui.mount({
        plugin: 'usage-beginner', surface: 'terminal', component: 'Pane', requestId: 'usage-beginner-terms',
        props: { title: 'Term history', isFocused: true, bodyColumns: 100, placement: 'dock', scroll: { offset: 0, bodyRows: 20 }, view: {} },
      })
    },
  }
}

test('main Edit and Write trigger one Haiku call for a short answer, and turn.start drops old changes', async ($, on) => {
  const h = setup($, on)
  await h.start('old')
  await h.callEdit('/old.ts')
  await h.start('main', 'Update main.ts')
  expect((await h.callEdit()).result?.filePath).toBe(path)
  await $.tool.call({ tool: 'Write', file_path: '/test/new.ts', content: 'const y = 2' })
  await h.callEdit('/denied')
  await h.callEdit('/error')
  await h.complete('sub', 'API '.repeat(51), 'agent-1')
  expect(h.calls).toHaveLength(0)
  await h.complete('main')
  await settle()
  expect(h.calls).toHaveLength(1)
  const sent = h.calls[0]!
  expect(sent.model).toBe('haiku')
  expect(sent.prompt).toContain('<answer>\nAPI\n</answer>')
  expect(sent.prompt).toContain('<request>\nUpdate main.ts\n</request>')
  expect(sent.prompt).toContain('<changes>\n' + changeOf(edit)!.diff + '\n--- /dev/null\n+++ /test/new.ts\n@@ -0,0 +1,1 @@\n+const y = 2\n</changes>')
  expect(sent.prompt).not.toContain('/old.ts')
  expect(sent.prompt).not.toContain('/denied')
  expect(sent.prompt).not.toContain('/error')
  expect(sent.system).toContain('(1) a large block of code was deleted, (2) a file the user did not mention in this turn was changed, (3) existing behavior changed')
  expect(sent.system).toContain('without judging it')
  expect(sent.system).toContain('at most 4 lines from the selected change')
  expect(sent.system).toContain('Skip blank lines, lines with only brackets, and lines that only moved or changed indentation.')
  expect(sent.system).toContain('Choose a deleted line only if it matters to the explanation.')
  expect(sent.system).toContain('one everyday sentence of at most 30 characters')
  expect(sent.system).toContain('In both note and plain, avoid all technical terms')
  expect(sent.system).toContain('"explain":[{"op":"add","code":"original code line","plain":"what the line does"}]')
  expect(h.saved().haiku_usage).toEqual([{ input_tokens: 11, output_tokens: 7, has_changes: true }])
  await h.start('no-changes')
  await h.complete('no-changes')
  await settle()
  expect(h.calls).toHaveLength(1)
})

test('subagent Edit result cannot contribute code to a main turn', async ($, on) => {
  const h = setup($, on)
  await h.start('main')
  await h.callEdit('/child.ts', 'agent-1')
  await h.complete('main')
  await settle()
  expect(h.calls).toHaveLength(0)
  expect(h.saved().focus_schedule).toBeUndefined()
})

test('main Bash and edits share one call with at most ten commands from the current turn', async ($, on) => {
  const h = setup($, on)
  await h.start('old')
  await h.callBash('rm /test/old')
  await h.start('main', 'Update main.ts')
  await h.callBash('rm /test/child', 'agent-1')
  await h.callBash('rm /test/denied')
  await h.callBash('git status')
  await h.callEdit()
  const commands = ['rm /test/one && cat /test/missing', ...Array.from({ length: 11 }, (_, i) => `ls && rm /test/file-${i}`)]
  for (const command of commands) await h.callBash(command)
  await h.complete('main')
  await settle()
  expect(h.calls).toHaveLength(1)
  expect(h.calls[0]!.prompt).toContain('<changes>\n' + changeOf(edit)!.diff + '\n</changes>')
  expect(h.calls[0]!.prompt).toContain('<commands>\n' + commands.slice(0, 10).join('\n') + '\n</commands>')
  expect(h.calls[0]!.system).toContain('If <commands> shows file deletion, uploading changes')
  expect(h.calls[0]!.system).toContain('Use only <commands> as evidence')
  expect(h.saved().focus_schedule.turns).toBe(1)
})

test('commands alone show a note and actions without a toggle, and survive in history', async ($, on) => {
  const h = setup($, on)
  h.files.set(glossaryPath, JSON.stringify({ version: 1, terms: {}, focus_schedule: { turns: 3, unopened: 0 } }))
  const note = 'Claude removed the old files.'
  const action = 'Removed three files'
  h.reply({ terms: [], focus: { note, actions: [action] } })
  await h.start('commands')
  await h.callBash('rm /test/one /test/two /test/three')
  await h.complete('commands', '')
  const ui = await h.mount()
  for (let i = 0; i < 30 && !(await ui.find({ text: note })); i++) await ui.redraw()
  expect(await ui.find({ text: 'This turn’s highlight' })).toBeDefined()
  expect(await ui.find({ text: 'Also this turn  ' + action })).toBeDefined()
  expect(await ui.find({ key: 'focus-toggle' })).toBeUndefined()
  expect(await ui.find({ text: 'Your turn to think' })).toBeUndefined()
  expect(h.calls).toHaveLength(1)
  expect(h.calls[0]!.prompt).toContain('<commands>\nrm /test/one /test/two /test/three\n</commands>')
  await settle()
  expect(h.saved().focus_schedule).toEqual({ turns: 4, unopened: 0 })
  expect(h.saved().focus_history).toEqual([{ time: 1_000_000, kind: 'note', text: note, actions: [action] }])
  const history = await h.mountHistory()
  expect(await history.find({ text: 'Also this turn  ' + action })).toBeDefined()
})

test('uses Bash-reported changed filenames even when only some code is available', async ($, on) => {
  const h = setup($, on, undefined, {
    files: [{ filePath: path, hunks: [patch] }], moreFiles: 1, changedFiles: [path, '/test/config.json'],
  })
  h.reply({ terms: [], focus: { ...focus, unrequested: ['config.json', 'fake.json'] } })
  await h.start('main', 'Update main.ts')
  await h.callBash('python /test/write-files.py')
  await h.complete('main')
  const ui = await h.mount()
  for (let i = 0; i < 30 && !(await ui.find({ key: 'focus-toggle' })); i++) await ui.redraw()
  expect(h.calls[0]!.prompt).toContain('<changes>\n' + changeOf(edit)!.diff + '\n--- /test/config.json\n+++ /test/config.json\n</changes>')
  expect(await ui.find({ text: 'It also changed files you didn’t mention: config.json' })).toBeDefined()
  await settle()
  const history = await h.mountHistory()
  expect(await history.find({ text: 'It also changed files you didn’t mention: config.json' })).toBeDefined()
})

test('commands sent to Haiku are clipped individually and together', async ($, on) => {
  const h = setup($, on)
  await h.start('main')
  for (let i = 0; i < 6; i++) await h.callBash(`python /test/script.py ${'x'.repeat(300)} OMIT`)
  await h.complete('main')
  await settle()
  const commands = h.calls[0]!.prompt.split('<commands>\n')[1]!.split('\n</commands>')[0]!
  expect(commands).toHaveLength(1500)
  expect(commands.split('\n')[0]).toHaveLength(300)
  expect(commands.endsWith('…(truncated)')).toBe(true)
  expect(commands).not.toContain('OMIT')
})

test('an Edit returning after the next main turn starts cannot leak into it', async ($, on) => {
  let release = () => {}, entered = () => {}
  const pending = new Promise<void>(resolve => { release = resolve })
  const editing = new Promise<void>(resolve => { entered = resolve })
  const h = setup($, on, async () => {
    entered()
    await pending
  })
  await h.start('old')
  const late = h.callEdit('/late.ts')
  await editing
  await h.start('new')
  release()
  await late
  await h.complete('new')
  await settle()
  expect(h.calls).toHaveLength(0)
})

test('quota pauses short changed turns before any model call', async ($, on) => {
  const h = setup($, on)
  h.files.set('/test/.claude/usage-status.json', JSON.stringify({
    rate_limits: { five_hour: { used_percentage: 90 } }, _received_at_ts: 100,
  }))
  await h.start('paused')
  await h.callEdit()
  await h.complete('paused')
  await settle()
  expect(h.calls).toHaveLength(0)
  expect(h.saved().haiku_usage).toBeUndefined()
  expect(h.saved().focus_schedule).toEqual({ turns: 1, unopened: 0 })
})

test('focus renders above terms, toggles its code with 7, and 0 dismisses both', async ($, on) => {
  const h = setup($, on)
  await h.start('main')
  await h.callEdit()
  await h.complete('main')
  const ui = await h.mount()
  for (let i = 0; i < 30 && !(await ui.find({ key: 'focus-toggle' })); i++) await ui.redraw()
  expect((await ui.findAll({ type: 'Text' })).map(node => node.text).slice(0, 3))
    .toEqual(['This turn’s highlight', focus.note, 'Terms'])
  expect((await ui.find({ key: 'focus-toggle' }))?.props.hotkey).toBe('7')
  expect((await ui.find({ key: 'focus-toggle' }))?.text).toBe('See where it changed')
  expect(await ui.find({ text: 'main.ts Line 40' })).toBeUndefined()
  await ui.press({ key: 'focus-toggle' })
  expect(await ui.find({ text: 'main.ts Line 40' })).toBeDefined()
  expect(await ui.find({ text: 'Removed  return x' })).toBeDefined()
  expect(await ui.find({ text: 'Added    return x + 1' })).toBeDefined()
  await ui.press({ key: 'focus-toggle' })
  expect(await ui.find({ text: 'Added    return x + 1' })).toBeUndefined()
  expect((await ui.find({ key: 'dismiss' }))?.props.hotkey).toBe('0')
  await ui.press({ key: 'dismiss' })
  expect(await ui.find({ key: 'focus-toggle' })).toBeUndefined()
  expect(await ui.find({ key: 'example-0' })).toBeUndefined()
})

test('localized before and after appear before the file, with actions and filenames always visible', async ($, on) => {
  const h = setup($, on)
  h.files.set(configPath, JSON.stringify({ lang: 'zh-TW', strings: {
    claude_beginner_focus_before: '之前', claude_beginner_focus_after: '現在',
    claude_beginner_focus_actions: '這輪也做了', claude_beginner_focus_unrequested: '你沒提到，但它也改了：{files}',
    claude_beginner_focus_line: '第 {line} 行',
  } }))
  const before = '之前  找不到檔案，程式就停住'
  const after = '現在  找不到檔案，當作沒東西，繼續跑'
  const actions = '這輪也做了  刪了 3 個檔案'
  const files = '你沒提到，但它也改了：config.json'
  h.reply({ terms: [], focus: {
    ...focus, before: before.slice(4), after: after.slice(4), actions: ['刪了 3 個檔案'], unrequested: ['config.json'],
  } })
  await $.session.start({ cwd: '/test', surface: 'terminal', isInteractive: false })
  await h.start('main', '更新 main.ts')
  await h.callEdit()
  await h.callEdit('/test/config.json')
  await h.callBash('rm /test/one /test/two /test/three')
  await h.complete('main')
  const ui = await h.mount()
  for (let i = 0; i < 30 && !(await ui.find({ key: 'focus-toggle' })); i++) await ui.redraw()
  expect(await ui.find({ text: actions })).toBeDefined()
  expect(await ui.find({ text: files })).toBeDefined()
  expect(await ui.find({ text: before })).toBeUndefined()
  expect(await ui.find({ text: after })).toBeUndefined()
  await ui.press({ key: 'focus-toggle' })
  const rows = (await ui.findAll({ type: 'Text' })).map(node => node.text)
  const expected = [focus.note, actions, files, before, after, 'main.ts 第 40 行', 'Removed  return x']
  const positions = expected.map(row => rows.indexOf(row))
  expect(positions.every((position, i) => position >= 0 && (i === 0 || position > positions[i - 1]!))).toBe(true)
  expect((await ui.find({ type: 'Text', text: /^之前$/ }))?.props.dimColor).toBe(true)
  expect((await ui.find({ type: 'Text', text: /^現在$/ }))?.props.dimColor).toBe(true)
})

test('judgment in either comparison row leaves the other row, code, actions and filenames visible', async ($, on) => {
  const h = setup($, on)
  for (const field of ['before', 'after'] as const) {
    h.reply({ terms: [], focus: {
      ...focus, before: 'It gave the same number', after: 'It gives one more',
      [field]: 'It fixed a b\u200bug', actions: ['Updated the settings'], unrequested: ['settings.json'],
    } })
    await h.start(field)
    await h.callEdit()
    await h.callEdit('/test/settings.json')
    await h.callBash('python /test/settings.py')
    await h.complete(field)
    const ui = await h.mount()
    for (let i = 0; i < 30 && !(await ui.find({ key: 'focus-toggle' })); i++) await ui.redraw()
    await ui.press({ key: 'focus-toggle' })
    expect(await ui.find({ text: focus.note })).toBeDefined()
    expect(await ui.find({ text: field === 'before' ? 'Before' : 'Now' })).toBeUndefined()
    expect(await ui.find({ text: field === 'before' ? 'Now  It gives one more' : 'Before  It gave the same number' })).toBeDefined()
    expect(await ui.find({ text: 'Added    return x + 1' })).toBeDefined()
    expect(await ui.find({ text: 'Also this turn  Updated the settings' })).toBeDefined()
    expect(await ui.find({ text: 'It also changed files you didn’t mention: settings.json' })).toBeDefined()
  }
})

test('localized focus uses a Windows basename and aligns explanations after truncating code', async ($, on) => {
  const h = setup($, on)
  h.files.set(configPath, JSON.stringify({ lang: 'zh-TW', strings: {
    claude_beginner_focus_add: '新增', claude_beginner_focus_del: '刪掉',
    claude_beginner_focus_range: '第 {start}-{end} 行', claude_beginner_focus_line: '第 {line} 行',
  } }))
  const file = 'C:\\work\\demo_cache.py'
  const long = 'x'.repeat(51)
  const explain = [
    { op: 'add', code: 'try:', plain: '先試著做下面的事' },
    { op: 'add', code: '讀檔()', plain: '打開檔案' },
    { op: 'add', code: long, plain: '把資料留下來' },
  ]
  h.reply({ terms: [], focus: { ...focus, file, lines: '1-3', note: '先試著打開檔案。', explain } })
  await $.session.start({ cwd: '/test', surface: 'terminal', isInteractive: false })
  await h.start('main')
  await $.tool.call({ tool: 'Write', file_path: file, content: 'try:\n    讀檔()\n    ' + long })
  await h.complete('main')
  const ui = await h.mount()
  for (let i = 0; i < 30 && !(await ui.find({ key: 'focus-toggle' })); i++) await ui.redraw()
  await ui.press({ key: 'focus-toggle' })
  expect(await ui.find({ text: 'demo_cache.py 第 1-3 行' })).toBeDefined()
  expect((await ui.find({ type: 'Text', text: /^新增$/ }))?.props.dimColor).toBe(true)
  expect(await ui.find({ text: '新增  try:' + ' '.repeat(48) + '先試著做下面的事' })).toBeDefined()
  expect(await ui.find({ text: '新增  讀檔()' + ' '.repeat(46) + '打開檔案' })).toBeDefined()
  expect(await ui.find({ text: '新增  ' + 'x'.repeat(49) + '…  把資料留下來' })).toBeDefined()
})

test('when every explanation is invalid, 7 shows four labeled code lines without explanations', async ($, on) => {
  const h = setup($, on)
  const file = '/test/fallback.py'
  h.reply({ terms: [], focus: { ...focus, file, lines: '1-5',
    explain: [{ op: 'del', code: 'first()', plain: 'Wrong operation' }],
  } })
  await h.start('main')
  await $.tool.call({ tool: 'Write', file_path: file, content: '  first()\nsecond()\nthird()\nfourth()\nfifth()' })
  await h.complete('main')
  const ui = await h.mount()
  for (let i = 0; i < 30 && !(await ui.find({ key: 'focus-toggle' })); i++) await ui.redraw()
  await ui.press({ key: 'focus-toggle' })
  const rows = (await ui.findAll({ type: 'Text' })).map(node => node.text).filter(text => text?.startsWith('Added  '))
  expect(rows).toEqual(['Added  first()', 'Added  second()', 'Added  third()', 'Added  fourth()'])
  expect(await ui.find({ text: 'Wrong operation' })).toBeUndefined()
  expect(await ui.find({ text: '+first()' })).toBeUndefined()
})

test('four unopened questions slow the cadence until pressing 7, including through a session restart', async ($, on) => {
  const h = setup($, on)
  const ui = await h.mount()
  for (let i = 1; i <= 32; i++) {
    if (i === 17) await $.session.start({ cwd: '/test', surface: 'terminal', isInteractive: false })
    h.tick()
    await h.start(String(i))
    await h.callEdit()
    await h.complete(String(i))
    for (let attempt = 0; attempt < 30 && !(await ui.find({ key: 'focus-toggle' })); attempt++) await ui.redraw()
    const question = [4, 8, 12, 16, 28, 32].includes(i)
    expect((await ui.find({ key: 'focus-toggle' }))?.text).toBe(question ? 'See how Claude wrote it' : 'See where it changed')
    expect(await ui.find({ text: question ? focus.question : focus.note })).toBeDefined()
    if (i === 28) {
      await ui.press({ key: 'focus-toggle' })
      expect(await ui.find({ text: 'Added    return x + 1' })).toBeDefined()
    }
    await settle()
    if (i === 16 || i === 28) {
      expect(h.saved().focus_schedule).toEqual({ turns: i, unopened: i === 16 ? 4 : 0, last_question_turn: i })
    }
    if (i === 16) expect(h.saved().focus_history.filter((row: { kind: string }) => row.kind === 'question')).toHaveLength(4)
  }
  expect(h.saved().focus_schedule).toEqual({ turns: 32, unopened: 1, last_question_turn: 32 })
})

test('localized risky focus appears on a question turn even without terms and hides the quiz', async ($, on) => {
  const h = setup($, on)
  h.files.set(configPath, JSON.stringify({ lang: 'zh-TW', strings: {
    claude_beginner_focus_note: '這輪重點', claude_beginner_focus_open_note: '看是哪裡',
  } }))
  h.files.set(glossaryPath, JSON.stringify({
    version: 1, focus_schedule: { turns: 3, unopened: 0 },
    terms: {
      api: { ...term, first_seen: 1, seen_count: 1, known: true, review_at: 1 },
      branch: { ...term, term: 'branch', plain: 'A separate line of work', first_seen: 1, seen_count: 1, known: false },
    },
  }))
  h.reply({ terms: [], focus: { ...focus, note: '給出答案前會先加一。', risky: true } })
  await $.session.start({ cwd: '/test', surface: 'terminal', isInteractive: true })
  const ui = await h.mount()
  expect(await ui.find({ key: 'quiz-0' })).toBeDefined()
  await h.start('risk')
  await h.callEdit()
  await h.complete('risk')
  for (let i = 0; i < 30 && !(await ui.find({ key: 'focus-toggle' })); i++) await ui.redraw()
  expect(h.calls[0]!.system).toContain('Traditional Chinese as written in Taiwan, with Taiwan wording for note and question, and for each plain in focus.explain')
  expect(await ui.find({ text: '這輪重點' })).toBeDefined()
  expect(await ui.find({ text: '給出答案前會先加一。' })).toBeDefined()
  expect((await ui.find({ key: 'focus-toggle' }))?.text).toBe('看是哪裡')
  expect(await ui.find({ key: 'quiz-0' })).toBeUndefined()
  expect(await ui.find({ key: 'example-0' })).toBeUndefined()
  expect(await ui.find({ key: 'all-known' })).toBeUndefined()
  await settle()
  expect(h.saved().focus_schedule).toEqual({ turns: 4, unopened: 0 })
  expect(h.saved().focus_history[0].kind).toBe('note')
})

test('a question hidden by the interface does not count as shown', async ($, on) => {
  const h = setup($, on)
  h.files.set(glossaryPath, JSON.stringify({ version: 1, terms: {}, focus_schedule: { turns: 3, unopened: 0 } }))
  const ui = await h.mount({ ...h.band, isWorking: true })
  await h.start('hidden')
  await h.callEdit()
  await h.complete('hidden')
  await settle()
  expect(h.saved().focus_history).toBeUndefined()
  expect(h.saved().focus_schedule.unopened).toBe(0)
  expect(await ui.find({ key: 'focus-toggle' })).toBeUndefined()
  await ui.redraw({ ...h.band, hasSurvey: true })
  expect(await ui.find({ key: 'focus-toggle' })).toBeUndefined()
  await ui.redraw(h.band)
  expect(await ui.find({ text: 'Your turn to think' })).toBeDefined()
  await settle()
  expect(h.saved().focus_schedule.unopened).toBe(1)
  expect(h.saved().focus_history).toHaveLength(1)
})

test('opening a note restores normal cadence after four missed questions only', async ($, on) => {
  const h = setup($, on)
  const ui = await h.mount()
  for (const unopened of [3, 4]) {
    h.files.set(glossaryPath, JSON.stringify({
      version: 1, terms: {}, focus_schedule: { turns: 16, unopened, last_question_turn: 16 },
    }))
    await h.start(String(unopened))
    await h.callEdit()
    await h.complete(String(unopened))
    for (let i = 0; i < 30 && !(await ui.find({ key: 'focus-toggle' })); i++) await ui.redraw()
    expect((await ui.find({ key: 'focus-toggle' }))?.text).toBe('See where it changed')
    await ui.press({ key: 'focus-toggle' })
    await settle()
    expect(h.saved().focus_schedule.unopened).toBe(unopened === 3 ? 3 : 0)
  }
})

test('history keeps 50 highlights newest first and usage keeps 200 calls without dropping legacy terms', async ($, on) => {
  const h = setup($, on)
  const known = { ...term, known: true, first_seen: 12, seen_count: 1 }
  const oldUsage = Array.from({ length: 200 }, (_, i) => ({ input_tokens: i, output_tokens: 0, has_changes: false }))
  const oldFocus = Array.from({ length: 50 }, (_, i) =>
    ({ time: i, kind: 'note', file: '/old.ts', lines: '1', text: `Highlight ${i}` }))
  h.files.set(glossaryPath, JSON.stringify({
    version: 1, terms: { api: known }, haiku_usage: oldUsage, focus_history: oldFocus,
  }))
  h.reply({ terms: [term], focus: { ...focus, explain: [{ op: 'add', code: 'return x + 1', plain: 'Give one more' }] } })
  await h.start('one')
  await h.callEdit()
  await h.complete('one')
  const ui = await h.mount()
  for (let i = 0; i < 30 && !(await ui.find({ key: 'focus-toggle' })); i++) await ui.redraw()
  await settle()
  expect(h.saved().focus_history).toEqual([...oldFocus.slice(1), {
    kind: 'note', text: focus.note, file: path, lines: focus.lines, time: 1_000_000,
  }])
  await h.start('two')
  h.reply([term])
  await h.complete('two', 'API '.repeat(51))
  await settle()
  expect(h.saved().haiku_usage).toEqual([
    ...oldUsage.slice(2),
    { input_tokens: 11, output_tokens: 7, has_changes: true },
    { input_tokens: 11, output_tokens: 7, has_changes: false },
  ])
  expect(h.saved().terms.api).toEqual(known)
  await $.command.run({ command: 'terms', args: '', origin: { kind: 'composer' }, presentation: { isFullscreen: true, columns: 100 } })
  const history = await $.ui.mount({
    plugin: 'usage-beginner', surface: 'terminal', component: 'Pane', requestId: 'usage-beginner-terms',
    props: { title: 'Term history', isFocused: true, bodyColumns: 100, placement: 'dock', scroll: { offset: 0, bodyRows: 20 }, view: {} },
  })
  const text = (await history.findAll({ type: 'Text' })).map(node => node.text)
  expect(text).toContain('Turn highlight history')
  expect(text).toContain(path + ':' + focus.lines)
  expect(text).not.toContain('Highlight 0')
  expect(text.indexOf(focus.note)).toBeLessThan(text.indexOf('Highlight 49'))
  expect(text.indexOf('Highlight 49')).toBeLessThan(text.indexOf('Highlight 1'))
  expect(text).not.toContain('input_tokens')
})
