// Runs the VS Code extension against the real server, with a small stand-in for the module vscode.
// Usage: node editor.js SCENARIO COMMAND FOLDER. Prints one JSON object, which test_extension.py checks.
'use strict'
const Module = require('module')
const path = require('path')
const { pathToFileURL, fileURLToPath } = require('url')

const [scenario, command, folder] = process.argv.slice(2)
const PATIENCE = 60000
const events = {}
const providers = {}
const shown = new Map()
const messages = []
let answer                      // the button to press in the next message
let waiting = []
let left                        // how many files had errors when the last message appeared

const event = name => listener => {
    (events[name] = events[name] || new Set()).add(listener)
    return { dispose: () => events[name].delete(listener) }
}
const fire = (name, value) => (events[name] || []).forEach(listener => listener(value))
const changed = () => { waiting = waiting.filter(check => !check()) }
const until = check => new Promise((done, failed) => {
    const timer = setTimeout(() => failed(new Error('waited too long for ' + check)), PATIENCE)
    waiting.push(() => { const ready = check(); if (ready) { clearTimeout(timer); done(ready) } return ready })
    changed()
})

class Uri {
    constructor(text) { this.text = text; this.scheme = text.split(':')[0] }
    static parse(text) { return new Uri(text) }
    toString() { return this.text }
}
class Position { constructor(line, character) { Object.assign(this, { line, character }) } }
class Range { constructor(a, b, c, d) { this.start = new Position(a, b); this.end = new Position(c, d) } }
class Location { constructor(uri, range) { Object.assign(this, { uri: String(uri), range }) } }
class Diagnostic { constructor(range, message, severity) { Object.assign(this, { range, message, severity }) } }
class DiagnosticRelatedInformation { constructor(location, message) { Object.assign(this, { location, message }) } }
class MarkdownString { constructor(value) { this.value = value } }
class Hover { constructor(contents, range) { Object.assign(this, { contents, range }) } }
class CompletionItem { constructor(label, kind) { Object.assign(this, { label, kind }) } }
class DocumentSymbol { constructor(name, detail, kind, range, selectionRange) { Object.assign(this, { name, detail, kind, range, selectionRange, children: [] }) } }
const provider = name => (selector, value) => { providers[name] = value; return { dispose() { delete providers[name] } } }
const say = async (text, ...buttons) => { messages.push(text); left = shown.size; setImmediate(changed); const pressed = buttons.includes(answer) ? answer : undefined; answer = undefined; return pressed }

const vscode = {
    Uri, Position, Range, Location, Diagnostic, DiagnosticRelatedInformation, MarkdownString, Hover, CompletionItem, DocumentSymbol,
    DiagnosticSeverity: { Error: 0 }, CompletionItemKind: { Function: 2, Field: 4, Variable: 5, Module: 8, Keyword: 13, Struct: 21 },
    SymbolKind: { Field: 7, Function: 11, Struct: 22 },
    workspace: {
        textDocuments: [], workspaceFolders: [{ uri: Uri.parse(pathToFileURL(folder).href) }],
        getConfiguration: () => ({ get: name => ({ command })[name] }),
        onDidOpenTextDocument: event('open'), onDidChangeTextDocument: event('change'), onDidCloseTextDocument: event('close'),
        createFileSystemWatcher: () => ({ onDidCreate: event('create'), onDidChange: event('disk'), onDidDelete: event('delete'), dispose() { } })
    },
    languages: {
        createDiagnosticCollection: () => ({
            set(uri, found) { shown.set(String(uri), found); changed() }, clear() { shown.clear(); changed() }, dispose() { }
        }),
        registerHoverProvider: provider('hover'), registerDefinitionProvider: provider('definition'), registerReferenceProvider: provider('references'), registerDocumentSymbolProvider: provider('symbols'),
        registerCompletionItemProvider: (selector, value, ...triggers) => provider('completion')(selector, { ...value, triggers })
    },
    window: { showErrorMessage: say, showWarningMessage: say, createOutputChannel: () => ({ append() { }, appendLine() { }, dispose() { } }) },
    commands: { executeCommand: async (...words) => { messages.push(words.join(' ')); changed() } }
}
const load = Module._load
Module._load = (name, ...rest) => name === 'vscode' ? vscode : load(name, ...rest)
const extension = require(path.join(__dirname, '../editors/vscode/extension.js'))

