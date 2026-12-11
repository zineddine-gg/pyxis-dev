// Texte libre écrit par quelqu'un d'autre (description d'un signalement, compte rendu, rapport, consignes, motif) avec
// un petit bouton « Traduire » : la traduction est faite sur le serveur par un modèle local (sans Internet) et
// s'affiche sous le texte, avec la mention « Traduction automatique locale » et un retour à l'original.
// Par défaut vers la langue de l'interface (français ou arabe) ; la flèche propose aussi les autres langues, kabyle
// et anglais compris. Sans moteur de traduction installé, seul le texte est affiché.

import { useState, type MouseEvent, type ReactNode } from "react";
import { useI18n } from "../../application/i18n";
import { langueProbable, traduire, useEtatTraduction, type LangueTraduction } from "../../application/traduction";
import { errorMessage } from "../../application/useAsync";
import "./TexteTraduisible.css";

type Props = {
  texte: string | null | undefined;
  /** Élément qui porte le texte (paragraphe par défaut) et sa classe, comme avant l'ajout de la traduction. */
  as?: "p" | "div";
  className?: string;
  /** Libellé affiché devant le texte (ex. « Consignes : »), jamais traduit par le modèle. */
  avant?: ReactNode;
  title?: string;
};

const LANGUES: LangueTraduction[] = ["fr", "ar", "kab", "en"];
const SENS = (langue: LangueTraduction) => (langue === "ar" ? "rtl" : "ltr");

// « pour » : le texte traduit ; si le texte affiché change (mise à jour en direct), l'ancienne traduction est oubliée.
type Resultat = { texte: string; cible: LangueTraduction; deja: boolean; pour: string };

export default function TexteTraduisible({ texte, as: Balise = "p", className, avant, title }: Props) {
  const { t, lang } = useI18n();
  const etat = useEtatTraduction();
  const [resultat, setResultat] = useState<Resultat | null>(null);
  const [travail, setTravail] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [choix, setChoix] = useState(false);

  const contenu = (texte ?? "").trim();
  const disponible = (etat.data?.disponible ?? false) && contenu.length >= 2;
  const source = langueProbable(contenu);
  // Vers la langue de l'interface ; un texte déjà dans cette langue part vers l'autre (français ↔ arabe).
  const cibleParDefaut: LangueTraduction = source === lang ? (lang === "fr" ? "ar" : "fr") : lang;
  const nom = (langue: LangueTraduction) => t(`s3.tr.lang.${langue}`);

  async function lancer(cible: LangueTraduction, e?: MouseEvent) {
    e?.stopPropagation();
    setErreur(null);
    setChoix(false);
    setTravail(true);
    try {
      const r = await traduire(contenu, cible);
      setResultat({ texte: r.texte, cible, deja: r.source === r.cible, pour: contenu });
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setTravail(false);
    }
  }

  function basculerChoix(e: MouseEvent) {
    e.stopPropagation();
    setChoix((c) => !c);
  }

  function original(e: MouseEvent) {
    e.stopPropagation();
    setResultat(null);
  }

  const actuel = resultat?.pour === contenu ? resultat : null;
  const traduction = actuel && !actuel.deja ? actuel : null;

  return (
    <div className="traduisible">
      {/* Sans libellé, le sens suit le texte (dir="auto"). Avec un libellé (dans la langue de l'interface), le
          paragraphe garde le sens de l'interface et le texte est isolé (<bdi>) : un texte français sous un libellé
          arabe ne passe pas de droite à gauche (point final rejeté au début), et inversement. */}
      <Balise className={className} dir={avant ? undefined : "auto"} title={title}>
        {avant}
        {avant ? <bdi>{texte}</bdi> : texte}
      </Balise>
      {disponible && !traduction && (
        <div className="traduisible__bar">
          <button
            type="button"
            className="traduisible__btn"
            disabled={travail}
            title={t("s3.tr.translateTo", { l: nom(cibleParDefaut) })}
            onClick={(e) => void lancer(cibleParDefaut, e)}
          >
            <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M4 5h8M8 3v2M10 5c-1 4-3 7-6 9M6 9c1 2 3 4 5 5M13 21l4-9 4 9M14.5 18h5" />
            </svg>
            {travail ? t("s3.tr.working") : t("s3.tr.translate")}
          </button>
          <button
            type="button"
            className={`traduisible__btn${choix ? " is-active" : ""}`}
            disabled={travail}
            aria-expanded={choix}
            aria-label={t("s3.tr.other")}
            title={t("s3.tr.other")}
            onClick={basculerChoix}
          >
            ▾
          </button>
          {choix &&
            LANGUES.filter((l) => l !== source).map((l) => (
              <button key={l} type="button" className="traduisible__btn" onClick={(e) => void lancer(l, e)}>
                {nom(l)}
              </button>
            ))}
          {actuel?.deja && <span className="traduisible__info">{t("s3.tr.same", { l: nom(actuel.cible) })}</span>}
          {erreur && <span className="traduisible__error">{erreur}</span>}
        </div>
      )}
      {traduction && (
        <div className="traduisible__resultat">
          <p dir={SENS(traduction.cible)} lang={traduction.cible}>
            {traduction.texte}
          </p>
          <div className="traduisible__mention">
            <span>
              {t("s3.tr.note")} · {nom(traduction.cible)}
            </span>
            <button type="button" className="traduisible__btn" onClick={original}>
              {t("s3.tr.original")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
