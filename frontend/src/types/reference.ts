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

export type ReadingStatus = 'unread' | 'skimmed' | 'reading' | 'read'

export type PaperLabel =
  | 'Foundational'
  | 'Method'
  | 'Benchmark'
  | 'Review'
  | 'Tool'
  | 'Pipeline'

export type AccessStatus =
  | 'unchecked'
  | 'retrieved-pdf'
  | 'retrieved-text'
  | 'free-not-downloaded'
  | 'no-open-copy-found'

export type RetractionStatus =
  | 'none'
  | 'retracted'
  | 'corrected'
  | 'expression-of-concern'

export interface Author {
  family: string
  given: string
  literal?: string | null
}

export interface ProvenanceEntry {
  source: string
  date: string
}

export interface VerificationEntry {
  source: string
  date: string
  checked_against_abstract: boolean
  notes?: string | null
}

export interface CustomFields {
  areas: string[]
  pipeline_step?: string | null
  label?: PaperLabel | null
  species: string[]
  data_type: string[]
  language_or_workflow?: string | null
  plant_support?: string | null
  containers: string[]
  models: string[]
  must_read: boolean
  reading_status: ReadingStatus
  review_section?: string | null
  contribution?: string | null
  extra?: Record<string, unknown>
}

export interface QualityStatus {
  doi_verified: boolean
  doi_verified_at?: string | null
  retraction_status: RetractionStatus
  retraction_notice_doi?: string | null
}

export interface AccessInfo {
  status: AccessStatus
  checked_at?: string | null
  source?: string | null
  oa_url?: string | null
  license?: string | null
  notes?: string | null
}

export interface FileEntry {
  sha256: string
  original_name: string
  mime_type: string
  size_bytes: number
  pages?: number | null
  word_count?: number | null
  title_match_score?: number | null
  validated: boolean
  added_at: string
}

export interface ReferenceItem {
  schema_version: number
  cite_key: string
  item_type: ItemType
  title: string
  authors: Author[]
  year?: number | null
  date?: string | null
  journal?: string | null
  volume?: string | null
  issue?: string | null
  pages?: string | null
  publisher?: string | null
  doi?: string | null
  version_dois: string[]
  preprint_doi?: string | null
  published_doi?: string | null
  pmid?: string | null
  arxiv_id?: string | null
  url?: string | null
  abstract?: string | null
  tags: string[]
  custom: CustomFields
  verification: Record<string, VerificationEntry>
  _provenance: Record<string, ProvenanceEntry>
  quality: QualityStatus
  access: AccessInfo
  files: FileEntry[]
  notes: string
  csl_json: Record<string, unknown>
}

export interface FacetCount {
  name: string
  count: number
}

export interface ReferenceListResponse {
  items: ReferenceItem[]
  total: number
  stats: {
    all: number
    must_read: number
    unread: number
    unverified: number
    needs_pdf: number
  }
  facets: {
    tags: FacetCount[]
    areas: FacetCount[]
    labels: FacetCount[]
  }
}

export interface ImportPreviewItem {
  source: string
  record?: Record<string, unknown> | null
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
  pdfs_fetched?: number
  warnings?: string[]
}

export interface PdfImportResponse extends ReferenceItem {
  warnings?: string[]
  used_stub_fallback?: boolean
}

export interface CompareResponse {
  columns: { key: string; label: string }[]
  rows: Record<string, string>[]
  markdown: string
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

export const PAPER_LABELS: PaperLabel[] = [
  'Foundational',
  'Method',
  'Benchmark',
  'Review',
  'Tool',
  'Pipeline',
]

export const ACCESS_STATUS_LABELS: Record<AccessStatus, string> = {
  unchecked: 'Unchecked',
  'retrieved-pdf': 'PDF Stored',
  'retrieved-text': 'Full Text',
  'free-not-downloaded': 'Free (Link)',
  'no-open-copy-found': 'No OA Found',
}
