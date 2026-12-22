// Consultation du plan ORSEC : reproduction en HTML/CSS du canevas officiel 2022 (references/canevas/), toujours en
// arabe (RTL), quelle que soit la langue de l'interface (seuls les boutons, le filtre, les formulaires et la navigation
// suivent la langue de l'interface). Suite 3, tâche 20 : chaque feuille est une page A4 dont le numéro vient du plan
// des pages (domain/canevasPagination.ts) ; la table des matières et la navigation donnent les vrais numéros imprimés.
// Le rendu des feuilles est dans CanevasFeuilles.tsx.

import { ajusterFeuilles } from "./ajustementImpression";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { I18nContext, translate, useI18n, type I18nContextValue } from "../../../application/i18n";
import { traduireContenu } from "../../../application/i18n/contenu";
import { useImageSynthese } from "../../../application/cachets";
import { useReferentiel } from "../../../application/orsec";
import { usePlansOrsec, usePreparation, useReferentielInondation, useZonesRisque } from "../../../application/sprint3";
import { useAsync } from "../../../application/useAsync";
import { redactionApi } from "../../../data/sprint3Api";
import { CANEVAS, TYPES_AR, repartirMembres } from "../../../domain/canevas";
import {
  feuilleVisible,
  numeroFiche,
  paginer,
  premieresPages,
  sectionsDuNiveau,
  type DonneesCanevas,
  type NiveauCanevas,
  type SectionCanevas,
} from "../../../domain/canevasPagination";
import type { Module, ModuleParType } from "../../../domain/orsec";
import { estVide, type Fiche, type PlanOrsec } from "../../../domain/redaction";
import { btn, useSpace } from "../space";
import { Badge, Empty, PageHead, type Tone } from "../ui";
import { FeuilleCanevas, type ContexteCanevas, type TypeDoc } from "./CanevasFeuilles";

/* ------------------------------------------------------------------ sections */

/** Libellés de navigation des sections du canevas (arabe, français). */
const LIBELLES_SECTIONS: Record<SectionCanevas, [string, string]> = {
  intro: ["مدخل المخطط", "Présentation, références légales et territoire"],
  "01": ["الخرائط", "Cartographie et risques"],
  "02": ["جدول توزيع المقاييس حسب طبيعة الكارثة", "Modules par catastrophe et par phase"],
  "03": ["معلومات حول مسؤول المقياس ومستخلفه", "Responsables des modules et suppléants"],
  "04": ["هيكل مخطط تنظيم النجدة", "Organisation et activation du plan"],
  "05": ["آلية سير مخطط تنظيم النجدة", "Mécanisme d'exécution des secours"],
  "06": ["مركز القيادة", "Centre de commandement"],
  "07": ["المقياس", "Plan d'action de chaque module"],
  "08": ["تعبئة موارد المقياس", "Mobilisation des ressources"],
  "09": ["الموارد المسخرة من طرف كل مقياس", "Ressources par module"],
  reserves: [CANEVAS.reserves.wilaya?.titre ?? "الاحتياطات الإستراتيجية للولاية", "Réserves stratégiques de la wilaya"],
  approbation: [CANEVAS.approbation.titre, "Approbation du plan et visa"],
  annexes: [CANEVAS.annexes.titre, "Annexes"],
};

/** Anciennes adresses (fiche=10 : annexes administratives, fiche=11 : annexes techniques). */
const ANCIENNES_CLES: Record<string, SectionCanevas> = { "10": "approbation", "11": "annexes" };

function sectionCourante(value: string | null, sections: SectionCanevas[]): SectionCanevas {
  const cle = value && ANCIENNES_CLES[value] ? ANCIENNES_CLES[value] : value;
  return sections.find((s) => s === cle) ?? "intro";
}

/* ------------------------------------------------------------------ utilitaires */

