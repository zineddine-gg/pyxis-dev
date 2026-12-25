// Cas d'usage de la chaîne ORSEC, par acteur : référentiel, interventions (modules), tâches et appels
// (agents), demandes et plans (autorités), paramétrage (administrateur).

import {
  adminApi,
  agentApi,
  demandesApi,
  interventionsApi,
  moyensApi,
  plansApi,
  referentielApi,
} from "../data/orsecApi";
import type {
  Cloture,
  Demande,
  DemandeRenforts,
  EtatAffectation,
  EtatMission,
  EtatMoyen,
  MotifRejetRenfort,
  NiveauAlerte,
  Parametres,
  Phase,
  Plan,
  TypeMoyen,
  GravitePlan,
  MotifGravite,
  MotifBannissement,
} from "../domain/orsec";
import type { EvacuationIn } from "../domain/evacuation";
import { executer, useLiveGardee } from "./horsLigne";
import { announce, useLiveAsync } from "./live";
import { useAsync } from "./useAsync";

/* ---------- Référentiel ---------- */

export const useReferentiel = () => useAsync(() => referentielApi.get(), []);
export const useTerritoires = (type?: string) => useLiveAsync(() => referentielApi.territoires(type), [type]);
export const useOrganismes = (moduleId?: number) => useLiveAsync(() => referentielApi.organismes(moduleId), [moduleId]);

/* ---------- Interventions (PCO, PCF ; autorités en lecture) ---------- */

export const useInterventions = (actives = false) => useLiveAsync(() => interventionsApi.list(actives), [actives]);
export const useIntervention = (id: number | null) =>
  useLiveAsync(() => (id ? interventionsApi.get(id) : Promise.resolve(null)), [id]);
export const useAgentsModule = () => useLiveAsync(() => interventionsApi.moduleAgents(), []);

export const interventionActions = {
  lancer: (signalementId: number, agents: number[]) => interventionsApi.launch(signalementId, agents).then(announce),
  affecter: (id: number, agents: number[]) => interventionsApi.assign(id, agents).then(announce),
  /** PCO : la situation échappe au module, le PCF est prévenu. */
  horsControle: (id: number, motif: string) => interventionsApi.outOfControl(id, motif).then(announce),
  /** PCF : demande au président de l'APC de déclencher le plan communal. */
  demanderPlan: (id: number, motif: string) => interventionsApi.requestPlan(id, motif).then(announce),
  demanderEscalade: (id: number, motif: string) => interventionsApi.requestEscalation(id, motif).then(announce),
  cloturer: (id: number, cloture?: Cloture) => interventionsApi.close(id, cloture).then(announce),
};

/* ---------- Renforts de la Protection civile (OC-11) ---------- */

/** Modules que la Protection civile peut demander, avec leurs suggestions (chargées à l'ouverture de l'écran). */
export const useOptionsRenfort = (interventionId: number) =>
  useAsync(() => interventionsApi.renfortOptions(interventionId), [interventionId]);
/** Demandes adressées au module du PCO (la Protection civile n'en reçoit pas). */
export const useRenfortsRecus = (enabled = true) =>
  useLiveAsync(() => (enabled ? interventionsApi.renfortsRecus() : Promise.resolve([])), [enabled]);

/** L1 : renforts demandés par le PCO, à valider par ce PCF (liste vide pour les autres comptes). */
export const useRenfortsAValider = (enabled = true) =>
  useLiveAsync(() => (enabled ? interventionsApi.renfortsAValider() : Promise.resolve([])), [enabled]);

export const renfortActions = {
  demander: (interventionId: number, demande: DemandeRenforts) => interventionsApi.askRenforts(interventionId, demande).then(announce),
  accepter: (id: number, agents: number[]) => interventionsApi.acceptRenfort(id, agents).then(announce),
  refuser: (id: number, motif: string) => interventionsApi.refuseRenfort(id, motif).then(announce),
  /** L1 : le PCF transmet la demande de son PCO au module demandé, ou la refuse avec un motif prédéfini. */
  valider: (id: number) => interventionsApi.validateRenfort(id).then(announce),
  rejeter: (id: number, motif: MotifRejetRenfort, precision: string) =>
    interventionsApi.rejectRenfort(id, motif, precision).then(announce),
};

/* ---------- Agent : tâches et appels ---------- */

// Gardées sur le téléphone de l'agent : consultables sans réseau (BF22).
export const useTaches = () => useLiveGardee("taches", () => agentApi.tasks(), []);
export const useAppels = () => useLiveGardee("appels", () => agentApi.calls(), []);

/** Actions de l'agent : envoyées tout de suite, ou mises en file sans réseau (`differe`). */
export const agentActions = {
  majTache: (id: number, changes: { etat?: EtatAffectation; compte_rendu?: string }, libelle: string) =>
    executer("tache", id, changes, libelle),
  /** Mission d'un renfort, gardée sur le téléphone s'il n'y a pas de réseau. */
  majMission: (id: number, etat: EtatMission, libelle: string) => executer("mission", id, { etat }, libelle),
  /** Le message radio : l'agent prévient son PCO. */
  alerterPco: (id: number, niveau: NiveauAlerte, message: string, libelle: string) =>
    executer("alerte", id, { niveau, message }, libelle),
  confirmerAppel: (id: number, libelle: string) => executer("appel_confirmer", id, {}, libelle),
  declinerAppel: (id: number, libelle: string) => executer("appel_decliner", id, {}, libelle),
};

/* ---------- Plans et demandes (autorités ; rôles de module en lecture) ---------- */

