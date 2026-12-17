// Boutons à onglets du menu hors plan (17/12) : sur une page d'un groupe (Plan ORSEC, Zones, Exercices, Rapports, Mon
// équipe…), les autres pages du groupe sont des onglets au-dessus de la page. Les adresses ne changent pas.

import { NavLink, useLocation } from "react-router";
import { useI18n } from "../../application/i18n";
import type { User } from "../../domain/auth";
import { MenuBadge } from "./badges";
import { groupeDe, navLabelOf } from "./menu";
import { useSpace } from "./space";

export function OngletsGroupe({ user }: { user: User }) {
  const { pathname } = useLocation();
  const { t, tc } = useI18n();
  const space = useSpace();
  const chemin = pathname.replace(/^\/pro\/?/, "").split("/")[0];
  const entree = chemin ? groupeDe(user, chemin) : undefined;
  if (!entree) return null;
  return (
    <nav className={`${space}-tabs ep-onglets-groupe`} aria-label={t("ep.g.aria", { groupe: t(entree.groupe.libelle) })}>
      {entree.items.map((item) => (
        <NavLink key={item.path} to={`/pro/${item.path}`} className={({ isActive }) => `${space}-tab${isActive ? " is-active" : ""}`}>
          {tc(navLabelOf(item, user))}
          <MenuBadge path={item.path} user={user} />
        </NavLink>
      ))}
    </nav>
  );
}
