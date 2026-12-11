// Raison du blocage de la soumission par la commission (OC-12 C1, D27), dans la langue de l'écran : le serveur la
// donne en code et paramètres ; sa phrase française ne sert que de repli (ancien serveur).

import type { I18nContextValue } from "../../application/i18n";
import type { BlocageCommission } from "../../domain/commission";
import { formatDateTime } from "../format";
import { libellePeriode } from "./designationsLibelles";

export function texteBlocageCommission(
  { t, lang }: Pick<I18nContextValue, "t" | "lang">,
  raison: BlocageCommission | null | undefined,
  repli: string | null,
): string | null {
  if (!raison) return repli;
  const date = raison.date ? formatDateTime(raison.date, lang) : "";
  const semestre =
    raison.annee !== null && raison.semestre_numero !== null
      ? libellePeriode({ t }, { annee: raison.annee, semestre: raison.semestre_numero })
      : (raison.semestre ?? "");
  return t(`com.blocage.${raison.code}`, { date, n: raison.module ?? "", s: semestre });
}
