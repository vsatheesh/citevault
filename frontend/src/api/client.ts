import type {
  Attachment,
  Collection,
  ImportCommitResponse,
  ImportResolveResponse,
  ReadStatus,
  ReferenceCreate,
  ReferenceItem,
  ReferenceListResponse,
  ReferenceUpdate,
  Tag,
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
      if (data?.detail) message = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    } catch {
      // ignore
    }
    throw new Error(message)
  }
  return res.json() as Promise<T>
}

export interface ReferenceQuery {
  q?: string
  collection_id?: string
  tag_id?: string
  favorite?: boolean
  read_status?: ReadStatus
  item_type?: string
  year_from?: number
  year_to?: number
  sort?: string
  order?: 'asc' | 'desc'
}

export const api = {
  listReferences(query: ReferenceQuery): Promise<ReferenceListResponse> {
    const params = new URLSearchParams()
    Object.entries(query).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        params.set(k, String(v))
      }
    })
    const qs = params.toString()
    return request<ReferenceListResponse>(`/api/references${qs ? `?${qs}` : ''}`)
  },

  createReference(data: ReferenceCreate): Promise<ReferenceItem> {
    return request<ReferenceItem>('/api/references', {
      method: 'POST',
      body: JSON.stringify(data),
    })
  },

  updateReference(id: string, data: ReferenceUpdate): Promise<ReferenceItem> {
    return request<ReferenceItem>(`/api/references/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    })
  },

  deleteReference(id: string): Promise<{ deleted: boolean }> {
    return request(`/api/references/${id}`, { method: 'DELETE' })
  },

  batchAction(payload: {
    ids: string[]
    action:
      | 'add_collection'
      | 'remove_collection'
      | 'add_tag'
      | 'remove_tag'
      | 'set_read_status'
      | 'set_favorite'
      | 'delete'
    collection_id?: string
    tag_id?: string
    tag_name?: string
    read_status?: ReadStatus
    is_favorite?: boolean
  }): Promise<{ affected: number }> {
    return request('/api/references/batch', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  listCollections(): Promise<Collection[]> {
    return request<Collection[]>('/api/collections')
  },

  createCollection(data: { name: string; parent_id?: string | null; color?: string | null }): Promise<Collection> {
    return request<Collection>('/api/collections', {
      method: 'POST',
      body: JSON.stringify(data),
    })
  },

  updateCollection(
    id: string,
    data: { name?: string; parent_id?: string | null; color?: string | null },
  ): Promise<Collection> {
    return request<Collection>(`/api/collections/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    })
  },

  deleteCollection(id: string): Promise<{ deleted: boolean }> {
    return request(`/api/collections/${id}`, { method: 'DELETE' })
  },

  listTags(): Promise<Tag[]> {
    return request<Tag[]>('/api/tags')
  },

  createTag(data: { name: string; color?: string | null }): Promise<Tag> {
    return request<Tag>('/api/tags', {
      method: 'POST',
      body: JSON.stringify(data),
    })
  },

  deleteTag(id: string): Promise<{ deleted: boolean }> {
    return request(`/api/tags/${id}`, { method: 'DELETE' })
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
    references: ReferenceCreate[]
    collection_id?: string | null
    tag_names?: string[]
    skip_duplicates?: boolean
  }): Promise<ImportCommitResponse> {
    return request<ImportCommitResponse>('/api/import/commit', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  importPdf(file: File, collectionId?: string | null, tagNames?: string): Promise<ReferenceItem> {
    const fd = new FormData()
    fd.append('file', file)
    if (collectionId) fd.append('collection_id', collectionId)
    if (tagNames) fd.append('tag_names', tagNames)
    return request<ReferenceItem>('/api/import/pdf', {
      method: 'POST',
      body: fd,
    })
  },

  uploadAttachment(refId: string, file: File): Promise<Attachment> {
    const fd = new FormData()
    fd.append('file', file)
    return request<Attachment>(`/api/references/${refId}/attachments`, {
      method: 'POST',
      body: fd,
    })
  },

  deleteAttachment(attachmentId: string): Promise<{ deleted: boolean }> {
    return request(`/api/attachments/${attachmentId}`, { method: 'DELETE' })
  },

  getAttachmentUrl(attachmentId: string, download = false): string {
    return `/api/attachments/${attachmentId}/file${download ? '?download=true' : ''}`
  },

  async exportText(payload: {
    ids?: string[]
    collection_id?: string
    tag_id?: string
    format: 'bibtex' | 'ris' | 'csl-json'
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
