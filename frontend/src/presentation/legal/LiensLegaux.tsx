// Tâche 61 : liens vers les quatre pages légales, en bas de chaque écran (accueil, connexion, espaces citoyen,
// professionnel et administrateur, pages d'accès refusé et d'attente).
import { Link } from "react-router";
import { useI18n } from "../../application/i18n";
import { PAGES_LEGALES } from "./liste";
import "./legal.css";

export default function LiensLegaux({ sombre = false }: { sombre?: boolean }) {
  const { t } = useI18n();
  return (
    <nav className={`liens-legaux${sombre ? " liens-legaux--sombre" : ""}`} aria-label={t("leg.nav")}>
      {PAGES_LEGALES.map((p) => (
        <Link key={p.to} to={p.to}>
          {t(p.label)}
        </Link>
      ))}
    </nav>
  );
}
