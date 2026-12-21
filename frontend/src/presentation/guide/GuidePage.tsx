// Suite 12, tâche 96 : guide d'utilisation de CADM, public (sans compte), en français et en arabe.
// Ouvert depuis l'accueil public, l'espace citoyen, l'accueil de l'espace professionnel et le bas de chaque écran.
// « /guide?role=pco » ouvre directement la partie d'un rôle. Le contenu est dans guideContenu.ts.
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useI18n } from "../../application/i18n";
import logo from "../assets/Logo CADM.png";
import LanguageToggle from "../components/LanguageToggle";
import LiensLegaux from "../legal/LiensLegaux";
import { MODE_DEMO } from "../pages/auth/DemoAccounts";
import {
  CHAINE,
  COMMUN,
  CONNEXION,
  GLOSSAIRE,
  IA,
  INTRO,
  PARCOURS,
  PRINCIPES,
  ROLES,
  type Capture,
  type RoleGuide,
  type Texte,
} from "./guideContenu";
import "./guide.css";

/** Libellés de la page elle-même. */
const L = {
  accueil: { fr: "Accueil", ar: "الصفحة الرئيسية" },
  imprimer: { fr: "Imprimer ou PDF", ar: "طباعة أو PDF" },
  sommaire: { fr: "Sommaire", ar: "الفهرس" },
  principes: { fr: "Les principes", ar: "المبادئ" },
  chaine: { fr: "La chaîne d'alerte", ar: "سلسلة الإنذار" },
  chaineLead: {
    fr: "Chaque niveau ne passe la main au suivant que si la situation le dépasse. CADM suit ce circuit, sans raccourci.",
    ar: "لا يسلّم كل مستوى الأمر إلى المستوى الموالي إلا إذا تجاوزه الوضع. يتبع CADM هذا المسار دون اختصار.",
  },
  roles: { fr: "Les rôles", ar: "الأدوار" },
  rolesLead: {
    fr: "Choisissez votre rôle : vous trouverez à quoi il sert et, écran par écran, comment faire.",
    ar: "اختاروا دوركم: ستجدون فائدته، وطريقة العمل شاشة بشاشة.",
  },
  ia: { fr: "L'IA", ar: "الذكاء الاصطناعي" },
  commun: { fr: "Pour tous les comptes", ar: "لكل الحسابات" },
  parcours: { fr: "Parcours de démonstration", ar: "مسار العرض" },
  glossaire: { fr: "Glossaire", ar: "المصطلحات" },
  mission: { fr: "À quoi sert ce rôle", ar: "فائدة هذا الدور" },
  connexion: { fr: "Où se connecter", ar: "أين يتم الدخول" },
  demo: { fr: "Compte de démonstration", ar: "حساب العرض" },
  ou: { fr: "Où", ar: "أين" },
  aSavoir: { fr: "À savoir", ar: "للعلم" },
  etape: { fr: "Étape", ar: "الخطوة" },
  captureAVenir: { fr: "Capture à venir", ar: "صورة الشاشة قريبا" },
  haut: { fr: "Haut de page", ar: "أعلى الصفحة" },
  jamais: { fr: "Ce que l'IA ne fait jamais", ar: "ما لا يفعله الذكاء الاصطناعي أبدا" },
  voirRole: { fr: "Voir le guide", ar: "عرض الدليل" },
};

function useTexte() {
  const { lang } = useI18n();
  return (t: Texte) => (lang === "ar" ? t.ar : t.fr);
}

/** Capture de l'écran ; tant que le fichier n'existe pas, un cadre dit ce qu'elle montrera. */
function Figure({ capture, numero }: { capture: Capture; numero?: string }) {
  const x = useTexte();
  const [absente, setAbsente] = useState(false);
  return (
    <figure className="guide-figure">
      {absente ? (
        <div className="guide-figure__vide" role="img" aria-label={x(capture.legende)}>
          <span aria-hidden="true">🖼️</span>
          <strong>{x(L.captureAVenir)}</strong>
          <span>{x(capture.legende)}</span>
        </div>
      ) : (
        <img src={capture.fichier} alt={x(capture.legende)} loading="lazy" onError={() => setAbsente(true)} />
      )}
      <figcaption>
        {numero && <span className="guide-figure__num">{numero}</span>}
        {x(capture.legende)}
      </figcaption>
    </figure>
  );
}

