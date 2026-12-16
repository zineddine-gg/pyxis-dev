// Suite 6, tâche 39 : d'où vient la réponse (données de l'application, documents officiels ou conseil de l'IA),
// toujours visible, avec la mention EXERCICE quand la réponse touche un exercice.
import { useI18n } from "../../../application/i18n";
import type { OrigineReponse } from "../../../data/assistantBaseApi";

type Props = { origine: OrigineReponse; sourceDonnees?: string | null; exercice?: boolean };

export default function SourceReponse({ origine, sourceDonnees, exercice }: Props) {
  const { t } = useI18n();
  const libelle =
    origine === "base" ? sourceDonnees || t("s6.source.base") : origine === "conseil" ? t("s6.source.conseil") : t("s6.source.documents");
  return (
    <div className={`rb-source rb-source-${origine}`}>
      <span className="rb-source-libelle">{libelle}</span>
      {exercice && <span className="rb-exercice">{t("s6.exercice")}</span>}
    </div>
  );
}
