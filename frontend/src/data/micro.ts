// Micro du navigateur pour la dictée vocale : capture du son brut et encodage en WAV (PCM 16 bits, 16 kHz, mono).
// Le serveur décode ce format sans aucun décodeur externe, et le fichier reste petit (≈ 1,9 Mo pour 60 secondes).
// Dictée en direct (sprint 6, EQ02-325) : pendant qu'on parle, l'enregistrement est coupé sur les silences
// (decoupe.ts) ; chaque morceau (son à 16 kHz) est donné dès qu'il est prêt et part au serveur en fichier WAV complet,
// seul ou avec les morceaux suivants s'ils ont attendu ensemble (assembler).

import { Decoupeur, TamponSon, type Morceau } from "./decoupe";

const FREQUENCE = 16000;

export type Enregistrement = { wav: Blob; duree: number };

/** Un morceau de la dictée en direct (PCM 16 bits, 16 kHz), numéroté dans l'ordre de la parole (0, 1, 2…). */
export type MorceauDicte = { pcm: Int16Array; duree: number; numero: number };

export type Enregistreur = {
  /** Arrête le micro ; le dernier morceau (s'il contient de la parole) est donné aussitôt. Rend le nombre de
   * morceaux donnés en tout. */
  terminer: () => number;
  /** Arrête le micro sans rien donner de plus. */
  annuler: () => void;
};

type FenetreAudio = Window & { webkitAudioContext?: typeof AudioContext };

export function microDisponible(): boolean {
  return typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia;
}

/** Demande le micro et commence à enregistrer ; chaque morceau de parole est donné à surMorceau dès qu'il est
 * prêt. Lève une erreur si l'accès est refusé. */
export async function ouvrirMicro(surMorceau: (morceau: MorceauDicte) => void): Promise<Enregistreur> {
  const flux = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  const Contexte = window.AudioContext ?? (window as FenetreAudio).webkitAudioContext;
  if (!Contexte) {
    flux.getTracks().forEach((piste) => piste.stop());
    throw new Error("AudioContext indisponible");
  }
  const contexte = new Contexte();
  try {
    if (contexte.state === "suspended") await contexte.resume();
  } catch (err) {
    flux.getTracks().forEach((piste) => piste.stop());
    void contexte.close();
    throw err;
  }
  const source = contexte.createMediaStreamSource(flux);
  // ScriptProcessor : disponible partout, suffisant pour capter 60 secondes de parole (blocs d'environ 85 ms).
  const capteur = contexte.createScriptProcessor(4096, 1, 1);
  const frequence = contexte.sampleRate;
  const decoupeur = new Decoupeur(frequence);
  // Son gardé depuis le début du morceau en cours seulement (12 s au plus).
  const tampon = new TamponSon();
  let numero = 0;
  let ferme = false;
  const donner = (morceau: Morceau) => {
    const pcm = versPcm16k([tampon.extraire(morceau.debut, morceau.fin)], frequence);
    surMorceau({ pcm, duree: pcm.length / FREQUENCE, numero });
    numero += 1;
  };
  capteur.onaudioprocess = (e) => {
    if (ferme) return;
    const bloc = new Float32Array(e.inputBuffer.getChannelData(0));
    tampon.ajouter(bloc);
    decoupeur.ajouter(bloc).forEach(donner);
    tampon.oublierAvant(decoupeur.debutEnCours);
  };
  source.connect(capteur);
  capteur.connect(contexte.destination);

  const fermer = () => {
    if (ferme) return;
    ferme = true;
    capteur.onaudioprocess = null;
    capteur.disconnect();
    source.disconnect();
    flux.getTracks().forEach((piste) => piste.stop());
    void contexte.close();
  };

  return {
    terminer: () => {
      if (!ferme) {
        fermer();
        const dernier = decoupeur.finir();
        if (dernier) donner(dernier);
      }
      return numero;
    },
    annuler: fermer,
  };
}

/** Morceaux qui se suivent (dans l'ordre) → un seul fichier WAV : un seul calcul sur le serveur. */
export function assembler(morceaux: readonly MorceauDicte[]): Enregistrement {
  const pcm = new Int16Array(morceaux.reduce((n, m) => n + m.pcm.length, 0));
  let position = 0;
  for (const m of morceaux) {
    pcm.set(m.pcm, position);
    position += m.pcm.length;
  }
  return { wav: wavPcm(pcm), duree: pcm.length / FREQUENCE };
}

/** Son à la fréquence du micro → PCM 16 bits à 16 kHz (moyenne par fenêtre). */
function versPcm16k(blocs: Float32Array[], frequenceSource: number): Int16Array {
  const total = blocs.reduce((n, b) => n + b.length, 0);
  const brut = new Float32Array(total);
  let position = 0;
  for (const bloc of blocs) {
    brut.set(bloc, position);
    position += bloc.length;
  }
  const pas = frequenceSource / FREQUENCE;
  const longueur = Math.floor(total / pas);
  const pcm = new Int16Array(longueur);
  for (let i = 0; i < longueur; i += 1) {
    const debut = Math.floor(i * pas);
    const fin = Math.min(total, Math.max(debut + 1, Math.floor((i + 1) * pas)));
    let somme = 0;
    for (let j = debut; j < fin; j += 1) somme += brut[j];
    const valeur = Math.max(-1, Math.min(1, somme / (fin - debut)));
    pcm[i] = valeur < 0 ? valeur * 0x8000 : valeur * 0x7fff;
  }
  return pcm;
}

/** PCM 16 bits mono à 16 kHz → fichier WAV. */
function wavPcm(pcm: Int16Array): Blob {
  const tampon = new ArrayBuffer(44 + pcm.length * 2);
  const vue = new DataView(tampon);
  const texte = (decalage: number, valeur: string) => {
    for (let i = 0; i < valeur.length; i += 1) vue.setUint8(decalage + i, valeur.charCodeAt(i));
  };
  texte(0, "RIFF");
  vue.setUint32(4, 36 + pcm.length * 2, true);
  texte(8, "WAVE");
  texte(12, "fmt ");
  vue.setUint32(16, 16, true);
  vue.setUint16(20, 1, true); // PCM
  vue.setUint16(22, 1, true); // mono
  vue.setUint32(24, FREQUENCE, true);
  vue.setUint32(28, FREQUENCE * 2, true);
  vue.setUint16(32, 2, true);
  vue.setUint16(34, 16, true);
  texte(36, "data");
  vue.setUint32(40, pcm.length * 2, true);
  for (let i = 0; i < pcm.length; i += 1) vue.setInt16(44 + i * 2, pcm[i], true);
  return new Blob([tampon], { type: "audio/wav" });
}
