import { type RefObject } from 'react'
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Download,
  FileText,
  Layers,
  List,
  Plus,
  Search,
  Star,
  Table as TableIcon,
  Tag as TagIcon,
  Trash2,
} from 'lucide-react'

import { formatAuthorsShort } from '../lib/citations'
import {
  ACCESS_STATUS_LABELS,
  PAPER_LABELS,
  type ReadingStatus,
  type ReferenceItem,
} from '../types/reference'
import { ComparisonTable } from './ComparisonTable'

interface ReferenceListProps {
  items: ReferenceItem[]
  isLoading: boolean
  viewMode: 'list' | 'compare'
  onViewModeChange: (m: 'list' | 'compare') => void
  searchQuery: string
  onSearchChange: (q: string) => void
  searchInputRef: RefObject<HTMLInputElement | null>
  labelFilter: string
  onLabelChange: (v: string) => void
  readStatusFilter: string
  onReadStatusChange: (v: string) => void
  sort: string
  onSortChange: (v: string) => void
  order: 'asc' | 'desc'
  onOrderChange: (v: 'asc' | 'desc') => void
  selectedKey: string | null
  onSelectKey: (citeKey: string) => void
  checkedKeys: Set<string>
  onToggleCheck: (citeKey: string) => void
  onToggleAllChecked: () => void
  onClearChecked: () => void
  onToggleMustRead: (ref: ReferenceItem) => void
  onOpenImport: () => void
  onOpenExport: () => void
  onBatchAddArea: (area: string) => Promise<void>
  onBatchAddTag: (tag: string) => Promise<void>
  onBatchSetReadingStatus: (status: ReadingStatus) => Promise<void>
  onBatchDelete: () => Promise<void>
  onToast: (msg: string) => void
}

