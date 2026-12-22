// Encadré « Ce que disent les textes » : articles des textes officiels, mot pour mot. Ils viennent de la recherche
// sans IA (route /api/assistant/textes-officiels, affichée avant la réponse) ou, à défaut, des passages lus par l'IA.
import { useI18n } from "../../../application/i18n";
import type { ArticleOfficiel } from "../../../data/assistantBaseApi";
import "./articles.css";

type Props = { articles: ArticleOfficiel[] };

export default function ArticlesTrouves({ articles }: Props) {
  const { t } = useI18n();
  if (articles.length === 0) return null;
  return (
    <section className="art-trouves" aria-label={t("s6.articles.titre")}>
      <strong className="art-titre">{t("s6.articles.titre")}</strong>
      <p className="art-aide">{t("s6.articles.aide")}</p>
      {articles.map((a) => (
        <div className="art-bloc" key={`${a.reference}|${a.article}`}>
          <div className="art-ref">
            <bdi>
              {a.reference}
              {a.langue === "ar" ? "، " : ", "}
              {a.article.replace("art.", t("s6.articles.article"))}
            </bdi>
            {!a.complet && <span className="art-extrait"> · {t("s6.articles.extrait")}</span>}
          </div>
          <blockquote className="art-texte" lang={a.langue ?? "fr"} dir={a.langue === "ar" ? "rtl" : "ltr"}>
            {a.texte}
          </blockquote>
        </div>
      ))}
    </section>
  );
}
