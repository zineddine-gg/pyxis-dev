// Suite 4, tâche 28 : ordre de priorité des opérations de secours (loi 24-04, art. 68), dans l'aide du PCF (console
// du plan) et dans le tableau de situation. Affiché seulement : aucune action n'est bloquée selon cet ordre.

import { useI18n } from "../../application/i18n";

const PRIORITES_ART_68 = [1, 2, 3, 4, 5, 6, 7] as const;

export function PrioritesSecours() {
  const { t } = useI18n();
  return (
    <details className="pro-plus priorites-art68">
      <summary>{t("s4t.prio.titre")}</summary>
      <p>{t("s4t.prio.lead")}</p>
      <ol>
        {PRIORITES_ART_68.map((n) => (
          <li key={n}>{t(`s4t.prio.${n}`)}</li>
        ))}
      </ol>
      <p className="pro-sub">{t("s4t.prio.note")}</p>
    </details>
  );
}
