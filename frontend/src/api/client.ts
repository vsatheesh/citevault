import type {
  CompareResponse,
  FileEntry,
  ImportCommitResponse,
  ImportResolveResponse,
  PdfImportResponse,
  ReadingStatus,
  ReferenceItem,
  ReferenceListResponse,
} from '../types/reference'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...init?.headers,
    },
    ...init,
  })
  if (!res.ok) {
    let message = `Request failed (${res.status})`
    try {
      const data = await res.json()
      if (data?.detail) {
        message = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
      }
    } catch {
      // ignore
    }
    throw new Error(message)
  }
  return res.json() as Promise<T>
}

export interface ReferenceQuery {
  q?: string
  tag?: string
  area?: string
  label?: string
  reading_status?: ReadingStatus
  access_status?: string
  must_read?: boolean
  unverified?: boolean
  sort?: string
  order?: 'asc' | 'desc'
}

export const api = {
  health(): Promise<{ status: string; library: string; records: number }> {
    return request('/api/health')
  },

  listReferences(query: ReferenceQuery): Promise<ReferenceListResponse> {
    const params = new URLSearchParams()
    Object.entries(query).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== false) {
        params.set(k, String(v))
      }
    })
    const qs = params.toString()
    return request<ReferenceListResponse>(`/api/references${qs ? `?${qs}` : ''}`)
  },

  createReference(data: Record<string, unknown>): Promise<ReferenceItem> {
    return request<ReferenceItem>('/api/references', {
      method: 'POST',
      body: JSON.stringify(data),
    })
  },

  updateReference(citeKey: string, data: Record<string, unknown>): Promise<ReferenceItem> {
    return request<ReferenceItem>(`/api/references/${encodeURIComponent(citeKey)}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    })
  },

  deleteReference(citeKey: string): Promise<{ deleted: boolean }> {
    return request(`/api/references/${encodeURIComponent(citeKey)}`, { method: 'DELETE' })
  },

  batchAction(payload: {
    cite_keys: string[]
    action: 'add_tag' | 'add_area' | 'set_reading_status' | 'set_must_read' | 'delete'
    tag?: string
    area?: string
    reading_status?: ReadingStatus
    must_read?: boolean
  }): Promise<{ affected: number }> {
    return request('/api/references/batch', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  verifyReference(citeKey: string): Promise<{ notes: string[]; record: ReferenceItem }> {
    return request(`/api/references/${encodeURIComponent(citeKey)}/verify`, { method: 'POST' })
  },

  resolveOa(citeKey: string): Promise<{
    status: string
    source?: string | null
    oa_url?: string | null
    notes?: string | null
    record: ReferenceItem
  }> {
    return request(`/api/references/${encodeURIComponent(citeKey)}/oa`, { method: 'POST' })
  },

  getCompare(area?: string, label?: string): Promise<CompareResponse> {
    const params = new URLSearchParams()
    if (area) params.set('area', area)
    if (label) params.set('label', label)
    const qs = params.toString()
    return request<CompareResponse>(`/api/compare${qs ? `?${qs}` : ''}`)
  },

  resolveIdentifiers(identifiers: string[]): Promise<ImportResolveResponse> {
    return request<ImportResolveResponse>('/api/import/resolve', {
      method: 'POST',
      body: JSON.stringify({ identifiers }),
    })
  },

  parseImportText(text: string, format: 'auto' | 'bibtex' | 'ris' = 'auto'): Promise<ImportResolveResponse> {
    return request<ImportResolveResponse>('/api/import/parse-text', {
      method: 'POST',
      body: JSON.stringify({ text, format }),
    })
  },

  parseImportFile(file: File): Promise<ImportResolveResponse> {
    const fd = new FormData()
    fd.append('file', file)
    return request<ImportResolveResponse>('/api/import/parse-file', {
      method: 'POST',
      body: fd,
    })
  },

  commitImport(payload: {
    records: Record<string, unknown>[]
    tags?: string[]
    areas?: string[]
    skip_duplicates?: boolean
    fetch_oa_pdf?: boolean
  }): Promise<ImportCommitResponse> {
    return request<ImportCommitResponse>('/api/import/commit', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  importPdf(file: File, areas = '', tags = '', skipValidation = false): Promise<PdfImportResponse> {
    const fd = new FormData()
    fd.append('file', file)
    if (areas) fd.append('areas', areas)
    if (tags) fd.append('tags', tags)
    if (skipValidation) fd.append('skip_validation', 'true')
    return request<PdfImportResponse>('/api/import/pdf', {
      method: 'POST',
      body: fd,
    })
  },

  uploadAttachment(citeKey: string, file: File, skipValidation = false): Promise<FileEntry> {
    const fd = new FormData()
    fd.append('file', file)
    if (skipValidation) fd.append('skip_validation', 'true')
    return request<FileEntry>(`/api/references/${encodeURIComponent(citeKey)}/attachments`, {
      method: 'POST',
      body: fd,
    })
  },

  unlinkAttachment(citeKey: string, sha256: string): Promise<{ deleted: boolean }> {
    return request(
      `/api/references/${encodeURIComponent(citeKey)}/attachments/${encodeURIComponent(sha256)}`,
      { method: 'DELETE' },
    )
  },

  getAttachmentUrl(sha256: string, filename: string, download = false): string {
    const params = new URLSearchParams({ filename })
    if (download) params.set('download', 'true')
    return `/api/attachments/${encodeURIComponent(sha256)}/file?${params.toString()}`
  },

  async exportText(payload: {
    cite_keys?: string[]
    tag?: string
    area?: string
    label?: string
    format: 'bibtex' | 'ris' | 'csl-json' | 'compare-md' | 'compare-csv'
  }): Promise<string> {
    const res = await fetch('/api/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    if (!res.ok) {
      throw new Error(`Export failed (${res.status})`)
    }
    return res.text()
  },
}
