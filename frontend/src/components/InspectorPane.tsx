import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Check,
  Copy,
  Download,
  ExternalLink,
  FileText,
  FileUp,
  Info,
  Paperclip,
  Quote,
  Star,
  Trash2,
  X,
} from 'lucide-react'

import { api } from '../api/client'
import {
  CITATION_STYLES,
  formatBibliography,
  formatInTextCitation,
  type CitationStyleId,
} from '../lib/citations'
import {
  ITEM_TYPE_LABELS,
  type Author,
  type Collection,
  type ItemType,
  type ReadStatus,
  type ReferenceItem,
  type ReferenceUpdate,
} from '../types/reference'

interface InspectorPaneProps {
  reference: ReferenceItem
  collections: Collection[]
  onUpdate: (id: string, data: ReferenceUpdate) => Promise<void>
  onDelete: (id: string) => Promise<void>
  onRefresh: () => Promise<void>
  onClose: () => void
  onToast: (msg: string) => void
}

type TabId = 'info' | 'pdf' | 'cite' | 'notes'

function authorsToText(authors: Author[]): string {
  return authors
    .map((a) => (a.literal ? a.literal : a.given ? `${a.family}, ${a.given}` : a.family))
    .join('; ')
}

function textToAuthors(raw: string): Author[] {
  return raw
    .split(';')
    .map((s) => s.trim())
    .filter(Boolean)
    .map((part) => {
      if (part.includes(',')) {
        const [family, given] = part.split(',', 2).map((p) => p.trim())
        return { family: family || '', given: given || '' }
      }
      const bits = part.split(/\s+/)
      if (bits.length >= 2) {
        return { given: bits.slice(0, -1).join(' '), family: bits[bits.length - 1] }
      }
      return { family: '', given: '', literal: part }
    })
}

