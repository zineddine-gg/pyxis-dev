/**
 * Ajustement des feuilles A4 avant l'impression du plan ORSEC (tâche 46).
 *
 * Une feuille dont le contenu dépasse 297 mm serait coupée (la feuille cache ce qui dépasse). Avant d'imprimer, on
 * réduit le contenu de cette feuille seulement, par pas de 4 %, jusqu'à ce qu'il tienne ; le nombre de pages reste
 * celui du sommaire. En dessous de 60 % le texte deviendrait illisible : la feuille est alors signalée et rien n'est
 * imprimé sans l'accord de l'utilisateur. Ces deux seuils sont des choix de l'application.
 */
export const ECHELLE_MIN = 0.6;
export const PAS_ECHELLE = 0.04;

/** Plus grande échelle (1, 0,96, 0,92 … jusqu'à `min`) pour laquelle `deborde` répond faux ; null si aucune. */
export function echelleQuiTient(
  deborde: (echelle: number) => boolean,
  min: number = ECHELLE_MIN,
  pas: number = PAS_ECHELLE,
): number | null {
  for (let i = 0; ; i++) {
    const echelle = Math.round((1 - i * pas) * 100) / 100;
    if (echelle < min - 1e-9) return null;
    if (!deborde(echelle)) return echelle;
  }
}

/** Libellé d'une feuille pour l'avertissement : son numéro imprimé, sinon son rang dans le document (sommaire). */
export function libelleFeuille(numero: string | undefined, rang: number): string {
  return numero ? numero : `(${rang})`;
}

/**
 * Ajuste toutes les feuilles du document (sommaire compris) et rend les libellés de celles qui débordent encore à
 * l'échelle minimale. `mesure` dit si la feuille déborde avec l'échelle déjà posée sur elle.
 */
export function ajusterFeuilles<F>(
  feuilles: F[],
  poser: (feuille: F, echelle: number | null) => void,
  deborde: (feuille: F) => boolean,
  numero: (feuille: F) => string | undefined,
): { ajustees: number; trop: string[] } {
  let ajustees = 0;
  const trop: string[] = [];
  feuilles.forEach((f, i) => {
    poser(f, null);
    if (!deborde(f)) return;
    const echelle = echelleQuiTient((e) => {
      poser(f, e);
      return deborde(f);
    });
    if (echelle === null) {
      poser(f, ECHELLE_MIN);
      trop.push(libelleFeuille(numero(f), i + 1));
    } else {
      poser(f, echelle);
      ajustees += 1;
    }
  });
  return { ajustees, trop };
}
