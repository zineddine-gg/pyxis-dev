// Client HTTP de l'API : ajoute le jeton, décode le JSON et transforme les erreurs en ApiError.

import { API_URL } from "../config";
import { jamaisDifferee, lectureGardable, regleDifferable } from "./actionsHorsLigne";
import { fileEnvois, lectures, nouvelIdentifiant, proprietaire, type Envoi } from "./horsLigne";
import { sessionStore, storage } from "./storage";

const TOKEN_KEY = "cadm-token";

/** Langue de l'écran au moment de l'erreur (attribut lang posé par applyLanguage). */
export function ecranEnArabe(): boolean {
  return typeof document !== "undefined" && document.documentElement.lang === "ar";
}

/**
 * Erreur d'appel à l'API. Suite 2, tâche 15 : le serveur renvoie le texte français (`detail`) et, quand il existe, sa
 * version arabe (`detail_ar`) ; `message` est celle de la langue de l'écran, `detail` garde toujours le français.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;
  readonly detailAr: string | null;

  constructor(status: number, message: string, messageAr?: string | null) {
    super(messageAr && ecranEnArabe() ? messageAr : message);
    this.status = status;
    this.detail = message;
    this.detailAr = messageAr ?? null;
  }
}

/**
 * Suite 12, tâche 95 : action faite sans réseau et gardée sur l'appareil ; elle partira seule au retour du réseau.
 * Ce n'est pas un échec : l'écran l'affiche comme un message, et la liste des envois en attente la montre.
 */
export class ActionGardee extends ApiError {
  readonly gardee = true;

  constructor() {
    super(
      0,
      "Pas de réseau : votre action est gardée sur l'appareil et partira seule au retour du réseau.",
      "لا شبكة: حُفظ إجراؤكم في الجهاز وسيُرسل تلقائيًا عند عودة الشبكة.",
    );
  }
}

let onUnauthorized: (() => void) | null = null;

// Le serveur local répond-il ? Le téléphone peut avoir du Wi-Fi sans joindre le serveur (hors ligne, BF22) :
// c'est le résultat des appels qui fait foi, pas seulement navigator.onLine.
export const RESEAU_CHANGE = "cadm:reseau";
let joignable = typeof navigator === "undefined" ? true : navigator.onLine;

function marquerJoignable(valeur: boolean): void {
  if (valeur === joignable) return;
  joignable = valeur;
  if (valeur) plusAncienneLecture = null;
  window.dispatchEvent(new Event(RESEAU_CHANGE));
}

// Suite 12, tâche 95 : heure de la plus ancienne donnée gardée affichée depuis la perte du réseau (bandeau).
export const LECTURE_GARDEE = "cadm:lecture-gardee";
let plusAncienneLecture: string | null = null;
// Réponse servie depuis la copie de l'appareil -> heure de cette copie (lue par useLiveGardee).
const GARDEES = new WeakMap<object, string>();

function noterLectureGardee(data: unknown, le: string): void {
  if (data !== null && typeof data === "object") GARDEES.set(data, le);
  if (plusAncienneLecture === null || le < plusAncienneLecture) {
    plusAncienneLecture = le;
    window.dispatchEvent(new Event(LECTURE_GARDEE));
  }
}

/** Heure de la copie quand `data` vient de la mémoire de l'appareil (serveur injoignable), sinon null. */
export function heureCopieGardee(data: unknown): string | null {
  return data !== null && typeof data === "object" ? GARDEES.get(data) ?? null : null;
}

export const reseau = {
  joignable: () => joignable,
  /** Le navigateur annonce la perte du réseau : inutile d'attendre l'échec d'un appel. */
  horsLigne: () => marquerJoignable(false),
  /** Heure de la plus ancienne donnée gardée affichée depuis la perte du réseau. */
  donneesDu: () => plusAncienneLecture,
};

