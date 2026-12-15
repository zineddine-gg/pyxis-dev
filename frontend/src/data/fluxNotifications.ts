// Suite tâche 7 : flux en temps réel des notifications (Server-Sent Events sur GET /api/notifications/flux).
// EventSource ne sait pas envoyer l'en-tête Authorization : le flux est lu avec fetch, le jeton reste hors de
// l'adresse. Le flux ne porte que le compteur ; le texte des notifications est relu par les routes habituelles.

import { API_URL } from "../config";
import { tokenStore } from "./http";

export type EtatFlux = { non_lues: number; dernier_id: number };

type Rappels = {
  /** Le flux est ouvert (true) ou coupé (false) : coupé, l'interrogation toutes les 10 secondes reprend. */
  onConnexion: (ouvert: boolean) => void;
  /** Le compteur a changé (et une fois à l'ouverture). */
  onNotifications: (etat: EtatFlux) => void;
  /** Suite 2, tâche 14 : une position du suivi en direct est arrivée sur un plan de ses territoires. */
  onSuivi?: (dernierId: number) => void;
  /** Suite 5, tâche 34 : une analyse de photo a changé (le numéro seul, rien du contenu). */
  onAnalysePhoto?: () => void;
};

// Choix de l'application : nouvel essai après 5 s, puis de plus en plus espacé jusqu'à 1 min si le serveur refuse ;
// 2 min quand le compte a déjà trop de flux ouverts (409). Pas de nouvel essai sur 401 : l'interrogation habituelle
// reçoit aussi le 401 et ramène à la connexion.
const ATTENTE_MIN_MS = 5_000;
const ATTENTE_MAX_MS = 60_000;
const ATTENTE_TROP_DE_FLUX_MS = 120_000;

/** Découpe le texte reçu en événements SSE ; renvoie ce qui reste d'un événement incomplet. */
export function lireEvenements(tampon: string, surEvenement: (nom: string, donnees: string) => void): string {
  const blocs = tampon.replace(/\r\n/g, "\n").split("\n\n");
  const reste = blocs.pop() ?? "";
  for (const bloc of blocs) {
    let nom = "message";
    const donnees: string[] = [];
    for (const ligne of bloc.split("\n")) {
      if (ligne.startsWith(":")) continue; // ligne de maintien
      if (ligne.startsWith("event:")) nom = ligne.slice(6).trim();
      else if (ligne.startsWith("data:")) donnees.push(ligne.slice(5).trim());
    }
    if (donnees.length) surEvenement(nom, donnees.join("\n"));
  }
  return reste;
}

/** Ouvre le flux et le rouvre tant qu'on ne l'arrête pas. Renvoie la fonction qui l'arrête. */
export function ouvrirFluxNotifications({ onConnexion, onNotifications, onSuivi, onAnalysePhoto }: Rappels): () => void {
  let arrete = false;
  let controleur: AbortController | null = null;
  let minuterie: number | undefined;
  let attente = ATTENTE_MIN_MS;

  const reprendre = (delai: number) => {
    if (arrete) return;
    minuterie = window.setTimeout(() => void connecter(), delai);
  };

  const connecter = async () => {
    const jeton = tokenStore.get();
    if (arrete || !jeton || typeof ReadableStream === "undefined") return;
    controleur = new AbortController();
    let prochain = attente;
    let retenter = true;
    try {
      const reponse = await fetch(`${API_URL}/api/notifications/flux`, {
        headers: { Accept: "text/event-stream", Authorization: `Bearer ${jeton}` },
        signal: controleur.signal,
        cache: "no-store",
      });
      if (reponse.status === 401) {
        retenter = false; // la session est terminée : pas de nouvel essai
        return;
      }
      if (!reponse.ok || !reponse.body) {
        prochain = reponse.status === 409 ? ATTENTE_TROP_DE_FLUX_MS : attente;
        attente = Math.min(attente * 2, ATTENTE_MAX_MS);
        return;
      }
      onConnexion(true);
      attente = ATTENTE_MIN_MS;
      prochain = ATTENTE_MIN_MS;
      const lecteur = reponse.body.pipeThrough(new TextDecoderStream()).getReader();
      let tampon = "";
      let fin = false;
      while (!fin) {
        const { value, done } = await lecteur.read();
        if (done) break;
        tampon = lireEvenements(tampon + value, (nom, donnees) => {
          if (nom === "notifications") onNotifications(JSON.parse(donnees) as EtatFlux);
          if (nom === "suivi") onSuivi?.((JSON.parse(donnees) as { dernier_id: number }).dernier_id);
          // Suite 5, tâche 34 : une analyse de photo a changé sur les territoires du compte.
          if (nom === "analyse_photo") onAnalysePhoto?.();
          if (nom === "fin") {
            fin = true;
            const { raison } = JSON.parse(donnees) as { raison?: string };
            prochain = raison === "trop_de_flux" ? ATTENTE_TROP_DE_FLUX_MS : ATTENTE_MAX_MS;
          }
        });
      }
    } catch {
      // Réseau coupé ou flux arrêté : l'interrogation toutes les 10 secondes prend le relais.
      attente = Math.min(attente * 2, ATTENTE_MAX_MS);
    } finally {
      onConnexion(false);
      if (retenter) reprendre(prochain);
    }
  };

  void connecter();
  return () => {
    arrete = true;
    window.clearTimeout(minuterie);
    controleur?.abort();
  };
}