export const usePlansActifs = () => useLiveAsync(() => plansApi.actifs(), []);
export const usePlans = (etat?: "declenche" | "leve") => useLiveAsync(() => plansApi.list(etat), [etat]);
export const usePlan = (id: number | null) => useLiveAsync(() => (id ? plansApi.get(id) : Promise.resolve(null)), [id]);
export const useEffectifs = (id: number | null) =>
  useLiveAsync(() => (id ? plansApi.staffing(id) : Promise.resolve(null)), [id]);
export const useTableauSituation = (id: number | null) =>
  useLiveAsync(() => (id ? plansApi.tableauSituation(id) : Promise.resolve(null)), [id]);
export const useAlertesTerritoires = () => useLiveAsync(() => plansApi.alertes(), []);
export const useDemandes = (etat?: Demande["etat"]) => useLiveAsync(() => demandesApi.list(etat), [etat]);
/** Espace du plan (17/12) : plans actifs, chargés seulement si le compte les lit (sinon le serveur refuserait). */
export const usePlansActifsSi = (actif: boolean) =>
  useLiveAsync(() => (actif ? plansApi.actifs() : Promise.resolve([] as Plan[])), [actif]);
/** Menu hors plan (17/12) : demandes de déclenchement qui attendent ce compte ; le bouton « Demandes » n'apparaît
 *  que s'il y en a. */
export const useDemandesEnAttenteSi = (actif: boolean) =>
  useLiveAsync(
    () => (actif ? demandesApi.list("en_attente").then((ds) => ds.filter((d) => d.peut_traiter)) : Promise.resolve([] as Demande[])),
    [actif],
  );

/** Bandeau du citoyen : plan ou alerte sur sa commune, et consignes. */
export const useSituation = (enabled: boolean) =>
  useLiveAsync(() => (enabled ? plansApi.situation() : Promise.resolve(null)), [enabled]);

export const planActions = {
  declencher: (typeCode: string, motif: string, exercice = false, gravite?: GravitePlan, evacuation?: EvacuationIn | null) =>
    plansApi.trigger(typeCode, motif, exercice, gravite, evacuation).then(announce),
  changerGravite: (id: number, gravite: GravitePlan, motif: MotifGravite, precision = "") =>
    plansApi.gravite(id, gravite, motif, precision).then(announce),
  changerPhase: (id: number, phase: Phase) => plansApi.phase(id, phase).then(announce),
  lever: (id: number, motif: string) => plansApi.lift(id, motif).then(announce),
  traiterDemande: (id: number, accepter: boolean, motif?: string, gravite?: GravitePlan, evacuation?: EvacuationIn | null) =>
    demandesApi.process(id, accepter, motif, gravite, evacuation).then(announce),
  demanderNiveauSuperieur: (motif: string, typeCode?: string) => demandesApi.requestUpper(motif, typeCode).then(announce),
};

/* ---------- Administration ---------- */

export const useVoisinages = () => useLiveAsync(() => adminApi.voisinages(), []);
export const useModulesAdmin = () => useLiveAsync(() => adminApi.modules(), []);
export const useTypesAdmin = () => useLiveAsync(() => adminApi.types(), []);
export const useParametres = () => useLiveAsync(() => adminApi.parametres(), []);
/** Historique des signalements de la wilaya de l'administrateur. */
export const useHistorique = (statut?: string) => useLiveAsync(() => adminApi.historique(statut), [statut]);

/** Auteurs de fausses alertes volontaires à bannir ou à ignorer (25/12). */
export const useFauxSignalements = () => useLiveAsync(() => adminApi.fauxSignalements(), []);

export const adminActions = {
  creerTerritoire: (input: Parameters<typeof adminApi.createTerritoire>[0]) => adminApi.createTerritoire(input).then(announce),
  ajouterVoisinage: (a: number, b: number) => adminApi.addVoisinage(a, b).then(announce),
  retirerVoisinage: (id: number) => adminApi.removeVoisinage(id).then(announce),
  modifierModule: (id: number, changes: { nom?: string; nom_arabe?: string }) => adminApi.updateModule(id, changes).then(announce),
  creerOrganisme: (input: { nom: string; sigle: string; module_id: number }) => adminApi.createOrganisme(input).then(announce),
  basculerOrganisme: (id: number, actif: boolean) => adminApi.updateOrganisme(id, { actif }).then(announce),
  modifierType: (code: string, changes: { libelle?: string; consignes?: string }) => adminApi.updateType(code, changes).then(announce),
  modifierParametres: (changes: Partial<Parametres>) => adminApi.updateParametres(changes).then(announce),
  /** Désactive le compte d'un citoyen qui abuse des signalements ; il ne peut plus se connecter. */
  bannir: (userId: number, motif: MotifBannissement, precision: string) =>
    adminApi.bannir(userId, motif, precision).then(announce),
  ignorerFaux: (userId: number) => adminApi.ignorerFaux(userId).then(announce),
  reactiver: (userId: number) => adminApi.reactiver(userId).then(announce),
};

/* ---------- Moyens matériels (PCO ; PCF et autorités en lecture) ---------- */

export const useMoyens = () => useLiveGardee("moyens", () => moyensApi.list(), []);

export const moyenActions = {
  ajouter: (input: { designation: string; type: TypeMoyen; quantite?: number }) => moyensApi.create(input).then(announce),
  changerEtat: (id: number, etat: EtatMoyen) => moyensApi.update(id, { etat }).then(announce),
  controler: (id: number, input: { controle_le?: string; etat?: EtatMoyen }) => moyensApi.controler(id, input).then(announce),
};
