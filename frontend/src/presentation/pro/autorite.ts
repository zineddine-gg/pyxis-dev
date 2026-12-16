// Vrai titre du responsable d'un module (document du cours) à côté de la fonction PCF, en une ligne :
// « Directeur de la Santé et de la Population · PCF module 3 ». Le titre vient du serveur (seule source) ;
// sa traduction arabe est dans application/i18n/content.ts.

import type { I18nContextValue } from "../../application/i18n";
import type { User } from "../../domain/auth";

type Traduire = Pick<I18nContextValue, "t" | "tc">;

/** Titre officiel avec la mention PCF ; sans titre connu (plan national, ancien serveur), « PCF module N ». */
export function lignePcf({ t, tc }: Traduire, titre: string | null | undefined, numero: number | null | undefined): string {
  if (!numero) return titre ? tc(titre) : "";
  return titre ? t("s3.pcf.line", { titre: tc(titre), n: numero }) : `PCF module ${numero}`;
}

/** Nom du PCF suivi de son titre, sur une ligne : « Karim Haddad · Directeur des Transports ». Les comptes de
 *  démonstration portent déjà le titre dans leur nom : il n'est pas répété. */
export function nomEtTitre({ tc }: Traduire, nom: string | null | undefined, titre: string | null | undefined): string {
  if (!titre) return nom ?? "";
  if (!nom) return tc(titre);
  return nom.startsWith(titre) ? nom : `${nom} · ${tc(titre)}`;
}

/** Fonction affichée d'un compte : le directeur de module par son vrai titre, les autres par leur rôle. */
export function fonctionDe(i18n: Traduire, user: User): string {
  return user.role_code === "directeur_module" && user.module_autorite
    ? lignePcf(i18n, user.module_autorite, user.module_numero)
    : i18n.tc(user.role_libelle);
}

/** Autorité d'un territoire dans l'échange avec le module 4 (D16) : « Président de l'APC de El Kseur » ou « Wali de la
 *  wilaya de Béjaïa » (et, pour les anciens messages, « Secrétaire général de la commune de … »). */
export function titreAutoriteEchange(
  { t }: Traduire,
  cote: "apc" | "wali" | "sg",
  niveau: "commune" | "wilaya",
  nom: string,
): string {
  if (cote === "sg") return t(`ech.sg.${niveau}`, { nom });
  return t(cote === "apc" ? "ech.apc" : "ech.wali", { nom });
}
