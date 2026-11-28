from __future__ import annotations

import json
from pathlib import Path

from app.db import get_conn
from app.repositories import references as ref_repo
from app.services.exporters import export_bibtex, export_csl_json, export_ris
from app.services.parsers import detect_and_parse

SAMPLE_BIBTEX = """
@article{lecun2015deep,
  title = {Deep learning},
  author = {LeCun, Yann and Bengio, Yoshua and Hinton, Geoffrey},
  journal = {Nature},
  volume = {521},
  number = {7553},
  pages = {436--444},
  year = {2015},
  doi = {10.1038/nature14539},
  keywords = {deep learning, neural networks}
}
"""

SAMPLE_RIS = """TY  - JOUR
TI  - AlphaFold: Highly accurate protein structure prediction
AU  - Jumper, John
AU  - Evans, Richard
JO  - Nature
PY  - 2021
VL  - 596
IS  - 7873
SP  - 583
EP  - 589
DO  - 10.1038/s41586-021-03819-2
KW  - protein folding
ER  - 
"""


def test_bibtex_parse_and_roundtrip(temp_db: Path) -> None:
    parsed = detect_and_parse(SAMPLE_BIBTEX)
    assert len(parsed) == 1
    p = parsed[0]
    assert p.title == "Deep learning"
    assert len(p.authors) == 3
    assert p.authors[0].family == "LeCun"
    assert p.year == 2015
    assert p.pages == "436-444"
    assert p.doi == "10.1038/nature14539"
    assert "deep learning" in p.tag_names

    with get_conn(temp_db) as conn:
        saved = ref_repo.create_reference(conn, p)
        bib_out = export_bibtex([saved])
        assert "@article{lecun2015deep," in bib_out
        assert "doi = {10.1038/nature14539}" in bib_out

        csl_out = json.loads(export_csl_json([saved]))
        assert len(csl_out) == 1
        assert csl_out[0]["DOI"] == "10.1038/nature14539"
        assert csl_out[0]["issued"] == {"date-parts": [[2015]]}


def test_ris_parse_and_roundtrip(temp_db: Path) -> None:
    parsed = detect_and_parse(SAMPLE_RIS)
    assert len(parsed) == 1
    p = parsed[0]
    assert p.title == "AlphaFold: Highly accurate protein structure prediction"
    assert len(p.authors) == 2
    assert p.year == 2021
    assert p.pages == "583-589"
    assert p.doi == "10.1038/s41586-021-03819-2"

    with get_conn(temp_db) as conn:
        saved = ref_repo.create_reference(conn, p)
        ris_out = export_ris([saved])
        assert "TY  - JOUR" in ris_out
        assert "SP  - 583" in ris_out
        assert "EP  - 589" in ris_out
        assert "DO  - 10.1038/s41586-021-03819-2" in ris_out
