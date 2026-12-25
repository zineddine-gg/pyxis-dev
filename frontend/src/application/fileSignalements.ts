// Suite 11, tâche 86 (décision du chef de projet, point 6) : signalement du citoyen sans réseau, envoyé seul au
// retour du réseau. Même mécanisme que la file de l'agent (application/horsLigne.ts) : clé unique (pas de double
// envoi), heure réelle gardée (le serveur corrige le décalage de l'horloge du téléphone), refus du serveur montré au
// citoyen avec son motif, rien n'est perdu en silence. La photo entre dans la file déjà réduite : le formulaire la
// réduit dès qu'elle est choisie (brouillonSignalement.reduirePhoto), la caméra intégrée la prend déjà en JPEG réduit.

import { useCallback, useEffect, useState } from "react";
import { ApiError, reseau, RESEAU_CHANGE } from "../data/http";
import { fileSignalements, FILE_SIGNALEMENTS_CHANGEE, type SignalementEnFile } from "../data/fileSignalements";
import { nouvelIdentifiant } from "../data/horsLigne";
import { signalementsApi } from "../data/signalementsApi";
import type { NouveauSignalement, Signalement } from "../domain/signalement";
import { announce } from "./live";

export type { SignalementEnFile } from "../data/fileSignalements";

/** Réseau coupé (0) ou délai dépassé (408) : le signalement attend. Session expirée (401) : il attend aussi. */
const reseauEnCause = (err: unknown) => err instanceof ApiError && (err.status === 0 || err.status === 408 || err.status === 401);

function versNouveau(s: SignalementEnFile): NouveauSignalement {
  const photo = s.photo ? new File([s.photo], s.photoNom ?? "photo.jpg", { type: s.photo.type || "image/jpeg" }) : null;
  return { ...s.signalement, photo };
}

/** Après un refus « trop de signalements en une heure » : pause avant de renvoyer la file. */
const PAUSE_LIMITE_MS = 5 * 60_000;
let reprise = 0;

let synchronisation: Promise<void> | null = null;

async function envoyerLaFile(proprietaire: number): Promise<void> {
  let change = false;
  try {
    for (const s of await fileSignalements.lister(proprietaire)) {
      if (s.statut !== "en_attente") continue;
      try {
        await signalementsApi.create(versNouveau(s), { cle: s.cle, fait_le: s.fait_le, envoye_le: new Date().toISOString() });
        await fileSignalements.retirer(s.cle);
        change = true;
      } catch (err) {
        if (reseauEnCause(err)) break;
        // Limite d'envois par heure (25/12) : le signalement attend, il n'est pas perdu.
        if (err instanceof ApiError && err.status === 429) {
          reprise = Date.now() + PAUSE_LIMITE_MS;
          // Le citoyen lit pourquoi ses signalements attendent (avec les numéros d'urgence).
          for (const x of await fileSignalements.lister(proprietaire))
            if (x.statut === "en_attente") await fileSignalements.ajouter({ ...x, motif: err.message }).catch(() => undefined);
          break;
        }
        await fileSignalements.refuser(s, err instanceof Error ? err.message : String(err));
        change = true;
      }
    }
  } finally {
    if (change) announce(null);
  }
}

/** Envoie les signalements en attente, dans l'ordre ; s'arrête au premier échec de réseau. Un seul envoi à la fois. */
export function synchroniserSignalements(proprietaire: number): Promise<void> {
  if (Date.now() < reprise) return Promise.resolve();
  if (!synchronisation) {
    synchronisation = envoyerLaFile(proprietaire).finally(() => {
      synchronisation = null;
    });
  }
  return synchronisation;
}

/** Au retour du réseau, et toutes les 15 secondes tant qu'il reste des signalements en attente. */
export function demarrerEnvoiSignalements(proprietaire: number): () => void {
  reprise = 0; // la pause d'un compte ne vaut pas pour le suivant
  const essayer = () => void synchroniserSignalements(proprietaire);
  window.addEventListener("online", essayer);
  window.addEventListener(RESEAU_CHANGE, essayer);
  const minuteur = window.setInterval(async () => {
    if ((await fileSignalements.lister(proprietaire)).some((s) => s.statut === "en_attente")) essayer();
  }, 15_000);
  essayer();
  return () => {
    window.removeEventListener("online", essayer);
    window.removeEventListener(RESEAU_CHANGE, essayer);
    window.clearInterval(minuteur);
  };
}

/**
 * Envoie le signalement tout de suite si le serveur répond ; sinon (ou si le réseau tombe pendant l'envoi) il entre
 * dans la file et partira seul. Renvoie le signalement créé, ou `differe` s'il attend.
 */
export async function envoyerSignalement(
  input: NouveauSignalement,
  proprietaire: number,
): Promise<{ cree: Signalement } | { differe: true }> {
  const cle = nouvelIdentifiant();
  const faitLe = new Date().toISOString();
  if (reseau.joignable()) {
    try {
      const cree = await signalementsApi.create(input, { cle });
      announce(cree);
      return { cree };
    } catch (err) {
      if (!reseauEnCause(err)) throw err;
    }
  }
  const { photo = null, ...signalement } = input;
  await fileSignalements.ajouter({
    cle, proprietaire, fait_le: faitLe, signalement, photo, photoNom: photo?.name ?? null, statut: "en_attente",
  });
  return { differe: true };
}

export function useFileSignalements(proprietaire: number | null): {
  enFile: SignalementEnFile[];
  retirer: (cle: string) => void;
  reessayer: () => void;
} {
  const [enFile, setEnFile] = useState<SignalementEnFile[]>([]);
  useEffect(() => {
    if (proprietaire === null) return undefined;
    let vivant = true;
    const maj = () => void fileSignalements.lister(proprietaire).then((l) => vivant && setEnFile(l));
    maj();
    window.addEventListener(FILE_SIGNALEMENTS_CHANGEE, maj);
    return () => {
      vivant = false;
      window.removeEventListener(FILE_SIGNALEMENTS_CHANGEE, maj);
    };
  }, [proprietaire]);
  const retirer = useCallback((cle: string) => void fileSignalements.retirer(cle), []);
  const reessayer = useCallback(() => {
    reprise = 0; // demandé par la personne : pas de pause
    if (proprietaire !== null) void synchroniserSignalements(proprietaire);
  }, [proprietaire]);
  return { enFile, retirer, reessayer };
}