function SectionRole({ role, actif }: { role: RoleGuide; actif: boolean }) {
  const x = useTexte();
  return (
    <section id={`role-${role.id}`} className={`guide-role${actif ? " is-actif" : ""}`} aria-labelledby={`titre-${role.id}`}>
      <header className="guide-role__tete">
        <span className="guide-role__icone" aria-hidden="true">
          {role.icone}
        </span>
        <div>
          <h3 id={`titre-${role.id}`}>{x(role.nom)}</h3>
          <p className="guide-role__court">{x(role.court)}</p>
        </div>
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

      <ol className="guide-etapes">
        {role.etapes.map((e, i) => (
          <li key={i} className="guide-etape">
            <div className="guide-etape__num" aria-hidden="true">
              {i + 1}
            </div>
            <div className="guide-etape__corps">
              <h4>
                <span className="guide-sr">
                  {x(L.etape)} {i + 1} :{" "}
                </span>
                {x(e.titre)}
              </h4>
              {e.ou && (
                <p className="guide-etape__ou">
                  <span>{x(L.ou)}</span> {x(e.ou)}
                </p>
              )}
              <p>{x(e.texte)}</p>
              {e.aSavoir && (
                <p className="guide-astuce">
                  <strong>{x(L.aSavoir)} :</strong> {x(e.aSavoir)}
                </p>
              )}
              {e.capture && <Figure capture={e.capture} />}
            </div>
          </li>
        ))}
      </ol>
      <p className="guide-haut">
        <a href="#guide-haut">↑ {x(L.haut)}</a>
      </p>
    </section>
  );
}

