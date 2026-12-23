import test from 'node:test'
import assert from 'node:assert/strict'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { generateReply, getModels } from '../src/chatApi.js'

const user = (text) => ({ role: 'user', text })
const signal = () => new AbortController().signal
const options = { model: 'auto', think: false }

test('mocked discovery hides embeddings but preserves unavailable models', async (t) => {
  const model = { name: 'deepseek-r1:7b', role: 'reasoning', available: false }
  t.mock.method(globalThis, 'fetch', async () => Response.json({ registry: [model, { role: 'embedding' }] }))
  assert.deepEqual(await getModels(signal()), [model])
})

test('split NDJSON, final model, fallback and separate thinking reach the React message', async (t) => {
  const model = 'bodhastra:4b'
  const fallback_from = 'deepseek-r1:7b'
  const events = [
    { type: 'queued' },
    { type: 'route', model: fallback_from, switching: true },
    { type: 'route', model, fallback_from, think: true },
    { type: 'thinking', content: 'reasoning only' },
    { type: 'delta', content: 'नम' },
    { type: 'delta', content: 'स्ते' },
    { type: 'done', model, fallback_from, think: true, metrics: { elapsed_ms: 200 } },
  ]
  const bytes = new TextEncoder().encode(events.map(e => JSON.stringify(e)).join('\n'))
  t.mock.method(globalThis, 'fetch', async (url, request) => {
    assert.ok(url.endsWith('/api/chat/stream'))
    const body = JSON.parse(request.body)
    assert.equal(body.model, 'auto')
    assert.equal(body.previous_model, 'qwen2.5-coder:7b')
    assert.deepEqual(body.messages.map(m => m.content), ['first', 'answer', 'last'])
    assert.equal(body.include_thinking, true)
    return new Response(new ReadableStream({
      start(controller) {
        for (let i = 0; i < bytes.length; i += 2) controller.enqueue(bytes.slice(i, i + 2))
        controller.close()
      },
    }))
  })
  const history = [user('first'), { role: 'assistant', model: 'qwen2.5-coder:7b',
    text: 'answer', status: 'done', thinking: 'private' }, user('discard'),
    { role: 'assistant', text: 'partial', status: 'stopped' }, user('last')]
  const message = {}
  const updates = []
  const done = await generateReply(history, options, signal(), changes => {
    updates.push(changes)
    Object.assign(message, changes)
  })
  Object.assign(message, done)
  assert.ok(updates[0].queued)
  assert.ok(updates[1].switching)
  assert.equal(message.text, 'नमस्ते')
  assert.equal(message.thinking, 'reasoning only')
  assert.equal(message.model, model)
  const vite = await createServer({
    server: { middlewareMode: true, hmr: false, watch: null },
    optimizeDeps: { noDiscovery: true }, cacheDir: '.cache/vite-test',
  })
  try {
    const { AssistantMessage } = await vite.ssrLoadModule('/src/components/ChatMessage.jsx')
    const markup = renderToStaticMarkup(createElement(AssistantMessage, { message }))
    assert.match(markup, /<span>bodhastra:4b<\/span>/)
    assert.ok(markup.includes('deepseek-r1:7b unavailable · Using bodhastra:4b'))
    assert.match(markup, /<details[^>]*><summary>Thinking<\/summary><div>reasoning only<\/div><\/details>/)
    assert.ok(markup.includes('नमस्ते'))
  } finally {
    await vite.close()
  }
})

test('manual choice reaches fetch and cancellation propagates', async (t) => {
  const controller = new AbortController()
  t.mock.method(globalThis, 'fetch', async (_, request) => {
    assert.equal(JSON.parse(request.body).model, 'qwen2.5-coder:7b')
    assert.equal(request.signal, controller.signal)
    return new Promise((_, reject) => request.signal.addEventListener('abort', () => reject(request.signal.reason)))
  })
  const pending = generateReply([user('hi')], { model: 'qwen2.5-coder:7b' }, controller.signal, () => {})
  controller.abort()
  await assert.rejects(pending, { name: 'AbortError' })
})

test('interrupted streams and connection errors stay visible', async (t) => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response('{"type":"delta","content":"partial"}\n'))
  const run = () => generateReply([user('hello')], options, signal(), () => {})
  await assert.rejects(run(), /ended early/)
  fetch.mock.mockImplementation(async () => { throw new TypeError('offline') })
  await assert.rejects(run(), /Cannot reach/)
  fetch.mock.mockImplementation(async () => new Response('{"type":"error","detail":"Ollama offline"}\n'))
  await assert.rejects(run(), /Ollama offline/)
})
