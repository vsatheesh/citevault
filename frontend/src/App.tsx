import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type ReferenceQuery } from './api/client'
import { ExportModal } from './components/ExportModal'
import { ImportModal } from './components/ImportModal'
import { InspectorPane } from './components/InspectorPane'
import { ReferenceList } from './components/ReferenceList'
import { Sidebar, type NavFilter } from './components/Sidebar'
import type { ReadingStatus, ReferenceItem } from './types/reference'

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
  const [viewMode, setViewMode] = useState<'list' | 'compare'>('list')
  const [searchQuery, setSearchQuery] = useState('')
  const [labelFilter, setLabelFilter] = useState('')
  const [readStatusFilter, setReadStatusFilter] = useState('')
  const [sort, setSort] = useState('year')
  const [order, setOrder] = useState<'asc' | 'desc'>('desc')

  const [selectedKey, setSelectedKey] = useState<string | null>(null)
  const [checkedKeys, setCheckedKeys] = useState<Set<string>>(new Set())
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

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: () => api.health(),
  })

  const refQuery: ReferenceQuery = useMemo(() => {
    const q: ReferenceQuery = {
      q: searchQuery.trim() || undefined,
      label: labelFilter || undefined,
      reading_status: (readStatusFilter as ReadingStatus) || undefined,
      sort,
      order,
    }
    if (nav.kind === 'must_read') q.must_read = true
    if (nav.kind === 'unread') q.reading_status = 'unread'
    if (nav.kind === 'unverified') q.unverified = true
    if (nav.kind === 'needs_pdf') q.access_status = 'no-open-copy-found'
    if (nav.kind === 'area') q.area = nav.name
    if (nav.kind === 'label') q.label = nav.name
    if (nav.kind === 'tag') q.tag = nav.name
    return q
  }, [nav, searchQuery, labelFilter, readStatusFilter, sort, order])

  const refsQuery = useQuery({
    queryKey: ['references', refQuery],
    queryFn: () => api.listReferences(refQuery),
  })

  const invalidateAll = useCallback(async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ['references'] }),
      qc.invalidateQueries({ queryKey: ['health'] }),
    ])
  }, [qc])

  const rawItems = refsQuery.data?.items ?? []
  const items =
    nav.kind === 'needs_pdf'
      ? rawItems.filter((r) => r.access.status !== 'retrieved-pdf')
      : rawItems
  const stats = refsQuery.data?.stats ?? {
    all: 0,
    must_read: 0,
    unread: 0,
    unverified: 0,
    needs_pdf: 0,
  }
  const facets = refsQuery.data?.facets ?? { tags: [], areas: [], labels: [] }

  const selectedRef: ReferenceItem | null = useMemo(
    () => items.find((i) => i.cite_key === selectedKey) ?? null,
    [items, selectedKey],
  )

  const handleUpdateRef = async (citeKey: string, data: Record<string, unknown>) => {
    await api.updateReference(citeKey, data)
    await invalidateAll()
  }

  const handleDeleteRef = async (citeKey: string) => {
    await api.deleteReference(citeKey)
    if (selectedKey === citeKey) setSelectedKey(null)
    setCheckedKeys((prev) => {
      const next = new Set(prev)
      next.delete(citeKey)
      return next
    })
    await invalidateAll()
    showToast(`Deleted ${citeKey}`)
  }

  const handleToggleCheck = (citeKey: string) => {
    setCheckedKeys((prev) => {
      const next = new Set(prev)
      if (next.has(citeKey)) next.delete(citeKey)
      else next.add(citeKey)
      return next
    })
  }

  const handleToggleAllChecked = () => {
    if (items.length > 0 && items.every((i) => checkedKeys.has(i.cite_key))) {
      setCheckedKeys(new Set())
    } else {
      setCheckedKeys(new Set(items.map((i) => i.cite_key)))
    }
  }

  return (
    <div className={`app-shell ${selectedRef ? '' : 'no-inspector'}`}>
      <Sidebar
        nav={nav}
        onSelectNav={(next) => {
          setNav(next)
          setCheckedKeys(new Set())
        }}
        stats={stats}
        areas={facets.areas}
        labels={facets.labels}
        tags={facets.tags}
        libraryPath={healthQuery.data?.library}
        onToggleTheme={toggleColorScheme}
      />

      <ReferenceList
        items={items}
        isLoading={refsQuery.isLoading}
        viewMode={viewMode}
        onViewModeChange={setViewMode}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchInputRef={searchInputRef}
        labelFilter={labelFilter}
        onLabelChange={setLabelFilter}
        readStatusFilter={readStatusFilter}
        onReadStatusChange={setReadStatusFilter}
        sort={sort}
        onSortChange={setSort}
        order={order}
        onOrderChange={setOrder}
        selectedKey={selectedKey}
        onSelectKey={setSelectedKey}
        checkedKeys={checkedKeys}
        onToggleCheck={handleToggleCheck}
        onToggleAllChecked={handleToggleAllChecked}
        onClearChecked={() => setCheckedKeys(new Set())}
        onToggleMustRead={(ref) =>
          void handleUpdateRef(ref.cite_key, {
            custom: { ...ref.custom, must_read: !ref.custom.must_read },
          })
        }
        onOpenImport={() => setImportOpen(true)}
        onOpenExport={() => setExportOpen(true)}
        onBatchAddArea={async (area) => {
          await api.batchAction({
            cite_keys: Array.from(checkedKeys),
            action: 'add_area',
            area,
          })
          await invalidateAll()
          showToast(`Added area "${area}"`)
        }}
        onBatchAddTag={async (tag) => {
          await api.batchAction({
            cite_keys: Array.from(checkedKeys),
            action: 'add_tag',
            tag,
          })
          await invalidateAll()
          showToast(`Tagged with "${tag}"`)
        }}
        onBatchSetReadingStatus={async (reading_status) => {
          await api.batchAction({
            cite_keys: Array.from(checkedKeys),
            action: 'set_reading_status',
            reading_status,
          })
          await invalidateAll()
          showToast(`Marked as ${reading_status}`)
        }}
        onBatchDelete={async () => {
          const cite_keys = Array.from(checkedKeys)
          await api.batchAction({ cite_keys, action: 'delete' })
          if (selectedKey && checkedKeys.has(selectedKey)) setSelectedKey(null)
          setCheckedKeys(new Set())
          await invalidateAll()
          showToast(`Deleted ${cite_keys.length} record(s)`)
        }}
        onToast={showToast}
      />

      {selectedRef && (
        <InspectorPane
          reference={selectedRef}
          onUpdate={handleUpdateRef}
          onDelete={handleDeleteRef}
          onRefresh={invalidateAll}
          onClose={() => setSelectedKey(null)}
          onToast={showToast}
        />
      )}

      <ImportModal
        open={importOpen}
        onClose={() => setImportOpen(false)}
        defaultArea={nav.kind === 'area' ? nav.name : undefined}
        onImported={(count, skipped, pdfsFetched = 0, warnings = []) => {
          void invalidateAll()
          const parts = [`Imported ${count} record(s)`]
          if (pdfsFetched > 0) parts.push(`attached ${pdfsFetched} PDF(s)`)
          if (skipped > 0) parts.push(`skipped ${skipped} duplicate(s)`)
          if (warnings.length > 0) parts.push(`⚠ ${warnings[0]}`)
          showToast(parts.join(' · '))
        }}
      />

      <ExportModal
        open={exportOpen}
        onClose={() => setExportOpen(false)}
        visibleItems={items}
        checkedKeys={checkedKeys}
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
