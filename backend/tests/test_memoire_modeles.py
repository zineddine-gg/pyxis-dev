"""Suite, tâche 9 : modèles de dictée et de traduction chargés à la demande, libérés après un délai d'inactivité
réglable, jamais pendant un calcul, rechargés à la demande suivante."""

import threading
import time
from functools import lru_cache
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core import memoire_modeles
from app.core.config import Settings, get_settings
from app.modules.dictee import kabyle
from app.modules.dictee import service as dictee
from app.modules.traduction import service as traduction
from tests.test_dictee_metrics import _MoteurSimule, _wav, modeles_essai  # noqa: F401  (fixture)

pytest.importorskip("numpy")


@pytest.fixture
def faux_modele():
    """Un modèle factice enregistré dans la surveillance ; « liberations » compte les appels de libération."""
    liberations = []
    nom = f"essai-{time.monotonic_ns()}"
    memoire_modeles.enregistrer(nom, lambda: liberations.append(nom))
    yield nom, liberations
    memoire_modeles._modeles.pop(nom, None)


def _plus_tard(minutes: float) -> float:
    return time.monotonic() + minutes * 60


def test_settings_load_on_demand_by_default():
    settings = Settings(_env_file=None)
    assert settings.modeles_inactivite_minutes == 15
    assert settings.dictee_prechauffage is False and settings.traduction_prechauffage is False
    with pytest.raises(ValidationError):
        Settings(_env_file=None, modeles_inactivite_minutes=-1)


def test_model_is_freed_after_the_idle_delay_only(faux_modele, monkeypatch):
    nom, liberations = faux_modele
    monkeypatch.setattr(get_settings(), "modeles_inactivite_minutes", 10)
    # Jamais chargé : rien à libérer.
    assert nom not in memoire_modeles.liberer_inactifs(_plus_tard(60))
    with memoire_modeles.utilisation(nom):
        pass
    assert memoire_modeles.etat()[nom]["charge"] is True
    # Avant le délai : gardé.
    assert nom not in memoire_modeles.liberer_inactifs(_plus_tard(9))
    # Après le délai : libéré une fois, puis plus rien à libérer.
    assert nom in memoire_modeles.liberer_inactifs(_plus_tard(10.1))
    assert liberations == [nom] and memoire_modeles.etat()[nom]["charge"] is False
    assert nom not in memoire_modeles.liberer_inactifs(_plus_tard(60))


def test_model_is_never_freed_during_a_calculation(faux_modele, monkeypatch):
    nom, liberations = faux_modele
    monkeypatch.setattr(get_settings(), "modeles_inactivite_minutes", 1)
    memoire_modeles.marquer_charge(nom)
    with memoire_modeles.utilisation(nom):
        assert nom not in memoire_modeles.liberer_inactifs(_plus_tard(60))
    # Le délai repart de la fin du calcul.
    assert nom not in memoire_modeles.liberer_inactifs(_plus_tard(0.5))
    assert nom in memoire_modeles.liberer_inactifs(_plus_tard(2)) and liberations == [nom]


def test_delay_zero_keeps_models_loaded(faux_modele, monkeypatch):
    nom, liberations = faux_modele
    monkeypatch.setattr(get_settings(), "modeles_inactivite_minutes", 0)
    memoire_modeles.marquer_charge(nom)
    assert memoire_modeles.liberer_inactifs(_plus_tard(24 * 60)) == [] and liberations == []


def test_a_failing_release_does_not_stop_the_others(monkeypatch, faux_modele):
    nom, liberations = faux_modele
    monkeypatch.setattr(get_settings(), "modeles_inactivite_minutes", 1)

    def panne():
        raise RuntimeError("panne")

    memoire_modeles.enregistrer("essai-panne", panne)
    try:
        memoire_modeles.marquer_charge("essai-panne")
        memoire_modeles.marquer_charge(nom)
        liberes = memoire_modeles.liberer_inactifs(_plus_tard(5))
        assert nom in liberes and "essai-panne" not in liberes
        assert memoire_modeles.etat()["essai-panne"]["charge"] is True
    finally:
        memoire_modeles._modeles.pop("essai-panne", None)


def test_background_watch_frees_idle_models(faux_modele, monkeypatch):
    nom, liberations = faux_modele
    monkeypatch.setattr(memoire_modeles, "delai_secondes", lambda: 0.1)
    memoire_modeles.marquer_charge(nom)
    memoire_modeles.demarrer_surveillance()
    try:
        limite = time.monotonic() + 5
        while not liberations and time.monotonic() < limite:
            time.sleep(0.05)
        assert liberations == [nom]
    finally:
        memoire_modeles.arreter_surveillance()


