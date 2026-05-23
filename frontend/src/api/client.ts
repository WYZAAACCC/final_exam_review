const BASE_URL = '/api/v1'

let authToken: string | null = localStorage.getItem('token')

export function setToken(token: string | null) {
  authToken = token
  if (token) {
    localStorage.setItem('token', token)
  } else {
    localStorage.removeItem('token')
  }
}

export function getToken(): string | null {
  return authToken
}

interface RequestOptions {
  method?: string
  body?: unknown
  params?: Record<string, string | number | boolean | undefined>
}

function buildUrl(path: string, params?: Record<string, string | number | boolean | undefined>): string {
  let url = `${BASE_URL}${path}`
  if (params) {
    const searchParams = new URLSearchParams()
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== '') {
        searchParams.set(key, String(value))
      }
    }
    const qs = searchParams.toString()
    if (qs) url += `?${qs}`
  }
  return url
}

export async function api<T = unknown>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, params } = options

  const url = buildUrl(path, params)
  const isFormData = body instanceof FormData

  const headers: Record<string, string> = {}
  // Let browser set Content-Type with boundary for FormData
  if (!isFormData) {
    headers['Content-Type'] = 'application/json'
  }
  if (authToken) {
    headers['Authorization'] = `Bearer ${authToken}`
  }

  const fetchBody: BodyInit | undefined = isFormData
    ? (body as FormData)
    : body
      ? JSON.stringify(body)
      : undefined

  const response = await fetch(url, {
    method,
    headers,
    body: fetchBody,
  })

  if (response.status === 401) {
    setToken(null)
    window.location.href = '/login'
    throw new Error('Unauthorized')
  }

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: response.statusText }))
    throw new Error(error.detail || `HTTP ${response.status}`)
  }

  if (response.headers.get('content-type')?.includes('application/json')) {
    return response.json()
  }

  return response.text() as unknown as T
}

/** Upload a file with FormData + optional JSON fields. */
export async function upload<T = unknown>(
  path: string,
  file: File,
  extraFields?: Record<string, string>,
  params?: Record<string, string | number | boolean | undefined>,
): Promise<T> {
  const formData = new FormData()
  formData.append('file', file)
  if (extraFields) {
    for (const [key, value] of Object.entries(extraFields)) {
      formData.append(key, value)
    }
  }
  return api<T>(path, { method: 'POST', body: formData, params })
}

/** Upload multiple files + extra fields. */
export async function uploadMultiple<T = unknown>(
  path: string,
  files: File[],
  extraFields?: Record<string, string>,
  params?: Record<string, string | number | boolean | undefined>,
): Promise<T> {
  const formData = new FormData()
  for (const file of files) {
    formData.append('files', file)
  }
  if (extraFields) {
    for (const [key, value] of Object.entries(extraFields)) {
      formData.append(key, value)
    }
  }
  return api<T>(path, { method: 'POST', body: formData, params })
}