export const tokenStore = {
  get: () => storage.get(TOKEN_KEY) ?? sessionStore.get(TOKEN_KEY),
  /** Sans « Se souvenir de moi », le jeton est oublié à la fermeture du navigateur. */
  set: (token: string, persistent = true) => {
    tokenStore.clear();
    (persistent ? storage : sessionStore).set(TOKEN_KEY, token);
  },
  /** Suite 4, tâche 29 : nouveau jeton de la même session (après un changement de mot de passe), gardé au même
   *  endroit que l'ancien (« Se souvenir de moi » ou non). */
  remplacer: (token: string) => tokenStore.set(token, storage.get(TOKEN_KEY) !== null),
  clear: () => {
    storage.remove(TOKEN_KEY);
    sessionStore.remove(TOKEN_KEY);
  },
  /** Appelé quand l'API répond 401 (jeton expiré, compte désactivé). */
  onUnauthorized(handler: (() => void) | null) {
    onUnauthorized = handler;
  },
};

type Options = {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  json?: unknown;
  form?: FormData;
  query?: Record<string, string | number | boolean | undefined | null>;
  /** Délai d'attente (ms) : au-delà, le serveur est jugé injoignable (écrans de l'agent, hors ligne). */
  timeoutMs?: number;
  /** Permet d'annuler manuellement une requête en cours (ex. bouton Arrêter du chat). */
  signal?: AbortSignal;
  /** En-têtes en plus (suite 12, tâche 95 : identifiant et heures d'une action faite sans réseau). */
  entetes?: Record<string, string>;
};

function buildUrl(path: string, query?: Options["query"]): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return `${API_URL}${path}${qs ? `?${qs}` : ""}`;
}

