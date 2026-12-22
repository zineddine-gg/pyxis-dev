// Destinataire d'un rapport dans la langue de l'écran : le serveur donne son rôle et sa wilaya, et un libellé en
// français qui sert de repli.

type Destinataire = { destinataire: string; destinataire_role: string; destinataire_territoire: string | null };
type Traduire = (cle: string, valeurs?: Record<string, string | number>) => string;

export function destinataireRapport(t: Traduire, tc: (texte: string) => string, r: Destinataire): string {
  if (r.destinataire_role === "ministre") return t("psup.dest.national");
  if (r.destinataire_role === "wali") {
    return r.destinataire_territoire ? t("psup.dest.wali", { t: tc(r.destinataire_territoire) }) : t("psup.dest.waliSeul");
  }
  return r.destinataire;
}
