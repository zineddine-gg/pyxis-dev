// Suite 9, tâche 65 : la note d'un exercice, calculée par des règles côté serveur (exercices/notation.py). L'IA ne la
// calcule pas et ne la change pas ; elle écrit seulement, une fois l'exercice terminé, une relecture. Les poids et
// les délais de référence sont des choix de l'application, réglables par l'administrateur.

export type Perte = { points: number; fr: string; ar: string; attendu: string };
export type Critere = {
  code: string; fr: string; ar: string; max: number; points: number; pertes: Perte[]; note_fr: string; note_ar: string;
};
export type ActionNonComptee = { code: string; fr: string; ar: string };
export type NoteModule = {
  module: number; fr: string; ar: string; phases: string[]; note: number; sur: number; criteres: Critere[];
  non_comptes: ActionNonComptee[]; faites: string[]; manquantes: string[];
};
export type EtapeChaine = {
  code: string; fr: string; ar: string; minutes: number | null; reference: number; points: number; max: number;
};
export type NoteChaine = { note: number; sur: number; etapes: EtapeChaine[]; pertes: Perte[] };
export type NoteAutorite = { note: number; sur: number; criteres: Critere[]; non_comptes: ActionNonComptee[] };
export type NoteGlobale = {
  global: { note: number; sur: number; chaine: number; modules: number; autorite: number };
  poids: Record<string, number>;
  plan_declenche: boolean;
  releve: boolean;
};
export type Constat = {
  code: string; module: number | null; phase: string; fr: string; ar: string; fait: boolean | null; le: string | null;
};
export type Bilan = {
  exercice_id: number;
  portee: "tout" | "module";
  module: number | null;
  version: string;
  calculee_le: string | null;
  global: NoteGlobale | null;
  chaine: NoteChaine | null;
  autorite: NoteAutorite | null;
  modules: NoteModule[];
  chronologie: { date: string; action: string; titre_fr: string; titre_ar: string; acteur: string | null }[];
  commentaire_fr: string;
  commentaire_ar: string;
  relecture_ia: { calcul_id: number; langue: string; fin_le: string | null; constats: { type: string; texte: string }[] } | null;
  constats: Constat[];
  pilote: boolean;
};
export type NoteDeMonModule = {
  exercice_id: number; type_code: string; type_libelle: string; territoire: string; date_prevue: string;
  termine_le: string | null; module: number; note: number; detail: NoteModule;
};

/** Ton d'une note sur 20 (choix de l'application) : 14 et plus bien, 10 à 14 moyen, en dessous faible. */
export function tonNote(note: number): "success" | "warning" | "danger" {
  return note >= 14 ? "success" : note >= 10 ? "warning" : "danger";
}

/** Texte dans la langue de l'écran (le serveur envoie le français et l'arabe). */
export function selon(lang: string, fr: string, ar: string): string {
  return lang === "ar" ? ar || fr : fr;
}
