import pytest
from pydantic import ValidationError
from app.schemas.scenario import Phase, Choix, ScenarioJeu


def choix(correct):
    return Choix(texte="x", correct=correct, consequence="x", source="x")


def test_phase_valide():
    Phase(titre="t", situation="s", question="q",
          choix=[choix(True), choix(False), choix(False)])


def test_deux_bonnes_reponses_refuse():
    with pytest.raises(ValidationError):
        Phase(titre="t", situation="s", question="q",
              choix=[choix(True), choix(True), choix(False)])


def test_scenario_exige_quatre_phases():
    with pytest.raises(ValidationError):
        ScenarioJeu(titre="t", objectif_pedagogique="o", contexte="c",
                    roles=["r"], phases=[])