// EQ02-484 : partie « Les rôles » du guide. On choisit son module puis son rôle (agent, PCO, PCF), ou un autre compte :
// une seule fiche s'affiche. « /guide?module=1&role=pco » ouvre directement une fiche (lien de l'accueil du compte).
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import FicheModule from "./FicheModule";
import { TITRES_MOMENTS } from "./titresMoments";
import { ListeEtapes } from "./elements";
import { ROLES } from "./comptesContenu";
import type { MomentCompte, RoleGuide, Texte } from "./guideContenu";
import { MODE_DEMO } from "../pages/auth/DemoAccounts";
import { NOMS_MODULES, chargerModule } from "./modules";
import { NOMS_ROLES, ROLES_DU_MODULE, type ModuleGuide, type RoleModule } from "./modules/typesModule";
import { useTexte } from "./useTexte";

const L = {
  modules: { fr: "Vous êtes dans un module", ar: "أنتم في مقياس" },
  modulesLead: { fr: "Touchez votre module, puis votre rôle.", ar: "المسوا مقياسكم ثم دوركم." },
  autres: { fr: "Vous avez un autre compte", ar: "لديكم حساب آخر" },
  role: { fr: "Votre rôle dans le module", ar: "دوركم في المقياس" },
  mission: { fr: "À quoi sert ce rôle", ar: "فائدة هذا الدور" },
  connexion: { fr: "Où se connecter", ar: "أين يتم الدخول" },
  demo: { fr: "Compte de démonstration", ar: "حساب العرض" },
  imprimer: { fr: "Imprimer cette fiche", ar: "طباعة هذه البطاقة" },
  chargement: { fr: "Chargement…", ar: "جار التحميل…" },
  erreur: { fr: "Cette fiche n'a pas pu être chargée. Vérifiez votre réseau, puis rechargez la page.", ar: "تعذر تحميل هذه البطاقة. تحققوا من الشبكة ثم أعيدوا تحميل الصفحة." },
  limites: { fr: "Ce que vous ne faites pas", ar: "ما ليس من مهامكم" },
  wilaya: { fr: "À la wilaya", ar: "على مستوى الولاية" },
};

const MOMENTS_COMPTE: { code: MomentCompte; titre: Texte }[] = [
  { code: "avant", titre: TITRES_MOMENTS.avant },
  { code: "alerte", titre: TITRES_MOMENTS.alerte },
  { code: "plan", titre: TITRES_MOMENTS.plan },
  { code: "apres", titre: TITRES_MOMENTS.apres },
  { code: "wilaya", titre: L.wilaya },
];

const estRoleDeModule = (r: string | null): r is RoleModule => ROLES_DU_MODULE.includes(r as RoleModule);

/** Fiche d'un compte sans module (autorités, secrétaire général, citoyen…), dans l'ordre d'une crise. */
function FicheCompte({ role, onImprimer }: { role: RoleGuide; onImprimer?: () => void }) {
  const x = useTexte();
  const groupes = MOMENTS_COMPTE.map((m) => ({ ...m, etapes: role.etapes.filter((e) => e.moment === m.code) })).filter((g) => g.etapes.length > 0);
  return (
    <article className="guide-role guide-fiche" aria-labelledby={`titre-${role.id}`}>
      <header className="guide-role__tete">
        <div className="guide-fiche__titre">
          <h3 id={`titre-${role.id}`}>{x(role.nom)}</h3>
          <p className="guide-role__court">{x(role.court)}</p>
        </div>
        {onImprimer && (
          <button type="button" className="guide-bouton guide-fiche__imprimer" onClick={onImprimer}>
            {x(L.imprimer)}
          </button>
        )}
      </header>
      <div className="guide-role__infos">
        <div>
          <h4>{x(L.mission)}</h4>
          <p>{x(role.mission)}</p>
        </div>
        <dl>
          <dt>{x(L.connexion)}</dt>
          <dd>{x(role.connexion)}</dd>
          {MODE_DEMO && role.demo && role.demo.length > 0 && (
            <>
              <dt>{x(L.demo)}</dt>
              <dd>
                {role.demo.map((m) => (
                  <code key={m} dir="ltr">
                    {m}
                  </code>
                ))}
              </dd>
            </>
          )}
        </dl>
      </div>
      {groupes.map((g, i) => (
        <section key={g.code} className="guide-moment" aria-labelledby={`titre-${role.id}-${g.code}`}>
          <h4 className="guide-moment__titre" id={`titre-${role.id}-${g.code}`}>
            {x(g.titre)}
          </h4>
          <ListeEtapes
            etapes={g.etapes}
            debut={groupes.slice(0, i).reduce((n, p) => n + p.etapes.length, 0)}
            toutDeSuite={!onImprimer}
          />
        </section>
      ))}
      {role.limites.length > 0 && (
        <div className="guide-alerte">
          <strong>{x(L.limites)}</strong>
          <ul>
            {role.limites.map((l) => (
              <li key={l.fr}>{x(l)}</li>
            ))}
          </ul>
        </div>
      )}
    </article>
  );
}

