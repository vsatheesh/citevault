export type ItemType =
  | 'article-journal'
  | 'paper-conference'
  | 'book'
  | 'chapter'
  | 'thesis'
  | 'report'
  | 'webpage'
  | 'preprint'
  | 'misc'

export type ReadStatus = 'unread' | 'reading' | 'read'

export interface Author {
  family: string
  given: string
  literal?: string | null
}

export interface Tag {
  id: string
  name: string
  color?: string | null
  count: number
}

export interface Collection {
  id: string
  name: string
  parent_id?: string | null
  color?: string | null
  created_at: string
  count: number
}

export interface Attachment {
  id: string
  ref_id: string
  filename: string
  mime_type: string
  size_bytes: number
  created_at: string
}

export interface ReferenceItem {
  id: string
  cite_key: string
  item_type: ItemType
  title: string
  authors: Author[]
  year?: number | null
  date_str?: string | null
  journal?: string | null
  volume?: string | null
  issue?: string | null
  pages?: string | null
  publisher?: string | null
  doi?: string | null
  pmid?: string | null
  arxiv_id?: string | null
  url?: string | null
  abstract?: string | null
  notes: string
  extra: Record<string, unknown>
  is_favorite: boolean
  read_status: ReadStatus
  created_at: string
  updated_at: string
  collection_ids: string[]
  tags: Tag[]
  attachments: Attachment[]
  csl_json: Record<string, unknown>
}

export interface ReferenceCreate {
  cite_key?: string | null
  item_type: ItemType
  title: string
  authors: Author[]
  year?: number | null
  date_str?: string | null
  journal?: string | null
  volume?: string | null
  issue?: string | null
  pages?: string | null
  publisher?: string | null
  doi?: string | null
  pmid?: string | null
  arxiv_id?: string | null
  url?: string | null
  abstract?: string | null
  notes?: string
  extra?: Record<string, unknown>
  is_favorite?: boolean
  read_status?: ReadStatus
  collection_ids?: string[]
  tag_ids?: string[]
  tag_names?: string[]
}

export interface ReferenceUpdate extends Partial<ReferenceCreate> {}

export interface ReferenceListResponse {
  items: ReferenceItem[]
  total: number
  stats: {
    all: number
    favorites: number
    unread: number
    reading: number
    read: number
  }
}

export interface ImportPreviewItem {
  source: string
  reference?: ReferenceCreate | null
  duplicate_of?: string | null
  duplicate_title?: string | null
  error?: string | null
}

export interface ImportResolveResponse {
  items: ImportPreviewItem[]
}

export interface ImportCommitResponse {
  imported: ReferenceItem[]
  skipped_count: number
}

export const ITEM_TYPE_LABELS: Record<ItemType, string> = {
  'article-journal': 'Journal Article',
  'paper-conference': 'Conference Paper',
  book: 'Book',
  chapter: 'Book Chapter',
  thesis: 'Thesis',
  report: 'Report',
  webpage: 'Webpage',
  preprint: 'Preprint',
  misc: 'Other',
}
