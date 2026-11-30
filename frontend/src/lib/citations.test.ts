import { describe, expect, it } from 'vitest'

import { CITATION_STYLES, formatBibliography, formatInTextCitation } from './citations'
import type { ReferenceItem } from '../types/reference'

const sampleRef: ReferenceItem = {
  schema_version: 1,
  cite_key: 'lecun2015deep',
  item_type: 'article-journal',
  title: 'Deep learning',
  authors: [
    { family: 'LeCun', given: 'Yann' },
    { family: 'Bengio', given: 'Yoshua' },
    { family: 'Hinton', given: 'Geoffrey' },
  ],
  year: 2015,
  date: '2015',
  journal: 'Nature',
  volume: '521',
  issue: '7553',
  pages: '436-444',
  doi: '10.1038/nature14539',
  version_dois: [],
  tags: [],
  custom: {
    areas: [],
    species: [],
    data_type: [],
    containers: [],
    models: [],
    must_read: false,
    reading_status: 'unread',
  },
  verification: {},
  _provenance: {},
  quality: {
    doi_verified: true,
    retraction_status: 'none',
  },
  access: {
    status: 'unchecked',
  },
  files: [],
  notes: '',
  csl_json: {
    id: 'lecun2015deep',
    type: 'article-journal',
    title: 'Deep learning',
    author: [
      { family: 'LeCun', given: 'Yann' },
      { family: 'Bengio', given: 'Yoshua' },
      { family: 'Hinton', given: 'Geoffrey' },
    ],
    issued: { 'date-parts': [[2015]] },
    'container-title': 'Nature',
    volume: '521',
    issue: '7553',
    page: '436-444',
    DOI: '10.1038/nature14539',
  },
}

describe('offline CSL citation formatting', () => {
  for (const style of CITATION_STYLES) {
    it(`formats bibliography and in-text citation in ${style.label}`, () => {
      const bib = formatBibliography([sampleRef], style.id, 'text')
      expect(bib).toContain('LeCun')
      expect(bib).toContain('Deep learning')
      expect(bib).toContain('2015')

      const inText = formatInTextCitation(sampleRef, style.id)
      expect(inText.length).toBeGreaterThan(0)
    })
  }
})
