import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  FileText,
  FileUp,
  Globe,
  Info,
  Loader2,
  Paperclip,
  Quote,
  ShieldCheck,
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
  ACCESS_STATUS_LABELS,
  ITEM_TYPE_LABELS,
  PAPER_LABELS,
  type Author,
  type ItemType,
  type PaperLabel,
  type ReadingStatus,
  type ReferenceItem,
} from '../types/reference'

interface InspectorPaneProps {
  reference: ReferenceItem
  onUpdate: (citeKey: string, data: Record<string, unknown>) => Promise<void>
  onDelete: (citeKey: string) => Promise<void>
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

function csvToList(s: string): string[] {
  return s
    .split(',')
    .map((x) => x.trim())
    .filter(Boolean)
}

export function InspectorPane({
  reference,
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
  const [verifying, setVerifying] = useState(false)
  const [resolvingOa, setResolvingOa] = useState(false)
  const [viewingSha, setViewingSha] = useState<string | null>(null)
  const pdfInputRef = useRef<HTMLInputElement>(null)

  // Metadata fields
  const [title, setTitle] = useState(reference.title)
  const [itemType, setItemType] = useState<ItemType>(reference.item_type)
  const [authorsStr, setAuthorsStr] = useState(authorsToText(reference.authors))
  const [year, setYear] = useState(reference.year ? String(reference.year) : '')
  const [journal, setJournal] = useState(reference.journal ?? '')
  const [volume, setVolume] = useState(reference.volume ?? '')
  const [issue, setIssue] = useState(reference.issue ?? '')
  const [pages, setPages] = useState(reference.pages ?? '')
  const [doi, setDoi] = useState(reference.doi ?? '')
  const [pmid, setPmid] = useState(reference.pmid ?? '')
  const [arxivId, setArxivId] = useState(reference.arxiv_id ?? '')
  const [abstract, setAbstract] = useState(reference.abstract ?? '')
  const [tagsStr, setTagsStr] = useState(reference.tags.join(', '))

  // Typed custom fields
  const [label, setLabel] = useState<string>(reference.custom.label ?? '')
  const [areasStr, setAreasStr] = useState(reference.custom.areas.join(', '))
  const [langWorkflow, setLangWorkflow] = useState(reference.custom.language_or_workflow ?? '')
  const [plantSupport, setPlantSupport] = useState(reference.custom.plant_support ?? '')
  const [dataTypeStr, setDataTypeStr] = useState(reference.custom.data_type.join(', '))
  const [containersStr, setContainersStr] = useState(reference.custom.containers.join(', '))
  const [modelsStr, setModelsStr] = useState(reference.custom.models.join(', '))
  const [contribution, setContribution] = useState(reference.custom.contribution ?? '')

  // Markdown notes
  const [notes, setNotes] = useState(reference.notes ?? '')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    setTitle(reference.title)
    setItemType(reference.item_type)
    setAuthorsStr(authorsToText(reference.authors))
    setYear(reference.year ? String(reference.year) : '')
    setJournal(reference.journal ?? '')
    setVolume(reference.volume ?? '')
    setIssue(reference.issue ?? '')
    setPages(reference.pages ?? '')
    setDoi(reference.doi ?? '')
    setPmid(reference.pmid ?? '')
    setArxivId(reference.arxiv_id ?? '')
    setAbstract(reference.abstract ?? '')
    setTagsStr(reference.tags.join(', '))
    setLabel(reference.custom.label ?? '')
    setAreasStr(reference.custom.areas.join(', '))
    setLangWorkflow(reference.custom.language_or_workflow ?? '')
    setPlantSupport(reference.custom.plant_support ?? '')
    setDataTypeStr(reference.custom.data_type.join(', '))
    setContainersStr(reference.custom.containers.join(', '))
    setModelsStr(reference.custom.models.join(', '))
    setContribution(reference.custom.contribution ?? '')
    setNotes(reference.notes ?? '')
    setViewingSha(reference.files[0]?.sha256 ?? null)
  }, [reference])

