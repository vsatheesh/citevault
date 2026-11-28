import { Cite, plugins } from '@citation-js/core'
import '@citation-js/plugin-csl'

import type { Author, ReferenceItem } from '../types/reference'

export type CitationStyleId = 'apa' | 'nature' | 'ieee' | 'chicago' | 'mla'

export interface CitationStyleOption {
  id: CitationStyleId
  label: string
}

export const CITATION_STYLES: CitationStyleOption[] = [
  { id: 'apa', label: 'APA 7th' },
  { id: 'nature', label: 'Nature' },
  { id: 'ieee', label: 'IEEE' },
  { id: 'chicago', label: 'Chicago (Author-Date)' },
  { id: 'mla', label: 'MLA 9th' },
]

// Compact offline CSL 1.0.2 templates for Nature, IEEE, Chicago, and MLA
// (APA is built directly into @citation-js/plugin-csl)
const NATURE_CSL = `<?xml version="1.0" encoding="utf-8"?>
<style xmlns="http://purl.org/net/xbiblio/csl" class="in-text" version="1.0" demote-non-dropping-particle="sort-only" default-locale="en-GB">
  <info><title>Nature</title><id>http://www.zotero.org/styles/nature</id></info>
  <macro name="author">
    <names variable="author">
      <name sort-separator=", " delimiter=", " and="symbol" initialize-with=". " delimiter-precedes-last="never" name-as-sort-order="all"/>
      <et-al font-style="italic"/>
    </names>
  </macro>
  <citation collapse="citation-number">
    <layout vertical-align="sup" delimiter=","><text variable="citation-number"/></layout>
  </citation>
  <bibliography et-al-min="6" et-al-use-first="1" second-field-align="flush">
    <layout suffix=".">
      <text variable="citation-number" suffix=". "/>
      <group delimiter=" ">
        <text macro="author" suffix="."/>
        <text variable="title" suffix="."/>
        <text variable="container-title" form="short" font-style="italic"/>
        <text variable="volume" font-weight="bold" suffix=","/>
        <text variable="page"/>
        <date variable="issued" prefix="(" suffix=")"><date-part name="year"/></date>
      </group>
      <text variable="DOI" prefix=" https://doi.org/"/>
    </layout>
  </bibliography>
</style>`

const IEEE_CSL = `<?xml version="1.0" encoding="utf-8"?>
<style xmlns="http://purl.org/net/xbiblio/csl" class="in-text" version="1.0" demote-non-dropping-particle="sort-only" default-locale="en-US">
  <info><title>IEEE</title><id>http://www.zotero.org/styles/ieee</id></info>
  <macro name="author">
    <names variable="author">
      <name initialize-with=". " delimiter=", " and="text"/>
      <et-al font-style="italic"/>
    </names>
  </macro>
  <citation collapse="citation-number">
    <layout prefix="[" suffix="]" delimiter=", "><text variable="citation-number"/></layout>
  </citation>
  <bibliography et-al-min="7" et-al-use-first="1" second-field-align="flush">
    <layout suffix=".">
      <text variable="citation-number" prefix="[" suffix="] "/>
      <group delimiter=", ">
        <text macro="author"/>
        <text variable="title" quotes="true"/>
        <text variable="container-title" font-style="italic"/>
        <text variable="volume" prefix="vol. "/>
        <text variable="issue" prefix="no. "/>
        <text variable="page" prefix="pp. "/>
        <date variable="issued"><date-part name="year"/></date>
        <text variable="DOI" prefix="doi: "/>
      </group>
    </layout>
  </bibliography>
</style>`

const CHICAGO_CSL = `<?xml version="1.0" encoding="utf-8"?>
<style xmlns="http://purl.org/net/xbiblio/csl" class="in-text" version="1.0" default-locale="en-US">
  <info><title>Chicago Manual of Style (author-date)</title><id>http://www.zotero.org/styles/chicago-author-date</id></info>
  <macro name="author">
    <names variable="author">
      <name name-as-sort-order="first" and="text" sort-separator=", " delimiter=", " delimiter-precedes-last="always"/>
    </names>
  </macro>
  <macro name="author-short">
    <names variable="author"><name form="short" and="text" delimiter=", "/></names>
  </macro>
  <citation et-al-min="4" et-al-use-first="1">
    <layout prefix="(" suffix=")" delimiter="; ">
      <group delimiter=" ">
        <text macro="author-short"/>
        <date variable="issued"><date-part name="year"/></date>
      </group>
    </layout>
  </citation>
  <bibliography hanging-indent="true">
    <layout suffix=".">
      <group delimiter=". ">
        <text macro="author"/>
        <date variable="issued"><date-part name="year"/></date>
        <text variable="title" quotes="true"/>
        <group delimiter=" ">
          <text variable="container-title" font-style="italic"/>
          <text variable="volume"/>
          <text variable="issue" prefix="(" suffix=")"/>
          <text variable="page" prefix=": "/>
        </group>
      </group>
      <text variable="DOI" prefix=" https://doi.org/"/>
    </layout>
  </bibliography>
</style>`

