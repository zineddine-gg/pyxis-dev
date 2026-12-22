"""Mise en page des PDF du serveur (fpdf2) : rapport de levée, mise en alerte, point au niveau supérieur, export du plan.

Suite 13, tâche 98 : l'arabe s'écrit comme le français. Une seule police libre couvre les deux écritures (DejaVu Sans,
dossier « polices », licence à côté) ; uharfbuzz lie les lettres arabes et fpdf2 remet chaque ligne dans le bon sens,
textes mêlant arabe, français et chiffres compris. Un texte qui commence en arabe est aligné à droite, partout
(lignes, paragraphes, cases de tableau) : les documents n'ont rien à demander, tout se passe dans « _Pdf »."""

from __future__ import annotations

import unicodedata
from datetime import datetime
from pathlib import Path

from fpdf import FPDF
from fpdf.bidi import BidiParagraph
from fpdf.enums import TextDirection
from fpdf.fonts import FontFace

POLICES = Path(__file__).with_name("polices")
_FAMILLE = "DejaVu"
# DejaVu Sans est plus large que l'ancienne police (Helvetica) : même encombrement avec un corps un peu plus petit.
_ECHELLE = 0.88
# Une case de tableau plus haute qu'une page ferait échouer tout le document : au-delà, le texte est coupé (« … »).
_LIGNES_MAX_CASE = 35


def texte_pdf(texte: object) -> str:
    """Le texte tel qu'il est écrit, sans les caractères de commande invisibles (tabulation comprise)."""
    s = "" if texte is None else str(texte)
    s = s.replace("\r\n", "\n").replace("\t", " ")
    return "".join(c for c in s if c == "\n" or unicodedata.category(c) != "Cc")


# Ancien nom (avant la tâche 98, le texte était ramené en latin-1 et l'arabe devenait « ? ») : gardé pour les documents
# de « plans/ », qui l'importent.
latin1 = texte_pdf


def de_droite_a_gauche(phrase: str) -> bool:
    """Vrai si la première lettre du texte est arabe : c'est elle qui donne le sens de la ligne (règle Unicode)."""
    for c in phrase:
        sens = unicodedata.bidirectional(c)
        if sens in ("R", "AL"):
            return True
        if sens == "L":
            return False
    return False


def _cote(phrase: str) -> str:
    return "R" if de_droite_a_gauche(phrase) else "L"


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


# Marques invisibles : « gauche à droite » ; début et fin d’un morceau isolé « droite à gauche ».
_GD, _DEBUT_DG, _FIN_DG = "\u200e", "\u2067", "\u2069"


def _niveaux(phrase: str) -> list[tuple[str, int]]:
    """Chaque caractère et son niveau (algorithme Unicode) : 0 français, 1 arabe, 2 nombre à l'intérieur de l'arabe."""
    lettres = BidiParagraph(phrase, TextDirection.LTR, preserve_bn_chars=True).get_characters_with_embedding_level()
    return [(lettre.character, lettre.embedding_level) for lettre in lettres]


def _remettre_en_ordre(ligne: list[tuple[str, int]]) -> str:
    """Ligne française qui contient de l'arabe avec un nombre (« Accès par الطريق رقم 26 puis… ») : fpdf2 laisse le nombre
    à droite de l'arabe, alors qu'il se lit à sa gauche. Les morceaux sont remis dans l'ordre où ils se voient (règle
    L2), avec des marques invisibles pour qu'ils n'en bougent plus."""
    morceaux: list[tuple[int, str]] = []
    for lettre, niveau in ligne:
        if morceaux and morceaux[-1][0] == niveau:
            morceaux[-1] = (niveau, morceaux[-1][1] + lettre)
        else:
            morceaux.append((niveau, lettre))
    sortie, arabe = [], []
    for niveau, texte in [*morceaux, (0, "")]:
        if niveau:
            debut, fin = (_DEBUT_DG, _FIN_DG) if niveau % 2 else (_GD, _GD)
            arabe.insert(0, f"{debut}{texte}{fin}")
        else:
            sortie += [*arabe, _GD if arabe else "", texte]
            arabe = []
    return "".join(sortie)


