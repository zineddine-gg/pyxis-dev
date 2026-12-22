// Tâche 61 : liens vers les quatre pages légales, en bas de chaque écran (accueil, connexion, espaces citoyen,
// professionnel et administrateur, pages d'accès refusé et d'attente).
import { Link } from "react-router";
import { useI18n } from "../../application/i18n";
import { GUIDE_PATH } from "../../config";
import { PAGES_LEGALES } from "./liste";
import "./legal.css";

export default function LiensLegaux({ sombre = false }: { sombre?: boolean }) {
  const { t } = useI18n();
  return (
    <nav className={`liens-legaux${sombre ? " liens-legaux--sombre" : ""}`} aria-label={t("leg.nav")}>
      {/* Suite 12, tâche 96 : le guide d'utilisation, en premier. */}
      <Link to={GUIDE_PATH}>{t("s12.guide.lien")}</Link>
      {PAGES_LEGALES.map((p) => (
        <Link key={p.to} to={p.to}>
          {t(p.label)}
        </Link>
      ))}
    </nav>
  );
}
