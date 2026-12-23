const backend = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '')

// Send complete turns plus the latest question. Neither file metadata nor
// interrupted generations belong in the model's conversation history.
function context(messages) {
  return messages.filter((message, index) => {
    const reply = message.role === 'user' ? messages[index + 1] : message
    return !reply || reply.status === 'done'
  }).slice(-255).map(({ role, text }) => ({ role, content: text }))
}

export async function streamChat(messages, think, signal, onText) {
  let response
  try {
    response = await fetch(backend + '/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages: context(messages), think }),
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
        if (event.type === 'done') return event.metrics
        if (event.type === 'delta') onText(event.content)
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
