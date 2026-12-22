"""Mise en page PDF d'un rapport de levée (fpdf2, polices de base : texte ramené en latin-1)."""

from __future__ import annotations

from datetime import datetime

from fpdf import FPDF

_REMPLACEMENTS = {"—": "-", "–": "-", "’": "'", "‘": "'", "“": '"', "”": '"', "…": "...", "œ": "oe", "Œ": "OE", "→": "->", " ": " "}


def latin1(texte: object) -> str:
    s = "" if texte is None else str(texte)
    for a, b in _REMPLACEMENTS.items():
        s = s.replace(a, b)
    return s.encode("latin-1", "replace").decode("latin-1")


def _date(valeur: str | None) -> str:
    if not valeur:
        return "-"
    try:
        return datetime.fromisoformat(valeur).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return valeur


def _duree(minutes: int | None) -> str:
    if minutes is None:
        return "-"
    heures, reste = divmod(minutes, 60)
    return f"{heures} h {reste:02d}" if heures else f"{reste} min"


class _Pdf(FPDF):
    titre = ""

    def header(self) -> None:
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(120, 120, 120)
        self.cell(0, 6, latin1("CADM - Plan ORSEC - " + self.titre), new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(0, 0, 0)
        self.ln(2)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 6, f"Page {self.page_no()}/{{nb}}", align="C")


