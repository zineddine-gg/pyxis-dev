// Capacités de l'appareil utilisées par l'interface.

/** La caméra dans la page demande un contexte sécurisé (https ou localhost). */
export function canUseLiveCamera(): boolean {
  return typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia && window.isSecureContext;
}
