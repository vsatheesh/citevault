import { useRef, useState } from 'react'
import { AlertTriangle, FileText, FileUp, Loader2, PenLine, Sparkles } from 'lucide-react'

import { api } from '../api/client'
import { formatAuthorsShort } from '../lib/citations'
import {
  ITEM_TYPE_LABELS,
  type Author,
  type ImportPreviewItem,
  type ItemType,
} from '../types/reference'
import { ModalDialog } from './ModalDialog'

interface ImportModalProps {
  open: boolean
  onClose: () => void
  defaultArea?: string
  onImported: (count: number, skipped: number, pdfsFetched?: number, warnings?: string[]) => void
}

type ImportTab = 'identifier' | 'pdf' | 'file' | 'manual'

export function ImportModal({
  open,
  onClose,
  defaultArea,
  onImported,
}: ImportModalProps) {
  const [tab, setTab] = useState<ImportTab>('identifier')
  const [idInput, setIdInput] = useState('')
  const [rawText, setRawText] = useState('')
  const [previews, setPreviews] = useState<ImportPreviewItem[]>([])
  const [areaInput, setAreaInput] = useState(defaultArea ?? '')
  const [tagInput, setTagInput] = useState('')
  const [skipDuplicates, setSkipDuplicates] = useState(true)
  const [fetchOaPdf, setFetchOaPdf] = useState(true)
  const [skipPdfValidation, setSkipPdfValidation] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const pdfInputRef = useRef<HTMLInputElement>(null)
  const [pdfFiles, setPdfFiles] = useState<File[]>([])

  // Manual entry
  const [mTitle, setMTitle] = useState('')
  const [mAuthors, setMAuthors] = useState('')
  const [mYear, setMYear] = useState('')
  const [mType, setMType] = useState<ItemType>('article-journal')
  const [mJournal, setMJournal] = useState('')
  const [mDoi, setMDoi] = useState('')
  const [mUrl, setMUrl] = useState('')

  const resetAndClose = () => {
    setPreviews([])
    setPdfFiles([])
    setError(null)
    onClose()
  }

  const handleResolveIds = async () => {
    const lines = idInput
      .split(/[\n,]+/)
      .map((s) => s.trim())
      .filter(Boolean)
    if (lines.length === 0) return
    setLoading(true)
    setError(null)
    try {
      const res = await api.resolveIdentifiers(lines)
      setPreviews(res.items)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to resolve identifiers')
    } finally {
      setLoading(false)
    }
  }

  const handleQuickAddIds = async () => {
    const lines = idInput
      .split(/[\n,]+/)
      .map((s) => s.trim())
      .filter(Boolean)
    if (lines.length === 0) return
    setLoading(true)
    setError(null)
    try {
      const resolved = await api.resolveIdentifiers(lines)
      const errors = resolved.items.filter((i) => i.error).map((i) => `${i.source}: ${i.error}`)
      const recs = resolved.items
        .filter((i) => i.record && !i.error)
        .map((i) => i.record as Record<string, unknown>)
      if (recs.length === 0) {
        setError(errors.join('; ') || 'No valid references found')
        setPreviews(resolved.items)
        return
      }
      const tags = tagInput
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean)
      const areas = areaInput
        .split(',')
        .map((a) => a.trim())
        .filter(Boolean)
      const res = await api.commitImport({
        records: recs,
        tags,
        areas,
        skip_duplicates: skipDuplicates,
        fetch_oa_pdf: fetchOaPdf,
      })
      onImported(res.imported.length, res.skipped_count, res.pdfs_fetched ?? 0, res.warnings ?? [])
      if (errors.length > 0) {
        setError(errors.join('; '))
      } else {
        setIdInput('')
        resetAndClose()
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Import failed')
    } finally {
      setLoading(false)
    }
  }

  const handleParseText = async () => {
    if (!rawText.trim()) return
    setLoading(true)
    setError(null)
    try {
      const res = await api.parseImportText(rawText, 'auto')
      setPreviews(res.items)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to parse BibTeX/RIS')
    } finally {
      setLoading(false)
    }
  }

  const handleFileChange = async (file: File | undefined) => {
    if (!file) return
    setLoading(true)
    setError(null)
    try {
      const res = await api.parseImportFile(file)
      setPreviews(res.items)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to parse file')
    } finally {
      setLoading(false)
    }
  }

  const validRecords = previews
    .filter((p) => p.record && !p.error)
    .map((p) => p.record as Record<string, unknown>)

  const handleCommitPreviews = async () => {
    if (validRecords.length === 0) return
    setLoading(true)
    setError(null)
    try {
      const tags = tagInput
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean)
      const areas = areaInput
        .split(',')
        .map((a) => a.trim())
        .filter(Boolean)
      const res = await api.commitImport({
        records: validRecords,
        tags,
        areas,
        skip_duplicates: skipDuplicates,
        fetch_oa_pdf: fetchOaPdf,
      })
      onImported(res.imported.length, res.skipped_count, res.pdfs_fetched ?? 0, res.warnings ?? [])
      setIdInput('')
      setRawText('')
      resetAndClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Import failed')
    } finally {
      setLoading(false)
    }
  }

  const handleImportPdfs = async () => {
    if (pdfFiles.length === 0) return
    setLoading(true)
    setError(null)
    let importedCount = 0
    const errors: string[] = []
    const allWarnings: string[] = []
    try {
      for (const file of pdfFiles) {
        try {
          const imported = await api.importPdf(file, areaInput.trim(), tagInput.trim(), skipPdfValidation)
          importedCount += 1
          if (imported.warnings?.length) {
            allWarnings.push(...imported.warnings)
          }
        } catch (e) {
          errors.push(`${file.name}: ${e instanceof Error ? e.message : 'failed'}`)
        }
      }
      if (importedCount > 0) onImported(importedCount, 0, importedCount, allWarnings)
      if (errors.length > 0) setError(errors.join('; '))
      else resetAndClose()
    } finally {
      setLoading(false)
    }
  }

  const handleManualCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!mTitle.trim()) return
    setLoading(true)
    setError(null)
    try {
      const authors = mAuthors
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
      const tags = tagInput
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean)
      const areas = areaInput
        .split(',')
        .map((a) => a.trim())
        .filter(Boolean)

      await api.createReference({
        title: mTitle.trim(),
        authors,
        item_type: mType,
        year: mYear ? Number(mYear) : null,
        journal: mJournal.trim() || null,
        doi: mDoi.trim() || null,
        url: mUrl.trim() || null,
        tags,
        custom: { areas },
      })
      onImported(1, 0)
      setMTitle('')
      setMAuthors('')
      setMYear('')
      setMJournal('')
      setMDoi('')
      setMUrl('')
      resetAndClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not create reference')
    } finally {
      setLoading(false)
    }
  }

  return (
    <ModalDialog
      open={open}
      title="Add References"
      onClose={resetAndClose}
      footer={
        tab === 'pdf' ? (
          <>
            <button type="button" className="btn" onClick={resetAndClose}>
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={loading || pdfFiles.length === 0}
              onClick={() => void handleImportPdfs()}
            >
              {loading && <Loader2 size={14} />}
              Upload &amp; Import {pdfFiles.length > 0 ? `(${pdfFiles.length})` : ''}
            </button>
          </>
        ) : tab !== 'manual' ? (
          <>
            <button type="button" className="btn" onClick={resetAndClose}>
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={loading || validRecords.length === 0}
              onClick={() => void handleCommitPreviews()}
            >
              {loading && <Loader2 size={14} />}
              Import {validRecords.length > 0 ? `(${validRecords.length})` : ''}
            </button>
          </>
        ) : undefined
      }
    >
      <div className="tabs" style={{ marginBottom: 14 }}>
        <button
          type="button"
          className={`tab-btn ${tab === 'identifier' ? 'active' : ''}`}
          onClick={() => {
            setTab('identifier')
            setPreviews([])
            setError(null)
          }}
        >
          <Sparkles size={13} /> DOI / PMID / arXiv
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === 'pdf' ? 'active' : ''}`}
          onClick={() => {
            setTab('pdf')
            setPreviews([])
            setError(null)
          }}
        >
          <FileText size={13} /> PDF Upload
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === 'file' ? 'active' : ''}`}
          onClick={() => {
            setTab('file')
            setPreviews([])
            setError(null)
          }}
        >
          <FileUp size={13} /> BibTeX / RIS
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === 'manual' ? 'active' : ''}`}
          onClick={() => {
            setTab('manual')
            setPreviews([])
            setError(null)
          }}
        >
          <PenLine size={13} /> Manual Entry
        </button>
      </div>

      {error && (
        <div
          style={{
            padding: '8px 12px',
            borderRadius: 'var(--radius-sm)',
            background: 'var(--danger-soft)',
            color: 'var(--danger)',
            fontSize: 12,
            marginBottom: 12,
          }}
        >
          {error}
        </div>
      )}

      {tab === 'identifier' && (
        <div>
          <div className="field">
            <label>Paste one or more DOIs, PMIDs, or arXiv IDs (one per line)</label>
            <textarea
              rows={3}
              placeholder={'10.1038/s41467-025-63406-1\narXiv:1706.03762\nPMID:34035898'}
              value={idInput}
              onChange={(e) => setIdInput(e.target.value)}
              autoFocus
            />
          </div>

          <div className="field-grid" style={{ marginBottom: 10 }}>
            <div className="field" style={{ marginBottom: 0 }}>
              <label>Areas (comma-separated)</label>
              <input placeholder="e.g. phosphate starvation, gwas" value={areaInput} onChange={(e) => setAreaInput(e.target.value)} />
            </div>
            <div className="field" style={{ marginBottom: 0 }}>
              <label>Tags (comma-separated)</label>
              <input placeholder="e.g. SlSPX5, SPX" value={tagInput} onChange={(e) => setTagInput(e.target.value)} />
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 12 }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
              <input
                type="checkbox"
                checked={fetchOaPdf}
                onChange={(e) => setFetchOaPdf(e.target.checked)}
              />
              Automatically download &amp; validate Open-Access PDF when available
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
              <input
                type="checkbox"
                checked={skipDuplicates}
                onChange={(e) => setSkipDuplicates(e.target.checked)}
              />
              Skip items already in library (matching DOI, PMID, or arXiv ID)
            </label>
          </div>

          <div style={{ display: 'flex', gap: 8, marginBottom: 14 }}>
            <button
              type="button"
              className="btn btn-primary"
              disabled={loading || !idInput.trim()}
              onClick={() => void handleQuickAddIds()}
            >
              {loading ? <Loader2 size={14} /> : <Sparkles size={14} />}
              {loading ? 'Importing & Fetching PDF...' : 'Add & Fetch PDF'}
            </button>
            <button
              type="button"
              className="btn"
              disabled={loading || !idInput.trim()}
              onClick={() => void handleResolveIds()}
            >
              Preview First
            </button>
          </div>
        </div>
      )}

      {tab === 'pdf' && (
        <div>
          <div
            className="dropzone"
            onClick={() => pdfInputRef.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              const dropped = Array.from(e.dataTransfer.files).filter((f) =>
                f.name.toLowerCase().endsWith('.pdf'),
              )
              if (dropped.length > 0) setPdfFiles((prev) => [...prev, ...dropped])
            }}
          >
            <input
              ref={pdfInputRef}
              type="file"
              accept=".pdf,application/pdf"
              multiple
              hidden
              onChange={(e) => {
                const picked = Array.from(e.target.files ?? [])
                if (picked.length > 0) setPdfFiles((prev) => [...prev, ...picked])
              }}
            />
            <FileText size={22} style={{ color: 'var(--accent)', marginBottom: 4 }} />
            <div style={{ fontWeight: 500 }}>Drop PDF file(s) here, or click to browse</div>
            <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 4 }}>
              Extracts DOI/arXiv ID, validates PDF quality, stores by SHA-256, and writes a YAML record.
            </div>
          </div>

          <div className="field-grid" style={{ marginBottom: 8 }}>
            <div className="field" style={{ marginBottom: 0 }}>
              <label>Areas (comma-separated)</label>
              <input placeholder="e.g. gwas, workflows" value={areaInput} onChange={(e) => setAreaInput(e.target.value)} />
            </div>
            <div className="field" style={{ marginBottom: 0 }}>
              <label>Tags (comma-separated)</label>
              <input placeholder="e.g. review, nextflow" value={tagInput} onChange={(e) => setTagInput(e.target.value)} />
            </div>
          </div>

          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, marginBottom: 10 }}>
            <input
              type="checkbox"
              checked={skipPdfValidation}
              onChange={(e) => setSkipPdfValidation(e.target.checked)}
            />
            Skip PDF validation gate (allow short / scanned PDFs)
          </label>

          {pdfFiles.length > 0 && (
            <div style={{ maxHeight: 180, overflowY: 'auto' }}>
              {pdfFiles.map((f, idx) => (
                <div
                  key={`${f.name}-${idx}`}
                  className="preview-card"
                  style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
                >
                  <div>
                    <strong style={{ fontSize: 13 }}>{f.name}</strong>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                      {(f.size / 1024).toFixed(1)} KB
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => setPdfFiles((prev) => prev.filter((_, i) => i !== idx))}
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'file' && (
        <div>
          <div
            className="dropzone"
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              void handleFileChange(e.dataTransfer.files[0])
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".bib,.ris,.txt"
              hidden
              onChange={(e) => void handleFileChange(e.target.files?.[0])}
            />
            <FileUp size={20} style={{ color: 'var(--accent)', marginBottom: 4 }} />
            <div style={{ fontWeight: 500 }}>Drop a .bib or .ris file here, or click to browse</div>
          </div>

          <div className="field">
            <label>Or paste BibTeX / RIS text directly</label>
            <textarea
              rows={5}
              placeholder="@article{...} or TY  - JOUR..."
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
            />
          </div>
          <button
            type="button"
            className="btn btn-primary"
            disabled={loading || !rawText.trim()}
            onClick={() => void handleParseText()}
            style={{ marginBottom: 14 }}
          >
            Parse Text
          </button>
        </div>
      )}

      {tab !== 'manual' && tab !== 'pdf' && previews.length > 0 && (
        <div>
          <div className="field-grid" style={{ marginBottom: 10 }}>
            <div className="field" style={{ marginBottom: 0 }}>
              <label>Apply Areas (comma-separated)</label>
              <input placeholder="e.g. gwas, workflows" value={areaInput} onChange={(e) => setAreaInput(e.target.value)} />
            </div>
            <div className="field" style={{ marginBottom: 0 }}>
              <label>Apply Tags (comma-separated)</label>
              <input placeholder="e.g. review, genomics" value={tagInput} onChange={(e) => setTagInput(e.target.value)} />
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 10 }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
              <input
                type="checkbox"
                checked={fetchOaPdf}
                onChange={(e) => setFetchOaPdf(e.target.checked)}
              />
              Automatically download &amp; validate Open-Access PDF when available
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
              <input
                type="checkbox"
                checked={skipDuplicates}
                onChange={(e) => setSkipDuplicates(e.target.checked)}
              />
              Skip items already in library (matching DOI, PMID, or arXiv ID)
            </label>
          </div>

          <div style={{ maxHeight: 220, overflowY: 'auto' }}>
            {previews.map((p, idx) => {
              const rec = p.record as { title?: string; authors?: Author[]; year?: number; journal?: string } | undefined
              return (
                <div key={`${p.source}-${idx}`} className="preview-card">
                  {p.error ? (
                    <div style={{ color: 'var(--danger)', fontSize: 12 }}>
                      <strong>{p.source}:</strong> {p.error}
                    </div>
                  ) : rec ? (
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                        <strong style={{ fontSize: 13 }}>{rec.title}</strong>
                        {p.duplicate_of && (
                          <span className="badge badge-dup">
                            <AlertTriangle size={11} /> Duplicate ({p.duplicate_of})
                          </span>
                        )}
                      </div>
                      <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 2 }}>
                        {formatAuthorsShort(rec.authors ?? [])}
                        {rec.year ? ` · ${rec.year}` : ''}
                        {rec.journal ? ` · ${rec.journal}` : ''}
                      </div>
                    </div>
                  ) : (
                    <div style={{ color: 'var(--danger)', fontSize: 12 }}>
                      Unexpected response format — please restart <code>make serve</code> so the backend matches the updated UI.
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      )}

      {tab === 'manual' && (
        <form onSubmit={handleManualCreate}>
          <div className="field">
            <label>Title *</label>
            <input required value={mTitle} onChange={(e) => setMTitle(e.target.value)} autoFocus />
          </div>
          <div className="field">
            <label>Authors (semicolon-separated: Last, First)</label>
            <input
              placeholder="Mölder, Felix; Köster, Johannes"
              value={mAuthors}
              onChange={(e) => setMAuthors(e.target.value)}
            />
          </div>
          <div className="field-grid">
            <div className="field">
              <label>Type</label>
              <select value={mType} onChange={(e) => setMType(e.target.value as ItemType)}>
                {(Object.keys(ITEM_TYPE_LABELS) as ItemType[]).map((k) => (
                  <option key={k} value={k}>
                    {ITEM_TYPE_LABELS[k]}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label>Year</label>
              <input type="number" value={mYear} onChange={(e) => setMYear(e.target.value)} />
            </div>
          </div>
          <div className="field">
            <label>Journal / Venue</label>
            <input value={mJournal} onChange={(e) => setMJournal(e.target.value)} />
          </div>
          <div className="field-grid">
            <div className="field">
              <label>DOI</label>
              <input value={mDoi} onChange={(e) => setMDoi(e.target.value)} />
            </div>
            <div className="field">
              <label>URL</label>
              <input value={mUrl} onChange={(e) => setMUrl(e.target.value)} />
            </div>
          </div>
          <div className="field-grid">
            <div className="field">
              <label>Areas (comma-separated)</label>
              <input value={areaInput} onChange={(e) => setAreaInput(e.target.value)} />
            </div>
            <div className="field">
              <label>Tags (comma-separated)</label>
              <input value={tagInput} onChange={(e) => setTagInput(e.target.value)} />
            </div>
          </div>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 12 }}>
            <button type="button" className="btn" onClick={resetAndClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={loading || !mTitle.trim()}>
              Save YAML Record
            </button>
          </div>
        </form>
      )}
    </ModalDialog>
  )
}
