from __future__ import annotations

from fastapi.testclient import TestClient


def test_full_api_workflow(client: TestClient) -> None:
    # Health check
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    # Create collection
    c_resp = client.post("/api/collections", json={"name": "AI Papers", "color": "#3b82f6"})
    assert c_resp.status_code == 201
    coll_id = c_resp.json()["id"]

    # Parse BibTeX text
    bib = """
    @inproceedings{vaswani2017attention,
      title={Attention Is All You Need},
      author={Vaswani, Ashish and Shazeer, Noam},
      booktitle={Advances in Neural Information Processing Systems},
      year={2017},
      doi={10.48550/arXiv.1706.03762}
    }
    """
    p_resp = client.post("/api/import/parse-text", json={"text": bib, "format": "auto"})
    assert p_resp.status_code == 200
    items = p_resp.json()["items"]
    assert len(items) == 1
    assert items[0]["duplicate_of"] is None

    # Commit import into collection with extra tag
    commit_resp = client.post(
        "/api/import/commit",
        json={
            "references": [items[0]["reference"]],
            "collection_id": coll_id,
            "tag_names": ["core"],
            "skip_duplicates": True,
        },
    )
    assert commit_resp.status_code == 200
    assert len(commit_resp.json()["imported"]) == 1
    ref_id = commit_resp.json()["imported"][0]["id"]

    # Re-parsing detects duplicate
    p2 = client.post("/api/import/parse-text", json={"text": bib})
    assert p2.json()["items"][0]["duplicate_of"] == ref_id

    # Re-committing skips duplicate
    commit2 = client.post(
        "/api/import/commit",
        json={"references": [items[0]["reference"]], "skip_duplicates": True},
    )
    assert commit2.json()["skipped_count"] == 1
    assert len(commit2.json()["imported"]) == 0

    # Export as BibTeX, RIS, CSL-JSON
    for fmt, snippet in [
        ("bibtex", "@inproceedings{vaswani2017attention,"),
        ("ris", "TY  - CONF"),
        ("csl-json", '"Attention Is All You Need"'),
    ]:
        exp = client.post("/api/export", json={"collection_id": coll_id, "format": fmt})
        assert exp.status_code == 200
        assert snippet in exp.text