def _section(pdf: FPDF, titre: str) -> None:
    # Jamais un titre ou un en-tête de tableau seul en bas de page.
    if pdf.get_y() > pdf.h - 50:
        pdf.add_page()
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_fill_color(240, 236, 232)
    pdf.cell(0, 8, latin1(titre), fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    pdf.set_font("Helvetica", "", 10)


def _ligne(pdf: FPDF, libelle: str, valeur: object) -> None:
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(55, 6, latin1(libelle))
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(0, 6, latin1(valeur if valeur not in (None, "") else "-"), new_x="LMARGIN", new_y="NEXT")


def _tableau(pdf: FPDF, entetes: list[str], lignes: list[list[object]], largeurs: list[int]) -> None:
    pdf.set_font("Helvetica", "B", 9)
    for entete, largeur in zip(entetes, largeurs, strict=True):
        pdf.cell(largeur, 7, latin1(entete), border=1)
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    for ligne in lignes:
        for valeur, largeur in zip(ligne, largeurs, strict=True):
            texte = latin1(valeur)
            while pdf.get_string_width(texte) > largeur - 2 and len(texte) > 3:
                texte = texte[:-4] + "..."
            pdf.cell(largeur, 6, texte, border=1)
        pdf.ln()
    if not lignes:
        pdf.cell(sum(largeurs), 6, "Aucun.", border=1, new_x="LMARGIN", new_y="NEXT")


def transmission_pdf(rapport) -> str | None:
    """Suite 13, tâche 103 : rapport sans destinataire dans l'application (transmis par l'autorité, ou à transmettre)."""
    if not rapport.sans_destinataire:
        return None
    if rapport.transmis_le is None:
        return "Aucun compte du destinataire dans l'application : rapport à transmettre par l'autorité du plan."
    return f"Transmis par l'autorité du plan, par ses canaux, le {rapport.transmis_le.strftime('%d/%m/%Y')}."


def rapport_pdf(contenu: dict, compression: bool = True, comptes_rendus: list[dict] | None = None,
                transmission: str | None = None) -> bytes:
    plan = contenu.get("plan", {})
    exercice = "[EXERCICE] " if contenu.get("exercice") else ""
    pdf = _Pdf(format="A4")
    pdf.set_compression(compression)
    pdf.titre = f"{contenu.get('reference', '')} {exercice}".strip()
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.multi_cell(0, 9, latin1(f"{exercice}Rapport de levée - {plan.get('libelle', '')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, latin1(f"Destinataire : {contenu.get('destinataire', '-')} (décret n° 19-59, art. 48)"), new_x="LMARGIN", new_y="NEXT")
    if transmission:
        pdf.multi_cell(0, 6, latin1(transmission), new_x="LMARGIN", new_y="NEXT")

    _section(pdf, "1. Le plan")
    programme = contenu.get("exercice_programme")
    if programme:
        # L6 (art. 47 et 48) : rapport établi à l'issue d'une simulation du programme annuel.
        _ligne(pdf, "Exercice programmé", f"le {'/'.join(reversed(programme.get('date_prevue', '').split('-')))}"
               f" (décret n° 19-59, art. 47)")
        _ligne(pdf, "Avis de la Protection civile",
               f"{programme.get('avis_pc') or '-'}{' - ' + programme['avis_precision'] if programme.get('avis_precision') else ''}")
    bilan = contenu.get("bilan_exercice")
    if bilan:
        # Suite 9, tâche 65 : note de l'exercice, calculée par des règles (choix de l'application), jointe au rapport.
        _ligne(pdf, "Note de l'exercice", f"{bilan.get('note')}/20 (chaîne d'alerte {bilan.get('chaine')}/20, "
               f"modules {bilan.get('modules')}/20, autorité {bilan.get('autorite')}/20)")
        _ligne(pdf, "Notes des modules", ", ".join(f"module {m['module']} : {m['note']}/20"
                                                   for m in bilan.get("notes_modules", [])) or "-")
        _ligne(pdf, "Commentaire", bilan.get("commentaire_fr"))
    _ligne(pdf, "Référence", plan.get("reference"))
    _ligne(pdf, "Type de catastrophe", f"{plan.get('type_code', '')} - {plan.get('type_nom', '')}")
    _ligne(pdf, "Origine", plan.get("origine"))
    _ligne(pdf, "Motif du déclenchement", plan.get("motif"))
    _ligne(pdf, "Déclenché par", f"{plan.get('declenche_par', '-')} le {_date(plan.get('declenche_le'))}")
    _ligne(pdf, "Levé par", f"{plan.get('leve_par', '-')} le {_date(plan.get('leve_le'))}")
    _ligne(pdf, "Motif de la levée", plan.get("motif_levee"))
    _ligne(pdf, "Durée totale", _duree(plan.get("duree_minutes")))
    if contenu.get("plan_englobant"):
        _ligne(pdf, "Englobé par", contenu["plan_englobant"])

    _section(pdf, "2. Phases")
    _tableau(
        pdf, ["Phase", "Début", "Fin", "Durée"],
        [[p["libelle"], _date(p["debut"]), _date(p["fin"]), _duree(p["duree_minutes"])] for p in contenu.get("phases", [])],
        [60, 42, 42, 36],
    )

    effectifs = contenu.get("effectifs", {})
    _section(pdf, "3. Modules mobilisés et effectifs")
    pdf.cell(
        0, 6,
        latin1(f"Agents appelés : {effectifs.get('appeles', 0)} - présents : {effectifs.get('confirmes', 0)} - "
               f"indisponibles : {effectifs.get('indisponibles', 0)}"),
        new_x="LMARGIN", new_y="NEXT",
    )
    pdf.ln(1)
    _tableau(
        pdf, ["Module", "Mobilisé", "Libéré", "Durée", "Appelés", "Présents"],
        [
            [f"M{m['numero']} {m['nom']}" + (" (resté en attente)" if m.get("etat") == "attente" else ""),
             _date(m["mobilise_le"]), _date(m["libere_le"]), _duree(m["duree_minutes"]), m["appeles"], m["confirmes"]]
            for m in contenu.get("modules", [])
        ],
        [62, 30, 30, 20, 19, 19],
    )

    interventions = contenu.get("interventions", {})
    _section(pdf, "4. Interventions et appuis")
    _ligne(pdf, "Interventions", interventions.get("total", 0))
    _ligne(pdf, "Hors de contrôle", interventions.get("hors_controle", 0))
    _ligne(pdf, "Appuis demandés", ", ".join(f"{a['module']} ({a['etat']})" for a in interventions.get("appuis", [])) or "Aucun")

    _section(pdf, "5. Territoires mis en alerte et plans englobés")
    _tableau(
        pdf, ["Territoire", "Raison", "Début", "Levée"],
        [[a["territoire"], a["raison"], _date(a["debut"]), _date(a["levee"])] for a in contenu.get("alertes", [])],
        [50, 50, 40, 40],
    )
    englobes = contenu.get("plans_englobes", [])
    if englobes:
        pdf.ln(2)
        for p in englobes:
            pdf.cell(0, 6, latin1(f"- {p['reference']} {p['libelle']} ({p['etat']})"), new_x="LMARGIN", new_y="NEXT")

    _section(pdf, "6. Chronologie")
    _tableau(
        pdf, ["Date", "Action", "Acteur"],
        [[_date(e["date"]), e["action"], e["acteur"]] for e in contenu.get("chronologie", [])],
        [36, 80, 64],
    )

    # OC-13 C1 (D37) : points de situation, en bref (la chronologie ne les reprend pas un à un). Absents des rapports
    # levés avant : la section n'apparaît alors pas.
    numero = 7
    points = contenu.get("points_situation")
    if points is not None:
        _section(pdf, f"{numero}. Points de situation")
        numero += 1
        _ligne(pdf, "Points reçus", f"{points.get('total', 0)} (rappels à la Protection civile : {points.get('rappels', 0)}, "
                                    f"retards signalés au PCF : {points.get('retards', 0)})")
        if points.get("superieurs") is not None:
            _ligne(pdf, "Au niveau supérieur", f"{points['superieurs']} point(s) envoyé(s) au wali ou au ministre")
        pdf.ln(1)
        derniers = points.get("derniers", [])
        _tableau(
            pdf, ["Dernier point", "Territoire", "Heure", "Décès", "Blessés", "Disparus", "Sinistrés", "Hébergés"],
            [
                [f"M{p['module_numero']} {p['module_nom']}", p["territoire"], _date(p["cree_le"]), p["deces"], p["blesses"],
                 p["disparus"], p["sinistres"], p["heberges"]]
                for p in derniers
            ],
            [48, 26, 28, 14, 15, 16, 16, 17],
        )
        for p in derniers:
            qui = f"M{p['module_numero']} ({p['territoire']})"
            moyens = ", ".join(f"{m['quantite']} × {m['libelle']}" for m in p.get("moyens") or [])
            if p.get("moyens_engages"):
                moyens = f"{moyens}. Précision : {p['moyens_engages']}" if moyens else p["moyens_engages"]
            if moyens:
                _ligne(pdf, f"Moyens {qui}", moyens)
            for b in p.get("besoins_modules") or []:
                texte = " ; ".join(b.get("missions") or [])
                if b.get("precision"):
                    texte = f"{texte}. Précision : {b['precision']}" if texte else b["precision"]
                _ligne(pdf, f"Besoin {qui}", f"Module {b['module_numero']} ({b['module_nom']}) : {texte}")
            if p.get("besoins"):
                _ligne(pdf, f"Besoins {qui}", p["besoins"])

    # L3 : évacuations non faites signalées par la Protection civile (absentes des rapports levés avant).
    anomalies = contenu.get("anomalies_evacuation")
    if anomalies:
        _section(pdf, f"{numero}. Évacuations non faites signalées")
        numero += 1
        _tableau(
            pdf, ["Évacuation", "Signalement", "Motif", "Le", "Traitement"],
            [
                [a["evacuation"], f"{a['nature']} ({a['territoire']})" if a.get("territoire") else a["nature"], a["motif"],
                 _date(a["signalee_le"]), f"{a['traitement']} ({_date(a['traitee_le'])})" if a.get("traitee_le")
                 else "Non traitée"]
                for a in anomalies
            ],
            [24, 44, 44, 28, 40],
        )
    # L4 (tâche C) : registre des réquisitions (absent des rapports levés avant : la section n'apparaît alors pas).
    requisitions = contenu.get("requisitions")
    if requisitions is not None:
        _section(pdf, f"{numero}. Réquisitions ({len(requisitions)})")
        numero += 1
        _tableau(
            pdf, ["Réquisitionné", "Qté", "Propriétaire", "Arrêté", "Du", "Au (prévu)", "Restitué le"],
            [
                [f"{r['categorie_libelle']} : {r['designation']}", r["quantite"], r["proprietaire"], r["reference_arrete"],
                 _date(r["debut"])[:10], _date(r["fin_prevue"])[:10],
                 _date(r["restitue_le"])[:10] if r.get("restitue_le") else "non restitué"]
                for r in requisitions
            ],
            [44, 10, 32, 24, 20, 22, 28],
        )
        for r in requisitions:
            qui = f"{r['categorie_libelle']} : {r['designation']}"
            _ligne(pdf, "Motif", f"{qui} - {r['motif']}")
            if r.get("restitue_le"):
                etat = r.get("etat_retour") or "-"
                if r.get("etat_retour_precision"):
                    etat = f"{etat} ({r['etat_retour_precision']})"
                _ligne(pdf, "État au retour", f"{qui} - {etat}")
    # Suite, tâche 8 : décisions des PCF (absent des rapports levés avant : la section n'apparaît alors pas).
    decisions = contenu.get("decisions_pcf")
    if decisions is not None:
        _section(pdf, f"{numero}. Décisions des PCF ({len(decisions)})")
        numero += 1
        _tableau(
            pdf, ["Le", "Décidé par", "Motif", "Modules concernés"],
            [[_date(dc["date"]), dc["fonction"], dc["motif"], ", ".join(str(n) for n in dc["modules"])]
             for dc in decisions],
            [30, 60, 60, 30],
        )
        for dc in decisions:
            if dc.get("precision"):
                _ligne(pdf, f"{_date(dc['date'])} - M{dc['module']}", f"{dc['motif']} : {dc['precision']}")
    # L5 : suivi des mesures de relèvement (absent si le plan n'est pas passé en relèvement).
    releve = contenu.get("releve")
    if releve:
        _section(pdf, f"{numero}. Mesures de relèvement")
        numero += 1
        _tableau(
            pdf, ["Mesure", "Module", "État", "Mise à jour"],
            [[m["libelle"], f"M{s['numero']} {s['nom']}", s["etat_libelle"], _date(s.get("maj_le"))]
             for m in releve for s in m["modules"]],
            [70, 52, 26, 32],
        )
        for m in releve:
            for s in m["modules"]:
                if s.get("commentaire"):
                    _ligne(pdf, f"M{s['numero']} - {m['libelle']}", s["commentaire"])

    # Suite, tâche 13 : suivi en direct, résumé par module (les positions ne figurent jamais dans le rapport ; elles
    # sont supprimées 30 jours après la levée).
    suivi = contenu.get("suivi_gps")
    if suivi:
        _section(pdf, f"{numero}. Suivi en direct (résumé par module)")
        numero += 1
        _tableau(
            pdf, ["Module", "PCO", "PCF", "Agents", "Positions", "Du", "Au"],
            [[f"M{s['numero']} {s['nom']}" if s.get("numero") else "-", s["pco"], s["pcf"], s["agents"],
              s["positions"], _date(s.get("debut")), _date(s.get("fin"))]
             for s in suivi],
            [52, 12, 12, 16, 20, 34, 34],
        )
        _ligne(pdf, "Conservation", "Positions supprimées 30 jours après la levée (choix de l'application).")

    # Rapport général : comptes rendus des PCF des modules engagés, phase par phase (urgence, relèvement).
    if comptes_rendus:
        remis = sum(1 for c in comptes_rendus if c["etat"] == "remis")
        _section(pdf, f"{numero}. Comptes rendus des modules ({remis}/{len(comptes_rendus)} remis)")
        phase_courante = None
        for c in comptes_rendus:
            if c.get("phase_libelle") and c["phase_libelle"] != phase_courante:
                phase_courante = c["phase_libelle"]
                pdf.set_font("Helvetica", "B", 11)
                pdf.multi_cell(0, 7, latin1(f"Phase : {phase_courante}"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "B", 10)
            etat = "remis" if c["etat"] == "remis" else "en attente"
            # Le vrai titre du PCF accompagne son nom (sauf s'il le porte déjà, comme les comptes de démonstration).
            qui, titre = c.get("redacteur") or "sans PCF", c.get("autorite") or ""
            if titre and not qui.startswith(titre):
                qui = f"{titre}, PCF : {qui}"
            pdf.multi_cell(0, 6, latin1(f"Module {c['module_numero']} - {c['module_nom']} ({etat}, {qui})"),
                           new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 10)
            for libelle, cle in (("Actions menées", "actions"), ("Ressources humaines", "ressources_humaines"),
                                 ("Moyens matériels", "moyens_materiels"), ("Bilan", "bilan"), ("Difficultés", "difficultes")):
                if c.get(cle):
                    _ligne(pdf, libelle, c[cle])
            pdf.ln(1)
    return bytes(pdf.output())