const ETAT_PLAN_TONE: Record<PlanOrsec["etat"], Tone> = {
  en_redaction: "warning",
  soumis: "info",
  vise_attente: "info",
  approuve: "success",
  en_vigueur: "success",
  archive: "neutral",
};

const MODULES_FALLBACK: Module[] = [
  { id: 1, numero: 1, nom: "Secours, sauvetage et évacuation", nom_arabe: "النجدة والإنقاذ والإجلاء", organismes: [] },
  { id: 2, numero: 2, nom: "Sécurité et ordre public", nom_arabe: "الأمن والنظام العام", organismes: [] },
  { id: 3, numero: 3, nom: "Prise en charge médicale", nom_arabe: "التكفل الطبي والنفسي بالمنكوبين ونظافة الأماكن", organismes: [] },
  { id: 4, numero: 4, nom: "Communication et information", nom_arabe: "الاتصال والإعلام", organismes: [] },
  { id: 5, numero: 5, nom: "Solidarité et ravitaillement", nom_arabe: "التضامن والنشاطات الإنسانية والتموين", organismes: [] },
  { id: 6, numero: 6, nom: "Énergie", nom_arabe: "الطاقة", organismes: [] },
  { id: 7, numero: 7, nom: "Hébergement provisoire", nom_arabe: "الإيواء المؤقت", organismes: [] },
  { id: 8, numero: 8, nom: "Travaux publics", nom_arabe: "الأشغال العمومية", organismes: [] },
  { id: 9, numero: 9, nom: "Alimentation en eau potable", nom_arabe: "التزويد بالماء الصالح للشرب", organismes: [] },
  { id: 10, numero: 10, nom: "Matériels et équipements divers", nom_arabe: "العتاد والتجهيزات المختلفة", organismes: [] },
  { id: 11, numero: 11, nom: "Liaisons et télécommunications", nom_arabe: "المواصلات السلكية واللاسلكية", organismes: [] },
  { id: 12, numero: 12, nom: "Transport", nom_arabe: "النقل", organismes: [] },
  { id: 13, numero: 13, nom: "Expertises, évaluation et bilan", nom_arabe: "الخبرة والتقييم والحصيلة", organismes: [] },
];

function EnArabe({ children }: { children: ReactNode }) {
  const parent = useI18n();
  const valeur = useMemo<I18nContextValue>(
    () => ({
      ...parent,
      lang: "ar",
      dir: "rtl",
      t: (key, vars) => translate("ar", key, vars),
      tc: (text) => traduireContenu("ar", text),
    }),
    [parent],
  );
  return <I18nContext.Provider value={valeur}>{children}</I18nContext.Provider>;
}

function planParDefaut(rows: PlanOrsec[], territoireId?: number | null): PlanOrsec | undefined {
  const duTerritoire = territoireId ? rows.filter((p) => p.territoire_id === territoireId) : [];
  return (
    duTerritoire.find((p) => p.etat === "en_vigueur") ??
    duTerritoire.find((p) => p.etat === "approuve") ??
    duTerritoire[0] ??
    rows.find((p) => p.etat === "en_vigueur") ??
    rows[0]
  );
}

function marques(rows: ModuleParType[] | undefined): Map<string, Set<number>> {
  const map = new Map<string, Set<number>>();
  for (const row of rows ?? []) {
    const cle = `${row.etape}|${row.type_code}`;
    const set = map.get(cle) ?? new Set<number>();
    set.add(row.module_numero);
    map.set(cle, set);
  }
  return map;
}

function normaliser(texte: string | null | undefined): string {
  return (texte ?? "").normalize("NFD").replace(/[\u0300-\u036f\u064b-\u065f]/g, "").toLowerCase().trim();
}

function texteFiche(f: Fiche): string[] {
  const personnes = [f.responsable, ...f.suppleants, ...f.membres].filter((p) => !estVide(p));
  return [
    f.module_nom,
    f.module_nom_arabe,
    ...personnes.flatMap((p) => [p.nom, p.prenom, p.fonction, p.organisme ?? "", p.telephone, p.telephone2, p.telephone_fixe ?? "", p.email]),
    ...f.missions,
    ...f.moyens.map((m) => m.designation),
  ];
}