export function InspectorPane({
  reference,
  collections,
  onUpdate,
  onDelete,
  onRefresh,
  onClose,
  onToast,
}: InspectorPaneProps) {
  const [tab, setTab] = useState<TabId>('info')
  const [style, setStyle] = useState<CitationStyleId>('apa')
  const [bibtex, setBibtex] = useState<string>('')
  const [copiedKey, setCopiedKey] = useState<string | null>(null)
  const [uploadingPdf, setUploadingPdf] = useState(false)
  const [viewingAttId, setViewingAttId] = useState<string | null>(null)
  const pdfInputRef = useRef<HTMLInputElement>(null)

  // Editable form state synced with selected reference
  const [title, setTitle] = useState(reference.title)
  const [citeKey, setCiteKey] = useState(reference.cite_key)
  const [itemType, setItemType] = useState<ItemType>(reference.item_type)
  const [authorsStr, setAuthorsStr] = useState(authorsToText(reference.authors))
  const [year, setYear] = useState(reference.year ? String(reference.year) : '')
  const [journal, setJournal] = useState(reference.journal ?? '')
  const [volume, setVolume] = useState(reference.volume ?? '')
  const [issue, setIssue] = useState(reference.issue ?? '')
  const [pages, setPages] = useState(reference.pages ?? '')
  const [publisher, setPublisher] = useState(reference.publisher ?? '')
  const [doi, setDoi] = useState(reference.doi ?? '')
  const [pmid, setPmid] = useState(reference.pmid ?? '')
  const [arxivId, setArxivId] = useState(reference.arxiv_id ?? '')
  const [url, setUrl] = useState(reference.url ?? '')
  const [abstract, setAbstract] = useState(reference.abstract ?? '')
  const [notes, setNotes] = useState(reference.notes ?? '')
  const [newTag, setNewTag] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    setTitle(reference.title)
    setCiteKey(reference.cite_key)
    setItemType(reference.item_type)
    setAuthorsStr(authorsToText(reference.authors))
    setYear(reference.year ? String(reference.year) : '')
    setJournal(reference.journal ?? '')
    setVolume(reference.volume ?? '')
    setIssue(reference.issue ?? '')
    setPages(reference.pages ?? '')
    setPublisher(reference.publisher ?? '')
    setDoi(reference.doi ?? '')
    setPmid(reference.pmid ?? '')
    setArxivId(reference.arxiv_id ?? '')
    setUrl(reference.url ?? '')
    setAbstract(reference.abstract ?? '')
    setNotes(reference.notes ?? '')
    setViewingAttId(reference.attachments[0]?.id ?? null)
  }, [reference])

  useEffect(() => {
    if (tab !== 'cite') return
    let cancelled = false
    api
      .exportText({ ids: [reference.id], format: 'bibtex' })
      .then((txt) => {
        if (!cancelled) setBibtex(txt.trim())
      })
      .catch(() => {
        if (!cancelled) setBibtex('')
      })
    return () => {
      cancelled = true
    }
  }, [tab, reference.id, reference.updated_at])

  const formattedBib = useMemo(
    () => formatBibliography([reference], style, 'text'),
    [reference, style],
  )
  const formattedInText = useMemo(
    () => formatInTextCitation(reference, style),
    [reference, style],
  )

  const handleSaveInfo = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      await onUpdate(reference.id, {
        title: title.trim() || reference.title,
        cite_key: citeKey.trim() || reference.cite_key,
        item_type: itemType,
        authors: textToAuthors(authorsStr),
        year: year.trim() ? Number(year) : null,
        journal: journal.trim() || null,
        volume: volume.trim() || null,
        issue: issue.trim() || null,
        pages: pages.trim() || null,
        publisher: publisher.trim() || null,
        doi: doi.trim() || null,
        pmid: pmid.trim() || null,
        arxiv_id: arxivId.trim() || null,
        url: url.trim() || null,
        abstract: abstract.trim() || null,
      })
      onToast('Reference saved')
    } finally {
      setSaving(false)
    }
  }

  const handleSaveNotes = async () => {
    if (notes === reference.notes) return
    await onUpdate(reference.id, { notes })
    onToast('Notes saved')
  }

  const copyText = async (key: string, text: string) => {
    await navigator.clipboard.writeText(text)
    setCopiedKey(key)
    onToast('Copied to clipboard')
    setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 1800)
  }

  const toggleCollection = (cid: string) => {
    const has = reference.collection_ids.includes(cid)
    const next = has
      ? reference.collection_ids.filter((id) => id !== cid)
      : [...reference.collection_ids, cid]
    void onUpdate(reference.id, { collection_ids: next })
  }

  const addTag = (e: React.FormEvent) => {
    e.preventDefault()
    const cleaned = newTag.trim()
    if (!cleaned) return
    const existingNames = reference.tags.map((t) => t.name)
    if (!existingNames.some((n) => n.toLowerCase() === cleaned.toLowerCase())) {
      void onUpdate(reference.id, { tag_names: [...existingNames, cleaned] })
    }
    setNewTag('')
  }

  const removeTag = (tagId: string) => {
    const remainingIds = reference.tags.filter((t) => t.id !== tagId).map((t) => t.id)
    void onUpdate(reference.id, { tag_ids: remainingIds })
  }

  const handleUploadPdf = async (file: File | undefined) => {
    if (!file) return
    setUploadingPdf(true)
    try {
      const att = await api.uploadAttachment(reference.id, file)
      await onRefresh()
      setViewingAttId(att.id)
      onToast(`Attached ${att.filename}`)
    } catch (e) {
      onToast(e instanceof Error ? e.message : 'PDF upload failed')
    } finally {
      setUploadingPdf(false)
    }
  }

  const handleDeletePdf = async (attId: string, filename: string) => {
    if (!confirm(`Remove attached PDF "${filename}"?`)) return
    await api.deleteAttachment(attId)
    if (viewingAttId === attId) setViewingAttId(null)
    await onRefresh()
    onToast('Attachment removed')
  }

  return (
    <aside className="inspector" aria-label="Reference inspector">
      <div className="inspector-header">
        <div className="tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'info'}
            className={`tab-btn ${tab === 'info' ? 'active' : ''}`}
            onClick={() => setTab('info')}
          >
            <Info size={13} /> Info
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'pdf'}
            className={`tab-btn ${tab === 'pdf' ? 'active' : ''}`}
            onClick={() => setTab('pdf')}
          >
            <Paperclip size={13} /> PDF{reference.attachments.length > 0 ? ` (${reference.attachments.length})` : ''}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'cite'}
            className={`tab-btn ${tab === 'cite' ? 'active' : ''}`}
            onClick={() => setTab('cite')}
          >
            <Quote size={13} /> Cite
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'notes'}
            className={`tab-btn ${tab === 'notes' ? 'active' : ''}`}
            onClick={() => setTab('notes')}
          >
            <FileText size={13} /> Notes
          </button>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 2 }}>
          <button
            type="button"
            className="icon-btn"
            title="Toggle favorite"
            aria-label="Toggle favorite"
            onClick={() => void onUpdate(reference.id, { is_favorite: !reference.is_favorite })}
          >
            <Star
              size={15}
              fill={reference.is_favorite ? '#f59e0b' : 'none'}
              color={reference.is_favorite ? '#f59e0b' : 'currentColor'}
            />
          </button>
          <button
            type="button"
            className="icon-btn"
            title="Delete reference"
            aria-label="Delete reference"
            onClick={() => {
              if (confirm(`Delete "${reference.title}"?`)) {
                void onDelete(reference.id)
              }
            }}
          >
            <Trash2 size={15} />
          </button>
          <button type="button" className="icon-btn" aria-label="Close inspector" onClick={onClose}>
            <X size={15} />
          </button>
        </div>
      </div>

      <div className="inspector-body">
        {tab === 'info' && (
          <form onSubmit={handleSaveInfo}>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 12 }}>
              <select
                className="select-sm"
                value={reference.read_status}
                onChange={(e) =>
                  void onUpdate(reference.id, { read_status: e.target.value as ReadStatus })
                }
                aria-label="Read status"
              >
                <option value="unread">Unread</option>
                <option value="reading">Reading</option>
                <option value="read">Read</option>
              </select>
              {reference.doi && (
                <a
                  className="btn btn-sm"
                  href={`https://doi.org/${reference.doi}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  DOI <ExternalLink size={11} />
                </a>
              )}
              {reference.arxiv_id && (
                <a
                  className="btn btn-sm"
                  href={`https://arxiv.org/abs/${reference.arxiv_id}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  arXiv <ExternalLink size={11} />
                </a>
              )}
              {reference.pmid && (
                <a
                  className="btn btn-sm"
                  href={`https://pubmed.ncbi.nlm.nih.gov/${reference.pmid}/`}
                  target="_blank"
                  rel="noreferrer"
                >
                  PubMed <ExternalLink size={11} />
                </a>
              )}
            </div>

            <div className="field">
              <label>Title</label>
              <textarea rows={2} value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>

            <div className="field">
              <label>Authors (semicolon-separated: Last, First)</label>
              <input value={authorsStr} onChange={(e) => setAuthorsStr(e.target.value)} />
            </div>

            <div className="field-grid">
              <div className="field">
                <label>Type</label>
                <select value={itemType} onChange={(e) => setItemType(e.target.value as ItemType)}>
                  {(Object.keys(ITEM_TYPE_LABELS) as ItemType[]).map((k) => (
                    <option key={k} value={k}>
                      {ITEM_TYPE_LABELS[k]}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Year</label>
                <input
                  type="number"
                  value={year}
                  onChange={(e) => setYear(e.target.value)}
                  placeholder="2024"
                />
              </div>
            </div>

            <div className="field">
              <label>Journal / Venue</label>
              <input value={journal} onChange={(e) => setJournal(e.target.value)} />
            </div>

            <div className="field-grid">
              <div className="field">
                <label>Volume</label>
                <input value={volume} onChange={(e) => setVolume(e.target.value)} />
              </div>
              <div className="field">
                <label>Issue</label>
                <input value={issue} onChange={(e) => setIssue(e.target.value)} />
              </div>
            </div>

            <div className="field-grid">
              <div className="field">
                <label>Pages</label>
                <input value={pages} onChange={(e) => setPages(e.target.value)} />
              </div>
              <div className="field">
                <label>Cite Key</label>
                <input value={citeKey} onChange={(e) => setCiteKey(e.target.value)} />
              </div>
            </div>

            <div className="field-grid">
              <div className="field">
                <label>DOI</label>
                <input value={doi} onChange={(e) => setDoi(e.target.value)} />
              </div>
              <div className="field">
                <label>Publisher</label>
                <input value={publisher} onChange={(e) => setPublisher(e.target.value)} />
              </div>
            </div>

            <div className="field-grid">
              <div className="field">
                <label>PMID</label>
                <input value={pmid} onChange={(e) => setPmid(e.target.value)} />
              </div>
              <div className="field">
                <label>arXiv ID</label>
                <input value={arxivId} onChange={(e) => setArxivId(e.target.value)} />
              </div>
            </div>

            <div className="field">
              <label>URL</label>
              <input value={url} onChange={(e) => setUrl(e.target.value)} />
            </div>

            <div className="field">
              <label>Abstract</label>
              <textarea rows={4} value={abstract} onChange={(e) => setAbstract(e.target.value)} />
            </div>

            <button type="submit" className="btn btn-primary" disabled={saving} style={{ width: '100%', marginBottom: 18 }}>
              {saving ? 'Saving...' : 'Save Metadata'}
            </button>

            <div className="field">
              <label>Collections</label>
              {collections.length === 0 ? (
                <div style={{ fontSize: 12, color: 'var(--text-faint)' }}>No collections created yet.</div>
              ) : (
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {collections.map((c) => {
                    const active = reference.collection_ids.includes(c.id)
                    return (
                      <button
                        key={c.id}
                        type="button"
                        className={`tag-chip ${active ? 'active' : ''}`}
                        onClick={() => toggleCollection(c.id)}
                      >
                        {c.name}
                      </button>
                    )
                  })}
                </div>
              )}
            </div>

            <div className="field" style={{ marginTop: 12 }}>
              <label>Tags</label>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 6 }}>
                {reference.tags.map((t) => (
                  <span key={t.id} className="tag-chip">
                    <span className="tag-dot" style={{ background: t.color ?? '#3b82f6' }} />
                    {t.name}
                    <button
                      type="button"
                      style={{ border: 'none', background: 'none', padding: 0, color: 'var(--text-faint)' }}
                      aria-label={`Remove tag ${t.name}`}
                      onClick={() => removeTag(t.id)}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
              <div style={{ display: 'flex', gap: 6 }}>
                <input
                  placeholder="Add tag and press Enter..."
                  value={newTag}
                  onChange={(e) => setNewTag(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault()
                      addTag(e)
                    }
                  }}
                />
                <button type="button" className="btn btn-sm" onClick={addTag}>
                  Add
                </button>
              </div>
            </div>
          </form>
        )}

        {tab === 'pdf' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12, height: '100%' }}>
            <div
              className="dropzone"
              style={{ padding: 14, marginBottom: 0 }}
              onClick={() => pdfInputRef.current?.click()}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault()
                void handleUploadPdf(e.dataTransfer.files[0])
              }}
            >
              <input
                ref={pdfInputRef}
                type="file"
                accept=".pdf,application/pdf"
                hidden
                onChange={(e) => {
                  void handleUploadPdf(e.target.files?.[0])
                  e.target.value = ''
                }}
              />
              <FileUp size={18} style={{ color: 'var(--accent)', marginBottom: 2 }} />
              <div style={{ fontSize: 13, fontWeight: 500 }}>
                {uploadingPdf ? 'Uploading & indexing PDF...' : 'Drop a PDF here or click to attach'}
              </div>
            </div>

            {reference.attachments.length === 0 ? (
              <div style={{ fontSize: 12, color: 'var(--text-muted)', textAlign: 'center', padding: 16 }}>
                No PDF attached yet. Attached PDFs are stored in <code>./data/pdfs/</code> and indexed for full-text search.
              </div>
            ) : (
              <>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {reference.attachments.map((att) => (
                    <div
                      key={att.id}
                      className="preview-card"
                      style={{
                        marginBottom: 0,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 8,
                        borderColor: viewingAttId === att.id ? 'var(--accent)' : undefined,
                      }}
                    >
                      <button
                        type="button"
                        style={{
                          border: 'none',
                          background: 'none',
                          padding: 0,
                          textAlign: 'left',
                          flex: 1,
                          minWidth: 0,
                        }}
                        onClick={() => setViewingAttId(att.id)}
                      >
                        <div style={{ fontSize: 13, fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {att.filename}
                        </div>
                        <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                          {(att.size_bytes / 1024).toFixed(1)} KB
                        </div>
                      </button>
                      <div style={{ display: 'flex', gap: 4 }}>
                        <a
                          className="icon-btn"
                          href={api.getAttachmentUrl(att.id, false)}
                          target="_blank"
                          rel="noreferrer"
                          title="Open in new tab"
                          aria-label={`Open ${att.filename} in new tab`}
                        >
                          <ExternalLink size={14} />
                        </a>
                        <a
                          className="icon-btn"
                          href={api.getAttachmentUrl(att.id, true)}
                          download={att.filename}
                          title="Download PDF"
                          aria-label={`Download ${att.filename}`}
                        >
                          <Download size={14} />
                        </a>
                        <button
                          type="button"
                          className="icon-btn"
                          title="Delete PDF"
                          aria-label={`Delete ${att.filename}`}
                          onClick={() => void handleDeletePdf(att.id, att.filename)}
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>

                {viewingAttId && (
                  <iframe
                    title="PDF preview"
                    src={api.getAttachmentUrl(viewingAttId, false)}
                    style={{
                      width: '100%',
                      flex: 1,
                      minHeight: 420,
                      border: '1px solid var(--border)',
                      borderRadius: 'var(--radius-sm)',
                      background: '#fff',
                    }}
                  />
                )}
              </>
            )}
          </div>
        )}

        {tab === 'cite' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="field" style={{ marginBottom: 0 }}>
              <label>Citation Style (Offline CSL)</label>
              <select
                value={style}
                onChange={(e) => setStyle(e.target.value as CitationStyleId)}
              >
                {CITATION_STYLES.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                <span style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                  Bibliography Entry
                </span>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => void copyText('bib', formattedBib)}
                >
                  {copiedKey === 'bib' ? <Check size={12} /> : <Copy size={12} />} Copy
                </button>
              </div>
              <div className="cite-preview-box">{formattedBib}</div>
            </div>

            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                <span style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                  In-Text & LaTeX
                </span>
              </div>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => void copyText('intext', formattedInText)}
                >
                  {copiedKey === 'intext' ? <Check size={12} /> : <Copy size={12} />} {formattedInText}
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => void copyText('latex', `\\cite{${reference.cite_key}}`)}
                >
                  {copiedKey === 'latex' ? <Check size={12} /> : <Copy size={12} />}{' '}
                  {`\\cite{${reference.cite_key}}`}
                </button>
              </div>
            </div>

            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                <span style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                  BibTeX
                </span>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => void copyText('bibtex', bibtex)}
                >
                  {copiedKey === 'bibtex' ? <Check size={12} /> : <Copy size={12} />} Copy BibTeX
                </button>
              </div>
              <pre className="code-block">{bibtex || 'Loading...'}</pre>
            </div>
          </div>
        )}

        {tab === 'notes' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, height: '100%' }}>
            <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
              Notes are full-text indexed and searchable from the main search bar.
            </div>
            <textarea
              style={{
                flex: 1,
                minHeight: 320,
                padding: 12,
                borderRadius: 'var(--radius-sm)',
                border: '1px solid var(--border)',
                background: 'var(--surface-subtle)',
                fontFamily: 'inherit',
                fontSize: 13,
                lineHeight: 1.55,
              }}
              placeholder="Write your reading notes, key takeaways, methods, or quotes (Markdown supported)..."
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              onBlur={() => void handleSaveNotes()}
            />
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void handleSaveNotes()}
              disabled={notes === reference.notes}
            >
              Save Notes
            </button>
          </div>
        )}
      </div>
    </aside>
  )
}
