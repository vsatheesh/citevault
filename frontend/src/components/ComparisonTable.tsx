import { Check, Copy, Download } from 'lucide-react'
import { useState } from 'react'

import { api } from '../api/client'
import type { ReferenceItem } from '../types/reference'

interface ComparisonTableProps {
  items: ReferenceItem[]
  selectedKey: string | null
  onSelectKey: (citeKey: string) => void
  onToast: (msg: string) => void
}

export function ComparisonTable({
  items,
  selectedKey,
  onSelectKey,
  onToast,
}: ComparisonTableProps) {
  const [copied, setCopied] = useState(false)

  const handleCopyMarkdown = async () => {
    const md = await api.exportText({
      cite_keys: items.map((i) => i.cite_key),
      format: 'compare-md',
    })
    await navigator.clipboard.writeText(md)
    setCopied(true)
    onToast('Copied Markdown comparison table')
    setTimeout(() => setCopied(false), 1800)
  }

  const handleDownloadCsv = async () => {
    const csv = await api.exportText({
      cite_keys: items.map((i) => i.cite_key),
      format: 'compare-csv',
    })
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'citevault-comparison.csv'
    a.click()
    URL.revokeObjectURL(url)
    onToast('Downloaded citevault-comparison.csv')
  }

  return (
    <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '10px 16px',
          borderBottom: '1px solid var(--border)',
          background: 'var(--surface-subtle)',
          fontSize: 12,
        }}
      >
        <span style={{ color: 'var(--text-muted)' }}>
          Built deterministically from each paper&apos;s <code>custom:</code> YAML fields. Click any row to edit in the Inspector.
        </span>
        <div style={{ display: 'flex', gap: 6 }}>
          <button
            type="button"
            className="btn btn-sm"
            disabled={items.length === 0}
            onClick={() => void handleCopyMarkdown()}
          >
            {copied ? <Check size={12} /> : <Copy size={12} />} Copy Markdown
          </button>
          <button
            type="button"
            className="btn btn-sm btn-primary"
            disabled={items.length === 0}
            onClick={() => void handleDownloadCsv()}
          >
            <Download size={12} /> Download CSV
          </button>
        </div>
      </div>

      <div style={{ flex: 1, overflow: 'auto', padding: 14 }}>
        {items.length === 0 ? (
          <div className="empty-state">
            <h3>No papers match the current filter</h3>
          </div>
        ) : (
          <table className="compare-table">
            <thead>
              <tr>
                <th>Cite Key</th>
                <th>Year</th>
                <th>Label</th>
                <th>Language / Workflow</th>
                <th>Plant Support</th>
                <th>Data Types</th>
                <th>Containers</th>
                <th>Models</th>
                <th>Access</th>
                <th>Abstract Checked</th>
              </tr>
            </thead>
            <tbody>
              {items.map((r) => {
                const verEntries = Object.values(r.verification || {})
                const verState =
                  verEntries.length === 0
                    ? 'none'
                    : verEntries.every((v) => v.checked_against_abstract)
                      ? 'yes'
                      : 'no'
                return (
                  <tr
                    key={r.cite_key}
                    className={r.cite_key === selectedKey ? 'selected' : ''}
                    onClick={() => onSelectKey(r.cite_key)}
                  >
                    <td>
                      <strong>{r.cite_key}</strong>
                    </td>
                    <td>{r.year ?? ''}</td>
                    <td>{r.custom.label ?? ''}</td>
                    <td>{r.custom.language_or_workflow ?? ''}</td>
                    <td>{r.custom.plant_support ?? ''}</td>
                    <td>{r.custom.data_type.join(', ')}</td>
                    <td>{r.custom.containers.join(', ')}</td>
                    <td>{r.custom.models.join(', ')}</td>
                    <td>
                      <span className="badge">{r.access.status}</span>
                    </td>
                    <td>
                      {verState === 'yes' && <span className="badge badge-read">Checked</span>}
                      {verState === 'no' && <span className="badge badge-dup">Unverified</span>}
                      {verState === 'none' && <span style={{ color: 'var(--text-faint)' }}>—</span>}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
