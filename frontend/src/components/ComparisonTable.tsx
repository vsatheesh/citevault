import { Check, Copy, Download } from 'lucide-react'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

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

  const compareQuery = useQuery({
    queryKey: ['compare-schema', items.map((i) => i.cite_key).join(',')],
    queryFn: () => api.getCompare(),
  })

  const visibleSet = new Set(items.map((i) => i.cite_key))
  const columns = compareQuery.data?.columns ?? [
    { key: 'cite_key', label: 'Cite Key' },
    { key: 'year', label: 'Year' },
    { key: 'label', label: 'Label' },
    { key: 'language_or_workflow', label: 'Language / Workflow' },
    { key: 'plant_support', label: 'Plant Support' },
    { key: 'data_type', label: 'Input / Data Types' },
    { key: 'containers', label: 'Containers' },
    { key: 'models', label: 'Models' },
    { key: 'access', label: 'Access' },
    { key: 'verified', label: 'Abstract Checked' },
  ]
  const rows = (compareQuery.data?.rows ?? []).filter((r) => visibleSet.has(r.cite_key))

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
          Built deterministically from <code>custom:</code> YAML fields (columns customizable in{' '}
          <code>citevault.toml</code>). Click any row to edit.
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
                {columns.map((c) => (
                  <th key={c.key}>{c.label}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.cite_key}
                  className={row.cite_key === selectedKey ? 'selected' : ''}
                  onClick={() => onSelectKey(row.cite_key)}
                >
                  {columns.map((c) => {
                    const val = row[c.key] ?? ''
                    if (c.key === 'cite_key') {
                      return (
                        <td key={c.key}>
                          <strong>{val}</strong>
                        </td>
                      )
                    }
                    if (c.key === 'access' && val) {
                      return (
                        <td key={c.key}>
                          <span className="badge">{val}</span>
                        </td>
                      )
                    }
                    if (c.key === 'verified') {
                      return (
                        <td key={c.key}>
                          {val === 'yes' && <span className="badge badge-read">Checked</span>}
                          {val === 'NO' && <span className="badge badge-dup">Unverified</span>}
                          {val !== 'yes' && val !== 'NO' && (
                            <span style={{ color: 'var(--text-faint)' }}>—</span>
                          )}
                        </td>
                      )
                    }
                    return <td key={c.key}>{val}</td>
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