/* ------------------------------------------------------------------ page */

export default function ConsultationPlanPage() {
  const { user } = useAuth();
  const space = useSpace();
  const { lang, tc, t } = useI18n();
  const ar = lang === "ar";
  const tr = (arabic: string, french: string) => (ar ? arabic : french);
  const [params, setParams] = useSearchParams();

  const plans = usePlansOrsec();
  const rows = plans.data ?? [];
  const choix = Number(params.get("plan")) || null;
  const plan = rows.find((p) => p.id === choix) ?? planParDefaut(rows, user?.territoire_id);
  const niveau: NiveauCanevas = plan?.niveau === "wilaya" ? "wilaya" : "commune";
  const sections = sectionsDuNiveau(niveau);
  const section = sectionCourante(params.get("fiche"), sections);
  const fichesKey = plan?.fiches.map((f) => `${f.id}:${f.etat}`).join("|") ?? "";

  // D48 : le plan entier en un appel (fiches lisibles, directeurs désignés, commission, SG, réserves).
  const docState = useAsync(() => (plan ? redactionApi.document(plan.id) : Promise.resolve(null)), [plan?.id, fichesKey]);
  const doc = docState.data ?? null;
  const historique = useAsync(() => (plan ? redactionApi.historique(plan.id) : Promise.resolve(null)), [plan?.id]);
  // Suite 13, tâche 100 : synthèse des risques et déclaration « aucune catastrophe connue » (imprimées dans le plan).
  const preparation = usePreparation(plan?.id ?? null).data ?? null;
  const syntheseImage = useImageSynthese(plan?.id ?? null,
    preparation?.piece?.startsWith("image/") ? (preparation.synthese_le ?? "image") : null);
  const [moduleFiltre, setModuleFiltre] = useState<number | null>(null);
  const [recherche, setRecherche] = useState("");
  const [impression, setImpression] = useState(false);
  /** Pages dont le contenu dépasse la feuille A4 (mesurées avant d'imprimer). */
  const [debordements, setDebordements] = useState<string[] | null>(null);

  const referentiel = useReferentiel();
  const zones = useZonesRisque();
  const inondation = useReferentielInondation();

  const fiches = [...(doc?.fiches ?? [])].sort((a, b) => a.module_numero - b.module_numero);
  const modules = referentiel.data?.modules?.length ? referentiel.data.modules : MODULES_FALLBACK;
  // Filtre par module et recherche (numéro, nom, personne, téléphone, fonction, mission, moyen).
  const q = normaliser(recherche);
  const filtreActif = moduleFiltre !== null || q !== "";
  const visibles = new Set<number>();
  for (const m of modules) {
    if (moduleFiltre !== null && m.numero !== moduleFiltre) continue;
    const f = fiches.find((x) => x.module_numero === m.numero);
    const textes = [String(m.numero), m.nom, m.nom_arabe, ...(f ? texteFiche(f) : [])];
    if (!q || textes.some((x) => normaliser(x).includes(q))) visibles.add(m.numero);
  }
  const modulesVus = impression || !filtreActif ? new Set(modules.map((m) => m.numero)) : visibles;
  const sectionsTrouvees = q
    ? sections.filter((s) => normaliser(`${numeroFiche(s, niveau)} ${LIBELLES_SECTIONS[s].join(" ")}`).includes(q))
    : [];
  const rienTrouve = filtreActif && modulesVus.size === 0 && sectionsTrouvees.length === 0;

  // Le document est toujours en arabe : libellés arabes des types, quelle que soit la langue de l'interface.
  const typesReferentiel = referentiel.data?.types ?? [];
  const types: TypeDoc[] = typesReferentiel.length
    ? typesReferentiel.map((ty) => ({ code: ty.code, libelle: TYPES_AR[ty.code] ?? ty.libelle }))
    : Object.entries(TYPES_AR).map(([code, libelle]) => ({ code, libelle }));
  // Fiche 02 : la table du document (figée à l'approbation), sinon celle du référentiel.
  const table = marques(doc?.modules_par_type?.length ? doc.modules_par_type : referentiel.data?.modules_par_type);
  const zonesDuTerritoire = (zones.data ?? []).filter(
    (z) => z.actif !== false && (!plan || z.territoire_id === plan.territoire_id || z.communes.includes(plan.territoire)),
  );
  // Fiche 01 : une carte par nature de risque présente dans les zones du territoire, dans l'ordre du référentiel.
  const typesZones = types.filter((ty) => zonesDuTerritoire.some((z) => z.type_code === ty.code));
  // Annexes : consignes enregistrées par nature de catastrophe (référentiel de l'application, en français).
  const typesConsignes = typesReferentiel
    .filter((ty) => ty.consignes && ty.consignes.trim() !== "")
    .map((ty) => ({ code: ty.code, libelle: TYPES_AR[ty.code] ?? ty.libelle, consignes: ty.consignes }));
  // Le référentiel « inondation » de l'application est celui de la DPC de Béjaïa (wilaya 06) : joint à ses plans seulement.
  const inondationRef = plan?.wilaya_numero === "06" ? (inondation.data ?? null) : null;

  const donnees: DonneesCanevas = {
    niveau,
    modules: modules.map((m) => ({ numero: m.numero, nom: m.nom_arabe || m.nom })),
    typesZones,
    historique: historique.data?.lignes.length ?? 0,
    missions: Object.fromEntries(fiches.map((f) => [f.module_numero, f.missions.length + (f.missions_releve?.length ?? 0)])),
    membresAutres: Object.fromEntries(fiches.map((f) => [f.module_numero, repartirMembres(f).autres.length])),
    moyens: Object.fromEntries(fiches.map((f) => [f.module_numero, f.moyens.length])),
    signales: compter((doc?.moyens_a_signaler ?? []).map((x) => x.module_numero)),
    reserves: doc?.reserves?.length ?? 0,
    synthese: { texte: preparation?.synthese ?? "", piece: !!preparation?.piece },
    typesConsignes: typesConsignes.map(({ code, libelle }) => ({ code, libelle })),
    interventionInondation: inondationRef !== null,
  };
  const { pages, sommaire } = paginer(donnees);
  const debuts = premieresPages(pages);

  useEffect(() => {
    if (!impression || !plan) return;
    const titre = document.title;
    // Nom du PDF proposé par le navigateur : en arabe, comme le document.
    document.title = `${plan.reference} - ${plan.niveau === "wilaya" ? "مخطط تنظيم النجدة للولاية" : "مخطط تنظيم النجدة للبلدية"} - ${traduireContenu("ar", plan.territoire)}`;
    const fin = () => {
      effacerAjustements();
      setImpression(false);
      setDebordements(null);
    };
    window.addEventListener("afterprint", fin, { once: true });
    const minuteur = window.setTimeout(() => {
      // Vérification A4 de toutes les feuilles, sommaire compris : une feuille trop pleine est réduite jusqu'à tenir
      // dans 297 mm ; seule celle qui ne tient pas même réduite est signalée avant d'imprimer.
      const trop = ajusterPourImpression();
      if (trop.length > 0) setDebordements(trop);
      else window.print();
    }, 400);
    return () => {
      window.clearTimeout(minuteur);
      window.removeEventListener("afterprint", fin);
      document.title = titre;
    };
  }, [impression, plan]);

  const niveauLabel = plan
    ? tr(plan.niveau === "wilaya" ? "ولاية" : "بلدية", plan.niveau === "wilaya" ? "Wilaya" : "Commune")
    : undefined;
  const territoire = plan ? tc(plan.territoire) : "";
  const indexSection = sections.indexOf(section);

  function aller(cle: SectionCanevas) {
    setParams({
      ...(plan ? { plan: String(plan.id) } : {}),
      ...(cle === "intro" ? {} : { fiche: cle }),
    });
  }

  function choisirPlan(id: number) {
    setParams({
      plan: String(id),
      ...(section === "intro" ? {} : { fiche: section }),
    });
  }

  const ctx: ContexteCanevas | null = plan
    ? {
        plan: doc?.plan ?? plan,
        niveau,
        doc,
        modules,
        modulesVus,
        fiches,
        types,
        table,
        zones: zonesDuTerritoire,
        typesZones,
        historique: historique.data ?? null,
        historiqueChargement: historique.loading,
        rechargerHistorique: historique.reload,
        preparation,
        syntheseImage,
        typesConsignes,
        inondation: inondationRef,
        impression,
        pages,
        sommaire,
        onAller: aller,
        tr,
      }
    : null;
  const feuilles = ctx
    ? pages.filter((p) => (impression || p.section === section || (section === "intro" && p.numero === null)) && feuilleVisible(p, modulesVus, modules.map((m) => m.numero), impression))
    : [];

  return (
    <div className="rc-page consult-page canv-page" data-lang={lang}>
      <PageHead
        eyebrow={plan ? `${territoire} · ${niveauLabel}` : (user?.territoire_nom ?? undefined)}
        title={tr("استشارة مخطط تنظيم النجدة", "Consulter le plan ORSEC")}
        lead={tr(
          "المخطط الرسمي، للقراءة داخل التطبيق، باللغة العربية دائماً كما في نموذج المديرية العامة للحماية المدنية.",
          "Le canevas officiel, à lire dans l'application, toujours en arabe comme le document de la DGPC.",
        )}
        leadPlus={
          <p>
            {tr(
              "تعيد هذه الصفحة إنتاج نموذج مخطط تنظيم النجدة لسنة 2022 بترتيبه وترقيم صفحاته. تأتي المسؤوليات والمهام والموارد من البطاقات التي يودعها مسؤولو المقاييس، وتبقى الخانات التي لا تتوفر معلوماتها في التطبيق فارغة (……).",
              "Cette page reproduit le canevas ORSEC 2022 dans son ordre et avec sa numérotation de pages. Les responsables, les missions et les ressources proviennent des fiches remises par les directeurs de module ; les cases dont l'application n'a pas l'information restent vides (……).",
            )}
          </p>
        }
        actions={
          plan && (
            <div className="consult-export">
              <button type="button" className={btn(space)} disabled={!doc} onClick={() => setImpression(true)}
                title={tr("يطبع المخطط كاملاً (أو يحفظه بصيغة PDF) صفحة بصفحة كما في النموذج الرسمي", "Imprime tout le plan (ou l'enregistre en PDF), page par page comme le canevas")}>
                {tr("طباعة / PDF", "Imprimer / PDF")}
              </button>
            </div>
          )
        }
      />

      {plans.error && <p className="pro-banner tone-danger is-compact">{plans.error}</p>}

      {debordements && (
        <div className="pro-banner tone-warning canv-debordement" role="alert">
          <p>
            {tr(
              `محتوى الصفحات التالية يتجاوز ورقة A4 حتى بعد تصغيره إلى 60 % وسيُقطع عند الطباعة : ${debordements.join("، ")}.`,
              `Le contenu de ces pages dépasse la feuille A4 même réduit à 60 % et serait coupé à l'impression : ${debordements.join(", ")}.`,
            )}
          </p>
          <div className={`${space}-actions`}>
            <button type="button" className={btn(space)} onClick={() => { effacerAjustements(); setDebordements(null); setImpression(false); }}>
              {tr("إلغاء", "Annuler")}
            </button>
            <button type="button" className={btn(space, "primary")} onClick={() => window.print()}>
              {tr("الطباعة رغم ذلك", "Imprimer quand même")}
            </button>
          </div>
        </div>
      )}

      {plan && (
        <div className="canv-filtres" role="search">
          <label className="consult-picker">
            <span>{tr("المقياس", "Module")}</span>
            <select className="pro-input" value={moduleFiltre ?? ""} onChange={(e) => setModuleFiltre(e.target.value ? Number(e.target.value) : null)}>
              <option value="">{tr("كل المقاييس", "Tous les modules")}</option>
              {modules.map((m) => (
                <option key={m.numero} value={m.numero}>
                  {m.numero}. {ar ? m.nom_arabe || m.nom : m.nom}
                </option>
              ))}
            </select>
          </label>
          <label className="consult-picker canv-filtres__recherche">
            <span>{tr("بحث", "Rechercher")}</span>
            <input className="pro-input" type="search" value={recherche} onChange={(e) => setRecherche(e.target.value)}
              placeholder={tr("رقم المقياس، اسم، هاتف، وسيلة، خطر، بطاقة…", "N° de module, nom, téléphone, moyen, risque, fiche…")} />
          </label>
          {sectionsTrouvees.length > 0 && (
            <p className="canv-filtres__aller">
              {tr("الانتقال إلى : ", "Aller à : ")}
              {sectionsTrouvees.map((s) => (
                <button key={s} type="button" className="pro-link" onClick={() => aller(s)}>
                  {s !== "intro" ? `${numeroFiche(s, niveau)} · ` : ""}{tr(...LIBELLES_SECTIONS[s])}
                </button>
              ))}
            </p>
          )}
          {rienTrouve && <p className="pro-banner tone-warning is-compact">{tr("لا توجد نتيجة لهذا البحث.", "Aucun résultat pour cette recherche.")}</p>}
          {filtreActif && !rienTrouve && (
            <button type="button" className="pro-link" onClick={() => { setModuleFiltre(null); setRecherche(""); }}>
              {tr("إلغاء التصفية", "Effacer le filtre")}
            </button>
          )}
        </div>
      )}

      <div className="canv-toolbar">
        {rows.length > 1 && (
          <label className="consult-picker">
            <span>{tr("نسخة المخطط", "Version du plan")}</span>
            <select className="pro-input" value={plan?.id ?? ""} onChange={(e) => choisirPlan(Number(e.target.value))}>
              {rows.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.reference} · {tc(p.territoire)} · {t(`s3.red.state.${p.etat}`)}
                </option>
              ))}
            </select>
          </label>
        )}
        {plan && (
          <div className="canv-toolbar__badges">
            <Badge tone={ETAT_PLAN_TONE[plan.etat]}>{t(`s3.red.state.${plan.etat}`)}</Badge>
            <span className="canv-canevas-label">
              {niveau === "wilaya"
                ? tr("نموذج مخطط الولاية 2022", "Canevas de wilaya 2022")
                : tr("نموذج مخطط البلدية 2022", "Canevas communal 2022")}
            </span>
          </div>
        )}
      </div>

      {plans.loading && !plan && <p className="pro-sub">{tr("جارٍ تحميل المخطط…", "Chargement du plan…")}</p>}
      {!plans.loading && !plan && (
        <Empty>
          {tr(
            "لا يوجد مخطط تنظيم نجدة قابل للقراءة على ترابكم. يظهر المخطط هنا بمجرد المصادقة عليه من طرف السلطة المختصة.",
            "Aucun plan ORSEC lisible pour votre territoire. Le plan apparaît ici dès qu'il est approuvé par l'autorité compétente.",
          )}
        </Empty>
      )}

      {plan && ctx && (
        <div className="canv-layout">
          <nav className="canv-nav" aria-label={tr("فهرس مخطط تنظيم النجدة", "Sommaire du canevas ORSEC")}>
            <p className="canv-nav__title">{tr("الفهرس", "Sommaire")}</p>
            {sections.map((s) => (
              <button
                key={s}
                type="button"
                className={`canv-nav__item${s === section ? " is-active" : ""}`}
                aria-current={s === section ? "page" : undefined}
                onClick={() => aller(s)}
              >
                <span className="canv-nav__num">{s === "intro" ? "—" : numeroFiche(s, niveau)}</span>
                <span className="canv-nav__text">
                  <strong>{tr(...LIBELLES_SECTIONS[s])}</strong>
                  {debuts[s] !== undefined && <small>{tr(`ص ${debuts[s]}`, `p. ${debuts[s]}`)}</small>}
                </span>
              </button>
            ))}
          </nav>

          <div className="canv-reader">
            <div className="canv-canevas-head" dir="rtl" lang="ar">
              <span className="canv-canevas-head__state">{translate("ar", `s3.red.state.${plan.etat}`)}</span>
              <h2>
                {niveau === "wilaya" ? "مخطط تنظيم النجدة للولاية" : "مخطط تنظيم النجدة للبلدية"} —{" "}
                {traduireContenu("ar", plan.territoire)}
              </h2>
              <p>
                {section !== "intro" ? `البطاقة رقم ${numeroFiche(section, niveau)} · ` : ""}
                {LIBELLES_SECTIONS[section][0]} · <span dir="ltr">{plan.reference}</span>
              </p>
            </div>

            {docState.error && <p className="pro-banner tone-danger is-compact">{docState.error}</p>}
            {historique.error && <p className="pro-banner tone-danger is-compact">{historique.error}</p>}

            <EnArabe>
              <div className={`canv-document${impression ? " is-printing" : ""}`} dir="rtl" lang="ar">
                {feuilles.map((p, i) => (
                  <FeuilleCanevas key={`${p.type}-${p.numero ?? `x${i}`}-${i}`} page={p} ctx={ctx} />
                ))}
                {feuilles.length === 0 && (
                  <p className="pro-sub">
                    {tr("لا توجد صفحة من هذه البطاقة تطابق التصفية.", "Aucune page de cette fiche ne correspond au filtre.")}
                  </p>
                )}
              </div>
            </EnArabe>

            <nav className="canv-pager" aria-label={tr("البطاقة السابقة والتالية", "Fiche précédente et suivante")}>
              {indexSection > 0 && (
                <button type="button" className={btn(space)} onClick={() => aller(sections[indexSection - 1])}>
                  {tr("← السابق", "← Précédent")}
                </button>
              )}
              {indexSection < sections.length - 1 && (
                <button
                  type="button"
                  className={`${btn(space, "soft", true)} canv-pager__next`}
                  onClick={() => aller(sections[indexSection + 1])}
                >
                  {tr("التالي →", "Suivant →")}
                </button>
              )}
            </nav>
          </div>
        </div>
      )}
    </div>
  );
}

function compter(numeros: number[]): Record<number, number> {
  const out: Record<number, number> = {};
  for (const n of numeros) out[n] = (out[n] ?? 0) + 1;
  return out;
}

function feuillesImprimees(): HTMLElement[] {
  return Array.from(document.querySelectorAll<HTMLElement>(".canv-document.is-printing .canv-sheet"));
}

/** Réduit les feuilles trop pleines (variable --canv-echelle) ; rend celles qui débordent encore. */
function ajusterPourImpression(): string[] {
  return ajusterFeuilles(
    feuillesImprimees(),
    (f, e) => (e === null ? f.style.removeProperty("--canv-echelle") : f.style.setProperty("--canv-echelle", String(e))),
    (f) => f.scrollHeight > f.clientHeight + 2,
    (f) => f.dataset.page,
  ).trop;
}

function effacerAjustements() {
  document.querySelectorAll<HTMLElement>(".canv-sheet").forEach((f) => f.style.removeProperty("--canv-echelle"));
}
