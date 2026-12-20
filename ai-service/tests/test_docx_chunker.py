"""Vérifie que les tableaux Word ne séparent plus l'intitulé du responsable."""

from io import BytesIO

import pytest
from docx import Document

from app.rag.docx_chunker import chunk_docx

pytestmark = pytest.mark.phase1


def _docx_avec_tableau() -> bytes:
    doc = Document()
    doc.add_paragraph(
        "بطاقــة رقم 09-08 : الموارد المسخرة من طرف مقياس الأشغــــــــال العمــــــوميـــــــــة"
    )
    table = doc.add_table(rows=3, cols=8)
    headers = [
        "",
        "الاسم و اللقب",
        "الوظيفة",
        "الهيئة",
        "المنصب في المقياس",
        "العنوان",
        "الهاتف النقال",
        "هاتف المـكتب",
    ]
    for index, value in enumerate(headers):
        table.rows[0].cells[index].text = value
    rows = [
        ["", "اسم تجريبي أول", "رئيس فرع الاشغال العمومية", "", "مسؤول المقياس", "القصر", "0700000001", "034000004"],
        ["", "اسم تجريبي ثان", "تقني سامي فرع الاشغال العمومية", "", "المستخلف 1 لمسؤول المقياس", "القصر", "0600000002", "034000004"],
    ]
    for row_index, values in enumerate(rows, start=1):
        for col_index, value in enumerate(values):
            table.rows[row_index].cells[col_index].text = value
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def test_un_chunk_par_responsable_avec_intitule_repete():
    chunks = chunk_docx(_docx_avec_tableau())

    mesures = [chunk for chunk in chunks if chunk.measure_number == "09-08"]
    assert len(mesures) == 2
    assert all(chunk.section and "09-08" in chunk.section for chunk in mesures)
    assert any("اسم تجريبي أول" in chunk.text for chunk in mesures)
    assert any("0700000001" in chunk.text for chunk in mesures)
    assert any("034000004" in chunk.text for chunk in mesures)


def test_entete_bilingue_et_role_conserves():
    texte = "\n".join(chunk.text for chunk in chunk_docx(_docx_avec_tableau()))

    assert "travaux publics / الأشغال العمومية" in texte
    assert "responsable / مسؤول" in texte
    assert "Rôle : مسؤول المقياس" in texte
    assert "Rôle : المستخلف 1 لمسؤول المقياس" in texte
    assert "suppléant / مستخلف" in texte
