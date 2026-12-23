// Opt-in. Start the local API first. No downloads or test doubles.
import assert from 'node:assert/strict'
import { getModels, streamChat } from '../src/chatApi.js'

const catalog = await getModels()
const prompts = {
  general: ['Hello, how are you?', 'Explain AWS EC2 in Hindi.'],
  coding: ['Write a Python calculator program.', 'Debug this Python function.',
    'Mujhe Python mein ek REST API bana kar do.'],
  reasoning: ['Solve a complex mathematical reasoning problem.'],
}
assert.equal(catalog.length, 3)
for (const item of catalog) {
  if (!item.available) {
    console.log('SKIP unavailable', item.name)
    continue
  }
  for (const text of [...prompts[item.role], 'Reply with just the word OK.']) {
    const model = text.startsWith('Reply') ? item.name : 'auto'
    let answer = ''
    let reasoning = ''
    let route
    const done = await streamChat([{ role: 'user', text }], { model, think: false },
      AbortSignal.timeout(200000), (event) => {
        if (event.type === 'route') route = event.model
        if (event.type === 'delta') answer += event.content
        if (event.type === 'thinking') reasoning += event.content
      })
    console.log(model, text, done.model, done.metrics.finish_reason,
      answer.length, 'answer characters,', reasoning.length, 'thinking characters')
    assert.equal(done.model, item.name)
    assert.equal(route, item.name)
    assert.equal(done.fallback_from, null)
    assert.ok(answer.trim())
    assert.doesNotMatch(answer, /<\/?(?:think|analysis|reasoning)/i)
    assert.equal(done.metrics.finish_reason, 'stop')
  }
}
