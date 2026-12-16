"""Remet la démonstration à zéro : vide l'activité (signalements, interventions, demandes, plans, notifications,
rapports, plans ORSEC rédigés, journal) en gardant les comptes, les territoires, les modules et les moyens.

    python scripts/vider_activite.py               # base indiquée par DATABASE_URL (.env), SQLite seulement
    python scripts/vider_activite.py chemin.db     # une autre base SQLite

Une copie de sauvegarde est faite avant (même dossier, suffixe -avant-remise-a-zero-<date>.db).
Le journal est normalement en ajout seul (déclencheurs) : ils sont retirés le temps du nettoyage puis remis.
"""

import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

# Ordre : les tables qui en référencent d'autres d'abord.
ACTIVITE = [
    # Simulations d'exercice (IA4) puis scénarios (IA1), avant les plans d'exercice qu'elles référencent
    "reponses_simulation", "evenements_simulation", "simulations_exercice", "scenarios_exercice",
    # Sprint 3 : rapports, comptes rendus, rédaction du plan ORSEC ; commission et PV (OC-12 C1, D27) : remarques des
    # modules (qui référencent les fiches) et convocations (lecture, pointage), puis les réunions, avant les plans
    # rédigés qu'elles référencent ; « positions_commission » : table de la première version, vidée sur les bases
    # qui l'ont encore
    "remarques_commission", "convocations_commission", "positions_commission",
    "comptes_rendus_module", "comptes_rendus_phase", "rapports_levee", "demandes_comptes", "imports_csv", "fiches_plan",
    "reunions_commission", "plans_orsec_redaction",
    # Chaîne ORSEC ; points de situation (OC-13 C1, D37), leurs moyens engagés et leurs besoins d'abord ; information de la population (D16) et actions inondation,
    # rattachées au plan ; missions des renforts et envois différés (hors ligne), rattachés aux demandes d'appui et
    # aux interventions ; coordination du module 2 avec la Protection civile (OC-12 C5, D31) : le fil, puis la
    # coordination, avant les signalements qu'elle référence ; historique des états de surveillance des zones et
    # missions de surveillance des agents (OC-12 C3, D29), avant les zones saisies pendant la démonstration
    # (supprimées plus bas) ; zones interdites confiées au module 2 (OC-12 C4, D30), avant les changements d'état
    # qu'elles référencent ; évacuations (OC-12 C2, D28) et leurs accusés de réception, avant les plans et les zones
    # (anomalies signalées par la Protection civile, L3, et par l'IA, IA3, d'abord)
    "anomalies_evacuation_ia", "anomalies_evacuation", "evacuation_accuses", "evacuations",
    # Points de situation envoyés au wali ou au ministre (OC-13 C5, D41), avant les plans qu'ils référencent
    "points_superieurs",
    "participations", "mises_en_alerte", "modules_mobilises", "point_situation_moyens",
    "point_situation_besoins", "points_situation", "messages_information",
    "actions_inondation", "plans", "demandes_declenchement", "missions_renfort", "demandes_appui", "affectations",
    "envoi_differe", "interventions", "messages_securite", "coordinations_securite",
    # Suite 5, tâche 33 : analyses des photos (et avis de la Protection civile), avant les signalements
    "analyses_photo", "routages", "signalements",
    "charges_interdiction", "changements_etat_zone", "missions_zone",
    # Notifications (leurs SMS à envoyer d'abord, suite 6) et journal
    "sms_envois", "notifications", "journal",
    # Anciennes tables des sprints 1 et 2 (plus utilisées par le code)
    "incident_evenements", "incidents", "alertes", "missions", "demandes_renfort", "activations", "plans_orsec",
]


def chemin_base() -> Path:
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.core.config import get_settings

    url = get_settings().database_url
    if not url.startswith("sqlite:///"):
        raise SystemExit("Ce script ne traite que les bases SQLite (pour PostgreSQL, repartez d'une base neuve).")
    return Path(url.removeprefix("sqlite:///"))


def main() -> None:
    base = chemin_base().resolve()
    if not base.exists():
        raise SystemExit(f"Base introuvable : {base}")
    sauvegarde = base.with_name(f"{base.stem}-avant-remise-a-zero-{datetime.now():%Y%m%d-%H%M%S}.db")
    source = sqlite3.connect(base)
    copie = sqlite3.connect(sauvegarde)
    source.backup(copie)  # copie cohérente, même si l'API utilise la base
    copie.close()
    print(f"Sauvegarde : {sauvegarde.name}")

    c = source
    c.execute("PRAGMA busy_timeout = 10000")
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    declencheurs = c.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' AND tbl_name='journal'").fetchall()
    with c:  # une seule transaction : tout ou rien
        for nom, _ in declencheurs:
            c.execute(f'DROP TRIGGER "{nom}"')
        if "zone_risque" in tables:
            # Zones à risque officielles du plan ORSEC (OC-07) : elles restent ; seul leur lien vers un plan déclenché,
            # qui va être supprimé, est retiré (la base ferait de même : ON DELETE SET NULL).
            n = c.execute("UPDATE zone_risque SET plan_id = NULL WHERE plan_id IS NOT NULL").rowcount
            print(f"  {'zone_risque (lien au plan)':24} {n:>5} ligne(s) détachée(s)")
        for table in ACTIVITE:
            if table in tables:
                n = c.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                c.execute(f'DELETE FROM "{table}"')
                print(f"  {table:24} {n:>5} ligne(s) supprimée(s)")
        if "zones_risque" in tables:
            # Zones à risque : celles saisies pendant la démonstration partent ; celles du référentiel restent,
            # remises en service si elles avaient été retirées.
            n = c.execute("DELETE FROM zones_risque WHERE reference = 0").rowcount
            c.execute("UPDATE zones_risque SET actif = 1, motif_retrait = NULL WHERE reference = 1")
            colonnes = {r[1] for r in c.execute("PRAGMA table_info(zones_risque)")}
            if "etat_surveillance" in colonnes:
                # OC-12 C3 (D29) : la surveillance de la Protection civile repart de zéro (toutes les zones « normale »).
                motifs = ", etat_motif_code = NULL, etat_precision = NULL" if "etat_motif_code" in colonnes else ""
                remises = c.execute("UPDATE zones_risque SET etat_surveillance = 'normale', etat_motif = NULL, "
                                    f"etat_modifie_le = NULL, etat_modifie_par_id = NULL{motifs} "
                                    "WHERE etat_surveillance <> 'normale' OR etat_modifie_le IS NOT NULL").rowcount
                print(f"  {'zones_risque (états)':24} {remises:>5} ligne(s) remise(s) à l'état normal")
            print(f"  {'zones_risque (saisies)':24} {n:>5} ligne(s) supprimée(s)")
        if "sqlite_sequence" in tables:
            c.executemany("DELETE FROM sqlite_sequence WHERE name = ?", [(t,) for t in ACTIVITE])
        for _, sql in declencheurs:
            c.execute(sql)
    gardees = {t: c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
               for t in ("utilisateurs", "territoires", "modules", "moyens") if t in tables}
    c.execute("VACUUM")
    c.close()
    print("Gardé :", ", ".join(f"{t} {n}" for t, n in gardees.items()))


if __name__ == "__main__":
    main()
