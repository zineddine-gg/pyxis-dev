// Suite 6, tâches 43 et 44 : conseils de l'IA (aide à la décision). La demande part dans la file du serveur (202) ;
// l'étape du calcul arrive par un flux SSE lu avec fetch (le jeton reste dans l'en-tête, jamais dans l'adresse).
// Rien ici ne change une donnée du plan : on demande, on lit, on arrête, on donne son avis.
import { API_URL } from "../config";
import { lireEvenements } from "./fluxNotifications";
import { request, tokenStore } from "./http";

export type CasConseil =
  | "evacuation"
  | "premiere_heure"
  | "oublis"
  | "et_si"
  | "point_situation"
  | "apres_levee"
  | "plan_orsec"
  | "apres_exercice";

export type FaitCite = { id: string; texte?: string; heure?: string | null; source?: string };
export type TexteOfficiel = { reference: string; titre: string; article: string; extrait: string };

export type Conseil = {
  numero: string;
  action: string;
  action_libelle: string;
  module: number | null;
  qui: string;
  qui_libelle: string;
  urgence: string;
  urgence_libelle: string;
  raison: string;
  faits: FaitCite[];
  texte_officiel: TexteOfficiel | null;
  choix_application: boolean;
  a_verifier: string;
  confiance: string;
  confiance_libelle: string;
  page: string | null;
  exercice: boolean;
};

export type Constat = {
  numero: string;
  type: "point_fort" | "a_ameliorer";
  texte: string;
  faits: FaitCite[];
  texte_officiel: TexteOfficiel | null;
};

export type EtatCalcul = "en_attente" | "en_cours" | "fini" | "erreur" | "arrete";

export type CalculConseil = {
  id: number;
  cas: CasConseil;
  cas_libelle: string;
  etat: EtatCalcul;
  etape: string;
  etat_libelle: string;
  etape_libelle: string | null;
  erreur: string;
  erreur_message: string | null;
  exercice: boolean;
  mention: string | null;
  situation: string | null;
  situation_changee?: boolean | null;
  position?: number | null;
  peut_arreter: boolean;
  hypothese: string | null;
  conseils: Conseil[];
  options: { numero: string; titre: string; hypothese: string; conseils: Conseil[] }[];
  constats: Constat[];
  pas_assez: boolean;
  message: string | null;
  manque: string[];
  bandeau: string;
  /** Avis déjà donnés par le demandeur, par numéro de conseil (C1, O1C2…). */
  avis?: Record<string, Avis>;
  immediat?: { dossier?: { faits: FaitCite[] }; anomalies?: { id: number; titre?: string; texte?: string; gravite?: string }[] };
};

export type Choix = { code: string; libelle: string };
export type Avis = { utile: boolean; motif_code: string | null };
export type ChoixConseils = {
  cas: Choix[];
  hypotheses: Choix[];
  motifs_pas_utile: Choix[];
};

export const conseilApi = {
  choix: (langue: string) => request<ChoixConseils>("/api/conseil/choix", { query: { langue } }),
  demander: (cible: { planId?: number; planOrsecId?: number }, cas: CasConseil, langue: string, hypothese_code?: string, precision?: string) => {
    if (cible.planOrsecId) {
      return request<CalculConseil>(`/api/conseil/plans-orsec/${cible.planOrsecId}/conseils`, { method: "POST", json: { langue } });
    }
    if (cas === "apres_exercice") {
      return request<CalculConseil>(`/api/conseil/plans/${cible.planId}/apres-exercice`, { method: "POST", json: { langue } });
    }
    return request<CalculConseil>(`/api/conseil/plans/${cible.planId}/conseils`, {
      method: "POST",
      json: { cas, langue, hypothese_code: hypothese_code || null, precision: precision ?? "" },
    });
  },
  lire: (id: number, langue: string) => request<CalculConseil>(`/api/conseil/calculs/${id}`, { query: { langue } }),
  arreter: (id: number, langue: string) =>
    request<CalculConseil>(`/api/conseil/calculs/${id}/arreter`, { method: "POST", query: { langue } }),
  avis: (id: number, numero: string, utile: boolean, motif_code: string | null, precision: string) =>
    request<{ enregistre: boolean }>(`/api/conseil/calculs/${id}/avis`, {
      method: "POST",
      json: { numero, utile, motif_code, precision },
    }),
};

export type EtapeFlux = {
  id: number;
  etat: EtatCalcul;
  etape: string;
  position: number | null;
  etat_libelle: string;
  etape_libelle: string | null;
  peut_arreter: boolean;
};

/** Suit l'étape d'un calcul jusqu'à sa fin. Renvoie la fonction qui ferme le flux. Si le flux ne s'ouvre pas, la
 *  page relit le calcul toutes les 3 secondes (`surCoupure`). */
export function suivreCalcul(
  id: number,
  surEtape: (etape: EtapeFlux) => void,
  surFin: () => void,
  surCoupure: () => void,
): () => void {
  const controleur = new AbortController();
  const jeton = tokenStore.get();
  void (async () => {
    try {
      const reponse = await fetch(`${API_URL}/api/conseil/calculs/${id}/flux`, {
        headers: { Accept: "text/event-stream", ...(jeton ? { Authorization: `Bearer ${jeton}` } : {}) },
        signal: controleur.signal,
        cache: "no-store",
      });
      if (!reponse.ok || !reponse.body || typeof ReadableStream === "undefined") {
        surCoupure();
        return;
      }
      const lecteur = reponse.body.pipeThrough(new TextDecoderStream()).getReader();
      let tampon = "";
      let fini = false;
      while (!fini) {
        const { value, done } = await lecteur.read();
        if (done) break;
        tampon = lireEvenements(tampon + value, (nom, donnees) => {
          if (nom === "etat") surEtape(JSON.parse(donnees) as EtapeFlux);
          if (nom === "fin") fini = true;
        });
      }
      if (fini) surFin();
      else surCoupure();
    } catch {
      if (!controleur.signal.aborted) surCoupure();
    }
  })();
  return () => controleur.abort();
}