/** Fiche détaillée du module, chargée à la demande. */
function FicheChargee({ numero, role, onImprimer }: { numero: number; role: RoleModule; onImprimer: () => void }) {
  const x = useTexte();
  const [guide, setGuide] = useState<ModuleGuide | null>(null);
  const [erreur, setErreur] = useState(false);
  useEffect(() => {
    let actif = true;
    chargerModule(numero).then(
      (g) => actif && setGuide(g),
      () => actif && setErreur(true),
    );
    return () => {
      actif = false;
    };
  }, [numero]);
  if (erreur) return <p className="guide-alerte" role="alert">{x(L.erreur)}</p>;
  if (!guide) return <p role="status">{x(L.chargement)}</p>;
  return <FicheModule guide={guide} nom={NOMS_MODULES[numero - 1].nom} role={role} onImprimer={onImprimer} />;
}

export default function ChoixDuGuide({ onImprimer }: { onImprimer: () => void }) {
  const x = useTexte();
  const [params, setParams] = useSearchParams();
  const roleDemande = params.get("role");
  const n = Number(params.get("module"));
  // « ?role=pco » sans module (ancien lien) : le module 1, que l'on change d'un clic.
  const module = NOMS_MODULES.some((m) => m.numero === n) ? n : estRoleDeModule(roleDemande) ? 1 : null;
  const role: RoleModule = estRoleDeModule(roleDemande) ? roleDemande : "agent";
  const compte = module === null ? ROLES.find((r) => r.id === roleDemande) : undefined;

  const fiche = useRef<HTMLDivElement>(null);
  const cle = module !== null ? `${module}-${role}` : (compte?.id ?? "");
  useEffect(() => {
    if (cle) fiche.current?.scrollIntoView({ block: "start" });
  }, [cle]);

  const choisirModule = (numero: number) => setParams({ module: String(numero), role }, { preventScrollReset: true });
  const choisirRole = (r: RoleModule) => setParams({ module: String(module), role: r }, { preventScrollReset: true });

  return (
    <>
      <h3 className="guide-sous-titre">{x(L.modules)}</h3>
      <p className="guide-lead">{x(L.modulesLead)}</p>
      <div className="guide-modules">
        {NOMS_MODULES.map((m) => (
          <button
            key={m.numero}
            type="button"
            className="guide-modules__un"
            aria-pressed={module === m.numero}
            onClick={() => choisirModule(m.numero)}
          >
            <b>{m.numero}</b>
            <span>{x(m.nom)}</span>
          </button>
        ))}
      </div>

      <h3 className="guide-sous-titre">{x(L.autres)}</h3>
      <div className="guide-choix">
        {ROLES.map((r) => (
          <button
            key={r.id}
            type="button"
            className="guide-choix__role"
            aria-pressed={compte?.id === r.id}
            onClick={() => setParams({ role: r.id }, { preventScrollReset: true })}
          >
            <strong>{x(r.nom)}</strong>
            <small>{x(r.court)}</small>
          </button>
        ))}
      </div>

      <div ref={fiche} className="guide-choisie">
        {module !== null && (
          <>
            <div className="guide-onglets" role="group" aria-label={x(L.role)}>
              {ROLES_DU_MODULE.map((r) => (
                <button key={r} type="button" aria-pressed={role === r} onClick={() => choisirRole(r)}>
                  <strong>{x(NOMS_ROLES[r].nom)}</strong>
                  <small>{x(NOMS_ROLES[r].aide)}</small>
                </button>
              ))}
            </div>
            <FicheChargee key={module} numero={module} role={role} onImprimer={onImprimer} />
          </>
        )}
        {compte && <FicheCompte role={compte} onImprimer={onImprimer} />}
      </div>
    </>
  );
}

/** Toutes les fiches à la suite, pour imprimer le guide entier. */
export function ToutesLesFiches({ modules }: { modules: ModuleGuide[] }) {
  return (
    <>
      {modules.flatMap((g) =>
        ROLES_DU_MODULE.map((r) => (
          <FicheModule key={`${g.numero}-${r}`} guide={g} nom={NOMS_MODULES[g.numero - 1].nom} role={r} />
        )),
      )}
      {ROLES.map((r) => (
        <FicheCompte key={r.id} role={r} />
      ))}
    </>
  );
}
