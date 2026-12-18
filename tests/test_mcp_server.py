from __future__ import annotations

import json

import httpx
import pytest
import respx

from citevault.config import CiteVaultConfig
from citevault.mcp_server import create_mcp_server
from citevault.storage.yaml_store import YamlStore


async def _call_tool_json(server, name: str, args: dict) -> dict:
    raw = await server.call_tool(name, args)
    # mcp 2.x returns either (content_blocks, structured_dict) or CallToolResult
    if isinstance(raw, tuple) and len(raw) == 2 and isinstance(raw[1], dict):
        return raw[1]
    if hasattr(raw, "structuredContent") and isinstance(raw.structuredContent, dict):
        return raw.structuredContent
    blocks = raw[0] if isinstance(raw, tuple) else getattr(raw, "content", raw)
    return json.loads(blocks[0].text)


@pytest.mark.asyncio
async def test_mcp_server_full_workflow_and_provenance(temp_lib: CiteVaultConfig) -> None:
    server = create_mcp_server(temp_lib.library_path)
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    assert {
        "search_papers",
        "get_paper",
        "add_paper",
        "annotate_paper",
        "verify_paper",
        "lint_bibliography",
        "export_bibliography",
    }.issubset(tool_names)

    # 1. Add a paper via mocked Crossref (without OA PDF download)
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
                        "issued": {"date-parts": [[2021]]},
                        "volume": "10",
                        "page": "33",
                        "DOI": "10.12688/f1000research.29032.2",
                    }
                },
            )
        )
        mock.route().mock(return_value=httpx.Response(404))
        added = await _call_tool_json(
            server,
            "add_paper",
            {
                "identifier": "10.12688/f1000research.29032.2",
                "tags": ["snakemake"],
                "areas": ["workflow"],
                "fetch_oa_pdf": False,
            },
        )
    assert added["cite_key"] == "molder2021sustainable"

    # 2. User manually locks custom.label -> LLM annotate_paper MUST NOT overwrite it
    store = YamlStore(temp_lib)
    rec = store.load("molder2021sustainable")
    assert rec is not None
    rec.custom.label = "Tool"
    rec.set_provenance(["custom.label"], "user")
    store.save(rec)

    annotated = await _call_tool_json(
        server,
        "annotate_paper",
        {
            "cite_key": "molder2021sustainable",
            "label": "Pipeline",  # should be skipped because source='user'
            "contribution": "Python DAG workflow manager for reproducible bioinformatics.",
            "language_or_workflow": "Python / Snakemake",
            "containers": ["docker", "singularity"],
            "notes_append": "Drafted via MCP.",
        },
    )
    assert "custom.label" in annotated["skipped_user_locked"]
    assert "custom.contribution" in annotated["updated_fields"]
    assert "contribution" in annotated["unverified_fields"]

    # Confirm YAML on disk has source='llm', checked_against_abstract=False, and preserved label='Tool'
    paper = await _call_tool_json(server, "get_paper", {"cite_key": "molder2021sustainable"})
    assert paper["custom"]["label"] == "Tool"
    assert paper["_provenance"]["custom.contribution"]["source"] == "llm"
    assert paper["verification"]["contribution"]["checked_against_abstract"] is False
    assert "Drafted via MCP." in paper["notes"]

    # 3. Search unverified papers & lint in strict mode
    found = await _call_tool_json(server, "search_papers", {"unverified_only": True})
    assert found["total"] == 1
    assert found["items"][0]["cite_key"] == "molder2021sustainable"

    lint_res = await _call_tool_json(server, "lint_bibliography", {"offline": True, "strict": True})
    assert lint_res["ok"] is False
    assert any(i["code"] == "UNVERIFIED_FIELD" for i in lint_res["issues"])

    # 4. Export BibTeX & Comparison Markdown
    exp_bib = await _call_tool_json(server, "export_bibliography", {"format": "bibtex"})
    assert "@article{molder2021sustainable," in exp_bib["content"]

    exp_md = await _call_tool_json(server, "export_bibliography", {"format": "compare-md"})
    assert "| molder2021sustainable |" in exp_md["content"]
