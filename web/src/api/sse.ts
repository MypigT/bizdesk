/** POST + SSE 流式读取（EventSource 只支持 GET） */
export interface SseEvent {
  event: string
  data: any
}

export async function streamPost(
  url: string,
  body: any,
  onEvent: (e: SseEvent) => void,
  signal?: AbortSignal
) {
  const token = localStorage.getItem('bizdesk_token') || ''
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify(body),
    signal
  })
  if (!res.ok) {
    let msg = `请求失败 (${res.status})`
    try {
      msg = (await res.json()).detail || msg
    } catch {
      /* ignore */
    }
    throw new Error(msg)
  }
  const reader = res.body!.getReader()
  const decoder = new TextDecoder()
  let buf = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const blocks = buf.split('\n\n')
    buf = blocks.pop() || ''
    for (const block of blocks) {
      let event = 'message'
      let data = ''
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        else if (line.startsWith('data:')) data += line.slice(5).trim()
      }
      if (!data) continue
      try {
        onEvent({ event, data: JSON.parse(data) })
      } catch {
        onEvent({ event, data })
      }
    }
  }
}
