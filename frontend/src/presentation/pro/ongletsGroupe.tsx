// Boutons à onglets du menu hors plan (17/12) : sur une page d'un groupe (Plan ORSEC, Zones, Mon équipe…), les autres
// pages du groupe sont des onglets au-dessus de la page. Les adresses ne changent pas.
// Suite 10, tâche 71 (revue IHM) : un onglet peut ouvrir une deuxième rangée (« Plan ORSEC » : Le plan, Plans réels,
// Plans d'exercice ; sous « Le plan » : rédaction, commission, fiche…). La première rangée reste courte.

import { Link, useLocation } from "react-router";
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
  const actif = entree.onglets.find((o) => o.pages.some((p) => p.path === chemin));
  const libelle = (o: (typeof entree.onglets)[number]) => (o.libelle ? t(o.libelle) : tc(navLabelOf(o.pages[0], user)));
  return (
    <>
      <nav className={`${space}-tabs ep-onglets-groupe`} aria-label={t("ep.g.aria", { groupe: t(entree.groupe.libelle) })}>
        {entree.onglets.map((o) => {
          const estActif = o === actif;
          return (
            <Link
              key={o.chemin}
              to={`/pro/${o.pages[0].path}`}
              className={`${space}-tab${estActif ? " is-active" : ""}`}
              aria-current={estActif ? "page" : undefined}
            >
              {libelle(o)}
              {o.pages.map((p) => (
                <MenuBadge key={p.path} path={p.path} user={user} />
              ))}
            </Link>
          );
        })}
      </nav>
      {actif && actif.pages.length > 1 && (
        <nav className="ep-sous-onglets" aria-label={t("ep.g.sousAria", { onglet: libelle(actif) })}>
          {actif.pages.map((p) => (
            <Link
              key={p.path}
              to={`/pro/${p.path}`}
              className={`ep-sous-onglet${p.path === chemin ? " is-active" : ""}`}
              aria-current={p.path === chemin ? "page" : undefined}
            >
              {tc(navLabelOf(p, user))}
              <MenuBadge path={p.path} user={user} />
            </Link>
          ))}
        </nav>
      )}
    </>
  );
}