const MLA_CSL = `<?xml version="1.0" encoding="utf-8"?>
<style xmlns="http://purl.org/net/xbiblio/csl" class="in-text" version="1.0" default-locale="en-US">
  <info><title>Modern Language Association 9th edition</title><id>http://www.zotero.org/styles/modern-language-association</id></info>
  <macro name="author">
    <names variable="author">
      <name name-as-sort-order="first" and="text" delimiter-precedes-last="always" delimiter=", "/>
    </names>
  </macro>
  <macro name="author-short">
    <names variable="author"><name form="short" and="text" delimiter=", "/></names>
  </macro>
  <citation et-al-min="3" et-al-use-first="1">
    <layout prefix="(" suffix=")" delimiter="; ">
      <text macro="author-short"/>
    </layout>
  </citation>
  <bibliography hanging-indent="true" et-al-min="3" et-al-use-first="1">
    <layout suffix=".">
      <group delimiter=". ">
        <text macro="author"/>
        <text variable="title" quotes="true"/>
        <group delimiter=", ">
          <text variable="container-title" font-style="italic"/>
          <text variable="volume" prefix="vol. "/>
          <text variable="issue" prefix="no. "/>
          <date variable="issued"><date-part name="year"/></date>
          <text variable="page" prefix="pp. "/>
        </group>
      </group>
      <text variable="DOI" prefix=" https://doi.org/"/>
    </layout>
  </bibliography>
</style>`

let templatesRegistered = false

function ensureTemplates(): void {
  if (templatesRegistered) return
  const cslConfig = plugins.config.get('@csl')
  if (cslConfig?.templates) {
    cslConfig.templates.add('nature', NATURE_CSL)
    cslConfig.templates.add('ieee', IEEE_CSL)
    cslConfig.templates.add('chicago', CHICAGO_CSL)
    cslConfig.templates.add('mla', MLA_CSL)
  }
  templatesRegistered = true
}

export function formatBibliography(
  refs: ReferenceItem[],
  style: CitationStyleId,
  outputFormat: 'text' | 'html' = 'text',
): string {
  if (refs.length === 0) return ''
  ensureTemplates()
  try {
    const cslData = refs.map((r) => r.csl_json)
    const cite = new Cite(cslData)
    return cite
      .format('bibliography', {
        format: outputFormat,
        template: style,
        lang: 'en-US',
      })
      .trim()
  } catch {
    return refs.map((r) => fallbackFormat(r)).join('\n')
  }
}

export function formatInTextCitation(ref: ReferenceItem, style: CitationStyleId): string {
  ensureTemplates()
  try {
    const cite = new Cite([ref.csl_json])
    return cite
      .format('citation', {
        format: 'text',
        template: style,
        lang: 'en-US',
      })
      .trim()
  } catch {
    const first = ref.authors[0]?.family || ref.authors[0]?.literal || 'Anon'
    return `(${first}${ref.authors.length > 1 ? ' et al.' : ''}, ${ref.year ?? 'n.d.'})`
  }
}

export function formatAuthorsShort(authors: Author[]): string {
  if (!authors || authors.length === 0) return 'Unknown author'
  const first = authors[0].family || authors[0].literal || authors[0].given || 'Unknown'
  if (authors.length === 1) return first
  if (authors.length === 2) {
    const second = authors[1].family || authors[1].literal || authors[1].given || ''
    return `${first} & ${second}`
  }
  return `${first} et al.`
}

function fallbackFormat(ref: ReferenceItem): string {
  const auth = formatAuthorsShort(ref.authors)
  const yr = ref.year ? ` (${ref.year}).` : '.'
  const venue = ref.journal ? ` ${ref.journal}.` : ''
  return `${auth}${yr} ${ref.title}.${venue}`
}
