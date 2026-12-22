// EQ02-484 : fiche d'un rôle (agent, PCO ou PCF) dans un module, dans l'ordre d'une crise.
import { MODE_DEMO } from "../pages/auth/DemoAccounts";
import { ListeEtapes } from "./elements";
import type { Texte } from "./guideContenu";
import { MOMENTS, NOMS_ROLES, type ModuleGuide, type MomentGuide, type RoleModule } from "./modules/typesModule";
import { useTexte } from "./useTexte";

export const TITRES_MOMENTS: Record<MomentGuide, Texte> = {
  avant: { fr: "Avant la crise", ar: "قبل الأزمة" },
  alerte: { fr: "Une alerte arrive", ar: "عند وصول إنذار" },
  plan: { fr: "Pendant le plan ORSEC", ar: "أثناء مخطط ORSEC" },
  apres: { fr: "Après", ar: "بعد ذلك" },
};

const L = {
  module: { fr: "Module", ar: "المقياس" },
  leModule: { fr: "Votre module", ar: "مقياسكم" },
  vous: { fr: "Votre rôle", ar: "دوركم" },
  limites: { fr: "Ce que vous ne faites pas", ar: "ما ليس من مهامكم" },
  demo: { fr: "Compte de démonstration", ar: "حساب العرض" },
  imprimer: { fr: "Imprimer cette fiche", ar: "طباعة هذه البطاقة" },
};

type Props = {
  guide: ModuleGuide;
  nom: Texte;
  role: RoleModule;
  /** Absent quand tout le guide est imprimé. */
  onImprimer?: () => void;
};

export default function FicheModule({ guide, nom, role, onImprimer }: Props) {
  const x = useTexte();
  const fiche = guide.fiches[role];
  const id = `fiche-m${guide.numero}-${role}`;
  // Numérotation continue : le moment suivant reprend après la dernière étape du précédent.
  const debuts = MOMENTS.map((_, i) => MOMENTS.slice(0, i).reduce((n, m) => n + fiche.moments[m].length, 0));
  return (
    <article className="guide-role guide-fiche" aria-labelledby={id}>
      <header className="guide-role__tete">
        <div className="guide-fiche__titre">
          <h3 id={id}>
            {x(NOMS_ROLES[role].nom)} · {x(L.module)} {guide.numero}
          </h3>
          <p className="guide-role__court">{x(fiche.court)}</p>
        </div>
        {onImprimer && (
          <button type="button" className="guide-bouton guide-fiche__imprimer" onClick={onImprimer}>
            {x(L.imprimer)}
          </button>
        )}
      </header>

      <div className="guide-role__infos">
        <div>
          <h4>{x(L.vous)}</h4>
          <p>{x(fiche.mission)}</p>
          {MODE_DEMO && fiche.demo.length > 0 && (
            <p>
              {x(L.demo)} :{" "}
              {fiche.demo.map((m) => (
                <code key={m} dir="ltr">
                  {m}
                </code>
              ))}
            </p>
          )}
        </div>
        <div>
          <h4>
            {x(L.leModule)} : {x(nom)}
          </h4>
          <p>{x(guide.mission)}</p>
        </div>
      </div>

      {MOMENTS.map((m, i) =>
        fiche.moments[m].length === 0 ? null : (
          <section key={m} className="guide-moment" aria-labelledby={`${id}-${m}`}>
            <h4 className="guide-moment__titre" id={`${id}-${m}`}>
              {x(TITRES_MOMENTS[m])}
            </h4>
            <ListeEtapes etapes={fiche.moments[m]} debut={debuts[i]} toutDeSuite={!onImprimer} />
          </section>
        ),
      )}

      <div className="guide-alerte">
        <strong>{x(L.limites)}</strong>
        <ul>
          {fiche.limites.map((l) => (
            <li key={l.fr}>{x(l)}</li>
          ))}
        </ul>
      </div>
    </article>
  );
}
