// Starts mendlang serve and passes on what it says: errors while typing, hover, go to definition, uses, suggestions and the outline.
// The server speaks the Language Server Protocol. This is the part of it that Mend uses, without other packages.
'use strict'
const vscode = require('vscode')
const { spawn } = require('child_process')

let server          // the running Server, if there is one
let problems        // the errors that VS Code shows
let log

class Server {
    constructor(command) {
        this.answers = new Map()
        this.number = 0
        this.input = Buffer.alloc(0)
        this.over = false
        this.process = spawn(command, ['serve'], { stdio: 'pipe' })
        this.process.stdout.on('data', data => this.receive(data))
        this.process.stderr.on('data', data => log.append(String(data)))
        // A write can fail before the end of the process is known. What follows is in exit.
        this.process.stdin.on('error', () => { })
        this.process.on('error', error => this.end(() => cannotStart(command, error)))
        this.process.on('exit', code => this.end(() => ended(code)))
        const folders = (vscode.workspace.workspaceFolders || []).map(folder => ({ uri: folder.uri.toString(), name: folder.name || '' }))
        this.ask('initialize', { processId: process.pid, rootUri: folders.length ? folders[0].uri : null, workspaceFolders: folders, capabilities: {} })
        this.tell('initialized', {})
        vscode.workspace.textDocuments.forEach(document => this.open(document))
    }

    send(message) {
        if (this.over) return
        const data = Buffer.from(JSON.stringify({ jsonrpc: '2.0', ...message }))
        this.process.stdin.write(Buffer.concat([Buffer.from(`Content-Length: ${data.length}\r\n\r\n`), data]))
    }

    tell(method, params) { this.send({ method, params }) }

    // The answer, or null if there is none.
    ask(method, params) {
        if (this.over) return Promise.resolve(null)
        const id = ++this.number
        return new Promise(done => {
            this.answers.set(id, done)
            this.send({ id, method, params })
        })
    }

    receive(data) {
        this.input = Buffer.concat([this.input, data])
        while (true) {
            const end = this.input.indexOf('\r\n\r\n')
            if (end < 0) return
            const start = end + 4, size = Number(/content-length: *(\d+)/i.exec(this.input.toString('latin1', 0, end))[1])
            if (this.input.length < start + size) return
            const message = JSON.parse(this.input.toString('utf8', start, start + size))
            this.input = this.input.subarray(start + size)
            this.handle(message)
        }
    }

    handle(message) {
        if (message.method === 'textDocument/publishDiagnostics') return show(message.params)
        const done = this.answers.get(message.id)
        this.answers.delete(message.id)
        if (message.error) log.appendLine(message.error.message)
        if (done) done(message.error ? null : message.result)
    }

    open(document) {
        if (document.languageId === 'mend') {
            const uri = document.uri.toString()
            this.tell('textDocument/didOpen', { textDocument: { uri, languageId: 'mend', version: document.version, text: document.getText() } })
        }
    }

    change({ document, contentChanges }) {
        if (document.languageId === 'mend' && contentChanges.length) {
            this.tell('textDocument/didChange', {
                textDocument: { uri: document.uri.toString(), version: document.version }, contentChanges: [{ text: document.getText() }]
            })
        }
    }

    close(document) {
        if (document.languageId === 'mend') this.tell('textDocument/didClose', { textDocument: { uri: document.uri.toString() } })
    }

    end(report) {
        if (this.over) return
        this.over = true
        this.answers.forEach(done => done(null))
        this.answers.clear()
        if (server === this) {
            server = undefined
            problems.clear()
            report()
        }
    }

    // Ask it to end, and do not wait longer than two seconds.
    async stop() {
        const gone = new Promise(done => this.process.once('exit', done))
        this.ask('shutdown').then(() => { this.tell('exit'); this.process.stdin.end() })
        const timer = setTimeout(() => this.process.kill(), 2000)
        await gone
        clearTimeout(timer)
    }
}

function start() {
    server = new Server(vscode.workspace.getConfiguration('mend').get('command') || 'mendlang')
}