  useEffect(() => {
    if (tab !== 'cite') return
    let cancelled = false
    api
      .exportText({ cite_keys: [reference.cite_key], format: 'bibtex' })
      .then((txt) => {
        if (!cancelled) setBibtex(txt.trim())
      })
      .catch(() => {
        if (!cancelled) setBibtex('')
      })
    return () => {
      cancelled = true
    }
  }, [tab, reference.cite_key, reference.title, reference.year])

  const formattedBib = useMemo(
    () => formatBibliography([reference], style, 'text'),
    [reference, style],
  )
  const formattedInText = useMemo(
    () => formatInTextCitation(reference, style),
    [reference, style],
  )

  const unverifiedFields = Object.entries(reference.verification || {}).filter(
    ([, v]) => !v.checked_against_abstract,
  )

  const handleSaveInfo = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      await onUpdate(reference.cite_key, {
        title: title.trim() || reference.title,
        item_type: itemType,
        authors: textToAuthors(authorsStr),
        year: year.trim() ? Number(year) : null,
        journal: journal.trim() || null,
        volume: volume.trim() || null,
        issue: issue.trim() || null,
        pages: pages.trim() || null,
        doi: doi.trim() || null,
        pmid: pmid.trim() || null,
        arxiv_id: arxivId.trim() || null,
        abstract: abstract.trim() || null,
        tags: csvToList(tagsStr),
        custom: {
          ...reference.custom,
          label: (label || null) as PaperLabel | null,
          areas: csvToList(areasStr),
          language_or_workflow: langWorkflow.trim() || null,
          plant_support: plantSupport.trim() || null,
          data_type: csvToList(dataTypeStr),
          containers: csvToList(containersStr),
          models: csvToList(modelsStr),
          contribution: contribution.trim() || null,
        },
      })
      onToast(`Saved records/${reference.cite_key}.yaml`)
    } finally {
      setSaving(false)
    }
  }

  const handleMarkVerified = async () => {
    const updatedVer = { ...reference.verification }
    for (const key of Object.keys(updatedVer)) {
      updatedVer[key] = { ...updatedVer[key], checked_against_abstract: true }
    }
    await onUpdate(reference.cite_key, { verification: updatedVer })
    onToast('Marked fields as checked against abstract')
  }

  const handleVerifyDoi = async () => {
    setVerifying(true)
    try {
      const res = await api.verifyReference(reference.cite_key)
      await onRefresh()
      onToast(res.notes[0] || 'Verification complete')
    } catch (e) {
      onToast(e instanceof Error ? e.message : 'Verification failed')
    } finally {
      setVerifying(false)
    }
  }

  const handleFindOa = async () => {
    setResolvingOa(true)
    try {
      const res = await api.resolveOa(reference.cite_key)
      await onRefresh()
      onToast(`OA status: ${res.status}${res.source ? ` (${res.source})` : ''}`)
    } catch (e) {
      onToast(e instanceof Error ? e.message : 'OA lookup failed')
    } finally {
      setResolvingOa(false)
    }
  }

  const handleSaveNotes = async () => {
    if (notes === reference.notes) return
    await onUpdate(reference.cite_key, { notes })
    onToast(`Saved notes/${reference.cite_key}.md`)
  }

  const handleUploadPdf = async (file: File | undefined) => {
    if (!file) return
    setUploadingPdf(true)
    try {
      const entry = await api.uploadAttachment(reference.cite_key, file, false)
      await onRefresh()
      setViewingSha(entry.sha256)
      onToast(`Stored sha256=${entry.sha256.slice(0, 10)}…`)
    } catch (e) {
      const msg = e instanceof Error ? e.message : 'PDF upload failed'
      if (msg.includes('validation failed') && confirm(`${msg}\n\nAttach anyway (skip validation)?`)) {
        const entry = await api.uploadAttachment(reference.cite_key, file, true)
        await onRefresh()
        setViewingSha(entry.sha256)
        onToast(`Attached (validation skipped)`)
      } else {
        onToast(msg)
      }
    } finally {
      setUploadingPdf(false)
    }
  }

  const handleUnlinkPdf = async (sha256: string, name: string) => {
    if (!confirm(`Unlink "${name}" from ${reference.cite_key}?`)) return
    await api.unlinkAttachment(reference.cite_key, sha256)
    if (viewingSha === sha256) setViewingSha(null)
    await onRefresh()
    onToast('PDF unlinked')
  }

  const copyText = async (key: string, text: string) => {
    await navigator.clipboard.writeText(text)
    setCopiedKey(key)
    onToast('Copied to clipboard')
    setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 1800)
  }

  const viewingFile = reference.files.find((f) => f.sha256 === viewingSha) ?? null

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
            <Paperclip size={13} /> PDF{reference.files.length > 0 ? ` (${reference.files.length})` : ''}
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
            title="Toggle must-read"
            onClick={() =>
              void onUpdate(reference.cite_key, {
                custom: { ...reference.custom, must_read: !reference.custom.must_read },
              })
            }
          >
            <Star
              size={15}
              fill={reference.custom.must_read ? '#f59e0b' : 'none'}
              color={reference.custom.must_read ? '#f59e0b' : 'currentColor'}
            />
          </button>
          <button
            type="button"
            className="icon-btn"
            title="Delete record"
            onClick={() => {
              if (confirm(`Delete records/${reference.cite_key}.yaml?`)) {
                void onDelete(reference.cite_key)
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
                value={reference.custom.reading_status}
                onChange={(e) =>
                  void onUpdate(reference.cite_key, {
                    custom: {
                      ...reference.custom,
                      reading_status: e.target.value as ReadingStatus,
                    },
                  })
                }
                aria-label="Reading status"
              >
                <option value="unread">Unread</option>
                <option value="skimmed">Skimmed</option>
                <option value="reading">Reading</option>
                <option value="read">Read</option>
              </select>

              <button
                type="button"
                className="btn btn-sm"
                disabled={verifying || !reference.doi}
                onClick={() => void handleVerifyDoi()}
              >
                {verifying ? <Loader2 size={12} /> : <ShieldCheck size={12} />} Verify DOI
              </button>

              <button
                type="button"
                className="btn btn-sm"
                disabled={resolvingOa}
                onClick={() => void handleFindOa()}
              >
                {resolvingOa ? <Loader2 size={12} /> : <Globe size={12} />} Find OA PDF
              </button>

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
            </div>

            {unverifiedFields.length > 0 && (
              <div
                style={{
                  padding: '8px 10px',
                  borderRadius: 'var(--radius-sm)',
                  background: 'var(--warning-soft)',
                  color: 'var(--warning)',
                  fontSize: 12,
                  marginBottom: 12,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 8,
                }}
              >
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                  <AlertTriangle size={14} />
                  Unverified ({unverifiedFields.map(([k]) => k).join(', ')})
                </span>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => void handleMarkVerified()}
                >
                  <CheckCircle2 size={12} /> Mark Verified
                </button>
              </div>
            )}

            {reference.access.notes && (
              <div
                style={{
                  padding: '8px 10px',
                  borderRadius: 'var(--radius-sm)',
                  background: 'var(--surface-subtle)',
                  border: '1px solid var(--border)',
                  color: 'var(--text-muted)',
                  fontSize: 12,
                  marginBottom: 12,
                }}
              >
                <strong>Import / Access Note:</strong> {reference.access.notes}
              </div>
            )}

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
                <input type="number" value={year} onChange={(e) => setYear(e.target.value)} />
              </div>
            </div>

            <div className="field">
              <label>Journal / Venue</label>
              <input value={journal} onChange={(e) => setJournal(e.target.value)} />
            </div>

            <div className="field-grid">
              <div className="field">
                <label>Volume / Issue</label>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input placeholder="Vol" value={volume} onChange={(e) => setVolume(e.target.value)} />
                  <input placeholder="Issue" value={issue} onChange={(e) => setIssue(e.target.value)} />
                </div>
              </div>
              <div className="field">
                <label>Pages</label>
                <input value={pages} onChange={(e) => setPages(e.target.value)} />
              </div>
            </div>

            <div className="field-grid">
              <div className="field">
                <label>DOI</label>
                <input value={doi} onChange={(e) => setDoi(e.target.value)} />
              </div>
              <div className="field">
                <label>PMID / arXiv</label>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input placeholder="PMID" value={pmid} onChange={(e) => setPmid(e.target.value)} />
                  <input placeholder="arXiv" value={arxivId} onChange={(e) => setArxivId(e.target.value)} />
                </div>
              </div>
            </div>

            <div className="field">
              <label>Tags (comma-separated)</label>
              <input value={tagsStr} onChange={(e) => setTagsStr(e.target.value)} />
            </div>

            <hr style={{ border: 'none', borderTop: '1px solid var(--border)', margin: '14px 0' }} />
            <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 8 }}>
              Typed Custom Fields (Comparison Table)
            </div>

            <div className="field-grid">
              <div className="field">
                <label>Label</label>
                <select value={label} onChange={(e) => setLabel(e.target.value)}>
                  <option value="">None</option>
                  {PAPER_LABELS.map((l) => (
                    <option key={l} value={l}>
                      {l}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Plant Support</label>
                <input
                  placeholder="yes / no / partial"
                  value={plantSupport}
                  onChange={(e) => setPlantSupport(e.target.value)}
                />
              </div>
            </div>

            <div className="field">
              <label>Areas (comma-separated)</label>
              <input value={areasStr} onChange={(e) => setAreasStr(e.target.value)} />
            </div>

            <div className="field">
              <label>Language / Workflow</label>
              <input
                placeholder="e.g. Nextflow, Python / Snakemake, R"
                value={langWorkflow}
                onChange={(e) => setLangWorkflow(e.target.value)}
              />
            </div>

            <div className="field-grid">
              <div className="field">
                <label>Input / Data Types</label>
                <input value={dataTypeStr} onChange={(e) => setDataTypeStr(e.target.value)} />
              </div>
              <div className="field">
                <label>Containers</label>
                <input
                  placeholder="docker, singularity"
                  value={containersStr}
                  onChange={(e) => setContainersStr(e.target.value)}
                />
              </div>
            </div>

            <div className="field">
              <label>Models (comma-separated)</label>
              <input
                placeholder="e.g. MLM, FarmCPU, BLINK"
                value={modelsStr}
                onChange={(e) => setModelsStr(e.target.value)}
              />
            </div>

            <div className="field">
              <label>Contribution Summary</label>
              <textarea rows={2} value={contribution} onChange={(e) => setContribution(e.target.value)} />
            </div>

            <div className="field">
              <label>Abstract</label>
              <textarea rows={3} value={abstract} onChange={(e) => setAbstract(e.target.value)} />
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              disabled={saving}
              style={{ width: '100%' }}
            >
              {saving ? 'Saving YAML...' : `Save records/${reference.cite_key}.yaml`}
            </button>

            {Object.keys(reference._provenance || {}).length > 0 && (
              <div style={{ marginTop: 12, fontSize: 11, color: 'var(--text-faint)' }}>
                <strong>Provenance:</strong>{' '}
                {Object.entries(reference._provenance)
                  .slice(0, 5)
                  .map(([k, v]) => `${k}=${v.source}`)
                  .join(' · ')}
              </div>
            )}
          </form>
        )}

        {tab === 'pdf' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12, height: '100%' }}>
            <div style={{ fontSize: 12, color: 'var(--text-muted)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span>
                Access: <strong>{ACCESS_STATUS_LABELS[reference.access.status]}</strong>
                {reference.access.source ? ` (${reference.access.source})` : ''}
              </span>
              {reference.access.oa_url && (
                <a href={reference.access.oa_url} target="_blank" rel="noreferrer" className="btn btn-sm">
                  OA Link <ExternalLink size={11} />
                </a>
              )}
            </div>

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
                {uploadingPdf ? 'Validating & hashing PDF...' : 'Drop a PDF to validate & store by SHA-256'}
              </div>
            </div>

            {reference.files.length === 0 ? (
              <div style={{ fontSize: 12, color: 'var(--text-muted)', textAlign: 'center', padding: 16 }}>
                No PDF linked yet. Stored in <code>files/sha256/</code> by content hash.
              </div>
            ) : (
              <>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {reference.files.map((f) => (
                    <div
                      key={f.sha256}
                      className="preview-card"
                      style={{
                        marginBottom: 0,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 8,
                        borderColor: viewingSha === f.sha256 ? 'var(--accent)' : undefined,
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
                        onClick={() => setViewingSha(f.sha256)}
                      >
                        <div style={{ fontSize: 13, fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {f.original_name}
                        </div>
                        <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                          sha256:{f.sha256.slice(0, 10)}… · {(f.size_bytes / 1024).toFixed(1)} KB
                          {f.pages ? ` · ${f.pages}p` : ''}
                          {f.word_count ? ` · ${f.word_count}w` : ''}
                        </div>
                      </button>
                      <div style={{ display: 'flex', gap: 4 }}>
                        <a
                          className="icon-btn"
                          href={api.getAttachmentUrl(f.sha256, f.original_name, false)}
                          target="_blank"
                          rel="noreferrer"
                          title="Open in new tab"
                        >
                          <ExternalLink size={14} />
                        </a>
                        <a
                          className="icon-btn"
                          href={api.getAttachmentUrl(f.sha256, f.original_name, true)}
                          download={f.original_name}
                          title="Download PDF"
                        >
                          <Download size={14} />
                        </a>
                        <button
                          type="button"
                          className="icon-btn"
                          title="Unlink PDF"
                          onClick={() => void handleUnlinkPdf(f.sha256, f.original_name)}
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>

                {viewingFile && (
                  <iframe
                    title="PDF preview"
                    src={api.getAttachmentUrl(viewingFile.sha256, viewingFile.original_name, false)}
                    style={{
                      width: '100%',
                      flex: 1,
                      minHeight: 400,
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
              <select value={style} onChange={(e) => setStyle(e.target.value as CitationStyleId)}>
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
                <button type="button" className="btn btn-sm" onClick={() => void copyText('bib', formattedBib)}>
                  {copiedKey === 'bib' ? <Check size={12} /> : <Copy size={12} />} Copy
                </button>
              </div>
              <div className="cite-preview-box">{formattedBib}</div>
            </div>

            <div>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                <button type="button" className="btn btn-sm" onClick={() => void copyText('intext', formattedInText)}>
                  {copiedKey === 'intext' ? <Check size={12} /> : <Copy size={12} />} {formattedInText}
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => void copyText('latex', `\\cite{${reference.cite_key}}`)}
                >
                  {copiedKey === 'latex' ? <Check size={12} /> : <Copy size={12} />} {`\\cite{${reference.cite_key}}`}
                </button>
              </div>
            </div>

            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                <span style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                  BibTeX
                </span>
                <button type="button" className="btn btn-sm" onClick={() => void copyText('bibtex', bibtex)}>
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
              Saved to <code>notes/{reference.cite_key}.md</code> (git-tracked &amp; FTS5-indexed).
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
              placeholder="Write your reading notes in Markdown..."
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
              Save notes/{reference.cite_key}.md
            </button>
          </div>
        )}
      </div>
    </aside>
  )
}
