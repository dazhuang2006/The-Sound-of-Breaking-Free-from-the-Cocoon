import axios from 'axios'

const baseURL = import.meta.env.VITE_API_BASE || '/api/v1'

export const http = axios.create({ baseURL, timeout: 90000 })

http.interceptors.request.use((config) => {
  // ngrok 免费版会给浏览器请求插入提示页；带上该头可让 XHR 直接拿到 JSON。
  config.headers['ngrok-skip-browser-warning'] = 'true'
  const token = localStorage.getItem('pojian_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401 && !location.hash.includes('/login')) {
      localStorage.removeItem('pojian_token')
      location.hash = '#/login'
    }
    return Promise.reject(error)
  }
)

export function apiError(error) {
  const detail = error?.response?.data?.detail
  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg || JSON.stringify(item)).join('；')
  }
  return detail || error?.message || '网络异常，请稍后再试'
}

/**
 * Read the server's SSE stream with fetch. axios buffers XHR responses, so the
 * streaming endpoint uses fetch + ReadableStream instead.
 */
export async function streamChat(payload, handlers = {}) {
  const token = localStorage.getItem('pojian_token')
  const response = await fetch(`${baseURL}/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      'ngrok-skip-browser-warning': 'true',
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    },
    body: JSON.stringify(payload)
  })

  if (response.status === 401) {
    localStorage.removeItem('pojian_token')
    if (!location.hash.includes('/login')) location.hash = '#/login'
    throw new Error('登录已过期，请重新登录')
  }

  if (!response.ok) {
    let detail = ''
    try {
      const data = await response.json()
      detail = typeof data?.detail === 'string' ? data.detail : ''
    } catch {
      /* non-JSON error body */
    }
    throw new Error(detail || `请求失败（${response.status}）`)
  }

  if (!response.body) throw new Error('当前浏览器不支持流式输出')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const dispatch = (block) => {
    let event = 'message'
    const dataLines = []
    for (const line of block.split(/\r?\n/)) {
      if (!line || line.startsWith(':')) continue
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
    }
    if (!dataLines.length) return
    let data
    try {
      data = JSON.parse(dataLines.join('\n'))
    } catch {
      return
    }
    if (event === 'status') handlers.onStatus?.(data.message || '')
    else if (event === 'heartbeat') handlers.onHeartbeat?.(data)
    else if (event === 'meta') handlers.onMeta?.(data)
    else if (event === 'delta') handlers.onDelta?.(data.text || '')
    else if (event === 'done') handlers.onDone?.(data)
    else if (event === 'error') {
      throw new Error(data.detail || '生成失败，请稍后重试')
    }
  }

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let index
      while ((index = buffer.indexOf('\n\n')) >= 0) {
        const block = buffer.slice(0, index)
        buffer = buffer.slice(index + 2)
        dispatch(block)
      }
    }
    if (buffer.trim()) dispatch(buffer)
  } finally {
    reader.releaseLock()
  }
}