async function cannotStart(command, error) {
    log.appendLine(String(error))
    const pressed = await vscode.window.showWarningMessage(
        `Mend shows no errors, because ${command} cannot be started. Write the full path of the file mendlang in the setting mend.command.`, 'Open settings')
    if (pressed) vscode.commands.executeCommand('workbench.action.openSettings', 'mend.command')
}

async function ended(code) {
    const pressed = await vscode.window.showErrorMessage(`The Mend language server ended with status ${code}. The output Mend can say why.`, 'Start again')
    if (pressed && !server) start()
}

const place = range => new vscode.Range(range.start.line, range.start.character, range.end.line, range.end.character)
const location = where => new vscode.Location(vscode.Uri.parse(where.uri), place(where.range))

function show({ uri, version, diagnostics }) {
    const document = vscode.workspace.textDocuments.find(document => document.uri.toString() === uri)
    // Errors of an older text would be in the wrong places. Those of the newest one are on their way.
    if (document && version !== undefined && version !== document.version) return
    problems.set(vscode.Uri.parse(uri), diagnostics.map(error => {
        const shown = new vscode.Diagnostic(place(error.range), error.message, vscode.DiagnosticSeverity.Error)
        shown.code = error.code
        shown.source = error.source
        shown.relatedInformation = (error.relatedInformation || []).map(note => new vscode.DiagnosticRelatedInformation(location(note.location), note.message))
        return shown
    }))
}

const ask = (method, document, position, more) => server ? server.ask('textDocument/' + method, {
    textDocument: { uri: document.uri.toString() }, ...position && { position: { line: position.line, character: position.character } }, ...more
}) : Promise.resolve(null)

function symbol(found) {
    // The protocol counts the kinds from 1, and VS Code from 0.
    const shown = new vscode.DocumentSymbol(found.name, found.detail || '', found.kind - 1, place(found.range), place(found.selectionRange))
    shown.children = (found.children || []).map(symbol)
    return shown
}

function suggestion(found) {
    const shown = new vscode.CompletionItem(found.label, found.kind - 1)
    shown.detail = found.detail
    if (found.documentation) shown.documentation = new vscode.MarkdownString(found.documentation.value)
    return shown
}

function activate(context) {
    log = vscode.window.createOutputChannel('Mend')
    problems = vscode.languages.createDiagnosticCollection('mend')
    const files = vscode.workspace.createFileSystemWatcher('**/*.mend')
    // 1 is a new file, 2 a changed one and 3 a deleted one.
    const onDisk = type => uri => server && server.tell('workspace/didChangeWatchedFiles', { changes: [{ uri: uri.toString(), type }] })
    context.subscriptions.push(
        log, problems, files, files.onDidCreate(onDisk(1)), files.onDidChange(onDisk(2)), files.onDidDelete(onDisk(3)),
        vscode.workspace.onDidOpenTextDocument(document => server && server.open(document)),
        vscode.workspace.onDidChangeTextDocument(event => server && server.change(event)),
        vscode.workspace.onDidCloseTextDocument(document => server && server.close(document)),
        vscode.languages.registerHoverProvider('mend', {
            async provideHover(document, position) {
                const found = await ask('hover', document, position)
                return found && new vscode.Hover(new vscode.MarkdownString(found.contents.value), place(found.range))
            }
        }),
        vscode.languages.registerDefinitionProvider('mend', {
            async provideDefinition(document, position) {
                const found = await ask('definition', document, position)
                return found && location(found)
            }
        }),
        vscode.languages.registerReferenceProvider('mend', {
            async provideReferences(document, position, context) {
                const found = await ask('references', document, position, { context: { includeDeclaration: context.includeDeclaration } })
                return found && found.map(location)
            }
        }),
        vscode.languages.registerCompletionItemProvider('mend', {
            async provideCompletionItems(document, position) {
                const found = await ask('completion', document, position)
                return found && found.map(suggestion)
            }
        }, '.'),
        vscode.languages.registerDocumentSymbolProvider('mend', {
            async provideDocumentSymbols(document) {
                const found = await ask('documentSymbol', document)
                return found && found.map(symbol)
            }
        }))
    start()
}

function deactivate() {
    const last = server
    server = undefined
    return last && last.stop()
}

module.exports = { activate, deactivate }
