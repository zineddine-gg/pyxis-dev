// Couleur des badges d'état des fiches de module et des demandes de comptes, et liste CSV des comptes à créer.
// Sortis des écrans (FicheModulePage, DemandeComptes) pour qu'ils n'exportent que des composants (suite, tâche 11).

import type { DemandeComptes, Fiche, PersonneACreer } from "../../domain/redaction";
import type { Tone } from "./ui";

export const ETAT_FICHE_TONE: Record<Fiche["etat"], Tone> = { a_remplir: "warning", remise: "info", a_corriger: "danger", validee: "success" };

export const ETAT_DEMANDE_TONE: Record<DemandeComptes["etat"], Tone> = { en_attente: "warning", traitee: "success", refusee: "danger" };

export function csvComptes(lignes: PersonneACreer[], module?: number): (string | number | null | undefined)[][] {
  return [
    ["nom", "prenom", "email", "fonction", "categorie", "telephone", "telephone2", "commune", "module"],
    ...lignes.map((l) => [l.nom, l.prenom, l.email, l.fonction, l.categorie, l.telephone, l.telephone2, l.commune, module]),
  ];
}