def _nombre_dans_l_arabe(phrase: str) -> bool:
    """Seul cas à remettre en ordre : une ligne arabe est déjà bien placée par fpdf2, nombres et français compris."""
    return (not de_droite_a_gauche(phrase) and any(unicodedata.bidirectional(c) in ("R", "AL") for c in phrase)
            and any(niveau >= 2 for _, niveau in _niveaux(phrase)))


def _lignes_en_ordre(phrase: str, lignes: list[str]) -> str:
    """Les lignes coupées par fpdf2, chacune remise en ordre. Les niveaux se calculent sur le texte entier : un morceau
    arabe peut continuer d'une ligne à l'autre."""
    niveaux, place, sortie = _niveaux(phrase), 0, []
    for ligne in lignes:
        lettres = []
        for lettre in ligne:
            while place < len(niveaux) and niveaux[place][0] != lettre:
                place += 1  # espace retirée à la coupure
            lettres.append((lettre, niveaux[place][1] if place < len(niveaux) else 0))
            place += 1
        sortie.append(_remettre_en_ordre(lettres))
    return "\n".join(sortie)


class _Pdf(FPDF):
    titre = ""
    _mise_en_lignes = False

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.add_font(_FAMILLE, "", POLICES / "DejaVuSans.ttf")
        self.add_font(_FAMILLE, "B", POLICES / "DejaVuSans-Bold.ttf")
        self.set_text_shaping(True)

    def set_font(self, family=None, style="", size=0) -> None:  # noqa: ANN001 (signature de fpdf2)
        """La police du dépôt à la place de « Helvetica », demandée par les documents. fpdf2 rappelle cette fonction
        lui-même (nouvelle page, tableau) avec la police déjà choisie : il n'y a alors rien à changer."""
        if family and family.lower() != _FAMILLE.lower():
            family, style, size = _FAMILLE, "B" if "B" in style else "", size * _ECHELLE
        super().set_font(family, style, size)

    def cell(self, w=None, h=None, text="", *args, **kwargs):  # noqa: ANN001, ANN002, ANN003, ANN201
        """Une ligne : à droite si le texte est arabe ; sur plusieurs lignes si elle dépasse la largeur de la page."""
        if w == 0 and not args and self.get_string_width(text) > self.epw - 2 * self.c_margin:
            return self.multi_cell(w, h, text, **kwargs)
        if text and "align" not in kwargs:
            kwargs["align"] = _cote(text)
        if text and _nombre_dans_l_arabe(text):
            text = _remettre_en_ordre(_niveaux(text))
        return super().cell(w, h, text, *args, **kwargs)

    def multi_cell(self, w, h=None, text="", *args, **kwargs):  # noqa: ANN001, ANN002, ANN003, ANN201
        if "align" not in kwargs:
            kwargs["align"] = _cote(text)
        # fpdf2 rappelle multi_cell pour calculer les lignes : ce second passage garde le texte tel quel.
        if not self._mise_en_lignes and _nombre_dans_l_arabe(text):
            self._mise_en_lignes = True
            try:
                lignes = super().multi_cell(w, h, text, dry_run=True, output="LINES")
            finally:
                self._mise_en_lignes = False
            text = _lignes_en_ordre(text, lignes)
        return super().multi_cell(w, h, text, *args, **kwargs)

    def header(self) -> None:
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(120, 120, 120)
        self.cell(0, 6, texte_pdf("CADM - Plan ORSEC - " + self.titre), new_x="LMARGIN", new_y="NEXT")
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
    pdf.cell(0, 8, texte_pdf(titre), fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    pdf.set_font("Helvetica", "", 10)


_NON_ATTRIBUEE = {"numero": None, "nom": "", "etat_libelle": "-", "maj_le": None}


def _ligne(pdf: FPDF, libelle: str, valeur: object) -> None:
    pdf.set_font("Helvetica", "B", 10)
    libelle = texte_pdf(libelle)
    if pdf.get_string_width(libelle) > 53 or "\n" in libelle:
        # Libellé trop long pour sa colonne : sur sa propre ligne, la valeur en dessous (sinon les deux se chevauchent).
        pdf.multi_cell(0, 6, libelle, new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(pdf.l_margin + 55)
    else:
        pdf.cell(55, 6, libelle)
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(0, 6, texte_pdf(valeur if valeur not in (None, "") else "-"), new_x="LMARGIN", new_y="NEXT")


def _case(pdf: FPDF, valeur: object, largeur: float) -> str:
    texte = texte_pdf(valeur)
    if len(texte) <= _LIGNES_MAX_CASE:
        return texte
    lignes = pdf.multi_cell(largeur, text=texte, dry_run=True, output="LINES")
    if len(lignes) <= _LIGNES_MAX_CASE:
        return texte
    return " ".join(lignes[:_LIGNES_MAX_CASE]) + "…"


def _tableau(pdf: FPDF, entetes: list[str], lignes: list[list[object]], largeurs: list[int]) -> None:
    """Tableau à bordures sur toute la largeur (« largeurs » donne les proportions) : retour à la ligne dans les cases,
    arabe à droite, en-têtes répétés à chaque page."""
    echelle = pdf.epw / sum(largeurs)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_fill_color(255, 255, 255)  # sinon les cases prennent le fond du titre de la section
    with pdf.table(
        width=pdf.epw, col_widths=largeurs, align="LEFT", line_height=4.6, padding=(0.7, 0),
        headings_style=FontFace(emphasis="BOLD", size_pt=7.2, fill_color=(247, 245, 243)), text_align="LEFT", v_align="TOP",
    ) as tableau:
        for ligne in [entetes, *lignes]:
            rangee = tableau.row()
            for valeur, largeur in zip(ligne, largeurs, strict=True):
                texte = _case(pdf, valeur, largeur * echelle)
                rangee.cell(texte, align=_cote(texte))
        if not lignes:
            tableau.row().cell("Aucun.", colspan=len(largeurs))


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
    pdf.multi_cell(0, 9, texte_pdf(f"{exercice}Rapport de levée - {plan.get('libelle', '')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, texte_pdf(f"Destinataire : {contenu.get('destinataire', '-')} (décret n° 19-59, art. 48)"), new_x="LMARGIN", new_y="NEXT")
    if transmission:
        pdf.multi_cell(0, 6, texte_pdf(transmission), new_x="LMARGIN", new_y="NEXT")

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
        texte_pdf(f"Agents appelés : {effectifs.get('appeles', 0)} - présents : {effectifs.get('confirmes', 0)} - "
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
            pdf.cell(0, 6, texte_pdf(f"- {p['reference']} {p['libelle']} ({p['etat']})"), new_x="LMARGIN", new_y="NEXT")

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
            [[m["libelle"], f"M{s['numero']} {s['nom']}" if s["numero"] else "Non attribuée", s["etat_libelle"], _date(s.get("maj_le"))]
             # Suite 13, tâche 104 : une mesure que personne n'a suivie reste au rapport.
             for m in releve for s in (m["modules"] or [_NON_ATTRIBUEE])],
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
                pdf.multi_cell(0, 7, texte_pdf(f"Phase : {phase_courante}"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "B", 10)
            etat = "remis" if c["etat"] == "remis" else "en attente"
            # Le vrai titre du PCF accompagne son nom (sauf s'il le porte déjà, comme les comptes de démonstration).
            qui, titre = c.get("redacteur") or "sans PCF", c.get("autorite") or ""
            if titre and not qui.startswith(titre):
                qui = f"{titre}, PCF : {qui}"
            pdf.multi_cell(0, 6, texte_pdf(f"Module {c['module_numero']} - {c['module_nom']} ({etat}, {qui})"),
                           new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 10)
            for libelle, cle in (("Actions menées", "actions"), ("Ressources humaines", "ressources_humaines"),
                                 ("Moyens matériels", "moyens_materiels"), ("Bilan", "bilan"), ("Difficultés", "difficultes")):
                if c.get(cle):
                    _ligne(pdf, libelle, c[cle])
            pdf.ln(1)
    return bytes(pdf.output())
