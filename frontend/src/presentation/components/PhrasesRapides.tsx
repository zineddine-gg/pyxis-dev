// Choix prédéfinis au-dessus d'un champ dictable (TexteDictable) : un clic ajoute la phrase au texte, un second clic
// la retire. Le texte reste libre (clavier ou dictée) pour préciser.

import { useI18n } from "../../application/i18n";
import { basculerPhrase, clesPhrases, type GroupePhrases } from "../../domain/saisie";
import "../pro/renforts.css";

export default function PhrasesRapides({
  groupe,
  value,
  onChange,
  maxLength,
}: {
  groupe: GroupePhrases;
  value: string;
  onChange: (value: string) => void;
  maxLength?: number;
}) {
  const { t } = useI18n();
  const phrases = clesPhrases(groupe).map((cle) => t(cle));
  return (
    <div className="renfort-suggestions phrases-rapides" role="group" aria-label={t("ph.choose")}>
      {phrases.map((phrase) => {
        const prise = value.includes(phrase);
        return (
          <button key={phrase} type="button" className={prise ? "is-active" : ""} aria-pressed={prise}
            onClick={() => onChange(basculerPhrase(value, phrase, maxLength))}>
            {phrase}
          </button>
        );
      })}
    </div>
  );
}
