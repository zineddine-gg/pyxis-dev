// Suite 3, tâche 20 : textes fixes du canevas ORSEC 2022 (references/canevas/), copiés mot pour mot dans canevas.json.
// backend/tests/test_suite3_canevas.py vérifie que chaque texte du fichier se retrouve dans le canevas du niveau.
import donnees from "./canevas.json";
import type { NiveauCanevas } from "./canevasPagination";
import { estVide, type Fiche, type Personne } from "./redaction";

export type ParNiveau<T> = { commune: T; wilaya: T };
export type FonctionCanevas = [string, string];
export type EtapeFonctions = { titre: string; fonctions: ParNiveau<FonctionCanevas[]> };
export type TableauReserve = { titre: string; colonnes: string[] };

export type Canevas = {
  note_importante: { titre: string; texte: ParNiveau<string> };
  fiche03: {
    colonnes_personne: string[];
    groupe_responsable: string;
    groupe_suppleant: string;
    colonne_modules: string;
    notes_releve: ParNiveau<string[]>;
  };
  /** Suite 13, tâche 99 : mise en alerte (4.ب-1), déclenchement (4.ب-2) et levée (4.ج) du plan, texte de chaque niveau. */
  fiche04: {
    titre_b: ParNiveau<string>;
    b1: { titre: string; intro: ParNiveau<string>; cas: ParNiveau<string[]>; informer: ParNiveau<string[]>;
      intro_actions: ParNiveau<string>; actions: ParNiveau<string[]> };
    b2: { titre: string; intro: ParNiveau<string>; cas: ParNiveau<string[]>; intro_actions: ParNiveau<string>;
      actions: ParNiveau<string[]> };
    c: { titre: ParNiveau<string>; paragraphes: ParNiveau<string[]> };
  };
  /** Suite 13, tâche 99 : organismes du PCF de wilaya, par numéro de module (6.أ-1). */
  fiche06: { organismes: { commune: null; wilaya: Record<string, string[]> } };
  fiche07: {
    a1: { titre: string; intro: ParNiveau<string>; actions: ParNiveau<string[]>; suite: ParNiveau<string>;
      choix: ParNiveau<string[]> };
    a2: { titre: string; intro: string; actions: ParNiveau<string[]> };
    b: { paragraphe_1: string; paragraphe_2: ParNiveau<string>; liste_1: string[]; paragraphe_3: ParNiveau<string>;
      liste_2: string[] };
    c_titre: string;
    c1: EtapeFonctions;
    c2: EtapeFonctions;
    c3: EtapeFonctions;
  };
  fiche09: {
    titre_a: string;
    colonnes_a: string[];
    centres: { pcf: string; pco: string };
    postes: ["pcf" | "pco", string][];
    titre_b: string;
    colonnes_b: string[];
    roles_b: string[];
    titre_c: string;
    titre_c1: string;
    titre_c2: string;
    colonnes_c1: string[];
    colonnes_c2: string[];
    cle: string;
    titre_d: string;
    titre_r: string;
    texte_r: string;
    note_sans_releve: ParNiveau<string>;
    note_releve: ParNiveau<string>;
    modules_releve: number[];
    phase_urgence: string;
    phase_releve: string;
  };
  reserves: { commune: null; wilaya: { titre: string; tableaux: TableauReserve[] } };
  approbation: {
    titre: string;
    pieces: ParNiveau<string[]>;
    visa: { titre: string; colonnes: string[] };
    mise_a_jour: { titre: string; colonnes: string[] };
  };
  annexes: { titre: string; comprend: ParNiveau<string[]>; a: ParNiveau<string>; b: string };
};

export const CANEVAS = donnees as unknown as Canevas;

/** Case vide du canevas. */
export const VIDE = "……";

export function selon<T>(valeur: ParNiveau<T>, niveau: NiveauCanevas): T {
  return valeur[niveau];
}

const normPoste = (texte: string) =>
  texte.replace(/[ً-ْـ\s.:]/g, "").replace(/[إأآ]/g, "ا").replace(/ة/g, "ه");

/** Fiche 09.أ : chaque personne de la fiche du module placée sur une ligne du canevas (24 postes).
 *
 * Choix de l'application (la fiche du module ne dit pas le poste) : le responsable va sur « مسؤول المقياس », les deux
 * premiers suppléants sur « المستخلف 1 / 2 لمسؤول المقياس », un membre dont la fonction est le nom exact d'un poste
 * du canevas sur ce poste ; tous les autres sont listés à part, après le tableau. */
export function repartirMembres(fiche: Fiche | undefined): { postes: (Personne | null)[]; autres: Personne[] } {
  const postes: (Personne | null)[] = CANEVAS.fiche09.postes.map(() => null);
  const autres: Personne[] = [];
  if (!fiche) return { postes, autres };
  if (!estVide(fiche.responsable)) postes[0] = fiche.responsable;
  fiche.suppleants.filter((p) => !estVide(p)).forEach((p, i) => {
    if (i < 2) postes[i + 1] = p;
    else autres.push(p);
  });
  for (const p of fiche.membres.filter((x) => !estVide(x))) {
    const cle = normPoste(p.fonction ?? "");
    const i = cle
      ? CANEVAS.fiche09.postes.findIndex(([, label], j) => j >= 3 && postes[j] === null && normPoste(label) === cle)
      : -1;
    if (i >= 0) postes[i] = p;
    else autres.push(p);
  }
  return { postes, autres };
}

/** Libellés arabes des natures de catastrophe (le document du plan est toujours en arabe). */
export const TYPES_AR: Record<string, string> = {
  C1: "الزلازل والأخطار الجيولوجية",
  C2: "الفيضانات",
  C3: "الأخطار المناخية",
  C4: "حرائق الغابات",
  C5: "الأخطار الصناعية والطاقوية",
  C6: "الأخطار الإشعاعية والنووية",
  C7: "الأخطار المرتبطة بصحة الإنسان",
  C8: "الأخطار المرتبطة بصحة الحيوان والنبات",
  C9: "أشكال التلوث",
  C10: "التجمعات البشرية الكبرى",
};
