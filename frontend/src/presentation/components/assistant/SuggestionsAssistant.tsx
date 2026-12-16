// Suite 6, tâche 39 : à l'ouverture, quelques questions adaptées au rôle et à la situation (données du serveur),
// pas une page pleine. Une question touchée part comme si elle avait été écrite.
import { useEffect, useState } from "react";
import { useI18n } from "../../../application/i18n";
import { suggestionsAssistant, type SuggestionsAssistant as Suggestions } from "../../../data/assistantBaseApi";

export default function SuggestionsAssistant({ onPoser }: { onPoser: (question: string) => void }) {
  const { t, lang } = useI18n();
  const [data, setData] = useState<Suggestions | null>(null);

  useEffect(() => {
    let vivant = true;
    suggestionsAssistant(lang === "ar" ? "ar" : "fr")
      .then((d) => {
        if (vivant) setData(d);
      })
      .catch(() => {
        if (vivant) setData(null);
      });
    return () => {
      vivant = false;
    };
  }, [lang]);

  if (!data || data.questions.length === 0) return null;
  return (
    <div className="rb-suggestions">
      <p className="rb-suggestions-titre">
        {data.plan_en_cours ? t("s6.suggestions.plan") : data.exercice ? t("s6.suggestions.exercice") : t("s6.suggestions.titre")}
      </p>
      <div className="rb-suggestions-liste">
        {data.questions.map((q) => (
          <button key={q} type="button" className="rb-suggestion" onClick={() => onPoser(q)}>
            {q}
          </button>
        ))}
      </div>
    </div>
  );
}
