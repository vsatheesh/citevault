import { useEffect, useMemo, useState } from 'react'
import { Check, Copy, Download } from 'lucide-react'

import { api } from '../api/client'
import {
  CITATION_STYLES,
  formatBibliography,
  type CitationStyleId,
} from '../lib/citations'
import type { ReferenceItem } from '../types/reference'
import { ModalDialog } from './ModalDialog'

interface ExportModalProps {
  open: boolean
  onClose: () => void
  visibleItems: ReferenceItem[]
  checkedIds: Set<string>
  onToast: (msg: string) => void
}

type ExportFormat = 'bibtex' | 'ris' | 'csl-json' | 'formatted'

export function ExportModal({
  open,
  onClose,
  visibleItems,
  checkedIds,
  onToast,
}: ExportModalProps) {
  const [scope, setScope] = useState<'selected' | 'visible' | 'all'>(
    checkedIds.size > 0 ? 'selected' : 'visible',
  )
  const [format, setFormat] = useState<ExportFormat>('bibtex')
  const [style, setStyle] = useState<CitationStyleId>('apa')
  const [output, setOutput] = useState('')
  const [loading, setLoading] = useState(false)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (open) {
      setScope(checkedIds.size > 0 ? 'selected' : 'visible')
    }
  }, [open, checkedIds.size])

  const targetItems = useMemo(() => {
    if (scope === 'selected') {
      return visibleItems.filter((i) => checkedIds.has(i.id))
    }
    return visibleItems
  }, [scope, visibleItems, checkedIds])

  useEffect(() => {
    if (!open) return
    let cancelled = false

    if (format === 'formatted') {
      if (scope === 'all') {
        setLoading(true)
        api
          .listReferences({ sort: 'year', order: 'desc' })
          .then((res) => {
            if (!cancelled) setOutput(formatBibliography(res.items, style, 'text'))
          })
          .finally(() => {
            if (!cancelled) setLoading(false)
          })
      } else {
        setOutput(formatBibliography(targetItems, style, 'text'))
      }
      return () => {
        cancelled = true
      }
    }

    setLoading(true)
    const ids = scope === 'all' ? undefined : targetItems.map((i) => i.id)
    api
      .exportText({ ids, format })
      .then((text) => {
        if (!cancelled) setOutput(text)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [open, scope, format, style, targetItems])

  const handleCopy = async () => {
    await navigator.clipboard.writeText(output)
    setCopied(true)
    onToast('Export copied to clipboard')
    setTimeout(() => setCopied(false), 1800)
  }

  const handleDownload = () => {
    const extMap: Record<ExportFormat, string> = {
      bibtex: 'bib',
      ris: 'ris',
      'csl-json': 'json',
      formatted: 'txt',
    }
    const blob = new Blob([output], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `citevault-export.${extMap[format]}`
    a.click()
    URL.revokeObjectURL(url)
    onToast(`Downloaded citevault-export.${extMap[format]}`)
  }

  return (
    <ModalDialog
      open={open}
      title="Export Citations"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Close
          </button>
          <button type="button" className="btn" onClick={() => void handleCopy()} disabled={!output}>
            {copied ? <Check size={14} /> : <Copy size={14} />} Copy
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleDownload}
            disabled={!output}
          >
            <Download size={14} /> Download File
          </button>
        </>
      }
    >
      <div className="field-grid">
        <div className="field">
          <label>Scope</label>
          <select
            value={scope}
            onChange={(e) => setScope(e.target.value as 'selected' | 'visible' | 'all')}
          >
            {checkedIds.size > 0 && (
              <option value="selected">Selected ({checkedIds.size})</option>
            )}
            <option value="visible">Current View ({visibleItems.length})</option>
            <option value="all">Entire Library</option>
          </select>
        </div>

        <div className="field">
          <label>Format</label>
          <select value={format} onChange={(e) => setFormat(e.target.value as ExportFormat)}>
            <option value="bibtex">BibTeX (.bib)</option>
            <option value="ris">RIS (.ris)</option>
            <option value="csl-json">CSL-JSON (.json)</option>
            <option value="formatted">Formatted Bibliography</option>
          </select>
        </div>
      </div>

      {format === 'formatted' && (
        <div className="field">
          <label>Citation Style</label>
          <select value={style} onChange={(e) => setStyle(e.target.value as CitationStyleId)}>
            {CITATION_STYLES.map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
          </select>
        </div>
      )}

      <div className="field" style={{ marginBottom: 0 }}>
        <label>Preview</label>
        <pre className="code-block" style={{ maxHeight: 320, overflowY: 'auto' }}>
          {loading ? 'Generating export...' : output || '(No references to export)'}
        </pre>
      </div>
    </ModalDialog>
  )
}
