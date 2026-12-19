// Client HTTP de l'API : ajoute le jeton, décode le JSON et transforme les erreurs en ApiError.

import { API_URL } from "../config";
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

let onUnauthorized: (() => void) | null = null;

// Le serveur local répond-il ? Le téléphone peut avoir du Wi-Fi sans joindre le serveur (hors ligne, BF22) :
// c'est le résultat des appels qui fait foi, pas seulement navigator.onLine.
export const RESEAU_CHANGE = "cadm:reseau";
let joignable = typeof navigator === "undefined" ? true : navigator.onLine;

function marquerJoignable(valeur: boolean): void {
  if (valeur === joignable) return;
  joignable = valeur;
  window.dispatchEvent(new Event(RESEAU_CHANGE));
}

export const reseau = {
  joignable: () => joignable,
  /** Le navigateur annonce la perte du réseau : inutile d'attendre l'échec d'un appel. */
  horsLigne: () => marquerJoignable(false),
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
};

function buildUrl(path: string, query?: Options["query"]): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return `${API_URL}${path}${qs ? `?${qs}` : ""}`;
}

async function send(path: string, { method = "GET", json, form, query, timeoutMs, signal }: Options = {}): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json" };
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

export async function request<T>(path: string, options?: Options): Promise<T> {
  const response = await send(path, options);
  return (response.status === 204 ? undefined : await response.json()) as T;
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