export default function GuidePage() {
  const { lang } = useI18n();
  const x = useTexte();
  const [params] = useSearchParams();
  const roleDemande = params.get("role");
  const roleActif = ROLES.some((r) => r.id === roleDemande) ? roleDemande : null;

  // Ouvert depuis l'espace d'un rôle : aller directement à sa partie.
  useEffect(() => {
    if (!roleActif) return;
    const el = document.getElementById(`role-${roleActif}`);
    el?.scrollIntoView({ block: "start" });
  }, [roleActif]);

  useEffect(() => {
    const avant = document.title;
    document.title = `${lang === "ar" ? INTRO.titre.ar : INTRO.titre.fr} · CADM`;
    return () => {
      document.title = avant;
    };
  }, [lang]);

  const sommaire: { id: string; label: Texte }[] = [
    { id: "principes", label: L.principes },
    { id: "chaine", label: L.chaine },
    { id: "connexion", label: CONNEXION.titre },
    { id: "roles", label: L.roles },
    { id: "ia", label: L.ia },
    { id: "commun", label: L.commun },
    { id: "parcours", label: L.parcours },
    { id: "glossaire", label: L.glossaire },
  ];

  return (
    <div className="guide" id="guide-haut">
      <header className="guide-barre">
        <Link to="/" className="guide-barre__marque">
          <img src={logo} alt="" />
          <span>CADM</span>
        </Link>
        <div className="guide-barre__actions">
          <Link to="/">{x(L.accueil)}</Link>
          <button type="button" className="guide-bouton" onClick={() => window.print()}>
            {x(L.imprimer)}
          </button>
          <LanguageToggle />
        </div>
      </header>

      <section className="guide-hero">
        <p className="guide-hero__sur">CADM · ORSEC</p>
        <h1>{x(INTRO.titre)}</h1>
        <p className="guide-hero__sous">{x(INTRO.sousTitre)}</p>
        <p>{x(INTRO.presentation)}</p>
      </section>

      <nav className="guide-sommaire" aria-label={x(L.sommaire)}>
        {sommaire.map((s) => (
          <a key={s.id} href={`#${s.id}`}>
            {x(s.label)}
          </a>
        ))}
      </nav>

      <main className="guide-contenu">
        <section id="principes" className="guide-bloc">
          <h2>{x(L.principes)}</h2>
          <div className="guide-cartes">
            {PRINCIPES.map((p, i) => (
              <article key={i} className="guide-carte">
                <span className="guide-carte__icone" aria-hidden="true">
                  {p.icone}
                </span>
                <h3>{x(p.titre)}</h3>
                <p>{x(p.texte)}</p>
              </article>
            ))}
          </div>
        </section>

        <section id="chaine" className="guide-bloc">
          <h2>{x(L.chaine)}</h2>
          <p className="guide-lead">{x(L.chaineLead)}</p>
          <ol className="guide-chaine">
            {CHAINE.map((c, i) => (
              <li key={i}>
                <strong>{x(c.qui)}</strong>
                <span>{x(c.fait)}</span>
              </li>
            ))}
          </ol>
        </section>

        <section id="connexion" className="guide-bloc">
          <h2>{x(CONNEXION.titre)}</h2>
          <ol className="guide-liste-num">
            {CONNEXION.etapes.map((e, i) => (
              <li key={i}>{x(e)}</li>
            ))}
          </ol>
          <Figure capture={CONNEXION.capture} />
        </section>

        <section id="roles" className="guide-bloc">
          <h2>{x(L.roles)}</h2>
          <p className="guide-lead">{x(L.rolesLead)}</p>
          <div className="guide-choix">
            {ROLES.map((r) => (
              <a key={r.id} href={`#role-${r.id}`} className={`guide-choix__role${roleActif === r.id ? " is-actif" : ""}`}>
                <span aria-hidden="true">{r.icone}</span>
                <strong>{x(r.nom)}</strong>
                <small>{x(r.court)}</small>
              </a>
            ))}
          </div>
          {ROLES.map((r) => (
            <SectionRole key={r.id} role={r} actif={roleActif === r.id} />
          ))}
        </section>

        <section id="ia" className="guide-bloc">
          <h2>{x(IA.titre)}</h2>
          <p className="guide-lead">{x(IA.lead)}</p>
          <table className="guide-table">
            <tbody>
              {IA.points.map((p, i) => (
                <tr key={i}>
                  <th scope="row">{x(p.qui)}</th>
                  <td>{x(p.quoi)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="guide-alerte">
            <strong>{x(L.jamais)} :</strong> {x(IA.jamais)}
          </p>
        </section>

        <section id="commun" className="guide-bloc">
          <h2>{x(L.commun)}</h2>
          <div className="guide-cartes guide-cartes--serrees">
            {COMMUN.map((c, i) => (
              <article key={i} className="guide-carte">
                <h3>{x(c.titre)}</h3>
                <p>{x(c.texte)}</p>
              </article>
            ))}
          </div>
        </section>

        <section id="parcours" className="guide-bloc">
          <h2>{x(PARCOURS.titre)}</h2>
          <p className="guide-lead">{x(PARCOURS.lead)}</p>
          <ol className="guide-parcours">
            {PARCOURS.etapes.map((e, i) => {
              const role = ROLES.find((r) => r.id === e.qui);
              return (
                <li key={i}>
                  <span className="guide-parcours__qui">
                    {role ? `${role.icone} ${x(role.nom)}` : e.qui}
                  </span>
                  <span>{x(e.texte)}</span>
                </li>
              );
            })}
          </ol>
        </section>

        <section id="glossaire" className="guide-bloc">
          <h2>{x(L.glossaire)}</h2>
          <dl className="guide-glossaire">
            {GLOSSAIRE.map((g, i) => (
              <div key={i}>
                <dt>{x(g.mot)}</dt>
                <dd>{x(g.sens)}</dd>
              </div>
            ))}
          </dl>
        </section>
      </main>

      <LiensLegaux />
    </div>
  );
}
