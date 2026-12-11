// Découpe de la dictée en direct (sprint 6, EQ02-325) : pendant qu'on parle, l'enregistrement est coupé en morceaux
// sur les silences et chaque morceau part au serveur dès qu'il est prêt ; à l'arrêt du micro, il ne reste que le
// dernier morceau à transcrire. Les morceaux qui attendent ensemble partent en un seul envoi (regrouper). Fonctions
// pures (ni micro ni page) : vérifiées sur des signaux de synthèse, et reprises à l'identique en Python par le banc de
// mesure de la dictée.
//
// L'énergie (RMS) est mesurée par trames de 20 ms. Une trame est de la parole si elle dépasse un seuil adapté au
// micro et à la voix : au-dessus du bruit de fond (4 fois le 10e centile des 10 dernières secondes), à 20 dB au plus
// sous la voix (un dixième du 90e centile des 3 dernières secondes : une voix plus faible qui suit une voix forte,
// quand on s'éloigne du micro, est reconnue après 3 s au plus), jamais sous 0,0001.
// Un morceau se termine, s'il contient au moins 0,5 s de trames de parole :
// - sur un silence de 0,5 s, si l'on parle depuis au moins 2 s (du début de la parole au début de ce silence) ;
// - sur un silence de 1 s (phrase courte suivie d'une vraie pause) ;
// - sinon à 12 s, au point le plus calme de la dernière seconde, pour ne pas couper un mot.
// Avant la parole, 0,3 s de silence au plus est gardé. Moins de 0,2 s de parole suivie d'1 s de silence (souffle,
// clic) est oublié, comme moins de 0,5 s suivie de 3 s de silence (toux, coup sur la table) ; un morceau sans 0,2 s
// de parole n'est jamais envoyé ; entre les deux, il attend la suite (un mot seul dit juste avant l'arrêt part).

/** Réglages, en trames de 20 ms (sauf les seuils). */
export const DECOUPE = {
  historique: 500, // 10 s : niveau du bruit de fond
  historiqueVoix: 150, // 3 s : niveau de la voix
  silence: 25, // 0,5 s
  oubli: 150, // 3 s de silence après moins de 0,5 s de parole : bruit isolé oublié
  paroleMin: 100, // 2 s parlées
  silenceLong: 50, // 1 s
  paroleCoupure: 25, // 0,5 s de trames de parole avant de couper sur un silence
  paroleEnvoi: 10, // 0,2 s de trames de parole
  morceauMax: 600, // 12 s
  recherche: 50, // 1 s
  avantParole: 15, // 0,3 s
  seuilMin: 0.0001,
  facteurBruit: 4,
  rapportVoix: 0.1,
};

export type ReglagesDecoupe = typeof DECOUPE;

export type Morceau = {
  /** Premier échantillon du morceau et fin (exclue), comptés depuis le début de l'enregistrement. */
  debut: number;
  fin: number;
  /** Trames de parole contenues, en secondes. */
  parole: number;
};

type Trame = { rms: number; parole: boolean };

/** Seuil de parole d'après les niveaux (RMS) des dernières trames. */
export function seuilParole(niveaux: readonly number[], reglages: ReglagesDecoupe = DECOUPE): number {
  if (!niveaux.length) return reglages.seuilMin;
  const centile = (valeurs: readonly number[], c: number) => {
    const tri = [...valeurs].sort((a, b) => a - b);
    return tri[Math.floor(((tri.length - 1) * c) / 100)];
  };
  const bruit = centile(niveaux, 10);
  const voix = centile(niveaux.slice(-reglages.historiqueVoix), 90);
  return Math.max(reglages.seuilMin, reglages.facteurBruit * bruit, reglages.rapportVoix * voix);
}

/** Reçoit le son bloc par bloc et rend les morceaux terminés (positions seulement : le son reste chez l'appelant). */
export class Decoupeur {
  private readonly frequence: number;
  private readonly reglages: ReglagesDecoupe;
  private readonly taille: number;
  private total = 0;
  private somme = 0;
  private compte = 0;
  private debut = 0;
  // Morceau en cours : ses trames, combien sont de la parole, la première de parole (-1 : aucune) et le nombre de
  // trames calmes à la fin.
  private trames: Trame[] = [];
  private parole = 0;
  private premier = -1;
  private calmes = 0;
  private readonly niveaux: number[] = [];

  constructor(frequence: number, reglages: ReglagesDecoupe = DECOUPE) {
    this.frequence = frequence;
    this.reglages = reglages;
    this.taille = Math.max(1, Math.round(frequence / 50));
  }

  /** Début du morceau en cours : le son d'avant ne servira plus. */
  get debutEnCours(): number {
    return this.debut;
  }

  /** Un bloc de son (ou sa partie de..a) ; rend les morceaux terminés par ce bloc. */
  ajouter(bloc: ArrayLike<number>, de = 0, a = bloc.length): Morceau[] {
    const morceaux: Morceau[] = [];
    for (let i = de; i < a; i += 1) {
      const x = bloc[i];
      this.somme += x * x;
      this.compte += 1;
      this.total += 1;
      if (this.compte === this.taille) {
        const morceau = this.trame(Math.sqrt(this.somme / this.taille));
        this.somme = 0;
        this.compte = 0;
        if (morceau) morceaux.push(morceau);
      }
    }
    return morceaux;
  }

  /** Fin de l'enregistrement : le dernier morceau, s'il contient de la parole. */
  finir(): Morceau | null {
    const morceau = this.parole >= this.reglages.paroleEnvoi ? this.morceau(this.total, this.parole) : null;
    this.debut = this.total;
    this.recompter([]);
    return morceau;
  }

