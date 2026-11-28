import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type ReferenceQuery } from './api/client'
import { ExportModal } from './components/ExportModal'
import { ImportModal } from './components/ImportModal'
import { InspectorPane } from './components/InspectorPane'
import { ReferenceList } from './components/ReferenceList'
import { Sidebar, type NavFilter } from './components/Sidebar'
import type { ReadStatus, ReferenceItem, ReferenceUpdate } from './types/reference'

function toggleColorScheme(): void {
  const meta = document.querySelector<HTMLMetaElement>('meta[name="color-scheme"]')
  if (!meta) return
  const systemDark = window.matchMedia('(prefers-color-scheme: dark)').matches
  const currentStored = localStorage.getItem('color-scheme')
  const renderedDark = currentStored ? currentStored === 'dark' : systemDark
  const target: 'light' | 'dark' = renderedDark ? 'light' : 'dark'
  const systemScheme: 'light' | 'dark' = systemDark ? 'dark' : 'light'

  if (target === systemScheme) {
    try {
      localStorage.removeItem('color-scheme')
    } catch {
      // ignore
    }
    meta.content = 'light dark'
  } else {
    try {
      localStorage.setItem('color-scheme', target)
    } catch {
      // ignore
    }
    meta.content = target
  }
}

export function App() {
  const qc = useQueryClient()
  const searchInputRef = useRef<HTMLInputElement>(null)

  const [nav, setNav] = useState<NavFilter>({ kind: 'all' })
  const [searchQuery, setSearchQuery] = useState('')
  const [itemTypeFilter, setItemTypeFilter] = useState('')
  const [readStatusFilter, setReadStatusFilter] = useState('')
  const [sort, setSort] = useState('created_at')
  const [order, setOrder] = useState<'asc' | 'desc'>('desc')

  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [checkedIds, setCheckedIds] = useState<Set<string>>(new Set())
  const [importOpen, setImportOpen] = useState(false)
  const [exportOpen, setExportOpen] = useState(false)
  const [toast, setToast] = useState<string | null>(null)

  const showToast = useCallback((msg: string) => {
    setToast(msg)
  }, [])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), 2600)
    return () => clearTimeout(timer)
  }, [toast])

  // Sync color-scheme across tabs
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key !== 'color-scheme') return
      const meta = document.querySelector<HTMLMetaElement>('meta[name="color-scheme"]')
      if (meta) {
        meta.content = e.newValue === 'light' || e.newValue === 'dark' ? e.newValue : 'light dark'
      }
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  // Keyboard shortcut Cmd/Ctrl+K to focus search
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        searchInputRef.current?.focus()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  const refQuery: ReferenceQuery = useMemo(() => {
    const q: ReferenceQuery = {
      q: searchQuery.trim() || undefined,
      item_type: itemTypeFilter || undefined,
      read_status: (readStatusFilter as ReadStatus) || undefined,
      sort: nav.kind === 'recent' ? 'created_at' : sort,
      order: nav.kind === 'recent' ? 'desc' : order,
    }
    if (nav.kind === 'favorites') q.favorite = true
    if (nav.kind === 'unread') q.read_status = 'unread'
    if (nav.kind === 'collection') q.collection_id = nav.id
    if (nav.kind === 'tag') q.tag_id = nav.id
    return q
  }, [nav, searchQuery, itemTypeFilter, readStatusFilter, sort, order])

  const refsQuery = useQuery({
    queryKey: ['references', refQuery],
    queryFn: () => api.listReferences(refQuery),
  })

  const collectionsQuery = useQuery({
    queryKey: ['collections'],
    queryFn: () => api.listCollections(),
  })

  const tagsQuery = useQuery({
    queryKey: ['tags'],
    queryFn: () => api.listTags(),
  })

  const invalidateAll = useCallback(async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ['references'] }),
      qc.invalidateQueries({ queryKey: ['collections'] }),
      qc.invalidateQueries({ queryKey: ['tags'] }),
    ])
  }, [qc])

  const items = refsQuery.data?.items ?? []
  const stats = refsQuery.data?.stats ?? { all: 0, favorites: 0, unread: 0, reading: 0, read: 0 }
  const collections = collectionsQuery.data ?? []
  const tags = tagsQuery.data ?? []

  const selectedRef: ReferenceItem | null = useMemo(
    () => items.find((i) => i.id === selectedId) ?? null,
    [items, selectedId],
  )

  const handleUpdateRef = async (id: string, data: ReferenceUpdate) => {
    await api.updateReference(id, data)
    await invalidateAll()
  }

  const handleDeleteRef = async (id: string) => {
    await api.deleteReference(id)
    if (selectedId === id) setSelectedId(null)
    setCheckedIds((prev) => {
      const next = new Set(prev)
      next.delete(id)
      return next
    })
    await invalidateAll()
    showToast('Reference deleted')
  }

  const handleToggleCheck = (id: string) => {
    setCheckedIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const handleToggleAllChecked = () => {
    if (items.length > 0 && items.every((i) => checkedIds.has(i.id))) {
      setCheckedIds(new Set())
    } else {
      setCheckedIds(new Set(items.map((i) => i.id)))
    }
  }

  return (
    <div className={`app-shell ${selectedRef ? '' : 'no-inspector'}`}>
      <Sidebar
        nav={nav}
        onSelectNav={(next) => {
          setNav(next)
          setCheckedIds(new Set())
        }}
        stats={stats}
        collections={collections}
        tags={tags}
        onCreateCollection={async (name, parentId) => {
          await api.createCollection({ name, parent_id: parentId ?? null })
          await invalidateAll()
          showToast(`Created collection "${name}"`)
        }}
        onDeleteCollection={async (id) => {
          await api.deleteCollection(id)
          await invalidateAll()
          showToast('Collection deleted')
        }}
        onDeleteTag={async (id) => {
          await api.deleteTag(id)
          await invalidateAll()
          showToast('Tag deleted')
        }}
        onToggleTheme={toggleColorScheme}
      />

      <ReferenceList
        items={items}
        isLoading={refsQuery.isLoading}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchInputRef={searchInputRef}
        itemTypeFilter={itemTypeFilter}
        onItemTypeChange={setItemTypeFilter}
        readStatusFilter={readStatusFilter}
        onReadStatusChange={setReadStatusFilter}
        sort={sort}
        onSortChange={setSort}
        order={order}
        onOrderChange={setOrder}
        selectedId={selectedId}
        onSelectId={setSelectedId}
        checkedIds={checkedIds}
        onToggleCheck={handleToggleCheck}
        onToggleAllChecked={handleToggleAllChecked}
        onClearChecked={() => setCheckedIds(new Set())}
        onToggleFavorite={(ref) => void handleUpdateRef(ref.id, { is_favorite: !ref.is_favorite })}
        onOpenImport={() => setImportOpen(true)}
        onOpenExport={() => setExportOpen(true)}
        collections={collections}
        onBatchAddCollection={async (collectionId) => {
          await api.batchAction({
            ids: Array.from(checkedIds),
            action: 'add_collection',
            collection_id: collectionId,
          })
          await invalidateAll()
          showToast('Added to collection')
        }}
        onBatchAddTag={async (tagName) => {
          await api.batchAction({
            ids: Array.from(checkedIds),
            action: 'add_tag',
            tag_name: tagName,
          })
          await invalidateAll()
          showToast(`Tagged with "${tagName}"`)
        }}
        onBatchSetReadStatus={async (status) => {
          await api.batchAction({
            ids: Array.from(checkedIds),
            action: 'set_read_status',
            read_status: status,
          })
          await invalidateAll()
          showToast(`Marked as ${status}`)
        }}
        onBatchDelete={async () => {
          const ids = Array.from(checkedIds)
          await api.batchAction({ ids, action: 'delete' })
          if (selectedId && checkedIds.has(selectedId)) setSelectedId(null)
          setCheckedIds(new Set())
          await invalidateAll()
          showToast(`Deleted ${ids.length} reference(s)`)
        }}
      />

      {selectedRef && (
        <InspectorPane
          reference={selectedRef}
          collections={collections}
          onUpdate={handleUpdateRef}
          onDelete={handleDeleteRef}
          onRefresh={invalidateAll}
          onClose={() => setSelectedId(null)}
          onToast={showToast}
        />
      )}

      <ImportModal
        open={importOpen}
        onClose={() => setImportOpen(false)}
        collections={collections}
        defaultCollectionId={nav.kind === 'collection' ? nav.id : null}
        onImported={(count, skipped) => {
          void invalidateAll()
          const msg =
            skipped > 0
              ? `Imported ${count} reference(s), skipped ${skipped} duplicate(s)`
              : `Imported ${count} reference(s)`
          showToast(msg)
        }}
      />

      <ExportModal
        open={exportOpen}
        onClose={() => setExportOpen(false)}
        visibleItems={items}
        checkedIds={checkedIds}
        onToast={showToast}
      />

      {toast && (
        <div className="toast" role="status" aria-live="polite">
          {toast}
        </div>
      )}
    </div>
  )
}
