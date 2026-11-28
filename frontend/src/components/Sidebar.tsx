import { useState } from 'react'
import {
  BookMarked,
  BookOpen,
  Clock,
  Folder,
  FolderPlus,
  Library,
  Moon,
  Plus,
  Star,
  Sun,
  Trash2,
} from 'lucide-react'

import type { Collection, Tag } from '../types/reference'

export type NavFilter =
  | { kind: 'all' }
  | { kind: 'favorites' }
  | { kind: 'unread' }
  | { kind: 'recent' }
  | { kind: 'collection'; id: string }
  | { kind: 'tag'; id: string }

interface SidebarProps {
  nav: NavFilter
  onSelectNav: (nav: NavFilter) => void
  stats: { all: number; favorites: number; unread: number; reading: number; read: number }
  collections: Collection[]
  tags: Tag[]
  onCreateCollection: (name: string, parentId?: string | null) => Promise<void>
  onDeleteCollection: (id: string) => Promise<void>
  onDeleteTag: (id: string) => Promise<void>
  onToggleTheme: () => void
}

export function Sidebar({
  nav,
  onSelectNav,
  stats,
  collections,
  tags,
  onCreateCollection,
  onDeleteCollection,
  onDeleteTag,
  onToggleTheme,
}: SidebarProps) {
  const [addingParentId, setAddingParentId] = useState<string | null | undefined>(undefined)
  const [newName, setNewName] = useState('')

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newName.trim()) return
    await onCreateCollection(newName.trim(), addingParentId ?? null)
    setNewName('')
    setAddingParentId(undefined)
  }

  const childrenOf = (parentId: string | null) =>
    collections.filter((c) => (c.parent_id ?? null) === parentId)

  const renderTree = (parentId: string | null, depth: number) =>
    childrenOf(parentId).map((c) => {
      const isActive = nav.kind === 'collection' && nav.id === c.id
      return (
        <div key={c.id}>
          <div className="collection-row" style={{ paddingLeft: depth * 14 }}>
            <button
              type="button"
              className={`nav-item ${isActive ? 'active' : ''}`}
              onClick={() => onSelectNav({ kind: 'collection', id: c.id })}
            >
              <Folder size={14} style={{ color: c.color ?? undefined, flexShrink: 0 }} />
              <span className="nav-item-label">{c.name}</span>
              <span className="nav-count">{c.count}</span>
            </button>
            <div className="row-actions">
              <button
                type="button"
                className="icon-btn"
                title="Add sub-collection"
                aria-label={`Add sub-collection in ${c.name}`}
                onClick={() => {
                  setAddingParentId(c.id)
                  setNewName('')
                }}
              >
                <Plus size={12} />
              </button>
              <button
                type="button"
                className="icon-btn"
                title="Delete collection"
                aria-label={`Delete collection ${c.name}`}
                onClick={() => {
                  if (confirm(`Delete collection "${c.name}"? References inside will not be deleted.`)) {
                    void onDeleteCollection(c.id)
                    if (isActive) onSelectNav({ kind: 'all' })
                  }
                }}
              >
                <Trash2 size={12} />
              </button>
            </div>
          </div>
          {addingParentId === c.id && (
            <form onSubmit={handleCreate} style={{ padding: `4px 8px 4px ${(depth + 1) * 14 + 8}px`, display: 'flex', gap: 4 }}>
              <input
                className="input-sm"
                style={{ flex: 1, minWidth: 0 }}
                placeholder="Sub-collection name..."
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                autoFocus
              />
              <button type="submit" className="btn btn-primary btn-sm">Add</button>
            </form>
          )}
          {renderTree(c.id, depth + 1)}
        </div>
      )
    })

  return (
    <aside className="sidebar" aria-label="Library navigation">
      <div className="sidebar-brand">
        <div className="brand-title">
          <span className="brand-logo" aria-hidden="true">
            <BookMarked size={15} />
          </span>
          CiteVault
        </div>
        <button
          type="button"
          className="icon-btn"
          title="Toggle color theme"
          aria-label="Toggle color theme"
          onClick={onToggleTheme}
        >
          <span className="theme-icon-sun" aria-hidden="true"><Sun size={15} /></span>
          <span className="theme-icon-moon" aria-hidden="true"><Moon size={15} /></span>
        </button>
      </div>

      <div className="sidebar-scroll">
        <div className="sidebar-section">
          <div className="sidebar-section-header">Library</div>
          <button
            type="button"
            className={`nav-item ${nav.kind === 'all' ? 'active' : ''}`}
            onClick={() => onSelectNav({ kind: 'all' })}
          >
            <Library size={14} />
            <span className="nav-item-label">All References</span>
            <span className="nav-count">{stats.all}</span>
          </button>
          <button
            type="button"
            className={`nav-item ${nav.kind === 'favorites' ? 'active' : ''}`}
            onClick={() => onSelectNav({ kind: 'favorites' })}
          >
            <Star size={14} />
            <span className="nav-item-label">Favorites</span>
            <span className="nav-count">{stats.favorites}</span>
          </button>
          <button
            type="button"
            className={`nav-item ${nav.kind === 'unread' ? 'active' : ''}`}
            onClick={() => onSelectNav({ kind: 'unread' })}
          >
            <BookOpen size={14} />
            <span className="nav-item-label">Unread</span>
            <span className="nav-count">{stats.unread}</span>
          </button>
          <button
            type="button"
            className={`nav-item ${nav.kind === 'recent' ? 'active' : ''}`}
            onClick={() => onSelectNav({ kind: 'recent' })}
          >
            <Clock size={14} />
            <span className="nav-item-label">Recently Added</span>
          </button>
        </div>

        <div className="sidebar-section">
          <div className="sidebar-section-header">
            <span>Collections</span>
            <button
              type="button"
              className="icon-btn"
              style={{ width: 22, height: 22 }}
              title="New collection"
              aria-label="New collection"
              onClick={() => {
                setAddingParentId(addingParentId === null ? undefined : null)
                setNewName('')
              }}
            >
              <FolderPlus size={13} />
            </button>
          </div>
          {addingParentId === null && (
            <form onSubmit={handleCreate} style={{ padding: '4px 8px 8px', display: 'flex', gap: 4 }}>
              <input
                className="input-sm"
                style={{ flex: 1, minWidth: 0 }}
                placeholder="Collection name..."
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                autoFocus
              />
              <button type="submit" className="btn btn-primary btn-sm">Add</button>
            </form>
          )}
          {collections.length === 0 ? (
            <div style={{ padding: '4px 10px', fontSize: 12, color: 'var(--text-faint)' }}>
              No collections yet
            </div>
          ) : (
            renderTree(null, 0)
          )}
        </div>

        <div className="sidebar-section">
          <div className="sidebar-section-header">
            <span>Tags</span>
          </div>
          {tags.length === 0 ? (
            <div style={{ padding: '4px 10px', fontSize: 12, color: 'var(--text-faint)' }}>
              Tags appear as you label papers
            </div>
          ) : (
            <div className="tag-cloud">
              {tags.map((t) => {
                const active = nav.kind === 'tag' && nav.id === t.id
                return (
                  <button
                    key={t.id}
                    type="button"
                    className={`tag-chip ${active ? 'active' : ''}`}
                    onClick={() => onSelectNav(active ? { kind: 'all' } : { kind: 'tag', id: t.id })}
                    onContextMenu={(e) => {
                      e.preventDefault()
                      if (confirm(`Delete tag "${t.name}"?`)) {
                        void onDeleteTag(t.id)
                        if (active) onSelectNav({ kind: 'all' })
                      }
                    }}
                    title="Click to filter, right-click to delete"
                  >
                    <span className="tag-dot" style={{ background: t.color ?? '#3b82f6' }} />
                    <span>{t.name}</span>
                    <span style={{ color: 'var(--text-faint)', fontSize: 11 }}>{t.count}</span>
                  </button>
                )
              })}
            </div>
          )}
        </div>
      </div>
    </aside>
  )
}