  private morceau(fin: number, parole: number): Morceau {
    return { debut: this.debut, fin, parole: (parole * this.taille) / this.frequence };
  }

  /** Le morceau en cours devient ces trames (déjà classées) : compteurs refaits. */
  private recompter(trames: Trame[]): void {
    this.trames = trames;
    this.parole = 0;
    this.premier = -1;
    this.calmes = 0;
    trames.forEach((t, k) => {
      if (t.parole) {
        this.parole += 1;
        this.calmes = 0;
        if (this.premier < 0) this.premier = k;
      } else this.calmes += 1;
    });
  }

  private trame(rms: number): Morceau | null {
    const r = this.reglages;
    this.niveaux.push(rms);
    if (this.niveaux.length > r.historique) this.niveaux.shift();
    const parole = rms > seuilParole(this.niveaux, r);
    this.trames.push({ rms, parole });
    if (parole) {
      this.parole += 1;
      this.calmes = 0;
      if (this.premier < 0) this.premier = this.trames.length - 1;
    } else this.calmes += 1;
    // Bruit isolé suivi d'un long silence : oublié (clic ou souffle après 1 s, toux ou coup après 3 s).
    const oubli = this.parole < r.paroleEnvoi ? r.silenceLong : this.parole < r.paroleCoupure ? r.oubli : Infinity;
    if (this.parole > 0 && this.calmes >= oubli) {
      this.parole = 0;
      this.premier = -1;
    }
    if (this.parole === 0) {
      // Pas encore de parole : seul le silence juste avant est gardé.
      const trop = this.trames.length - r.avantParole;
      if (trop > 0) {
        this.trames.splice(0, trop);
        this.debut += trop * this.taille;
      }
      return null;
    }
    const parle = this.trames.length - this.calmes - this.premier;
    const silence = this.calmes >= r.silenceLong || (this.calmes >= r.silence && parle >= r.paroleMin);
    if (silence && this.parole >= r.paroleCoupure) {
      const morceau = this.morceau(this.debut + this.trames.length * this.taille, this.parole);
      this.debut = morceau.fin;
      this.recompter([]);
      return morceau;
    }
    if (this.trames.length < r.morceauMax) return null;
    // Coupe forcée au point le plus calme de la dernière seconde ; la suite commence le morceau suivant.
    let j = this.trames.length - r.recherche;
    for (let k = j + 1; k < this.trames.length; k += 1) if (this.trames[k].rms < this.trames[j].rms) j = k;
    const avant = this.trames.slice(0, j).filter((t) => t.parole).length;
    const morceau = avant >= r.paroleEnvoi ? this.morceau(this.debut + j * this.taille, avant) : null;
    this.debut += j * this.taille;
    this.recompter(this.trames.slice(j));
    return morceau;
  }
}

/** Un signal entier, envoyé bloc par bloc comme par le micro (4096 échantillons) : les morceaux dans l'ordre. */
export function decouperSignal(signal: ArrayLike<number>, frequence: number, bloc = 4096, reglages: ReglagesDecoupe = DECOUPE): Morceau[] {
  const decoupeur = new Decoupeur(frequence, reglages);
  const morceaux: Morceau[] = [];
  for (let i = 0; i < signal.length; i += bloc) morceaux.push(...decoupeur.ajouter(signal, i, Math.min(signal.length, i + bloc)));
  const dernier = decoupeur.finir();
  if (dernier) morceaux.push(dernier);
  return morceaux;
}

/** Son gardé depuis le début du morceau en cours (12 s au plus, plus un bloc), repéré depuis le début. */
export class TamponSon {
  private blocs: { debut: number; donnees: Float32Array }[] = [];
  private fin = 0;

  ajouter(bloc: Float32Array): void {
    this.blocs.push({ debut: this.fin, donnees: bloc });
    this.fin += bloc.length;
  }

  extraire(debut: number, fin: number): Float32Array {
    const sortie = new Float32Array(Math.max(0, fin - debut));
    for (const b of this.blocs) {
      const a = Math.max(debut, b.debut);
      const z = Math.min(fin, b.debut + b.donnees.length);
      if (a < z) sortie.set(b.donnees.subarray(a - b.debut, z - b.debut), a - debut);
    }
    return sortie;
  }

  oublierAvant(position: number): void {
    while (this.blocs.length && this.blocs[0].debut + this.blocs[0].donnees.length <= position) this.blocs.shift();
  }
}

/** Durée au plus d'un envoi groupé : sous la fenêtre de 30 s de Whisper, calculée en une seule passe. */
export const ENVOI_MAX_SECONDES = 25;

/** Combien de morceaux de la file partent ensemble au prochain envoi : le premier, puis les suivants tant que le total
 * ne dépasse pas 25 s. Whisper calcule toujours une fenêtre entière de 30 s : un envoi de 3 s coûte presque autant
 * qu'un envoi de 20 s ; quand le serveur est plus lent que la parole, les morceaux qui ont attendu partent donc
 * ensemble, et l'attente ne s'allonge pas. */
export function regrouper(durees: readonly number[], max = ENVOI_MAX_SECONDES): number {
  let n = 0;
  let total = 0;
  while (n < durees.length && (n === 0 || total + durees[n] <= max)) {
    total += durees[n];
    n += 1;
  }
  return n;
}

/** Fin du texte déjà dicté envoyée avec le morceau suivant (continuité) : 200 caractères au plus, sans mot coupé. */
export function finDuTexte(texte: string, max = 200): string {
  const t = texte.replace(/\s+/g, " ").trim();
  if (t.length <= max) return t;
  const fin = t.slice(-max);
  if (t[t.length - max - 1] === " ") return fin;
  const espace = fin.indexOf(" ");
  return espace >= 0 ? fin.slice(espace + 1) : "";
}
