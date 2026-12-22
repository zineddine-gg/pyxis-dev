// Suite 12, tâche 96 : guide d'utilisation de CADM, public (sans compte), en français et en arabe.
// Ouvert depuis l'accueil public, l'espace citoyen, l'accueil de l'espace professionnel et le bas de chaque écran.
// « /guide?module=1&role=pco » ouvre directement une fiche. Les fiches des modules sont dans modules/, le reste dans
// guideContenu.ts.
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { useI18n } from "../../application/i18n";
import { applyTheme } from "../../application/theme";
import logo from "../assets/Logo CADM.png";
import LanguageToggle from "../components/LanguageToggle";
import ThemeToggle from "../components/ThemeToggle";
import LiensLegaux from "../legal/LiensLegaux";
import ChoixDuGuide, { ToutesLesFiches } from "./ChoixDuGuide";
import { Figure } from "./elements";
import {
  CHAINE,
  COMMUN,
  CONNEXION,
  GLOSSAIRE,
  IA,
  INTRO,
  PARCOURS,
  PRINCIPES,
  type Texte,
} from "./guideContenu";
import { ROLES } from "./comptesContenu";
import { NOMS_MODULES, chargerModule } from "./modules";
import { NOMS_ROLES, type ModuleGuide, type RoleModule } from "./modules/typesModule";
import { useTexte } from "./useTexte";
import "./guide.css";

/** Libellés de la page elle-même. */
const L = {
  accueil: { fr: "Accueil", ar: "الصفحة الرئيسية" },
  imprimer: { fr: "Tout imprimer ou PDF", ar: "طباعة الكل أو PDF" },
  sommaire: { fr: "Sommaire", ar: "الفهرس" },
  principes: { fr: "Les principes", ar: "المبادئ" },
  chaine: { fr: "La chaîne d'alerte", ar: "سلسلة الإنذار" },
  chaineLead: {
    fr: "Chaque niveau ne passe la main au suivant que si la situation le dépasse. CADM suit ce circuit, sans raccourci.",
    ar: "لا يسلّم كل مستوى الأمر إلى المستوى الموالي إلا إذا تجاوزه الوضع. يتبع CADM هذا المسار دون اختصار.",
  },
  roles: { fr: "Les rôles", ar: "الأدوار" },
  rolesLead: {
    fr: "Choisissez votre fiche : votre mission et, écran par écran, comment faire, avant, pendant et après la crise.",
    ar: "اختاروا بطاقتكم: مهمتكم وطريقة العمل شاشة بشاشة، قبل الأزمة وأثناءها وبعدها.",
  },
  ia: { fr: "L'IA", ar: "الذكاء الاصطناعي" },
  commun: { fr: "Pour tous les comptes", ar: "لكل الحسابات" },
  parcours: { fr: "Parcours de démonstration", ar: "مسار العرض" },
  glossaire: { fr: "Glossaire", ar: "المصطلحات" },
  haut: { fr: "Haut de page", ar: "أعلى الصفحة" },
  jamais: { fr: "Ce que l'IA ne fait jamais", ar: "ما لا يفعله الذكاء الاصطناعي أبدا" },
};

export default function GuidePage() {
  const { lang } = useI18n();
  const x = useTexte();
  // « Tout imprimer » affiche toutes les fiches le temps de l'impression ; « Imprimer cette fiche » n'imprime qu'elle.
  const [impression, setImpression] = useState<"fiche" | ModuleGuide[] | null>(null);
  const page = useRef<HTMLDivElement>(null);

  const imprimerTout = () =>
    void Promise.all(NOMS_MODULES.map((m) => chargerModule(m.numero))).then(
      (g) => setImpression(g.filter((m) => m !== null)),
      () => setImpression([]),
    );

  // En mode sombre, l'impression se fait quand même sur fond blanc (bouton de la page ou Ctrl + P).
  useEffect(() => {
    let sombre = false;
    const avant = () => {
      sombre ||= document.documentElement.dataset.theme === "dark";
      applyTheme("light");
    };
    const apres = () => {
      if (sombre) applyTheme("dark");
      sombre = false;
    };
    window.addEventListener("beforeprint", avant);
    window.addEventListener("afterprint", apres);
    return () => {
      window.removeEventListener("beforeprint", avant);
      window.removeEventListener("afterprint", apres);
      apres();
    };
  }, []);

  useEffect(() => {
    if (!impression) return;
    let actif = true;
    const fin = () => setImpression(null);
    window.addEventListener("afterprint", fin);
    // Les captures doivent être chargées avant l'impression (celles de la fiche attendent sinon le défilement).
    const images = Array.from(page.current?.querySelectorAll<HTMLImageElement>(".guide-figure img") ?? []);
    for (const i of images) i.loading = "eager";
    void Promise.allSettled(images.map((i) => i.decode())).then(() => actif && window.print());
    return () => {
      actif = false;
      window.removeEventListener("afterprint", fin);
    };
  }, [impression]);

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
    <div className={`guide${impression === "fiche" ? " guide--une-fiche" : ""}`} id="guide-haut" ref={page}>
      <header className="guide-barre">
        <Link to="/" className="guide-barre__marque">
          <img src={logo} alt="" />
          <span>CADM</span>
        </Link>
        <div className="guide-barre__actions">
          <Link to="/" className="guide-barre__large">
            {x(L.accueil)}
          </Link>
          <button type="button" className="guide-bouton guide-barre__large" onClick={imprimerTout}>
            {x(L.imprimer)}
          </button>
          <LanguageToggle />
          <ThemeToggle />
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
          {Array.isArray(impression) ? (
            <ToutesLesFiches modules={impression} />
          ) : (
            <ChoixDuGuide onImprimer={() => setImpression("fiche")} />
          )}
          <p className="guide-haut">
            <a href="#guide-haut">↑ {x(L.haut)}</a>
          </p>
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
              const role = ROLES.find((r) => r.id === e.qui) ?? NOMS_ROLES[e.qui as RoleModule];
              return (
                <li key={i}>
                  <span className="guide-parcours__qui">
                    {role ? x(role.nom) : e.qui}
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