const text = (name, content, languageId = 'mend') => {
    const uri = Uri.parse(pathToFileURL(path.join(folder, name)).href)
    return { uri, languageId, version: 1, content, getText() { return this.content } }
}
const open = document => { vscode.workspace.textDocuments.push(document); fire('open', document) }
const edit = (document, content) => { document.content = content; document.version++; fire('change', { document, contentChanges: [{}] }) }
const close = document => { vscode.workspace.textDocuments.splice(vscode.workspace.textDocuments.indexOf(document), 1); fire('close', document) }
const errors = document => shown.get(String(document.uri))
const count = (document, number) => until(() => errors(document) && errors(document).length === number && errors(document))

const WRONG = 'fn main() {\n    let a = 1\n    a = 2\n}\n'
const RIGHT = '// Half of it.\nfn half(n: i64) -> i64 { return n / 2 }\nstruct Point { x: f64 }\nfn main() { print(half(4)) }\n'
const scenarios = {
    async work(context) {
        const early = text('a.mend', WRONG), other = text('b.txt', 'let', 'plaintext')
        vscode.workspace.textDocuments.push(early, other)
        extension.activate(context)
        const [first] = await count(early, 1)
        edit(early, RIGHT)
        await count(early, 0)
        // A change that is not one, as when a file is saved.
        fire('change', { document: early, contentChanges: [] })
        const at = new Position(3, 19)
        const result = {
            first, hover: await providers.hover.provideHover(early, at), nothing: await providers.hover.provideHover(early, new Position(0, 0)),
            definition: await providers.definition.provideDefinition(early, at), symbols: await providers.symbols.provideDocumentSymbols(early),
            uses: await providers.references.provideReferences(early, at, { includeDeclaration: false }),
            all: await providers.references.provideReferences(early, at, { includeDeclaration: true }),
            completion: await providers.completion.provideCompletionItems(early, new Position(3, 20)), triggers: providers.completion.triggers,
            others: [...shown.keys()].filter(uri => uri.endsWith('.txt')).length
        }
        edit(early, WRONG)
        await count(early, 1)
        close(early)
        await count(early, 0)
        return result
    },
    async disk(context) {
        extension.activate(context)
        const document = text('a.mend', 'import half from "half.mend"\nfn main() { print(half(4)) }\n')
        open(document)
        await count(document, 1)
        const file = path.join(folder, 'half.mend')
        require('fs').writeFileSync(file, 'pub fn half(n: i64) -> i64 { return n / 2 }\n')
        fire('create', Uri.parse(pathToFileURL(file).href))
        await count(document, 0)
        return { file: fileURLToPath(pathToFileURL(file).href) }
    },
    async missing(context) {
        answer = 'Open settings'
        extension.activate(context)
        await until(() => messages.length === 2)
        const document = text('a.mend', RIGHT)
        open(document)
        edit(document, WRONG)
        return { messages, hover: await providers.hover.provideHover(document, new Position(3, 19)) }
    },
    // The server in this one ends when it reads the word stop for the first time.
    async ended(context) {
        extension.activate(context)
        const document = text('a.mend', WRONG)
        open(document)
        await count(document, 1)
        answer = 'Start again'
        edit(document, WRONG + '// stop')
        await until(() => messages.length === 1)
        await count(document, 1)
        return { messages, left }
    }
}

const context = { subscriptions: [] }
scenarios[scenario](context).then(async result => {
    await extension.deactivate()
    context.subscriptions.forEach(item => item.dispose())
    // Nothing keeps this process alive if the server has ended.
    process.stdout.write(JSON.stringify(result))
}).catch(error => { console.error(error); process.exit(1) })
