import { type RefObject } from 'react'
import {
  BookOpen,
  Download,
  FileText,
  FolderInput,
  Plus,
  Search,
  Star,
  Tag as TagIcon,
  Trash2,
} from 'lucide-react'

import { formatAuthorsShort } from '../lib/citations'
import {
  ITEM_TYPE_LABELS,
  type Collection,
  type ItemType,
  type ReadStatus,
  type ReferenceItem,
} from '../types/reference'

interface ReferenceListProps {
  items: ReferenceItem[]
  isLoading: boolean
  searchQuery: string
  onSearchChange: (q: string) => void
  searchInputRef: RefObject<HTMLInputElement | null>
  itemTypeFilter: string
  onItemTypeChange: (v: string) => void
  readStatusFilter: string
  onReadStatusChange: (v: string) => void
  sort: string
  onSortChange: (v: string) => void
  order: 'asc' | 'desc'
  onOrderChange: (v: 'asc' | 'desc') => void
  selectedId: string | null
  onSelectId: (id: string) => void
  checkedIds: Set<string>
  onToggleCheck: (id: string) => void
  onToggleAllChecked: () => void
  onClearChecked: () => void
  onToggleFavorite: (ref: ReferenceItem) => void
  onOpenImport: () => void
  onOpenExport: () => void
  collections: Collection[]
  onBatchAddCollection: (collectionId: string) => Promise<void>
  onBatchAddTag: (tagName: string) => Promise<void>
  onBatchSetReadStatus: (status: ReadStatus) => Promise<void>
  onBatchDelete: () => Promise<void>
}

export function ReferenceList({
  items,
  isLoading,
  searchQuery,
  onSearchChange,
  searchInputRef,
  itemTypeFilter,
  onItemTypeChange,
  readStatusFilter,
  onReadStatusChange,
  sort,
  onSortChange,
  order,
  onOrderChange,
  selectedId,
  onSelectId,
  checkedIds,
  onToggleCheck,
  onToggleAllChecked,
  onClearChecked,
  onToggleFavorite,
  onOpenImport,
  onOpenExport,
  collections,
  onBatchAddCollection,
  onBatchAddTag,
  onBatchSetReadStatus,
  onBatchDelete,
}: ReferenceListProps) {
  const allChecked = items.length > 0 && items.every((i) => checkedIds.has(i.id))

  return (
    <main className="main-pane">
      <div className="toolbar">
        <div className="search-box">
          <Search size={15} />
          <input
            ref={searchInputRef}
            type="search"
            className="search-input"
            placeholder="Search titles, authors, abstracts, notes, DOIs, tags..."
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            aria-label="Search references"
          />
          <span className="search-kbd">⌘K</span>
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
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: 'var(--text-muted)' }}>
            <input
              type="checkbox"
              checked={allChecked}
              onChange={onToggleAllChecked}
              aria-label="Select all visible references"
            />
            {items.length} {items.length === 1 ? 'reference' : 'references'}
          </label>

          <select
            className="select-sm"
            value={itemTypeFilter}
            onChange={(e) => onItemTypeChange(e.target.value)}
            aria-label="Filter by type"
          >
            <option value="">All types</option>
            {(Object.keys(ITEM_TYPE_LABELS) as ItemType[]).map((k) => (
              <option key={k} value={k}>
                {ITEM_TYPE_LABELS[k]}
              </option>
            ))}
          </select>

          <select
            className="select-sm"
            value={readStatusFilter}
            onChange={(e) => onReadStatusChange(e.target.value)}
            aria-label="Filter by read status"
          >
            <option value="">Any status</option>
            <option value="unread">Unread</option>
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
            <option value="created_at">Date Added</option>
            <option value="year">Year</option>
            <option value="title">Title</option>
            <option value="author">Author</option>
            <option value="journal">Journal</option>
            {searchQuery.trim() && <option value="relevance">Relevance</option>}
          </select>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => onOrderChange(order === 'desc' ? 'asc' : 'desc')}
            title="Toggle sort direction"
          >
            {order === 'desc' ? '↓ Desc' : '↑ Asc'}
          </button>
        </div>
      </div>

      {checkedIds.size > 0 && (
        <div className="batch-bar">
          <strong>{checkedIds.size} selected</strong>

          {collections.length > 0 && (
            <select
              className="select-sm"
              defaultValue=""
              onChange={(e) => {
                if (e.target.value) {
                  void onBatchAddCollection(e.target.value)
                  e.target.value = ''
                }
              }}
              aria-label="Add selected to collection"
            >
              <option value="">
                Add to collection...
              </option>
              {collections.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              const name = prompt('Tag name to apply to selected references:')
              if (name?.trim()) void onBatchAddTag(name.trim())
            }}
          >
            <TagIcon size={12} /> Tag
          </button>

          <button
            type="button"
            className="btn btn-sm"
            onClick={() => void onBatchSetReadStatus('read')}
          >
            <BookOpen size={12} /> Mark Read
          </button>

          <button type="button" className="btn btn-sm" onClick={onOpenExport}>
            <FolderInput size={12} /> Export Selected
          </button>

          <button
            type="button"
            className="btn btn-sm btn-danger"
            onClick={() => {
              if (confirm(`Delete ${checkedIds.size} selected reference(s)?`)) {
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

      <div className="ref-list">
        {isLoading ? (
          <div className="empty-state">Loading library...</div>
        ) : items.length === 0 ? (
          <div className="empty-state">
            <h3>No references found</h3>
            <p style={{ margin: 0, maxWidth: 340 }}>
              {searchQuery
                ? 'Try adjusting your search terms or clearing active filters.'
                : 'Add your first paper using a DOI, PMID, arXiv ID, BibTeX, or RIS file.'}
            </p>
            {!searchQuery && (
              <button type="button" className="btn btn-primary" onClick={onOpenImport}>
                <Plus size={15} /> Add Reference
              </button>
            )}
          </div>
        ) : (
          items.map((item) => {
            const isSelected = item.id === selectedId
            const isChecked = checkedIds.has(item.id)
            return (
              <div
                key={item.id}
                className={`ref-card ${isSelected ? 'selected' : ''}`}
                onClick={() => onSelectId(item.id)}
              >
                <input
                  type="checkbox"
                  checked={isChecked}
                  onClick={(e) => e.stopPropagation()}
                  onChange={() => onToggleCheck(item.id)}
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
                    {item.attachments.length > 0 && (
                      <span className="badge" style={{ color: 'var(--accent)' }}>
                        <FileText size={10} /> PDF{item.attachments.length > 1 ? ` (${item.attachments.length})` : ''}
                      </span>
                    )}
                    {item.read_status !== 'unread' && (
                      <span className={`badge badge-${item.read_status}`}>
                        {item.read_status}
                      </span>
                    )}
                    {item.tags.map((t) => (
                      <span key={t.id} className="badge">
                        <span className="tag-dot" style={{ background: t.color ?? '#3b82f6' }} />
                        {t.name}
                      </span>
                    ))}
                  </div>
                </div>
                <button
                  type="button"
                  className="icon-btn"
                  title={item.is_favorite ? 'Remove favorite' : 'Mark favorite'}
                  aria-label={item.is_favorite ? 'Remove favorite' : 'Mark favorite'}
                  onClick={(e) => {
                    e.stopPropagation()
                    onToggleFavorite(item)
                  }}
                >
                  <Star
                    size={15}
                    fill={item.is_favorite ? '#f59e0b' : 'none'}
                    color={item.is_favorite ? '#f59e0b' : 'currentColor'}
                  />
                </button>
              </div>
            )
          })
        )}
      </div>
    </main>
  )
}