def test_dictation_models_are_loaded_on_demand_freed_and_reloaded(modeles_essai, monkeypatch):  # noqa: F811
    monkeypatch.setattr(get_settings(), "modeles_inactivite_minutes", 15)
    modeles_essai.installer("base", "small", "large-v3-turbo")
    charges = []

    @lru_cache(maxsize=2)
    def charger(dossier):
        charges.append(Path(dossier).name)
        return _MoteurSimule()

    monkeypatch.setattr(dictee, "_charger", charger)
    # Rien n'est chargé avant la première dictée.
    assert charges == []
    assert dictee.transcrire(_wav(1), 1, "fr")["texte"] == "Feu de forêt au-dessus du village."
    assert charges == ["whisper-large-v3-turbo"]
    # Pendant une dictée, la surveillance ne libère pas le modèle.
    with memoire_modeles.utilisation(dictee.MEMOIRE_DICTEE):
        assert dictee.MEMOIRE_DICTEE not in memoire_modeles.liberer_inactifs(_plus_tard(60))
    assert charger.cache_info().currsize == 1
    # Après 15 minutes sans dictée : libéré ; la dictée suivante le recharge et fonctionne.
    assert dictee.MEMOIRE_DICTEE in memoire_modeles.liberer_inactifs(_plus_tard(16))
    assert charger.cache_info().currsize == 0 and not dictee._calculs and not dictee._materiels
    assert dictee.transcrire(_wav(1), 1, "fr")["texte"] == "Feu de forêt au-dessus du village."
    assert charges == ["whisper-large-v3-turbo", "whisper-large-v3-turbo"]


def test_two_dictations_at_once_keep_the_model(modeles_essai, monkeypatch):  # noqa: F811
    """Une dictée longue en cours : la libération attend qu'elle finisse."""
    monkeypatch.setattr(get_settings(), "modeles_inactivite_minutes", 1)
    modeles_essai.installer("large-v3-turbo")
    en_calcul, fin = threading.Event(), threading.Event()

    class _Lent(_MoteurSimule):
        def transcribe(self, audio, language, **options):
            en_calcul.set()
            fin.wait(5)
            return super().transcribe(audio, language, **options)

    monkeypatch.setattr(dictee, "_charger", lru_cache(maxsize=2)(lambda dossier: _Lent()))
    resultats = []
    fil = threading.Thread(target=lambda: resultats.append(dictee.transcrire(_wav(1), 1, "fr")))
    fil.start()
    assert en_calcul.wait(5)
    assert dictee.MEMOIRE_DICTEE not in memoire_modeles.liberer_inactifs(_plus_tard(60))
    fin.set()
    fil.join(5)
    assert resultats and resultats[0]["texte"]
    assert dictee.MEMOIRE_DICTEE in memoire_modeles.liberer_inactifs(_plus_tard(60))


def test_kabyle_model_is_freed(monkeypatch):
    monkeypatch.setattr(get_settings(), "modeles_inactivite_minutes", 1)
    charges = []
    monkeypatch.setattr(kabyle, "etat", lambda: (True, ""))
    monkeypatch.setattr(kabyle, "_charger", lru_cache(maxsize=1)(lambda chemin: charges.append(chemin) or object()))
    kabyle._moteur()
    memoire_modeles.marquer_charge(dictee.MEMOIRE_KABYLE)
    assert dictee.MEMOIRE_KABYLE in memoire_modeles.liberer_inactifs(_plus_tard(5))
    assert kabyle._charger.cache_info().currsize == 0
    kabyle._moteur()
    assert len(charges) == 2


def test_translation_engine_is_freed_and_reloaded(client, monkeypatch, tmp_path):
    from tests.test_traduction import _MoteurSimule as _Traducteur

    monkeypatch.setattr(get_settings(), "modeles_inactivite_minutes", 15)
    monkeypatch.setattr(get_settings(), "traduction_modele_dir", str(tmp_path))
    monkeypatch.setattr(traduction, "etat", lambda: (True, ""))
    charges = []

    @lru_cache(maxsize=1)
    def charger(chemin):
        charges.append(chemin)
        return _Traducteur()

    traduction.vider_caches()
    monkeypatch.setattr(traduction, "_charger", charger)
    try:
        assert charges == []
        assert traduction.traduire("feu de forêt", "fr", "ar")["texte"] == "FEU DE FORÊT"
        assert len(charges) == 1
        assert traduction.MEMOIRE in memoire_modeles.liberer_inactifs(_plus_tard(16))
        assert charger.cache_info().currsize == 0
        # Texte déjà traduit : la réponse vient du cache, sans recharger le moteur.
        assert traduction.traduire("feu de forêt", "fr", "ar")["texte"] == "FEU DE FORÊT" and len(charges) == 1
        # Nouveau texte : le moteur est rechargé.
        assert traduction.traduire("route coupée", "fr", "ar")["texte"] == "ROUTE COUPÉE" and len(charges) == 2
    finally:
        traduction.vider_caches()
