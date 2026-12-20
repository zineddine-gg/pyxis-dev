"""Tests du convertisseur de documents (tâche 1)."""

from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document
from openpyxl import Workbook

from ingest import converters

pytestmark = pytest.mark.phase1


def _ecrire_docx(path: Path) -> None:
    doc = Document()
    doc.add_heading(
        "بطاقة رقم 09-08 : الموارد المسخرة من طرف مقياس الأشغال العمومية",
        level=1,
    )
    doc.add_paragraph("Texte libre avant le tableau.")
    table = doc.add_table(rows=3, cols=3)
    for index, value in enumerate(["الاسم و اللقب", "المنصب في المقياس", "الهاتف النقال"]):
        table.rows[0].cells[index].text = value
    for index, value in enumerate(["اسم تجريبي أول", "مسؤول المقياس", "0700000001"]):
        table.rows[1].cells[index].text = value
    for index, value in enumerate(["اسم تجريبي ثان", "المستخلف 1", "0600000002"]):
        table.rows[2].cells[index].text = value
    doc.save(str(path))


def test_docx_paragraphes_et_tableaux_dans_l_ordre(tmp_path: Path):
    chemin = tmp_path / "plan.docx"
    _ecrire_docx(chemin)

    blocs = converters.convert(chemin)

    assert [bloc["type"] for bloc in blocs] == ["text", "text", "row", "row"]
    assert blocs[0]["text"].startswith("بطاقة رقم 09-08")
    assert blocs[1]["text"] == "Texte libre avant le tableau."

    section = "بطاقة رقم 09-08 : الموارد المسخرة من طرف مقياس الأشغال العمومية"
    premier = blocs[2]
    assert premier["section"] == section
    assert premier["source"] == "plan.docx"
    assert section in premier["text"]
    assert "الاسم و اللقب: اسم تجريبي أول" in premier["text"]
    assert "المنصب في المقياس: مسؤول المقياس" in premier["text"]
    assert "الهاتف النقال: 0700000001" in premier["text"]

    second = blocs[3]["text"]
    assert "الاسم و اللقب: اسم تجريبي ثان" in second
    assert "الهاتف النقال: 0600000002" in second


def test_docx_cellules_fusionnees_non_rep_tees(tmp_path: Path):
    chemin = tmp_path / "fusion.docx"
    doc = Document()
    table = doc.add_table(rows=2, cols=3)
    for index, value in enumerate(["Nom", "Poste", "Téléphone"]):
        table.rows[0].cells[index].text = value
    # Fusion horizontale de deux cellules de données : la valeur ne doit
    # apparaître qu'une seule fois dans le bloc.
    fusion = table.rows[1].cells[0].merge(table.rows[1].cells[1])
    fusion.text = "Nom Essai Un"
    table.rows[1].cells[2].text = "0700000001"
    doc.save(str(chemin))

    blocs = converters.convert_docx(chemin)

    assert len(blocs) == 1
    texte = blocs[0]["text"]
    assert texte.count("Nom Essai Un") == 1
    assert "Nom: Nom Essai Un" in texte
    assert "Téléphone: 0700000001" in texte


def test_docx_titre_fusionne_au_dessus_de_l_entete(tmp_path: Path):
    chemin = tmp_path / "titre.docx"
    doc = Document()
    table = doc.add_table(rows=3, cols=2)
    table.rows[0].cells[0].merge(table.rows[0].cells[1]).text = "Liste des responsables"
    table.rows[1].cells[0].text = "Nom"
    table.rows[1].cells[1].text = "Téléphone"
    table.rows[2].cells[0].text = "Mme Exemple"
    table.rows[2].cells[1].text = "0555000000"
    doc.save(str(chemin))

    blocs = converters.convert(chemin)

    assert len(blocs) == 1
    assert "Nom: Mme Exemple" in blocs[0]["text"]
    assert "Téléphone: 0555000000" in blocs[0]["text"]


def test_txt_et_markdown(tmp_path: Path):
    texte = tmp_path / "note.txt"
    texte.write_text("Ligne un\nLigne deux", encoding="utf-8")
    markdown = tmp_path / "note.md"
    markdown.write_text("# Titre\n\nContenu", encoding="utf-8")

    assert converters.convert(texte) == [
        {
            "type": "text",
            "text": "Ligne un\nLigne deux",
            "section": "",
            "source": "note.txt",
        }
    ]
    assert converters.convert(markdown)[0]["text"].startswith("# Titre")


def test_xlsx_une_ligne_par_bloc_avec_entete(tmp_path: Path):
    chemin = tmp_path / "responsables.xlsx"
    classeur = Workbook()
    feuille = classeur.active
    feuille.title = "Responsables"
    feuille.append(["Nom", "Fonction", "Téléphone"])
    feuille.append(["Nom Essai Un", "Chef de service", "0700000001"])
    feuille.append(["Nom Essai Deux", "Adjoint", "0600000002"])
    classeur.save(str(chemin))

    blocs = converters.convert(chemin)

    assert [bloc["type"] for bloc in blocs] == ["row", "row"]
    assert all(bloc["section"] == "Responsables" for bloc in blocs)
    assert "Nom: Nom Essai Un" in blocs[0]["text"]
    assert "Fonction: Adjoint" in blocs[1]["text"]
    assert "Téléphone: 0600000002" in blocs[1]["text"]


def test_pdf_texte_par_page(tmp_path: Path):
    pymupdf = converters._pymupdf()
    chemin = tmp_path / "note.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Plan ORSEC inondation")
    document.save(str(chemin))
    document.close()

    blocs = converters.convert(chemin)

    assert len(blocs) == 1
    assert blocs[0]["type"] == "text"
    assert blocs[0]["section"] == "Page 1"
    assert "Plan ORSEC inondation" in blocs[0]["text"]


def test_pdf_sans_texte_utilise_l_ocr(tmp_path: Path, monkeypatch):
    pymupdf = converters._pymupdf()
    chemin = tmp_path / "scan.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(str(chemin))
    document.close()

    monkeypatch.setattr(converters, "_ocr_page", lambda page: "Texte reconnu par OCR")

    blocs = converters.convert(chemin)

    assert len(blocs) == 1
    assert "Texte reconnu par OCR" in blocs[0]["text"]


def test_doc_sans_libreoffice_leve_une_erreur_claire(tmp_path: Path, monkeypatch):
    chemin = tmp_path / "ancien.doc"
    chemin.write_bytes(b"placeholder")
    monkeypatch.setattr(converters, "_soffice_binary", lambda: None)

    with pytest.raises(RuntimeError, match="LibreOffice"):
        converters.convert(chemin)


def test_format_inconnu_leve_une_erreur_claire(tmp_path: Path):
    chemin = tmp_path / "image.xyz"
    chemin.write_bytes(b"data")

    with pytest.raises(ValueError, match="Format non supporté"):
        converters.convert(chemin)


def test_fichier_absent(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        converters.convert(tmp_path / "absent.docx")
