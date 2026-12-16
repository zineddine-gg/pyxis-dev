"""Suite 7, tâche 49 : la CI surveille aussi les branches suite7-*."""

from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[2]


def test_ci_branches_suite7():
    ci = yaml.safe_load((RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    # PyYAML lit la clé « on » comme le booléen True.
    declencheurs = ci.get("on") or ci.get(True)
    assert "suite7-*" in declencheurs["push"]["branches"]
