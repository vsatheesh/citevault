import {
  AlertTriangle,
  BookMarked,
  BookOpen,
  FileWarning,
  Layers,
  Library,
  Moon,
  Star,
  Sun,
  Tag as TagIcon,
} from 'lucide-react'

import type { FacetCount } from '../types/reference'

export type NavFilter =
  | { kind: 'all' }
  | { kind: 'must_read' }
  | { kind: 'unread' }
  | { kind: 'unverified' }
  | { kind: 'needs_pdf' }
  | { kind: 'area'; name: string }
  | { kind: 'label'; name: string }
  | { kind: 'tag'; name: string }

interface SidebarProps {
  nav: NavFilter
  onSelectNav: (nav: NavFilter) => void
  stats: {
    all: number
    must_read: number
    unread: number
    unverified: number
    needs_pdf: number
  }
  areas: FacetCount[]
  labels: FacetCount[]
  tags: FacetCount[]
  libraryPath?: string
  onToggleTheme: () => void
}

export function Sidebar({
  nav,
  onSelectNav,
  stats,
  areas,
  labels,
  tags,
  libraryPath,
  onToggleTheme,
}: SidebarProps) {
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
            className={`nav-item ${nav.kind === 'must_read' ? 'active' : ''}`}
            onClick={() => onSelectNav({ kind: 'must_read' })}
          >
            <Star size={14} />
            <span className="nav-item-label">Must Read</span>
            <span className="nav-count">{stats.must_read}</span>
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
            className={`nav-item ${nav.kind === 'unverified' ? 'active' : ''}`}
            onClick={() => onSelectNav({ kind: 'unverified' })}
          >
            <AlertTriangle size={14} />
            <span className="nav-item-label">Unverified (LLM)</span>
            <span className="nav-count">{stats.unverified}</span>
          </button>
          <button
            type="button"
            className={`nav-item ${nav.kind === 'needs_pdf' ? 'active' : ''}`}
            onClick={() => onSelectNav({ kind: 'needs_pdf' })}
          >
            <FileWarning size={14} />
            <span className="nav-item-label">Needs PDF</span>
            <span className="nav-count">{stats.needs_pdf}</span>
          </button>
        </div>

        <div className="sidebar-section">
          <div className="sidebar-section-header">Areas</div>
          {areas.length === 0 ? (
            <div style={{ padding: '4px 10px', fontSize: 12, color: 'var(--text-faint)' }}>
              Add research areas to papers
            </div>
          ) : (
            areas.map((a) => {
              const active = nav.kind === 'area' && nav.name === a.name
              return (
                <button
                  key={a.name}
                  type="button"
                  className={`nav-item ${active ? 'active' : ''}`}
                  onClick={() =>
                    onSelectNav(active ? { kind: 'all' } : { kind: 'area', name: a.name })
                  }
                >
                  <Layers size={13} />
                  <span className="nav-item-label">{a.name}</span>
                  <span className="nav-count">{a.count}</span>
                </button>
              )
            })
          )}
        </div>

        <div className="sidebar-section">
          <div className="sidebar-section-header">Labels</div>
          {labels.length === 0 ? (
            <div style={{ padding: '4px 10px', fontSize: 12, color: 'var(--text-faint)' }}>
              Foundational, Tool, Pipeline…
            </div>
          ) : (
            <div className="tag-cloud">
              {labels.map((l) => {
                const active = nav.kind === 'label' && nav.name === l.name
                return (
                  <button
                    key={l.name}
                    type="button"
                    className={`tag-chip ${active ? 'active' : ''}`}
                    onClick={() =>
                      onSelectNav(active ? { kind: 'all' } : { kind: 'label', name: l.name })
                    }
                  >
                    <span>{l.name}</span>
                    <span style={{ color: 'var(--text-faint)', fontSize: 11 }}>{l.count}</span>
                  </button>
                )
              })}
            </div>
          )}
        </div>

        <div className="sidebar-section">
          <div className="sidebar-section-header">Tags</div>
          {tags.length === 0 ? (
            <div style={{ padding: '4px 10px', fontSize: 12, color: 'var(--text-faint)' }}>
              Tags appear as you label papers
            </div>
          ) : (
            <div className="tag-cloud">
              {tags.map((t) => {
                const active = nav.kind === 'tag' && nav.name === t.name
                return (
                  <button
                    key={t.name}
                    type="button"
                    className={`tag-chip ${active ? 'active' : ''}`}
                    onClick={() =>
                      onSelectNav(active ? { kind: 'all' } : { kind: 'tag', name: t.name })
                    }
                  >
                    <TagIcon size={11} />
                    <span>{t.name}</span>
                    <span style={{ color: 'var(--text-faint)', fontSize: 11 }}>{t.count}</span>
                  </button>
                )
              })}
            </div>
          )}
        </div>
      </div>

      {libraryPath && (
        <div
          style={{
            padding: '8px 12px',
            borderTop: '1px solid var(--border)',
            fontSize: 11,
            color: 'var(--text-faint)',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
          }}
          title={libraryPath}
        >
          YAML Library: {libraryPath}
        </div>
      )}
    </aside>
  )
}
