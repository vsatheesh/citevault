from __future__ import annotations

import httpx
import pytest
import respx

from citevault.config import CiteVaultConfig
from citevault.services.exporters import export_bibtex, export_csl_json, export_ris
from citevault.services.http_client import PoliteHttpClient
from citevault.services.importers import parse_bibtex_records, parse_ris_records
from citevault.services.resolvers import detect_identifier, resolve_identifier

SAMPLE_BIBTEX = """
@article{molder2021sustainable,
  title = {Sustainable data analysis with {Snakemake}},
  author = {M{\\"o}lder, Felix and Jablonski, Kim Philipp and K{\\"o}ster, Johannes},
  journal = {F1000Research},
  volume = {10},
  pages = {33--61},
  year = {2021},
  doi = {https://doi.org/10.12688/f1000research.29032.2},
  keywords = {workflow, reproducibility}
}
"""

SAMPLE_RIS = """TY  - JOUR
TI  - Highly accurate protein structure prediction with AlphaFold
AU  - Jumper, John
AU  - Evans, Richard
JO  - Nature
PY  - 2021
VL  - 596
IS  - 7873
SP  - 583
EP  - 589
DO  - 10.1038/s41586-021-03819-2
KW  - structural-biology
KW  - protein folding
ER  - 
"""


def test_detect_identifier_formats() -> None:
    assert detect_identifier("https://doi.org/10.1038/nature14539") == ("doi", "10.1038/nature14539")
    assert detect_identifier("doi:10.12688/f1000research.29032.2") == (
        "doi",
        "10.12688/f1000research.29032.2",
    )
    assert detect_identifier("arXiv:1706.03762v7") == ("arxiv", "1706.03762v7")
    assert detect_identifier("https://arxiv.org/abs/2301.00001") == ("arxiv", "2301.00001")
    assert detect_identifier("PMID:34035898") == ("pmid", "34035898")
    assert detect_identifier("https://pubmed.ncbi.nlm.nih.gov/34035898/") == ("pmid", "34035898")
    assert detect_identifier("not-an-identifier") is None


@pytest.mark.asyncio
async def test_resolve_doi_crossref_relations_and_openalex_abstract(
    temp_lib: CiteVaultConfig,
) -> None:
    with respx.mock(assert_all_called=False) as mock:
        mock.get("https://api.crossref.org/works/10.12688/f1000research.29032.2").mock(
            return_value=httpx.Response(
                200,
                json={
                    "message": {
                        "type": "journal-article",
                        "title": ["Sustainable data analysis with Snakemake"],
                        "author": [{"given": "Felix", "family": "Mölder"}],
                        "container-title": ["F1000Research"],
                        "issued": {"date-parts": [[2021, 4, 19]]},
                        "volume": "10",
                        "page": "33",
                        "DOI": "10.12688/f1000research.29032.2",
                        "relation": {
                            "has-version": [
                                {"id-type": "doi", "id": "10.12688/f1000research.29032.3"}
                            ]
                        },
                    }
                },
            )
        )
        # Crossref omitted abstract -> OpenAlex supplies inverted-index abstract
        mock.get(
            "https://api.openalex.org/works/https://doi.org/10.12688/f1000research.29032.2"
        ).mock(
            return_value=httpx.Response(
                200,
                json={"abstract_inverted_index": {"Snakemake": [0], "automates": [1], "workflows.": [2]}},
            )
        )
        async with PoliteHttpClient(temp_lib, rate_limit_enabled=False) as client:
            rec = await resolve_identifier("10.12688/f1000research.29032.2", client)

    assert rec.cite_key == "molder2021sustainable"
    assert rec.year == 2021
    assert rec.date == "2021-04-19"
    assert rec.version_dois == ["10.12688/f1000research.29032.3"]
    assert rec.abstract == "Snakemake automates workflows."
    assert rec.provenance["title"].source == "crossref"
    assert rec.provenance["abstract"].source == "openalex"
    assert rec.quality.doi_verified is True


@pytest.mark.asyncio
async def test_resolve_doi_falls_back_to_openalex_on_crossref_404(
    temp_lib: CiteVaultConfig,
) -> None:
    with respx.mock() as mock:
        mock.get("https://api.crossref.org/works/10.9999/oa-only").mock(
            return_value=httpx.Response(404)
        )
        mock.get("https://api.openalex.org/works/https://doi.org/10.9999/oa-only").mock(
            return_value=httpx.Response(
                200,
                json={
                    "display_name": "Plant GWAS Benchmark",
                    "publication_year": 2024,
                    "publication_date": "2024-06-01",
                    "authorships": [{"author": {"display_name": "Jane Doe"}}],
                    "primary_location": {
                        "source": {"display_name": "Plant Methods"},
                        "landing_page_url": "https://example.org/plantgwas",
                    },
                    "biblio": {"volume": "20", "first_page": "1", "last_page": "15"},
                    "abstract_inverted_index": {"Benchmarking": [0], "GWAS": [1]},
                },
            )
        )
        async with PoliteHttpClient(temp_lib, rate_limit_enabled=False) as client:
            rec = await resolve_identifier("10.9999/oa-only", client)

    assert rec.title == "Plant GWAS Benchmark"
    assert rec.authors[0].family == "Doe"
    assert rec.pages == "1-15"
    assert rec.abstract == "Benchmarking GWAS"
    assert rec.provenance["title"].source == "openalex"


