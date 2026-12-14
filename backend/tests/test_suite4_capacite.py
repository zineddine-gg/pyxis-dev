"""Suite 4, tâche 30 : outil de mesure de la capacité (charge/capacite.py). Seuils de la décision de la suite 4 :
95e centile au plus 2 s et échecs au plus 1 % ; aucune cible fixée."""

from charge import capacite as cap

ENTETE = ("Type,Name,Request Count,Failure Count,Median Response Time,Average Response Time,Min Response Time,"
          "Max Response Time,Average Content Size,Requests/s,Failures/s,50%,66%,75%,80%,90%,95%,98%,99%,99.9%,"
          "99.99%,100%\n")


def _csv(tmp_path, requetes, echecs, p95, nom="essai"):
    chemin = tmp_path / f"{nom}_stats.csv"
    chemin.write_text(
        ENTETE
        + f"GET,connexion,{requetes},{echecs},100,120,10,900,10,1.0,0,100,1,1,1,1,{p95},1,1,1,1,1\n"
        + f",Aggregated,{requetes},{echecs},110,130,10,950,10,2.5,0,110,1,1,1,1,{p95},1,1,1,1,1\n",
        encoding="utf-8",
    )
    return chemin


def test_lit_la_ligne_d_ensemble(tmp_path):
    palier = cap.palier_depuis(_csv(tmp_path, 1000, 3, 1500), 100)
    assert (palier.utilisateurs, palier.requetes, palier.echecs, palier.p95_ms, palier.par_seconde) == (
        100, 1000, 3, 1500.0, 2.5)
    assert palier.tenu


def test_seuils_de_la_suite_4(tmp_path):
    assert cap.palier_depuis(_csv(tmp_path, 1000, 10, 2000), 1).tenu  # 1 % et 2 000 ms : encore tenu
    assert not cap.palier_depuis(_csv(tmp_path, 1000, 11, 2000), 1).tenu  # plus de 1 % d'échecs
    assert not cap.palier_depuis(_csv(tmp_path, 1000, 0, 2100), 1).tenu  # 95e centile au-delà de 2 s
    assert not cap.palier_depuis(_csv(tmp_path, 0, 0, 0), 1).tenu  # aucune requête


def test_capacite_s_arrete_au_premier_palier_depasse(tmp_path):
    paliers = [cap.palier_depuis(_csv(tmp_path, 900, 0, p95, nom=str(u)), u)
               for u, p95 in ((50, 300), (100, 900), (200, 2600), (300, 1000))]
    assert cap.capacite(paliers) == 100
    assert cap.capacite(paliers[2:]) == 0
    texte = cap.tableau(paliers)
    assert "| 100 | 900 | 0 (0.0%) |" in texte and texte.count("| non |") == 1


def test_le_palier_lance_locust_avec_la_montee_et_la_duree(monkeypatch, tmp_path):
    vus = {}

    def faux_run(commande, check, env):
        vus["commande"], vus["env"] = commande, env

    monkeypatch.setattr(cap.subprocess, "run", faux_run)
    chemin = cap.lancer_palier("http://127.0.0.1:8000", 150, 120, str(tmp_path / "m"))
    commande = vus["commande"]
    assert commande[commande.index("-u") + 1] == "150" and commande[commande.index("-r") + 1] == "10"
    assert commande[commande.index("--run-time") + 1] == "135s"  # 15 s de montée puis 120 s au palier
    assert str(cap.RACINE) in vus["env"]["PYTHONPATH"]
    assert chemin.name == "m-150_stats.csv"
