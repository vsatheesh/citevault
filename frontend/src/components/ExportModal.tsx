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
  checkedKeys: Set<string>
  onToast: (msg: string) => void
}

type ExportFormat = 'bibtex' | 'ris' | 'csl-json' | 'compare-md' | 'compare-csv' | 'formatted'

export function ExportModal({
  open,
  onClose,
  visibleItems,
  checkedKeys,
  onToast,
}: ExportModalProps) {
  const [scope, setScope] = useState<'selected' | 'visible' | 'all'>(
    checkedKeys.size > 0 ? 'selected' : 'visible',
  )
  const [format, setFormat] = useState<ExportFormat>('bibtex')
  const [style, setStyle] = useState<CitationStyleId>('apa')
  const [output, setOutput] = useState('')
  const [loading, setLoading] = useState(false)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (open) {
      setScope(checkedKeys.size > 0 ? 'selected' : 'visible')
    }
  }, [open, checkedKeys.size])

  const targetItems = useMemo(() => {
    if (scope === 'selected') {
      return visibleItems.filter((i) => checkedKeys.has(i.cite_key))
    }
    return visibleItems
  }, [scope, visibleItems, checkedKeys])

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
    const cite_keys = scope === 'all' ? undefined : targetItems.map((i) => i.cite_key)
    api
      .exportText({ cite_keys, format })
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
      'compare-md': 'md',
      'compare-csv': 'csv',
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
      title="Export Citations & Tables"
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
            {checkedKeys.size > 0 && (
              <option value="selected">Selected ({checkedKeys.size})</option>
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
            <option value="compare-md">Comparison Table (Markdown)</option>
            <option value="compare-csv">Comparison Table (CSV)</option>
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
