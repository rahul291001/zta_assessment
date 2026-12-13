// Session-bound API access (review R1/H1). The token arrives once in the URL fragment printed by
// `oreta serve` (#session=...), is kept in sessionStorage for this tab, and is sent as a custom header
// on every API call. Fragments are never sent to servers or in referrers.
const KEY = 'oreta-session'

export function captureSessionToken(): void {
  const m = location.hash.match(/(?:^#|&)session=([A-Za-z0-9_-]+)/)
  if (m) {
    sessionStorage.setItem(KEY, m[1])
    // remove the token from the address bar, keeping any page route given with it (e.g. #/reports&session=...)
    const rest = location.hash.replace(/(?:^#|&)session=[A-Za-z0-9_-]+/, '').replace(/^#?&?/, '')
    history.replaceState(null, '', location.pathname + location.search + (rest ? '#' + rest : ''))
  }
}

export const hasSession = () => !!sessionStorage.getItem(KEY)

export function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  headers.set('X-Oreta-Session', sessionStorage.getItem(KEY) ?? '')
  return fetch(path, { ...init, headers, credentials: 'same-origin' })
}

/** Multipart upload with progress (XHR, because fetch has no upload progress). Same session header. */
export function uploadWithProgress(body: FormData, onProgress: (fraction: number) => void):
  Promise<{ status: number; json: Record<string, unknown> }> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/runs')
    xhr.setRequestHeader('X-Oreta-Session', sessionStorage.getItem(KEY) ?? '')
    xhr.upload.onprogress = e => { if (e.lengthComputable) onProgress(e.loaded / e.total) }
    xhr.upload.onload = () => onProgress(1)
    xhr.onload = () => {
      let json: Record<string, unknown> = {}
      try { json = JSON.parse(xhr.responseText) } catch { /* non-JSON error body */ }
      resolve({ status: xhr.status, json })
    }
    xhr.onerror = () => reject(new Error('network error'))
    xhr.send(body)
  })
}

/** Generate the assessment report now (server builds it from the redacted dataset) and download it. */
export const generateReport = (runId: string) =>
  downloadUrl(`/api/runs/${encodeURIComponent(runId)}/report`, 'assessment_report.docx')

export const downloadExport = (runId: string, name: string) =>
  downloadUrl(`/api/runs/${encodeURIComponent(runId)}/exports/${encodeURIComponent(name)}`, name)

async function downloadUrl(path: string, name: string): Promise<void> {
  const r = await apiFetch(path)
  if (!r.ok) throw new Error(`download failed (${r.status})`)
  const url = URL.createObjectURL(await r.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
