// Suite 11, tâche 86 (décision du chef de projet, point 6) : signalements faits sans réseau, gardés sur le téléphone
// du citoyen (avec leur photo déjà réduite) et envoyés seuls au retour du réseau, comme la file de l'agent.
// IndexedDB plutôt que le stockage local : une photo n'y tient pas. Chaque signalement a une clé unique (le serveur
// ne le crée qu'une fois) et garde l'heure réelle où il a été fait. Tout est rattaché au compte qui l'a fait ; la
// déconnexion efface la file (téléphone partagé, comme pour l'agent, D8).

import type { NouveauSignalement } from "../domain/signalement";

const BASE = "cadm-signalements";
const MAGASIN = "file";
export const FILE_SIGNALEMENTS_CHANGEE = "cadm:file-signalements";

export type SignalementEnFile = {
  /** Clé unique du signalement (UUID) : un envoi rejoué ne crée pas de doublon. */
  cle: string;
  /** Compte qui l'a fait. */
  proprietaire: number;
  /** Heure réelle du signalement, sur le téléphone. */
  fait_le: string;
  signalement: Omit<NouveauSignalement, "photo">;
  photo: Blob | null;
  photoNom: string | null;
  statut: "en_attente" | "refuse";
  /** Refus du serveur, ou raison de l'attente (trop de signalements en une heure). */
  motif?: string;
};

function ouvrir(): Promise<IDBDatabase> {
  return new Promise((ok, ko) => {
    if (typeof indexedDB === "undefined") {
      ko(new Error("IndexedDB indisponible"));
      return;
    }
    const demande = indexedDB.open(BASE, 1);
    demande.onupgradeneeded = () => {
      if (!demande.result.objectStoreNames.contains(MAGASIN)) demande.result.createObjectStore(MAGASIN, { keyPath: "cle" });
    };
    demande.onsuccess = () => ok(demande.result);
    demande.onerror = () => ko(demande.error);
  });
}

async function transaction<T>(mode: IDBTransactionMode, action: (magasin: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const base = await ouvrir();
  try {
    return await new Promise<T>((ok, ko) => {
      const requete = action(base.transaction(MAGASIN, mode).objectStore(MAGASIN));
      requete.onsuccess = () => ok(requete.result);
      requete.onerror = () => ko(requete.error);
    });
  } finally {
    base.close();
  }
}

const prevenir = () => window.dispatchEvent(new Event(FILE_SIGNALEMENTS_CHANGEE));

export const fileSignalements = {
  async lister(proprietaire: number): Promise<SignalementEnFile[]> {
    try {
      const tous = await transaction<SignalementEnFile[]>("readonly", (m) => m.getAll() as IDBRequest<SignalementEnFile[]>);
      return tous.filter((s) => s.proprietaire === proprietaire).sort((a, b) => a.fait_le.localeCompare(b.fait_le));
    } catch {
      return [];
    }
  },
  async ajouter(s: SignalementEnFile): Promise<void> {
    await transaction("readwrite", (m) => m.put(s));
    prevenir();
  },
  async retirer(cle: string): Promise<void> {
    try {
      await transaction("readwrite", (m) => m.delete(cle));
    } finally {
      prevenir();
    }
  },
  async refuser(s: SignalementEnFile, motif: string): Promise<void> {
    await transaction("readwrite", (m) => m.put({ ...s, statut: "refuse", motif }));
    prevenir();
  },
  /** Déconnexion : rien ne reste sur le téléphone. */
  async effacer(): Promise<void> {
    try {
      await transaction("readwrite", (m) => m.clear());
    } catch {
      // Pas d'IndexedDB : rien à effacer.
    }
    prevenir();
  },
};
