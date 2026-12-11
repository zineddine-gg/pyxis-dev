// Hors ligne (BF22) : ce que le téléphone de l'agent garde quand il ne joint plus le serveur.
// - les dernières données reçues (tâches, appels, moyens, profil), avec leur heure ;
// - la file des actions faites sans réseau, envoyées dans l'ordre au retour de la connexion.
// Tout est rangé sous le préfixe « cadm-hl: » et rattaché à un seul compte : un autre compte ou la
// déconnexion efface tout (D8).

const PREFIXE = "cadm-hl:";
const PROPRIETAIRE = `${PREFIXE}proprietaire`;
const FILE = `${PREFIXE}file`;
export const FILE_CHANGEE = "cadm:file-envois";

export type Gardee<T> = { data: T; le: string };

export type TypeEnvoi = "tache" | "mission" | "alerte" | "appel_confirmer" | "appel_decliner";

export type Envoi = {
  /** Identifiant unique de l'action : le serveur ne l'applique qu'une fois. */
  action_id: string;
  type: TypeEnvoi;
  /** Tâche (affectation), mission de renfort ou appel (participation) visé. */
  cible: number;
  corps: Record<string, unknown>;
  /** Heure réelle de l'action, sur le téléphone. */
  fait_le: string;
  /** Ce que l'agent voit dans la liste des envois en attente. */
  libelle: string;
  statut: "en_attente" | "refuse";
  motif?: string;
};

function lire(cle: string): string | null {
  try {
    return localStorage.getItem(cle);
  } catch {
    return null;
  }
}

function ecrire(cle: string, valeur: string): void {
  try {
    localStorage.setItem(cle, valeur);
  } catch {
    // Stockage plein ou interdit : le hors ligne n'est simplement pas disponible.
  }
}

function lireJson<T>(cle: string): T | null {
  const brut = lire(cle);
  if (!brut) return null;
  try {
    return JSON.parse(brut) as T;
  } catch {
    return null;
  }
}

/** Efface tout ce que le téléphone garde pour le hors ligne (déconnexion, autre compte). */
export function effacerDonneesHorsLigne(): void {
  try {
    const cles: string[] = [];
    for (let i = 0; i < localStorage.length; i++) {
      const cle = localStorage.key(i);
      if (cle?.startsWith(PREFIXE)) cles.push(cle);
    }
    cles.forEach((cle) => localStorage.removeItem(cle));
  } catch {
    // Ignoré.
  }
  window.dispatchEvent(new Event(FILE_CHANGEE));
}

/** Rattache les données gardées à ce compte ; celles d'un autre compte sont effacées. */
export function definirProprietaire(userId: number): void {
  const actuel = lire(PROPRIETAIRE);
  if (actuel !== null && actuel !== String(userId)) effacerDonneesHorsLigne();
  ecrire(PROPRIETAIRE, String(userId));
}

export function proprietaire(): number | null {
  const id = Number(lire(PROPRIETAIRE));
  return Number.isInteger(id) && id > 0 ? id : null;
}

export const memoire = {
  get<T>(nom: string): Gardee<T> | null {
    return proprietaire() === null ? null : lireJson<Gardee<T>>(`${PREFIXE}donnees:${nom}`);
  },
  set<T>(nom: string, data: T): Gardee<T> {
    const gardee = { data, le: new Date().toISOString() };
    if (proprietaire() !== null) ecrire(`${PREFIXE}donnees:${nom}`, JSON.stringify(gardee));
    return gardee;
  },
};

export const fileEnvois = {
  lister(): Envoi[] {
    return lireJson<Envoi[]>(FILE) ?? [];
  },
  enregistrer(envois: Envoi[]): void {
    ecrire(FILE, JSON.stringify(envois));
    window.dispatchEvent(new Event(FILE_CHANGEE));
  },
  ajouter(envoi: Envoi): void {
    fileEnvois.enregistrer([...fileEnvois.lister(), envoi]);
  },
  retirer(actionId: string): void {
    fileEnvois.enregistrer(fileEnvois.lister().filter((e) => e.action_id !== actionId));
  },
  refuser(actionId: string, motif: string): void {
    fileEnvois.enregistrer(
      fileEnvois.lister().map((e) => (e.action_id === actionId ? { ...e, statut: "refuse" as const, motif } : e)),
    );
  },
};

/** UUID v4, y compris sur http:// (crypto.randomUUID n'existe qu'en HTTPS ou sur localhost). */
export function nouvelIdentifiant(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const octets = crypto.getRandomValues(new Uint8Array(16));
  octets[6] = (octets[6] & 0x0f) | 0x40;
  octets[8] = (octets[8] & 0x3f) | 0x80;
  const hex = Array.from(octets, (o) => o.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