@pytest.mark.asyncio
async def test_resolve_pmid_pubmed_xml(temp_lib: CiteVaultConfig) -> None:
    xml_body = """<?xml version="1.0"?>
    <PubmedArticleSet>
      <PubmedArticle>
        <MedlineCitation>
          <Article>
            <Journal>
              <Title>Nature</Title>
              <JournalIssue>
                <Volume>521</Volume><Issue>7553</Issue>
                <PubDate><Year>2015</Year></PubDate>
              </JournalIssue>
            </Journal>
            <ArticleTitle>Deep learning.</ArticleTitle>
            <Pagination><MedlinePgn>436-44</MedlinePgn></Pagination>
            <Abstract>
              <AbstractText Label="SUMMARY">Multi-layer representations.</AbstractText>
            </Abstract>
            <AuthorList>
              <Author><LastName>LeCun</LastName><ForeName>Yann</ForeName></Author>
            </AuthorList>
          </Article>
        </MedlineCitation>
        <PubmedData>
          <ArticleIdList>
            <ArticleId IdType="doi">10.1038/nature14539</ArticleId>
          </ArticleIdList>
        </PubmedData>
      </PubmedArticle>
    </PubmedArticleSet>"""
    with respx.mock() as mock:
        mock.get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi").mock(
            return_value=httpx.Response(200, text=xml_body)
        )
        async with PoliteHttpClient(temp_lib, rate_limit_enabled=False) as client:
            rec = await resolve_identifier("PMID:26017442", client)

    assert rec.pmid == "26017442"
    assert rec.doi == "10.1038/nature14539"
    assert rec.authors[0].family == "LeCun"
    assert rec.abstract == "SUMMARY: Multi-layer representations."
    assert rec.provenance["pmid"].source == "pubmed"


@pytest.mark.asyncio
async def test_resolve_arxiv_atom_xml(temp_lib: CiteVaultConfig) -> None:
    atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
      <entry>
        <title>Attention Is All You Need</title>
        <published>2017-06-12T17:57:34Z</published>
        <summary>The dominant sequence transduction models rely on attention.</summary>
        <author><name>Ashish Vaswani</name></author>
      </entry>
    </feed>"""
    with respx.mock() as mock:
        mock.get("https://export.arxiv.org/api/query").mock(
            return_value=httpx.Response(200, text=atom_xml)
        )
        async with PoliteHttpClient(temp_lib, rate_limit_enabled=False) as client:
            rec = await resolve_identifier("1706.03762", client)

    assert rec.arxiv_id == "1706.03762"
    assert rec.year == 2017
    assert rec.item_type == "preprint"
    assert rec.authors[0].family == "Vaswani"
    assert rec.provenance["arxiv_id"].source == "arxiv"


def test_bibtex_parse_and_roundtrip() -> None:
    records = parse_bibtex_records(SAMPLE_BIBTEX, existing_keys={"molder2021sustainable"})
    assert len(records) == 1
    rec = records[0]
    assert rec.cite_key == "molder2021sustainablea"  # collision avoided
    assert rec.title == "Sustainable data analysis with Snakemake"
    assert rec.authors[0].family == "Mölder"
    assert rec.pages == "33-61"
    assert rec.doi == "10.12688/f1000research.29032.2"
    assert rec.tags == ["workflow", "reproducibility"]
    assert rec.provenance["title"].source == "bibtex"

    bib_out = export_bibtex(records)
    assert "@article{molder2021sustainablea," in bib_out
    assert "doi = {10.12688/f1000research.29032.2}" in bib_out
    csl_out = export_csl_json(records)
    assert '"DOI": "10.12688/f1000research.29032.2"' in csl_out

    rec.abstract = "Publisher copyrighted abstract text."
    assert '"abstract"' in export_csl_json(records, include_abstract=True)
    assert '"abstract"' not in export_csl_json(records, include_abstract=False)


def test_ris_parse_and_roundtrip() -> None:
    records = parse_ris_records(SAMPLE_RIS)
    assert len(records) == 1
    rec = records[0]
    assert rec.title == "Highly accurate protein structure prediction with AlphaFold"
    assert len(rec.authors) == 2
    assert rec.authors[0].family == "Jumper"
    assert rec.pages == "583-589"
    assert rec.doi == "10.1038/s41586-021-03819-2"
    assert rec.tags == ["structural-biology", "protein folding"]
    assert rec.provenance["title"].source == "ris"

    ris_out = export_ris(records)
    assert "TY  - JOUR" in ris_out
    assert "SP  - 583" in ris_out
    assert "EP  - 589" in ris_out
    assert "DO  - 10.1038/s41586-021-03819-2" in ris_out
