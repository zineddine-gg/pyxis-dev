"""Normalisation arabe et synonymes bilingues (points 2 du cahier des charges)."""

import pytest

from app.rag.arabic import norm_ar
from app.rag.synonyms import enrich_measure, expanded_terms, synonym_groups

pytestmark = pytest.mark.phase1


def test_norm_ar_supprime_tatweel_et_diacritiques():
    assert norm_ar("التكفــــل") == "التكفل"
    assert norm_ar("مَن إِلى") == "من الي"


def test_norm_ar_unifie_les_alif_et_alif_maqsura():
    assert norm_ar("إجراءات أمنية وآلية") == "اجراءات امنية والية"
    assert norm_ar("في المستشفى") == "في المستشفي"


def test_norm_ar_compacte_les_espaces_et_accepte_vide():
    assert norm_ar("  الصحة   العمومية \n") == "الصحة العمومية"
    assert norm_ar(None) == ""


def test_le_dictionnaire_est_lu_depuis_le_fichier_de_configuration():
    cles = {groupe["key"] for groupe in synonym_groups()}
    assert {"mesure", "responsable", "suppleant", "travaux_publics", "sante"} <= cles

    sante = next(g for g in synonym_groups() if g["key"] == "sante")
    assert "التكفل الطبي والنفسي للمنكوبين ونظافة الأمكنة" in sante["terms"]


def test_la_question_est_elargie_avec_les_variantes_bilingues():
    termes = expanded_terms("مسؤول مقياس الصحة")
    assert "mesure" in termes
    assert "responsable" in termes
    # La longue expression du corpus santé fait partie des variantes.
    assert any("التكفل الطبي" in terme for terme in termes)


def test_un_chunk_de_mesure_est_enrichi_titre_et_variantes():
    entete = enrich_measure(
        "بطاقة رقم 09-08 : الموارد المسخرة من طرف مقياس الأشغال العمومية"
    )
    assert "mesure / مقياس" in entete
    assert "travaux publics / الأشغال العمومية" in entete
    assert "Variantes :" in entete
