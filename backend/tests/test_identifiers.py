from __future__ import annotations

import httpx
import pytest
import respx

from app.services.identifiers import detect_identifier, resolve_identifier


def test_detect_identifier() -> None:
    assert detect_identifier("https://doi.org/10.1038/nature14539") == ("doi", "10.1038/nature14539")
    assert detect_identifier("10.1126/science.abc1234") == ("doi", "10.1126/science.abc1234")
    assert detect_identifier("arXiv:1706.03762v7") == ("arxiv", "1706.03762v7")
    assert detect_identifier("https://arxiv.org/abs/2301.00001") == ("arxiv", "2301.00001")
    assert detect_identifier("PMID:26017442") == ("pmid", "26017442")
    assert detect_identifier("26017442") == ("pmid", "26017442")
    assert detect_identifier("not-an-id") is None


@pytest.mark.asyncio
async def test_resolve_doi_crossref() -> None:
    with respx.mock(assert_all_called=False) as mock:
        mock.get("https://api.crossref.org/works/10.1038/nature14539").mock(
            return_value=httpx.Response(
                200,
                json={
                    "message": {
                        "type": "journal-article",
                        "title": ["Deep learning"],
                        "author": [{"given": "Yann", "family": "LeCun"}],
                        "container-title": ["Nature"],
                        "issued": {"date-parts": [[2015, 5, 28]]},
                        "volume": "521",
                        "issue": "7553",
                        "page": "436-444",
                        "DOI": "10.1038/nature14539",
                        "abstract": "<jats:p>Deep learning allows computational models.</jats:p>",
                    }
                },
            )
        )
        async with httpx.AsyncClient() as client:
            ref = await resolve_identifier("10.1038/nature14539", client)
        assert ref.title == "Deep learning"
        assert ref.year == 2015
        assert ref.journal == "Nature"
        assert ref.abstract == "Deep learning allows computational models."


@pytest.mark.asyncio
async def test_resolve_pmid_pubmed() -> None:
    xml_body = """<?xml version="1.0"?>
    <PubmedArticleSet>
      <PubmedArticle>
        <MedlineCitation>
          <Article>
            <Journal>
              <Title>Nature</Title>
              <JournalIssue><Volume>521</Volume><Issue>7553</Issue><PubDate><Year>2015</Year></PubDate></JournalIssue>
            </Journal>
            <ArticleTitle>Deep learning.</ArticleTitle>
            <Pagination><MedlinePgn>436-44</MedlinePgn></Pagination>
            <Abstract><AbstractText>Computational models composed of multiple layers.</AbstractText></Abstract>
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
        async with httpx.AsyncClient() as client:
            ref = await resolve_identifier("PMID:26017442", client)
        assert ref.pmid == "26017442"
        assert ref.doi == "10.1038/nature14539"
        assert ref.authors[0].family == "LeCun"


@pytest.mark.asyncio
async def test_resolve_arxiv() -> None:
    atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
      <entry>
        <title>Attention Is All You Need</title>
        <published>2017-06-12T17:57:34Z</published>
        <summary>The dominant sequence transduction models.</summary>
        <author><name>Ashish Vaswani</name></author>
      </entry>
    </feed>"""
    with respx.mock() as mock:
        mock.get("https://export.arxiv.org/api/query").mock(
            return_value=httpx.Response(200, text=atom_xml)
        )
        async with httpx.AsyncClient() as client:
            ref = await resolve_identifier("1706.03762", client)
        assert ref.arxiv_id == "1706.03762"
        assert ref.year == 2017
        assert ref.item_type == "preprint"
        assert ref.authors[0].family == "Vaswani"
