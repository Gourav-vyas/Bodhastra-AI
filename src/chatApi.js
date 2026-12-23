const backend = (import.meta.env?.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '')

// Send complete turns plus the latest question. Neither file metadata nor
// interrupted generations belong in the model's conversation history.
function context(messages) {
  return messages.filter((message, index) => {
    const reply = message.role === 'user' ? messages[index + 1] : message
    return !reply || reply.status === 'done'
  }).slice(-255).map(({ role, text }) => ({ role, content: text }))
}

export async function getModels(signal) {
  const response = await fetch(backend + '/api/models', { signal, cache: 'no-store' })
  if (!response.ok) throw new Error('Ollama unavailable')
  const { registry } = await response.json()
  return registry.filter((item) => item.role !== 'embedding')
}

export async function streamChat(messages, { model, think }, signal, onEvent) {
  const previous = messages.findLast((m) => m.role === 'assistant' && m.status === 'done')
  let response
  try {
    response = await fetch(backend + '/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        messages: context(messages), model, previous_model: previous?.model,
        think, include_thinking: true, progress: true,
      }),
      signal,
    })
  } catch (error) {
    if (signal.aborted) throw error
    throw new Error('Cannot reach the Bodhastra API at ' + backend + '. Start the backend or check VITE_API_URL.')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    if (typeof body.detail === 'string') throw new Error(body.detail)
    if (response.status === 422) throw new Error('Invalid message. Try sending a shorter question.')
    throw new Error('The backend returned HTTP ' + response.status + '. Try again.')
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let pending = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      pending += value || ''
      const lines = pending.split('\n')
      pending = done ? '' : lines.pop()
      for (const line of lines) {
        if (!line.trim()) continue
        const event = JSON.parse(line)
        if (event.type === 'error') throw new Error(event.detail)
        if (event.type === 'done') {
          if (!event.model || !event.metrics) throw new Error('Missing model details. Check the backend version.')
          return event
        }
        onEvent(event)
      }
      if (done) throw new Error('The response ended early. Check the backend and regenerate.')
    }
  } catch (error) {
    if (error instanceof TypeError || error instanceof SyntaxError) {
      throw new Error('The response stream was interrupted. Check the backend and regenerate.')
    }
    throw error
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

function modelDetails(event) {
  return { model: event.model, fallback: event.fallback_from, think: event.think }
}

export async function generateReply(messages, options, signal, update) {
  let text = ''
  let thinking = ''
  const done = await streamChat(messages, options, signal, (event) => {
    if (event.type === 'queued') update({ queued: true })
    if (event.type === 'route') {
      update({ ...modelDetails(event), switching: event.switching, queued: false })
    }
    if (event.type === 'thinking') {
      thinking += event.content
      update({ thinking, status: 'generating' })
    }
    if (event.type === 'delta') {
      text += event.content
      update({ text, status: 'generating' })
    }
  })
  return { ...modelDetails(done), status: 'done', metrics: done.metrics }
}