export function ReferenceList({
  items,
  isLoading,
  viewMode,
  onViewModeChange,
  searchQuery,
  onSearchChange,
  searchInputRef,
  labelFilter,
  onLabelChange,
  readStatusFilter,
  onReadStatusChange,
  sort,
  onSortChange,
  order,
  onOrderChange,
  selectedKey,
  onSelectKey,
  checkedKeys,
  onToggleCheck,
  onToggleAllChecked,
  onClearChecked,
  onToggleMustRead,
  onOpenImport,
  onOpenExport,
  onBatchAddArea,
  onBatchAddTag,
  onBatchSetReadingStatus,
  onBatchDelete,
  onToast,
}: ReferenceListProps) {
  const allChecked = items.length > 0 && items.every((i) => checkedKeys.has(i.cite_key))

  return (
    <main className="main-pane">
      <div className="toolbar">
        <div className="search-box">
          <Search size={15} />
          <input
            ref={searchInputRef}
            type="search"
            className="search-input"
            placeholder="Search titles, authors, abstracts, notes, DOIs, tags, areas..."
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            aria-label="Search references"
          />
          <span className="search-kbd">⌘K</span>
        </div>

        <div className="tabs" role="tablist" aria-label="View mode">
          <button
            type="button"
            role="tab"
            aria-selected={viewMode === 'list'}
            className={`tab-btn ${viewMode === 'list' ? 'active' : ''}`}
            onClick={() => onViewModeChange('list')}
            title="Library list view"
          >
            <List size={14} /> List
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={viewMode === 'compare'}
            className={`tab-btn ${viewMode === 'compare' ? 'active' : ''}`}
            onClick={() => onViewModeChange('compare')}
            title="Comparison table view"
          >
            <TableIcon size={14} /> Compare
          </button>
        </div>

        <button type="button" className="btn" onClick={onOpenExport}>
          <Download size={14} />
          Export
        </button>
        <button type="button" className="btn btn-primary" onClick={onOpenImport}>
          <Plus size={15} />
          Add Reference
        </button>
      </div>

      <div className="filter-bar">
        <div className="filter-group">
          <label
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              fontSize: 12,
              color: 'var(--text-muted)',
            }}
          >
            <input
              type="checkbox"
              checked={allChecked}
              onChange={onToggleAllChecked}
              aria-label="Select all visible references"
            />
            {items.length} {items.length === 1 ? 'paper' : 'papers'}
          </label>

          <select
            className="select-sm"
            value={labelFilter}
            onChange={(e) => onLabelChange(e.target.value)}
            aria-label="Filter by label"
          >
            <option value="">All labels</option>
            {PAPER_LABELS.map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </select>

          <select
            className="select-sm"
            value={readStatusFilter}
            onChange={(e) => onReadStatusChange(e.target.value)}
            aria-label="Filter by reading status"
          >
            <option value="">Any status</option>
            <option value="unread">Unread</option>
            <option value="skimmed">Skimmed</option>
            <option value="reading">Reading</option>
            <option value="read">Read</option>
          </select>
        </div>

        <div className="filter-group">
          <select
            className="select-sm"
            value={sort}
            onChange={(e) => onSortChange(e.target.value)}
            aria-label="Sort by"
          >
            <option value="year">Year</option>
            <option value="cite_key">Cite Key</option>
            <option value="title">Title</option>
            <option value="author">Author</option>
          </select>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => onOrderChange(order === 'desc' ? 'asc' : 'desc')}
          >
            {order === 'desc' ? '↓ Desc' : '↑ Asc'}
          </button>
        </div>
      </div>

      {checkedKeys.size > 0 && (
        <div className="batch-bar">
          <strong>{checkedKeys.size} selected</strong>

          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              const a = prompt('Area to apply to selected papers:')
              if (a?.trim()) void onBatchAddArea(a.trim())
            }}
          >
            <Layers size={12} /> Add Area
          </button>

          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              const t = prompt('Tag to apply to selected papers:')
              if (t?.trim()) void onBatchAddTag(t.trim())
            }}
          >
            <TagIcon size={12} /> Tag
          </button>

          <button
            type="button"
            className="btn btn-sm"
            onClick={() => void onBatchSetReadingStatus('read')}
          >
            <BookOpen size={12} /> Mark Read
          </button>

          <button type="button" className="btn btn-sm" onClick={onOpenExport}>
            <Download size={12} /> Export Selected
          </button>

          <button
            type="button"
            className="btn btn-sm btn-danger"
            onClick={() => {
              if (confirm(`Delete ${checkedKeys.size} selected YAML record(s)?`)) {
                void onBatchDelete()
              }
            }}
          >
            <Trash2 size={12} /> Delete
          </button>

          <button type="button" className="btn btn-sm" onClick={onClearChecked}>
            Clear
          </button>
        </div>
      )}

      {viewMode === 'compare' ? (
        <ComparisonTable
          items={items}
          selectedKey={selectedKey}
          onSelectKey={onSelectKey}
          onToast={onToast}
        />
      ) : (
        <div className="ref-list">
          {isLoading ? (
            <div className="empty-state">Loading YAML library...</div>
          ) : items.length === 0 ? (
            <div className="empty-state">
              <h3>No references found</h3>
              <p style={{ margin: 0, maxWidth: 360 }}>
                {searchQuery
                  ? 'Try adjusting your search terms or clearing active filters.'
                  : 'Add papers by DOI, PMID, arXiv ID, PDF upload, BibTeX, or RIS — or via the `citevault` CLI.'}
              </p>
              {!searchQuery && (
                <button type="button" className="btn btn-primary" onClick={onOpenImport}>
                  <Plus size={15} /> Add Reference
                </button>
              )}
            </div>
          ) : (
            items.map((item) => {
              const isSelected = item.cite_key === selectedKey
              const isChecked = checkedKeys.has(item.cite_key)
              const hasUnverified = Object.values(item.verification || {}).some(
                (v) => !v.checked_against_abstract,
              )
              return (
                <div
                  key={item.cite_key}
                  className={`ref-card ${isSelected ? 'selected' : ''}`}
                  onClick={() => onSelectKey(item.cite_key)}
                >
                  <input
                    type="checkbox"
                    checked={isChecked}
                    onClick={(e) => e.stopPropagation()}
                    onChange={() => onToggleCheck(item.cite_key)}
                    aria-label={`Select ${item.title}`}
                    style={{ marginTop: 3 }}
                  />
                  <div style={{ minWidth: 0 }}>
                    <div className="ref-title">{item.title}</div>
                    <div className="ref-meta">
                      <span>{formatAuthorsShort(item.authors)}</span>
                      {item.year && <span>· {item.year}</span>}
                      {item.journal && <span className="ref-venue">· {item.journal}</span>}
                    </div>
                    <div className="ref-tags-row">
                      <span className="badge">{item.cite_key}</span>
                      {item.custom.label && (
                        <span className="badge" style={{ fontWeight: 600 }}>
                          {item.custom.label}
                        </span>
                      )}
                      {item.files.length > 0 && (
                        <span className="badge" style={{ color: 'var(--accent)' }}>
                          <FileText size={10} /> PDF
                        </span>
                      )}
                      {item.quality.doi_verified && (
                        <span className="badge badge-read" title="DOI verified via Crossref">
                          <CheckCircle2 size={10} /> DOI OK
                        </span>
                      )}
                      {item.quality.retraction_status !== 'none' && (
                        <span className="badge" style={{ background: 'var(--danger-soft)', color: 'var(--danger)' }}>
                          <AlertTriangle size={10} /> {item.quality.retraction_status}
                        </span>
                      )}
                      {hasUnverified && (
                        <span className="badge badge-dup" title="Contains LLM-written field not checked against abstract">
                          <AlertTriangle size={10} /> Unverified
                        </span>
                      )}
                      {item.access.status !== 'unchecked' && item.access.status !== 'retrieved-pdf' && (
                        <span className="badge">{ACCESS_STATUS_LABELS[item.access.status]}</span>
                      )}
                      {item.tags.map((t) => (
                        <span key={t} className="badge">
                          #{t}
                        </span>
                      ))}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="icon-btn"
                    title={item.custom.must_read ? 'Unmark must-read' : 'Mark must-read'}
                    aria-label={item.custom.must_read ? 'Unmark must-read' : 'Mark must-read'}
                    onClick={(e) => {
                      e.stopPropagation()
                      onToggleMustRead(item)
                    }}
                  >
                    <Star
                      size={15}
                      fill={item.custom.must_read ? '#f59e0b' : 'none'}
                      color={item.custom.must_read ? '#f59e0b' : 'currentColor'}
                    />
                  </button>
                </div>
              )
            })
          )}
        </div>
      )}
    </main>
  )
}
