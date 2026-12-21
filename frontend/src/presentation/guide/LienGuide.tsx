// Suite 12, tâche 96 : encart « Comment utiliser CADM ? » des accueils (citoyen et professionnel). Il ouvre le guide
// directement sur la partie du rôle du compte. Volontairement léger : le contenu du guide n'est chargé qu'à l'ouverture.
import { Link } from "react-router";
import { useI18n } from "../../application/i18n";
import type { RoleCode } from "../../domain/auth";
import { lienDuGuide } from "./partiesGuide";
import "./lienGuide.css";

export default function LienGuide({ role }: { role?: RoleCode | null }) {
  const { t } = useI18n();
  return (
    <Link to={lienDuGuide(role)} className="lien-guide">
      <span className="lien-guide__icone" aria-hidden="true">
        📘
      </span>
      <span className="lien-guide__texte">
        <strong>{t("s12.guide.titre")}</strong>
        <span>{t("s12.guide.texte")}</span>
      </span>
      <span className="lien-guide__aller">{t("s12.guide.ouvrir")} →</span>
    </Link>
  );
}
