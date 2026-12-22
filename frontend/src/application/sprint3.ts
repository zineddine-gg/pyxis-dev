// Cas d'usage du sprint 3 : rapports de levée, rédaction du plan ORSEC, numéros d'urgence, dictée.

import {
  comptesRendusApi, demandesComptesApi, dicteeApi, inondationApi, redactionApi, rapportsApi, zonesRisqueApi, type FicheChanges,
} from "../data/sprint3Api";
import type { ActeScan, DemandeComptes, PersonneACreer } from "../domain/redaction";
import type { ZoneRisqueIn } from "../domain/risques";
import type { ChampCompteRendu } from "../domain/redaction";
import { useLiveGardee } from "./horsLigne";
import { announce, useLiveAsync } from "./live";
import { useAsync } from "./useAsync";

export const useRapports = () => useLiveAsync(() => rapportsApi.list(), []);
export const useRapport = (id: number | null) => useLiveAsync(() => (id ? rapportsApi.get(id) : Promise.resolve(null)), [id]);

export const noterTransmissionRapport = (id: number, jour: string) => rapportsApi.noterTransmission(id, jour).then(announce);

export const useComptesRendus = () => useLiveAsync(() => comptesRendusApi.list(), []);
export const compteRenduActions = {
  enregistrer: (id: number, data: Partial<Record<ChampCompteRendu, string>>) => comptesRendusApi.save(id, data).then(announce),
  remettre: (id: number, data: Partial<Record<ChampCompteRendu, string>>) => comptesRendusApi.remettre(id, data).then(announce),
};

export const usePlansOrsec = () => useLiveAsync(() => redactionApi.plans(), []);
export const usePlanOrsec = (id: number | null) => useLiveAsync(() => (id ? redactionApi.plan(id) : Promise.resolve(null)), [id]);
export const useControles = (id: number | null) => useLiveAsync(() => (id ? redactionApi.controles(id) : Promise.resolve(null)), [id]);
export const useFiche = (id: number | null) => useLiveAsync(() => (id ? redactionApi.fiche(id) : Promise.resolve(null)), [id]);
// Gardée sur le téléphone de l'agent : consultable sans réseau (BF22, D5).
export const useFichesMonModule = () => useLiveGardee("fiches", () => redactionApi.monModule(), []);

// Agents sans compte : le PCF demande leur création, l'administrateur de la wilaya la traite.
export const useDemandesComptes = (actif = true) =>
  useLiveAsync(() => (actif ? demandesComptesApi.list() : Promise.resolve([] as DemandeComptes[])), [actif]);
export const demandeComptesActions = {
  verifier: (ficheId: number, personnes: PersonneACreer[]) => redactionApi.comptesACreer(ficheId, personnes, false),
  envoyer: (ficheId: number, personnes: PersonneACreer[]) => redactionApi.comptesACreer(ficheId, personnes, true).then(announce),
  traiter: (id: number, creer: boolean, motif?: string) => demandesComptesApi.traiter(id, creer, motif).then(announce),
};

// Zones à risque : tous les comptes les consultent ; le secrétaire général les tient à jour.
export const useZonesRisque = (retirees = false) => useLiveAsync(() => zonesRisqueApi.list({ retirees }), [retirees]);
export const useTerritoiresGeres = () => useAsync(() => zonesRisqueApi.territoires(), []);
export const zoneActions = {
  creer: (data: ZoneRisqueIn) => zonesRisqueApi.creer(data).then(announce),
  modifier: (id: number, data: Partial<ZoneRisqueIn>) => zonesRisqueApi.modifier(id, data).then(announce),
  retirer: (id: number, motif: string) => zonesRisqueApi.retirer(id, motif).then(announce),
};
// Plan d'intervention inondation (DPC) : le référentiel ne change pas ; le suivi des démarches, si.
export const useReferentielInondation = () => useAsync(() => inondationApi.referentiel(), []);
export const usePlansInondation = () => useLiveAsync(() => inondationApi.plans(), []);
export const useSuiviInondation = (planId: number | null) =>
  useLiveAsync(() => (planId ? inondationApi.suivi(planId) : Promise.resolve(null)), [planId]);
export const inondationActions = {
  cocher: (planId: number, module: number, code: string, fait: boolean) =>
    inondationApi.cocher(planId, module, code, fait).then(announce),
};
// L'état de la dictée est demandé une fois pour toute la page (plusieurs champs dictables).
let etatDictee: ReturnType<typeof dicteeApi.etat> | null = null;
export const useEtatDictee = () =>
  useAsync(() => {
    etatDictee ??= dicteeApi.etat().catch((err) => {
      etatDictee = null;
      throw err;
    });
    return etatDictee;
  }, []);

/** Suite 13, tâche 100 : ce qui doit être prêt avant de soumettre le plan (décret 19-59, art. 9). */
export const usePreparation = (planId: number | null) =>
  useLiveAsync(() => (planId ? redactionApi.preparation(planId) : Promise.resolve(null)), [planId]);
export const preparationActions = {
  declarer: (id: number, declare: boolean) => redactionApi.declarerAucuneCatastrophe(id, declare).then(announce),
  synthese: (id: number, texte: string | null) => redactionApi.ecrireSynthese(id, texte).then(announce),
  joindre: (id: number, fichier: File) => redactionApi.joindreSynthese(id, fichier).then(announce),
  retirerPiece: (id: number) => redactionApi.retirerPieceSynthese(id).then(announce),
};

export const redactionActions = {
  ouvrir: (echeance: string | null, periode: "en_cours" | "prochaine" = "en_cours") =>
    redactionApi.ouvrir(echeance, periode).then(announce),
  relancer: (id: number, message: string, moduleIds?: number[]) => redactionApi.relancer(id, message, moduleIds).then(announce),
  soumettre: (id: number) => redactionApi.soumettre(id).then(announce),
  decider: (id: number, approuver: boolean, arrete?: string, motif?: string, deliberation?: { numero: string; date: string }) =>
    redactionApi.decider(id, approuver, arrete, motif, deliberation).then(announce),
  deposerScan: (id: number, quoi: "plan" | "visa", fichier: File) => redactionApi.deposerScan(id, quoi, fichier).then(announce),
  viser: (id: number) => redactionApi.viser(id).then(announce),
  // Complément de la tâche 51 : actes signés joints, visa du secrétariat du plan.
  deposerScanActe: (id: number, quoi: ActeScan, fichier: File) => redactionApi.deposerScanActe(id, quoi, fichier).then(announce),
  viserSecretariat: (id: number) => redactionApi.viserSecretariat(id).then(announce),
  modifier: (id: number, changes: FicheChanges) => redactionApi.modifier(id, changes).then(announce),
  remettre: (id: number) => redactionApi.remettre(id).then(announce),
  designer: (id: number, redacteurId: number) => redactionApi.affecter(id, redacteurId).then(announce),
  revoir: (id: number, valider: boolean, commentaire?: string) => redactionApi.revoir(id, valider, commentaire).then(announce),
  importer: (id: number, fichier: File) => redactionApi.importer(id, fichier),
  appliquer: (importId: number, remplacer: boolean) => redactionApi.appliquer(importId, remplacer).then(announce),
};
