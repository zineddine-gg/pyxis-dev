// Lot 1 (18/12) : marque « EXERCICE » bien visible sur chaque carte et chaque écran d'un objet d'exercice (signalement,
// intervention, renfort, plan). Choix de l'application : badge sur les cartes des listes, bandeau dans les détails.

import { useI18n } from "../../application/i18n";
import { Badge } from "./ui";

/** Badge court (listes et cartes). Rien pour un objet réel. */
export function BadgeExercice({ actif }: { actif?: boolean | null }) {
  const { t } = useI18n();
  if (!actif) return null;
  return <Badge tone="warning">{t("ep.bandeau.exercice")}</Badge>;
}

/** Bandeau des détails : rappelle que l'objet est un exercice et que l'IA d'aide est coupée. */
export function BandeauExercice({ actif }: { actif?: boolean | null }) {
  const { t } = useI18n();
  if (!actif) return null;
  return (
    <p className="pro-banner tone-warning is-compact" role="status">
      <strong>{t("ep.bandeau.exercice")}</strong> {t("lot1.bandeau.detail")}
    </p>
  );
}