async function send(path: string, { method = "GET", json, form, query, timeoutMs, signal, entetes }: Options = {}): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json", ...entetes };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (json !== undefined) headers["Content-Type"] = "application/json";

  let response: Response;
  // Wi-Fi accroché mais serveur muet : sans délai, l'appel resterait suspendu plus d'une minute.
  const controle = timeoutMs || signal ? new AbortController() : null;
  const onExternalAbort = () => controle?.abort();
  if (signal) {
    if (signal.aborted) throw new DOMException("Aborted", "AbortError");
    signal.addEventListener("abort", onExternalAbort, { once: true });
  }
  const minuteur = timeoutMs && controle ? window.setTimeout(() => controle.abort(), timeoutMs) : undefined;
  try {
    response = await fetch(buildUrl(path, query), {
      method,
      headers,
      body: form ?? (json !== undefined ? JSON.stringify(json) : undefined),
      signal: controle?.signal,
    });
  } catch {
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
    marquerJoignable(false);
    // Suite 10, tâche 74 (revue IHM) : message pour tout le monde, pas pour un développeur.
    throw new ApiError(0, "Pas de connexion au serveur. Vérifiez votre réseau, puis réessayez.", "لا اتصال بالخادم. تحقّقوا من الشبكة ثم أعيدوا المحاولة.");
  } finally {
    window.clearTimeout(minuteur);
    signal?.removeEventListener("abort", onExternalAbort);
  }
  // Une passerelle (proxy de développement, serveur web) répond 502 ou 504 quand l'API ne répond plus.
  marquerJoignable(![502, 504].includes(response.status));
  if ([502, 504].includes(response.status)) throw new ApiError(0, "Serveur injoignable.", "الخادم غير متاح.");

  if (!response.ok) {
    let message = `Erreur ${response.status}`;
    let messageAr: string | null = `خطأ ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") {
        message = body.detail;
        // Pas de version arabe : le texte du serveur reste en français plutôt qu'un message vide.
        messageAr = typeof body?.detail_ar === "string" ? body.detail_ar : null;
      }
    } catch {
      // Réponse sans JSON.
    }
    if (response.status === 401 && token) {
      tokenStore.clear();
      onUnauthorized?.();
    }
    throw new ApiError(response.status, message, messageAr);
  }
  return response;
}

async function lire<T>(path: string, options?: Options): Promise<T> {
  const response = await send(path, options);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

function cleLecture(path: string, query?: Options["query"]): string {
  return buildUrl(path, query).slice(API_URL.length);
}

/**
 * Appel à l'API. Suite 12, tâche 95 (hors ligne pour tous les comptes) :
 * - lecture (GET) : la dernière réponse est gardée sur l'appareil du compte connecté ; serveur injoignable, elle est
 *   rendue à la place d'une erreur (le bandeau « Hors ligne » dit de quand elle date) ;
 * - action de suivi (`actionsHorsLigne.ts`) : elle porte un identifiant unique ; sans réseau, elle est gardée dans la
 *   file et part seule au retour du réseau (ActionGardee) ; le serveur ne l'applique qu'une fois ;
 * - décision jamais différée : sans réseau, un message clair dit qu'elle doit être prise en ligne.
 */
export async function request<T>(path: string, options: Options = {}): Promise<T> {
  const methode = options.method ?? "GET";
  const connecte = proprietaire() !== null;
  if (methode === "GET") {
    const garder = connecte && lectureGardable(path);
    const cle = cleLecture(path, options.query);
    try {
      const data = await lire<T>(path, options);
      if (garder && data !== undefined) lectures.set(cle, data);
      return data;
    } catch (err) {
      const gardee = garder && err instanceof ApiError && err.status === 0 ? lectures.get<T>(cle) : null;
      if (!gardee) throw err;
      noterLectureGardee(gardee.data, gardee.le);
      return gardee.data;
    }
  }
  const regle = connecte && !options.form && !options.entetes ? regleDifferable(methode, path) : null;
  if (regle) return executerDifferable<T>(path, methode, options, regle.libelle);
  try {
    return await lire<T>(path, options);
  } catch (err) {
    if (err instanceof ApiError && err.status === 0 && !options.form && jamaisDifferee(path)) {
      throw new ApiError(
        0,
        "Pas de réseau : cette décision n'est pas gardée pour plus tard, elle se prend en ligne. En urgence, prévenez par téléphone.",
        "لا شبكة: هذا القرار لا يُحفظ لوقت لاحق، بل يُتّخذ عبر الشبكة. في الاستعجال، أخطروا بالهاتف.",
      );
    }
    throw err;
  }
}

type Methode = NonNullable<Options["method"]>;

async function executerDifferable<T>(path: string, methode: Methode, options: Options, libelle: string): Promise<T> {
  const envoi: Envoi = {
    action_id: nouvelIdentifiant(),
    type: "requete",
    cible: 0,
    corps: options.json === undefined ? {} : { json: options.json },
    fait_le: new Date().toISOString(),
    libelle,
    statut: "en_attente",
    methode: methode as Envoi["methode"],
    chemin: cleLecture(path, options.query),
  };
  // L'ordre des actions est gardé : rien ne passe devant une action déjà en attente.
  if (!joignable || fileEnvois.lister().some((e) => e.statut === "en_attente")) {
    fileEnvois.ajouter(envoi);
    throw new ActionGardee();
  }
  try {
    return await lire<T>(path, { ...options, entetes: { "X-Cadm-Action": envoi.action_id } });
  } catch (err) {
    // Réseau coupé pendant l'envoi : même identifiant, le serveur ne l'appliquera pas deux fois s'il l'a reçue.
    if (err instanceof ApiError && (err.status === 0 || err.status === 425)) {
      fileEnvois.ajouter(envoi);
      throw new ActionGardee();
    }
    throw err;
  }
}

/** Renvoie une action gardée (type « requete »), avec son identifiant et ses heures. */
export async function envoyerRequeteGardee(e: Envoi): Promise<void> {
  if (!e.methode || !e.chemin) throw new ApiError(422, "Action gardée illisible.", "إجراء محفوظ غير مقروء.");
  await send(e.chemin, {
    method: e.methode,
    json: "json" in e.corps ? e.corps.json : undefined,
    entetes: { "X-Cadm-Action": e.action_id, "X-Cadm-Fait-Le": e.fait_le, "X-Cadm-Envoye-Le": new Date().toISOString() },
  });
}

export async function requestBlob(path: string): Promise<Blob> {
  const response = await send(path);
  return response.blob();
}

/** Télécharge un fichier protégé (PDF, CSV, JSON) avec le jeton, sous le nom donné. */
export async function download(path: string, filename: string): Promise<void> {
  const blob = await requestBlob(path);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Envoie un formulaire (fichier) et décode la réponse JSON. */
export function upload<T>(path: string, form: FormData): Promise<T> {
  return request<T>(path, { method: "POST", form });
}
