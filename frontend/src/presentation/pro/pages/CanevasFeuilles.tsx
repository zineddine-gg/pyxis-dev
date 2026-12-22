// Suite 3, tâche 20 : feuilles A4 du document du plan ORSEC, toujours en arabe, dans l'ordre et avec la numérotation
// du canevas 2022 (references/canevas/). Chaque feuille est une page imprimée : son numéro vient du plan des pages
// (domain/canevasPagination.ts), jamais d'un nombre écrit en dur. Les textes fixes du canevas viennent de
// domain/canevas.json ; les cases sans donnée restent « …… ». Seules les données enregistrées dans l'application
// remplissent le document.

import { useState, type FormEvent, type ReactNode } from "react";
import { useImageDuPlan } from "../../../application/cachets";
import { translate } from "../../../application/i18n";
import { traduireContenu } from "../../../application/i18n/contenu";
import { redactionApi } from "../../../data/sprint3Api";
import { CASE_SECRETARIAT_AR, CASE_SECRETARIAT_WILAYA_AR, qualiteAr, type ActeCachet, type CachetActe } from "../../../domain/cachets";
import { CANEVAS, VIDE, repartirMembres, selon } from "../../../domain/canevas";
import {
  numeroFiche,
  LIGNES_HISTORIQUE,
  type LigneSommaire,
  type NiveauCanevas,
  type PageCanevas,
  type SectionCanevas,
} from "../../../domain/canevasPagination";
import type { ReferentielInondation } from "../../../domain/inondation";
import type { Module } from "../../../domain/orsec";
import {
  ACTES_SCAN,
  ACTES_SCAN_AR,
  estVide,
  ligneMiseAJour,
  MOTIFS_RETRAIT_HISTORIQUE,
  type ActeScan,
  type BasculeDoc,
  type BilanHistorique,
  type DocumentPlan,
  type Fiche,
  type HistoriqueCatastrophes,
  type MoyenSignale,
  type MotifRetraitHistorique,
  type Personne,
  type PlanOrsec,
  type PreparationPlan,
} from "../../../domain/redaction";
import type { ZoneRisque } from "../../../domain/risques";
import { MAP_COLORS } from "../../couleurs";
import TexteDictable from "../../components/TexteDictable";
import "../cachets.css";
import { btn, useSpace } from "../space";
import { ProMap, type MapZone } from "../ui";

/* ------------------------------------------------------------------ contexte */

export type TypeDoc = { code: string; libelle: string };

/** Tout ce dont les feuilles ont besoin, calculé une fois par la page. */
export type ContexteCanevas = {
  plan: PlanOrsec;
  niveau: NiveauCanevas;
  doc: DocumentPlan | null;
  modules: Module[];
  /** Modules montrés (filtre de l'écran) ; tous à l'impression. */
  modulesVus: Set<number>;
  fiches: Fiche[];
  types: TypeDoc[];
  table: Map<string, Set<number>>;
  zones: ZoneRisque[];
  typesZones: TypeDoc[];
  historique: HistoriqueCatastrophes | null;
  historiqueChargement: boolean;
  rechargerHistorique: () => void;
  /** Suite 13, tâche 100 : synthèse des risques et « aucune catastrophe connue » ; image jointe déjà chargée. */
  preparation: PreparationPlan | null;
  syntheseImage: string | null;
  typesConsignes: (TypeDoc & { consignes: string })[];
  inondation: ReferentielInondation | null;
  impression: boolean;
  pages: PageCanevas[];
  sommaire: LigneSommaire[];
  onAller: (section: SectionCanevas) => void;
  /** Langue de l'interface pour les formulaires et boutons (le document, lui, reste en arabe). */
  tr: (ar: string, fr: string) => string;
};

/* ------------------------------------------------------------------ libellés arabes */


const NATURES_AR: Record<string, string> = {
  vehicule: "وسيلة نقل",
  engin: "عتاد أشغال",
  materiel: "عتاد ومعدات",
  equipe: "فريق تدخل",
  medical: "وسيلة طبية",
};

const ORGANISMES_COMMUNE: Record<number, string[]> = {
  1: ["وحدة الحماية المدنية لقطاع التدخل"],
  2: ["فرقة الدرك الوطني لقطاع التدخل", "أمن الدائرة", "مندوبية الأمن العمومي للدائرة"],
  3: [
    "مديرية الصحة والسكان",
    "مديرية مؤسسة الصحة الجوارية / المؤسسة الاستشفائية",
    "مصلحة النظافة والنقاوة العمومية",
    "فرع المصالح الفلاحية (المصالح البيطرية)",
  ],
  4: ["الأمانة العامة للبلدية", "الإذاعة المحلية"],
  5: ["نائب رئيس المجلس الشعبي البلدي", "مصلحة الشؤون الاجتماعية للبلدية"],
  6: ["نائب رئيس المجلس الشعبي البلدي", "فرع شركة سونلغاز على مستوى البلدية"],
  7: ["نائب رئيس المجلس الشعبي البلدي", "مديرية أو مصلحة التعمير والتهيئة العمرانية للبلدية"],
  8: ["نائب رئيس المجلس الشعبي البلدي", "فرع الأشغال العمومية"],
  9: [
    "نائب رئيس المجلس الشعبي البلدي",
    "مصلحة أو فرع الموارد المائية",
    "مؤسسة الجزائرية للمياه على مستوى البلدية",
    "مصلحة أو فرع التجارة على مستوى البلدية",
  ],
  10: [
    "نائب رئيس المجلس الشعبي البلدي",
    "مصلحة المحاسبة والميزانية للبلدية",
    "إقليم الغابات على مستوى البلدية",
  ],
  11: ["اتصالات الجزائر على مستوى البلدية"],
  12: ["نائب رئيس المجلس الشعبي البلدي"],
  13: ["نائب رئيس المجلس الشعبي البلدي", "مصلحة التنظيم والشؤون العامة والإحصاء للبلدية"],
};

const ORGANISMES_WILAYA: Record<number, string[]> = {
  1: ["مديرية الحماية المدنية للولاية", "الوحدات التابعة لها على مستوى الولاية"],
  2: ["قيادة الدرك الوطني للولاية", "أمن الولاية", "المديرية العامة للأمن الوطني"],
  3: [
    "مديرية الصحة والسكان للولاية",
    "المؤسسات الاستشفائية العمومية",
    "مديرية البيئة",
    "مديرية المصالح الفلاحية (المصالح البيطرية)",
  ],
  4: ["مديرية الإعلام والاتصال", "الإذاعة الجهوية", "الأمانة العامة للولاية"],
  5: [
    "مديرية التجارة",
    "مديرية النشاط الاجتماعي والتضامن",
    "مديرية الشؤون الدينية والأوقاف",
    "الهلال الأحمر الجزائري",
  ],
  6: ["مديرية الطاقة", "سونلغاز", "سونطراك"],
  7: [
    "مديرية السكن",
    "مديرية الشباب والرياضة",
    "مديرية السياحة",
    "مديرية التربية",
    "مديرية التكوين المهني",
    "مديرية الشؤون الدينية",
    "مديرية الخدمات الجامعية",
  ],
  8: ["مديرية الأشغال العمومية", "مديرية الموارد المائية"],
  9: ["مديرية الموارد المائية", "الجزائرية للمياه", "مديرية التجارة"],
  10: ["مديرية الإدارة المحلية", "محافظة الغابات", "رؤساء المجالس الشعبية البلدية"],
  11: ["مديرية الاتصالات للولاية", "مديرية البريد والاتصالات السلكية واللاسلكية وتكنولوجيات الإعلام والرقمنة"],
  12: ["مديرية النقل"],
  13: [
    "مديرية البرمجة ومتابعة الميزانية",
    "مديرية الأملاك",
    "الخزينة الولائية",
    "مديرية التعمير والهندسة المعمارية والبناء",
    "مديرية الأشغال العمومية",
  ],
};

const LOIS_AR = [
  "القانون رقم 84/09 المؤرخ في 04/02/1984 المتضمن التنظيم الإقليمي للبلاد المعدل والمتمم.",
  "القانون رقم 03/10 المؤرخ في 19/07/2003 المتضمن حماية البيئة في إطار التنمية المستدامة.",
  "القانون رقم 04/20 المؤرخ في 25/12/2004 المتعلق بالوقاية من الأخطار الكبرى وتسيير الكوارث في إطار التنمية المستدامة.",
  "القانون رقم 10/11 المؤرخ في 22/06/2011 المتعلق بالبلدية.",
  "القانون رقم 07/12 المؤرخ في 21/02/2012 المتعلق بالولاية.",
  "القانون رقم 02/19 المؤرخ في 17/07/2019 المتعلق بالقواعد العامة للوقاية من أخطار الحريق والفزع.",
  "المرسوم رقم 232/85 المؤرخ في 25/08/1985 المتعلق بالوقاية من أخطار الكوارث.",
  "المرسوم التنفيذي رقم 402/90 المؤرخ في 15/12/1990 يتضمن تنظيم صندوق الكوارث الطبيعية والأخطار الطبيعية والتكنولوجية الكبرى وتسييره المعدل والمتمم.",
  "المرسوم التنفيذي رقم 181/04 المؤرخ في 24 جوان 2004 يتضمن إنشاء لجنة اتصال مرتبطة بالأخطار الطبيعية والتكنولوجية الكبرى.",
  "المرسوم التنفيذي رقم 194/11 المؤرخ في 22/05/2011 يتضمن مهام المندوبية الوطنية للمخاطر الكبرى وتنظيمها وسيرها.",
  "المرسوم التنفيذي رقم 59/19 المؤرخ في 02/02/2019 يحدد كيفيات إعداد مخططات تنظيم النجدة وتسييرها.",
  "القرار الوزاري المؤرخ في 19/01/2021 الصادر عن وزارة الداخلية الذي يحدد تشكيلة اللجنة الولائية واللجنة البلدية المكلفتين بإعداد مخططات تنظيم النجدة في حالة وقوع كارثة.",
  "القرار الوزاري المؤرخ في 19/01/2021 الصادر عن وزارة الداخلية الذي يحدد الدليل المتعلق بكيفية إنجاز مخططات تنظيم النجدة للولاية والبلدية والموقع الحساس.",
];

const CARTES_AUTRES_AR = [
  "خريطة شبكة الطرق البرية والسكة الحديدية ومختلف الهياكل القاعدية الخاصة بالنقل.",
  "خريطة توزيع السكان.",
  "خريطة خاصة بالمواقع الحساسة.",
  "المنشآت الصحية (العمومية والخاصة).",
  "المنشآت التربوية.",
  "خريطة تبين حدود محيط الإنذار للسكان ونقاط التجمع للسكان.",
];

const RAISONS_AR: Record<MoyenSignale["raison"], string> = {
  indisponible: "غير متوفرة",
  jamais_controle: "لم تُراقب أبدا",
  controle_depasse: "تجاوزت آجال المراقبة",
};

const MOTIFS_BASCULE_AR: Record<BasculeDoc["motif"], string> = {
  deces: "وفاة",
  cessation_fonctions: "انتهاء المهام",
  incapacite_durable: "عجز دائم",
  mutation: "نقل خارج الإقليم",
};

const MOTIFS_RETRAIT: Record<MotifRetraitHistorique, [string, string]> = {
  doublon: ["حدث مسجل مرتين", "Événement saisi deux fois"],
  erreur_saisie: ["خطأ في الإدخال (التاريخ أو النوع أو الحصيلة)", "Erreur de saisie (date, type ou bilan)"],
  hors_territoire: ["حدث وقع خارج الإقليم", "Événement hors du territoire"],
  non_confirme: ["حدث غير مؤكد من مصدر رسمي", "Événement non confirmé par une source officielle"],
  autre: ["سبب آخر", "Autre motif"],
};

const CHIFFRES_BILAN = ["deces", "blesses", "disparus", "sinistres", "heberges"] as const;
const CHIFFRES: Record<(typeof CHIFFRES_BILAN)[number], [string, string]> = {
  deces: ["وفيات", "Décès"],
  blesses: ["جرحى", "Blessés"],
  disparus: ["مفقودون", "Disparus"],
  sinistres: ["منكوبون", "Sinistrés"],
  heberges: ["مؤوون", "Hébergés"],
};

/* ------------------------------------------------------------------ utilitaires */

const deux = (n: number) => String(n).padStart(2, "0");

function nomComplet(p?: Personne | null): string {
  if (!p || estVide(p)) return "";
  return `${p.prenom ?? ""} ${p.nom ?? ""}`.trim();
}

/** Organisme d'une personne : le serveur met par défaut le nom (français) du module quand le compte n'en a pas ; dans
 * le document arabe, la case reste alors vide. */
function organismeDoc(p: Personne | null | undefined, fiche: Fiche | undefined): string {
  if (!p?.organisme) return "";
  return fiche && (p.organisme === fiche.module_nom || p.organisme === fiche.module_nom_arabe) ? "" : p.organisme;
}

function dateAr(value: string | null | undefined): string {
  if (!value) return VIDE;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("ar-DZ", { day: "2-digit", month: "2-digit", year: "numeric" }).format(date);
}

function annee(plan: PlanOrsec): string {
  const source = plan.decide_le ?? plan.en_vigueur_le ?? plan.ouvert_le ?? plan.echeance;
  const date = source ? new Date(source) : null;
  return date && !Number.isNaN(date.getTime()) ? String(date.getFullYear()) : String(new Date().getFullYear());
}

const nomModule = (m: Module | undefined, fiche?: Fiche) =>
  m ? m.nom_arabe || m.nom : fiche ? fiche.module_nom_arabe || fiche.module_nom : "";

function ou(valeur: ReactNode): ReactNode {
  return valeur === "" || valeur === null || valeur === undefined ? VIDE : valeur;
}

const entite = (n: NiveauCanevas) => (n === "wilaya" ? "الولاية" : "البلدية");
const autoriteLocale = (n: NiveauCanevas) => (n === "wilaya" ? "الوالي" : "رئيس المجلس الشعبي البلدي");

function moduleDe(ctx: ContexteCanevas, numero: number) {
  return { module: ctx.modules.find((m) => m.numero === numero), fiche: ctx.fiches.find((f) => f.module_numero === numero) };
}

/** Première page imprimée d'une feuille (renvois « انظر الصفحة »). */
function pageDe(ctx: ContexteCanevas, test: (p: PageCanevas) => boolean): number | null {
  return ctx.pages.find((p) => p.numero !== null && test(p))?.numero ?? null;
}

/* ------------------------------------------------------------------ blocs */

function Feuille({ numero, children, classe }: { numero: number | null; children: ReactNode; classe?: string }) {
  return (
    <article className={`canv-sheet${classe ? ` ${classe}` : ""}`} data-page={numero ?? undefined}>
      <div className="canv-sheet__inner">{children}</div>
      {numero !== null ? <div className="canv-sheet__page">{numero}</div> : null}
    </article>
  );
}

function FicheMark({ num, title }: { num: string; title: string }) {
  return (
    <>
      <div className="canv-mark" aria-hidden="true">
        <span className="canv-mark__word">البطاقة</span>
        <span className="canv-mark__num">رقم {num}</span>
      </div>
      <h2 className="canv-fiche-title">بطاقة رقم {num} : {title}</h2>
    </>
  );
}

const H3 = ({ children }: { children: ReactNode }) => <h3 className="canv-h3">{children}</h3>;
const H4 = ({ children }: { children: ReactNode }) => <h4 className="canv-h4">{children}</h4>;
const Para = ({ children }: { children: ReactNode }) => <p className="canv-para">{children}</p>;
const Note = ({ children }: { children: ReactNode }) => <p className="canv-note">{children}</p>;

function Liste({ items }: { items: ReactNode[] }) {
  return (
    <ul className="canv-list">
      {items.map((item, i) => (
        <li key={i}>{item}</li>
      ))}
    </ul>
  );
}

function Tableau({ entetes, lignes, classe }: { entetes: ReactNode[]; lignes: ReactNode[][]; classe?: string }) {
  return (
    <div className="canv-table-wrap">
      <table className={`canv-table${classe ? ` ${classe}` : ""}`}>
        <thead>
          <tr>
            {entetes.map((e, i) => (
              <th key={i}>{e}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {lignes.map((l, i) => (
            <tr key={i}>
              {l.map((c, j) => (
                <td key={j}>{ou(c)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const lignesVides = (n: number, colonnes: number): ReactNode[][] =>
  Array.from({ length: n }, () => Array.from({ length: colonnes }, () => VIDE));

/* ------------------------------------------------------------------ pages sans numéro */

function Couverture({ ctx }: { ctx: ContexteCanevas }) {
  const { plan } = ctx;
  const territoire = traduireContenu("ar", plan.territoire);
  const wilaya = plan.wilaya_nom ? traduireContenu("ar", plan.wilaya_nom) : VIDE;
  return (
    <div className="canv-cover">
      <div className="canv-cover__head">
        <p>الجمهورية الجزائرية الديمقراطية الشعبية</p>
        <p>وزارة الداخلية والجماعات المحلية والتهيئة العمرانية</p>
        <p>المديرية العامة للحماية المدنية</p>
        <p>مديرية الحماية المدنية لولاية {wilaya}</p>
      </div>
      <div className="canv-cover__title">
        <h1>
          مخطط
          <br />
          تنظيـــــــم النجدة {ctx.niveau === "wilaya" ? "للولايـــــــة" : "للبلدية"}
        </h1>
        <p className="canv-cover__territory">{territoire}</p>
        <p className="canv-cover__ref">
          المرجع : <span dir="ltr">{plan.reference}</span>
        </p>
      </div>
      <div className="canv-cover__seal">
        <span>الولاية رقم {plan.wilaya_numero ?? VIDE}</span>
        <span>{wilaya}</span>
      </div>
      <div className="canv-cover__foot">
        <p>سنـــــة</p>
        <p className="canv-cover__year">{annee(plan)}</p>
        <p className="canv-cover__version">النسخة رقم {plan.version}</p>
      </div>
    </div>
  );
}

function NoteImportante({ ctx }: { ctx: ContexteCanevas }) {
  return (
    <div className="canv-note-page">
      <h2 className="canv-toc__title">{CANEVAS.note_importante.titre}</h2>
      <p className="canv-para canv-note-page__texte">{selon(CANEVAS.note_importante.texte, ctx.niveau)}</p>
    </div>
  );
}

function Sommaire({ ctx, debut, fin }: { ctx: ContexteCanevas; debut: number; fin: number }) {
  return (
    <>
      {debut === 0 && <h2 className="canv-toc__title">الفهــــــــــــرس</h2>}
      <ol className="canv-toc">
        {ctx.sommaire.slice(debut, fin).map((ligne, i) => (
          <li key={i} className={ligne.sous ? "is-sub" : undefined}>
            <button type="button" className="canv-toc__line" onClick={() => ctx.onAller(ligne.section)}>
              <span className="canv-toc__label">{ligne.libelle}</span>
              <span className="canv-toc__dots" aria-hidden="true" />
              <span className="canv-toc__page">{ligne.page}</span>
            </button>
          </li>
        ))}
      </ol>
    </>
  );
}

/* ------------------------------------------------------------------ présentation */

function Presentation({ ctx }: { ctx: ContexteCanevas }) {
  const de = ctx.niveau === "wilaya" ? "للولاية" : "للبلدية";
  return (
    <>
      <H3>أ. وصف شكل المخطط :</H3>
      <Para>
        يقدم مخطط تنظيم النجدة {de} في مصنف بلون أزرق من أجل سهولة تحيينه، يجب أن تكون البطاقات والخرائط المحتواة بداخله
        بحجم أ4 (210 مم × 297 مم) أو أ3 (297 مم × 420 مم) موضوعة داخل حافظات بلاستيكية.
      </Para>
      <Para>يجب أن تظهر على الواجهة الأمامية الخارجية لغلاف المخطط وكذا على جانبه المعلومات التالية :</Para>
      <Liste
        items={[
          "الرأسيـة.",
          "اسم الولاية ورقمها ومديرية الحماية المدنية للولاية ذاتها كأمانة مخطط تنظيم النجدة.",
          "سنة الإعداد.",
          "ترافق المخطط نسخة رقمية.",
        ]}
      />
      <H3>ب. المراجــــــــع القانونيــــــــة :</H3>
      <ol className="canv-laws">
        {LOIS_AR.map((loi, i) => (
          <li key={i}>{loi}</li>
        ))}
      </ol>
    </>
  );
}

function Territoire({ ctx }: { ctx: ContexteCanevas }) {
  const { plan, niveau } = ctx;
  const e = entite(niveau);
  return (
    <>
      <H3>ج. تقديــــــــم {e} :</H3>
      <ol className="canv-laws">
        <li>الجغرافيا.</li>
        <li>النسمة وتوزيعها عبر تراب {e}.</li>
        <li>التنظيم الإداري {niveau === "wilaya" ? "للولاية" : "للبلدية"}.</li>
        <li>
          ملخص تحليلي حول الأخطار المعرضة لها {e} وكذا الأخطار المشتركة مع {niveau === "wilaya" ? "الولايات" : "البلديات"} المجاورة.
          {(ctx.preparation?.synthese || ctx.preparation?.piece) && ` (انظر البطاقة ${numeroFiche("annexes", niveau)}أ.)`}
        </li>
      </ol>
      <div className="canv-box">
        <h3 className="canv-box__title">بطاقة تعريف النسخة المعروضة</h3>
        <div className="canv-table-wrap">
          <table className="canv-table">
            <tbody>
              <tr>
                <th>المرجع</th>
                <td dir="ltr">{plan.reference}</td>
                <th>الإصدار</th>
                <td>{plan.version}</td>
              </tr>
              <tr>
                <th>التراب</th>
                <td>{traduireContenu("ar", plan.territoire)}</td>
                <th>المستوى</th>
                <td>{niveau === "wilaya" ? "ولاية" : "بلدية"}</td>
              </tr>
              <tr>
                <th>الحالة</th>
                <td>{translate("ar", `s3.red.state.${plan.etat}`)}</td>
                <th>سنة الإعداد</th>
                <td>{annee(plan)}</td>
              </tr>
              <tr>
                <th>رقم قرار المصادقة</th>
                <td>{ou(plan.arrete_numero)}</td>
                <th>تاريخ السريان</th>
                <td>{dateAr(plan.en_vigueur_le)}</td>
              </tr>
              <tr>
                <th>المصادق عليه من</th>
                <td>{ou(plan.decide_par)}</td>
                <th>أجل المراجعة</th>
                <td>{dateAr(plan.echeance)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ fiche 01 */

function zonesCercles(zones: ZoneRisque[]): MapZone[] {
  return zones
    .filter((z) => z.latitude !== null && z.longitude !== null)
    .map((z) => ({
      id: `z${z.id}`,
      pos: [z.latitude as number, z.longitude as number],
      radius: z.rayon_m ?? 800,
      color: z.niveau === "eleve" ? MAP_COLORS.danger : MAP_COLORS.warning,
      label: traduireContenu("ar", z.libelle),
      sub: z.type_libelle ? traduireContenu("ar", z.type_libelle) : undefined,
      solid: true,
    }));
}

function Carte({ plan, zones, legende }: { plan: PlanOrsec; zones: ZoneRisque[]; legende: string }) {
  const cercles = zonesCercles(zones);
  const centre: [number, number] | undefined =
    plan.latitude != null && plan.longitude != null ? [plan.latitude, plan.longitude] : undefined;
  if (!centre && cercles.length === 0) return <div className="canv-map-vide">{VIDE}</div>;
  return (
    <figure className="canv-map">
      <ProMap points={[]} zones={cercles} height={300} center={centre} zoom={centre ? 12 : 10} fit={!centre && cercles.length > 0} />
      <figcaption className="canv-note">{legende}</figcaption>
    </figure>
  );
}

const libelleType = (ctx: ContexteCanevas, code: string | null | undefined, repli?: string) =>
  ctx.types.find((t) => t.code === code)?.libelle ?? (repli ? traduireContenu("ar", repli) : VIDE);

function F01Carte({ ctx }: { ctx: ContexteCanevas }) {
  const e = entite(ctx.niveau);
  return (
    <>
      <h2 className="canv-fiche-title canv-fiche-title--groupe">البطاقات</h2>
      <FicheMark num="01" title="الخــرائــــــــــــط" />
      <H3>1.أ. خريطة {e} :</H3>
      <Para>
        تدرج في المخطط خريطة عامة {ctx.niveau === "wilaya" ? "للولاية" : "للبلدية"} تبين التقسيم الإداري، شبكة الطرق، التجمعات
        السكانية والمواقع الحساسة، وتكون مرجعا لتحديد مجال التدخل.
      </Para>
      <Carte plan={ctx.plan} zones={ctx.zones}
        legende="خريطة التراب وكل المواقع المعرضة للخطر المسجلة في التطبيق (تُعرض مخططات الديوان الوطني للإحصائيات عند توفرها)." />
    </>
  );
}

function F01Type({ ctx, typeCode }: { ctx: ContexteCanevas; typeCode: string | null }) {
  const e = entite(ctx.niveau);
  const premier = ctx.typesZones.length === 0 || ctx.typesZones[0].code === typeCode;
  const zones = typeCode ? ctx.zones.filter((z) => z.type_code === typeCode) : [];
  const libelle = typeCode ? libelleType(ctx, typeCode, zones[0]?.type_libelle) : null;
  return (
    <>
      {premier && (
        <>
          <H3>1.ب. خرائط موضوعية لتوزيع الأخطار في {e} :</H3>
          <Para>
            على أساس ما جاء به الملخص التحليلي حول الأخطار المعرضة لها {e} وكذا الأخطار المشتركة مع التراب المجاور، يتم إدراج
            مختلف الخرائط الخاصة بالمخاطر المعرضة لها {e}.
          </Para>
        </>
      )}
      {libelle === null ? (
        <>
          <Note>لا توجد منطقة معرضة للخطر مسجلة في التطبيق على هذا التراب.</Note>
          <div className="canv-map-vide">{VIDE}</div>
        </>
      ) : (
        <>
          <H4>خريطة : {libelle}</H4>
          <Carte plan={ctx.plan} zones={zones} legende={`المواقع المعرضة لخطر « ${libelle} » المسجلة في التطبيق.`} />
          <Tableau
            entetes={["الموقع المعرض للخطر", "البلدية", "المستوى"]}
            lignes={zones.map((z) => [
              traduireContenu("ar", z.libelle),
              traduireContenu("ar", z.communes[0] ?? z.territoire ?? ""),
              translate("ar", `zr.niveau.${z.niveau}`),
            ])}
          />
        </>
      )}
    </>
  );
}

function F01Autres() {
  return (
    <>
      <H3>1.ج. خرائط أخرى :</H3>
      <Liste items={CARTES_AUTRES_AR} />
      <div className="canv-map-vide">{VIDE}</div>
      <Note>
        ملاحظة : كل رئيس مقياس ملزم بتزويد أمانة المخطط بالخرائط المتعلقة باختصاصات هيئته أو بالأخطار الكبرى حسب مهامه في
        المخطط (نسخة ورقية وأخرى رقمية).
      </Note>
    </>
  );
}

function F01Historique({ ctx, debut, fin, derniere }: { ctx: ContexteCanevas; debut: number; fin: number; derniere: boolean }) {
  const lignes = ctx.historique?.lignes ?? [];
  const resume = (b: BilanHistorique | null) =>
    b ? CHIFFRES_BILAN.filter((k) => typeof b[k] === "number").map((k) => `${b[k]} ${CHIFFRES[k][0]}`).join("، ") || VIDE : VIDE;
  const [retrait, setRetrait] = useState<number | null>(null);
  const actions = !ctx.impression;
  return (
    <>
      {debut === 0 && (
        <H3>
          1.د. تاريخ الكوارث في الإقليم :
        </H3>
      )}
      <div className="canv-table-wrap">
        <table className="canv-table">
          <thead>
            <tr>
              <th>التاريخ</th>
              <th>النوع</th>
              <th>الخطورة</th>
              <th>الحصيلة</th>
              <th>المصدر</th>
              {actions && <th />}
            </tr>
          </thead>
          <tbody>
            {lignes.length === 0 && (
              <tr>
                <td colSpan={actions ? 6 : 5}>
                  {ctx.historiqueChargement ? "…"
                    : ctx.preparation?.aucune_catastrophe_le
                      ? `لا توجد أي كارثة معروفة (تصريح الأمين العام بتاريخ ${dateAr(ctx.preparation.aucune_catastrophe_le)}).`
                      : "لا توجد كارثة مسجلة."}
                </td>
              </tr>
            )}
            {lignes.slice(debut, fin).map((l) => (
              <tr key={`${l.source}-${l.id}`}>
                <td>{dateAr(l.date)}</td>
                <td>
                  {libelleType(ctx, l.type_code, l.type_libelle)}
                  {l.territoire !== ctx.plan.territoire ? ` (${traduireContenu("ar", l.territoire)})` : ""}
                </td>
                <td>{l.gravite === "critique" ? "حرجة" : "عادية"}</td>
                <td>
                  {resume(l.bilan)}
                  {l.precision ? (
                    <>
                      <br />
                      {l.precision}
                    </>
                  ) : null}
                </td>
                <td>{l.source === "rapport" ? `تقرير الرفع ${l.reference ?? ""}` : "حدث سابق مسجل"}</td>
                {actions && (
                  <td>
                    {l.peut_retirer && (
                      <button type="button" className="pro-link" onClick={() => setRetrait(l.id)}>
                        {ctx.tr("سحب", "Retirer")}
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {actions && retrait !== null && (
        <RetraitHistorique ctx={ctx} evenement={retrait} onFin={() => setRetrait(null)} />
      )}
      {actions && derniere && ctx.historique?.peut_saisir && <SaisieHistorique ctx={ctx} />}
      {derniere && lignes.length > LIGNES_HISTORIQUE && (
        <Note>إضافة من التطبيق (المرسوم 19-59، المادة 9 : تاريخ الأخطار) : ترقيم 1.د لا يغير ترقيم النموذج.</Note>
      )}
    </>
  );
}

/** Correction L5-2 : retrait par motif prédéfini et précision dictée, jamais de texte libre seul. */
function RetraitHistorique({ ctx, evenement, onFin }: { ctx: ContexteCanevas; evenement: number; onFin: () => void }) {
  const space = useSpace();
  // Suite 10, décision 7 : aucun motif pré-choisi (le choix est obligatoire).
  const [motif, setMotif] = useState<MotifRetraitHistorique | "">("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  async function retirer(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    if (!motif) {
      setErreur(ctx.tr("اختاروا سبب السحب.", "Choisissez le motif du retrait."));
      return;
    }
    try {
      await redactionApi.retirerHistorique(ctx.plan.id, evenement, motif, precision.trim());
      onFin();
      ctx.rechargerHistorique();
    } catch (err) {
      setErreur(err instanceof Error ? err.message : String(err));
    }
  }
  return (
    <form className="pro-form canv-form" onSubmit={(e) => void retirer(e)}>
      <label className="pro-field">
        <span className="pro-field__label">{ctx.tr("سبب السحب", "Motif du retrait")}</span>
        <select className="pro-input" required value={motif} onChange={(e) => setMotif(e.target.value as MotifRetraitHistorique | "")}>
          <option value="" />
          {MOTIFS_RETRAIT_HISTORIQUE.map((m) => (
            <option key={m} value={m}>
              {ctx.tr(...MOTIFS_RETRAIT[m])}
            </option>
          ))}
        </select>
      </label>
      <label className="pro-field is-wide">
        <span className="pro-field__label">
          {motif === "autre" ? ctx.tr("توضيح (إملاء، إلزامي)", "Précision (dictée, obligatoire)") : ctx.tr("توضيح (إملاء)", "Précision (dictée)")}
        </span>
        <TexteDictable rows={2} maxLength={1000} value={precision} onChange={setPrecision} required={motif === "autre"} />
      </label>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
      <div className={`${space}-actions`}>
        <button type="button" className={btn(space)} onClick={onFin}>
          {ctx.tr("إلغاء", "Annuler")}
        </button>
        <button type="submit" className={btn(space, "danger")}>
          {ctx.tr("سحب الحدث", "Retirer l'événement")}
        </button>
      </div>
    </form>
  );
}

function SaisieHistorique({ ctx }: { ctx: ContexteCanevas }) {
  const space = useSpace();
  const [ouvert, setOuvert] = useState(false);
  const [date, setDate] = useState("");
  const [type, setType] = useState("");
  // Suite 10, décision 7 : aucune gravité pré-choisie.
  const [gravite, setGravite] = useState<"normale" | "critique" | "">("");
  const [bilan, setBilan] = useState<Record<string, string>>({});
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [aujourdhui] = useState(() => new Date().toISOString().slice(0, 10));
  async function ajouter(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    if (!gravite) {
      setErreur(ctx.tr("اختاروا الخطورة.", "Choisissez la gravité."));
      return;
    }
    const chiffres = Object.fromEntries(
      CHIFFRES_BILAN.filter((k) => bilan[k] !== undefined && bilan[k] !== "").map((k) => [k, Number(bilan[k])]),
    );
    try {
      await redactionApi.ajouterHistorique(ctx.plan.id, {
        date_evenement: date, type_code: type, gravite, bilan: Object.keys(chiffres).length ? chiffres : null,
        precision: precision.trim() || null,
      });
      setOuvert(false);
      setDate(""); setType(""); setGravite(""); setBilan({}); setPrecision("");
      ctx.rechargerHistorique();
    } catch (err) {
      setErreur(err instanceof Error ? err.message : String(err));
    }
  }
  if (!ouvert) {
    return (
      <button type="button" className={btn(space, "soft", true)} onClick={() => setOuvert(true)}>
        {ctx.tr("+ تسجيل حدث سابق", "+ Enregistrer une catastrophe passée")}
      </button>
    );
  }
  return (
    <form className="pro-form canv-form" onSubmit={(e) => void ajouter(e)}>
      <label className="pro-field">
        <span className="pro-field__label">{ctx.tr("التاريخ", "Date")}</span>
        <input className="pro-input" type="date" required min="1900-01-01" max={aujourdhui} value={date} onChange={(e) => setDate(e.target.value)} />
      </label>
      <label className="pro-field">
        <span className="pro-field__label">{ctx.tr("النوع", "Type")}</span>
        <select className="pro-input" required value={type} onChange={(e) => setType(e.target.value)}>
          <option value="" />
          {ctx.types.map((t) => (
            <option key={t.code} value={t.code}>
              {t.libelle}
            </option>
          ))}
        </select>
      </label>
      <label className="pro-field">
        <span className="pro-field__label">{ctx.tr("الخطورة", "Gravité")}</span>
        <select className="pro-input" required value={gravite} onChange={(e) => setGravite(e.target.value as "normale" | "critique" | "")}>
          <option value="" />
          <option value="normale">{ctx.tr("عادية", "Normale")}</option>
          <option value="critique">{ctx.tr("حرجة", "Critique")}</option>
        </select>
      </label>
      {CHIFFRES_BILAN.map((k) => (
        <label key={k} className="pro-field">
          <span className="pro-field__label">{ctx.tr(...CHIFFRES[k])}</span>
          <input className="pro-input" type="number" min={0} max={1000000} value={bilan[k] ?? ""}
            onChange={(e) => setBilan({ ...bilan, [k]: e.target.value })} />
        </label>
      ))}
      <label className="pro-field is-wide">
        <span className="pro-field__label">{ctx.tr("توضيح (إملاء)", "Précision (dictée)")}</span>
        <TexteDictable rows={2} maxLength={1000} value={precision} onChange={setPrecision} />
      </label>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
      <div className={`${space}-actions`}>
        <button type="button" className={btn(space)} onClick={() => setOuvert(false)}>
          {ctx.tr("إلغاء", "Annuler")}
        </button>
        <button type="submit" className={btn(space, "primary")}>
          {ctx.tr("تسجيل", "Enregistrer")}
        </button>
      </div>
    </form>
  );
}

/* ------------------------------------------------------------------ fiche 02 */

function F02({ ctx, phase }: { ctx: ContexteCanevas; phase: "urgence" | "releve" }) {
  const modules = ctx.modules.filter((m) => ctx.modulesVus.has(m.numero));
  const code = phase === "urgence" ? "urgence" : "rehabilitation";
  return (
    <>
      {phase === "urgence" && (
        <>
          <FicheMark num="02" title="جدول توزيع المقاييس حسب طبيعة الكارثة" />
          <Para>
            يحدد هذا الجدول المقاييس المتدخلة حسب طبيعة الكارثة، وتوزع على مرحلتين : مرحلة الطوارئ ومرحلة التعافي (إعادة التأهيل
            و/أو البناء). ويتم التقييم والمراقبة طوال المرحلتين.
          </Para>
        </>
      )}
      <H3>{phase === "urgence" ? "2.أ. مرحلة الطوارئ" : "2.ب. مرحلة التعافي (إعادة التأهيل و/أو البناء)"}</H3>
      <div className="canv-matrix-wrap">
        <table className="canv-matrix">
          <thead>
            <tr>
              <th className="canv-matrix__corner">تعيين المقاييس</th>
              {ctx.types.map((t) => (
                <th key={t.code}>{t.libelle}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {modules.map((m) => (
              <tr key={m.numero}>
                <th scope="row">
                  {m.numero}. {nomModule(m)}
                </th>
                {ctx.types.map((t) => {
                  const marque = ctx.table.get(`${code}|${t.code}`)?.has(m.numero) ?? false;
                  return (
                    <td key={t.code} className={marque ? "is-on" : undefined}>
                      {marque ? "✱" : ""}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Note>✱ : المقياس معني بالتدخل في المرحلة والطبيعة المحددتين.</Note>
    </>
  );
}

/* ------------------------------------------------------------------ fiche 03 */

function F03({ ctx, phase }: { ctx: ContexteCanevas; phase: "urgence" | "releve" }) {
  const f3 = CANEVAS.fiche03;
  const numeros =
    phase === "urgence" ? ctx.modules.map((m) => m.numero) : CANEVAS.fiche09.modules_releve;
  const cellules = (p: Personne | null | undefined, fiche: Fiche | undefined) => [
    nomComplet(p),
    VIDE,
    p?.telephone_fixe ?? "",
    p ? p.telephone || p.telephone2 : "",
    organismeDoc(p, fiche),
  ];
  return (
    <>
      {phase === "urgence" && (
        <FicheMark num="03" title="معلومات حول مسؤول المقياس و مستخلفه لكافة المقاييس المتدخلة" />
      )}
      <H3>{phase === "urgence" ? "03أ. مرحلة الطوارئ" : "03ب. مرحلة إعادة التأهيل و/أو البناء"}</H3>
      <div className="canv-table-wrap">
        <table className="canv-table canv-table--dense">
          <thead>
            <tr>
              <th rowSpan={2}>{f3.colonne_modules}</th>
              <th colSpan={5}>{f3.groupe_responsable}</th>
              <th colSpan={5}>{f3.groupe_suppleant}</th>
            </tr>
            <tr>
              {[...f3.colonnes_personne, ...f3.colonnes_personne].map((c, i) => (
                <th key={i}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {numeros
              .filter((n) => ctx.modulesVus.has(n))
              .map((n) => {
                const { module, fiche } = moduleDe(ctx, n);
                // Suite 4, tâche 26 : une fiche n'est jamais remplie à partir d'une autre phase. L'application n'a pas
                // de responsable propre au relèvement : 03ب garde ses cases « …… » (le responsable et le suppléant de
                // l'urgence n'y sont pas repris).
                const urgence = phase === "urgence";
                const resp = urgence && fiche && !estVide(fiche.responsable) ? fiche.responsable : null;
                const sup = urgence ? (fiche?.suppleants.find((p) => !estVide(p)) ?? null) : null;
                return (
                  <tr key={n}>
                    <th scope="row">
                      {n}. {nomModule(module, fiche)}
                    </th>
                    {[...cellules(resp, urgence ? fiche : undefined), ...cellules(sup, urgence ? fiche : undefined)].map((c, i) => (
                      <td key={i}>{ou(c)}</td>
                    ))}
                  </tr>
                );
              })}
          </tbody>
        </table>
      </div>
      {phase === "releve" &&
        selon(f3.notes_releve, ctx.niveau).map((n, i) => (
          <Note key={i}>{n}</Note>
        ))}
    </>
  );
}

/* ------------------------------------------------------------------ fiche 04 */

function F04Structure({ ctx }: { ctx: ContexteCanevas }) {
  const commune = ctx.niveau !== "wilaya";
  return (
    <>
      <FicheMark num="04" title="هيكل مخطط تنظيم النجدة" />
      <H3>4.أ. الهيكل التنظيمي لمخطط تنظيم النجدة</H3>
      <div className="canv-org">
        <div className="canv-org__side">خلية يقظة على مستوى الدوائر الوزارية الممثلة</div>
        <div className="canv-org__line" />
        <div className="canv-org__top">
          <span className="canv-org__label">السلطة المحلية</span>
          <strong>{commune ? "رئيس المجلس الشعبي البلدي" : "والي الولاية"}</strong>
          <small>{commune ? "السلطة الأولى في البلدية" : "السلطة الأولى في الولاية"}</small>
        </div>
        <div className="canv-org__arrow" aria-hidden="true" />
        <div className="canv-org__mid">
          <div className="canv-org__box">
            <strong>خلية اليقظة</strong>
            <small>على مستوى الولاية</small>
          </div>
          <div className="canv-org__box canv-org__box--soft">
            <strong>المنظومة المحلية</strong>
            <small>التنسيق مع المصالح المحلية</small>
          </div>
        </div>
        <div className="canv-org__arrow" aria-hidden="true" />
        <div className="canv-org__box canv-org__box--strong">
          <strong>مركز القيادة الثابت</strong>
          <small>{commune ? "مقر البلدية" : "مقر الولاية"} — السيد ………………………</small>
        </div>
        <div className="canv-org__arrow" aria-hidden="true" />
        <div className="canv-org__box canv-org__box--strong">
          <strong>مركز القيادة العملياتي</strong>
          <small>رئاسة وحدة الحماية المدنية</small>
        </div>
        <div className="canv-org__arrow" aria-hidden="true" />
        <div className="canv-org__box">
          <strong>قواعد الإمداد اللوجستيكي للمقاييس</strong>
          <small>الموارد البشرية والمادية المحقمة في الميدان</small>
        </div>
      </div>
    </>
  );
}

function F04Activation({ ctx }: { ctx: ContexteCanevas }) {
  const page = pageDe(ctx, (p) => p.type === "f06-pco");
  return (
    <>
      <H3>4.ب. آلية تفعيل المخطط</H3>
      <H4>4.ب-1. حالة التأهب</H4>
      <Para>يوضع مخطط تنظيم النجدة في حالة تأهب من قبل السلطة المحلية في الحالات الآتية :</Para>
      <Liste
        items={[
          "التهديد بوقوع كارثة.",
          "إطلاق مخطط أو عدة مخططات لتنظيم النجدة للمواقع الحساسة على مستوى إقليم البلدية.",
          "إطلاق مخطط أو عدة مخططات داخلية للتدخل.",
          "إطلاق مخطط تنظيم النجدة لبلدية أو عدة بلديات مجاورة.",
        ]}
      />
      <Para>عند تلقيه الخبر المؤكد :</Para>
      <Liste
        items={[
          "يعين المقاييس المعنية بالكارثة (البطاقة رقم 02).",
          "يضع في حالة تأهب مسؤولي المقاييس المعنية (البطاقة رقم 03).",
          "يسارع رئيس وحدة الحماية المدنية بمكان الكارثة كمدير للعمليات.",
          "يستعلم من طرف مسؤولي المقاييس حول الإجراءات المتخذة.",
          "يحيط السيد الوالي علما بذلك.",
        ]}
      />
      <H4>4.ب-2. حالة الانطلاق</H4>
      <Para>
        يعلن عن حالة الانطلاق عند التأكد من وقوع الكارثة وتجاوز الإمكانيات المحلية، ويتم تفعيل المخطط بصفة رسمية، وتشرع
        المقاييس المعنية في تنفيذ مهامها تحت قيادة مركز القيادة العملياتي.
      </Para>
      <H3>4.ج. آلية رفع العد</H3>
      <Para>
        يرفع العد بعد التأكد من زوال الخطر واستقرار الوضعية، ويتم الإعلان عن ذلك من قبل السلطة المحلية، مع إعداد الحصيلة
        النهائية وتقييم التدخل من قبل المقاييس المعنية.
      </Para>
      <Note>أنظر الفقرة 6.ب. تشكيلة مركز القيادة العملياتي{page ? ` (ص ${page})` : ""}.</Note>
    </>
  );
}

/* ------------------------------------------------------------------ fiche 05 */

function F05Urgence({ ctx }: { ctx: ContexteCanevas }) {
  return (
    <>
      <FicheMark num="05" title={`آلية سير مخطط تنظيم النجدة ${ctx.niveau === "wilaya" ? "الولائي" : "البلدي"}`} />
      <Para>تنظم عمليات النجدة ويخطط لها بطريقة تسمح بالتكفل من خلالها بأقسام التدخلات التالية على أساس الأولوية :</Para>
      <Liste
        items={[
          "إنقاذ الأشخاص ونجدتهم.",
          "إقامة أماكن الإيواء المؤقتة والمؤمنة.",
          "التسيير الرشيد للإعانات.",
          "أمن وصحة المنكوبين وممتلكاتهم.",
          "التزويد بالماء الصالح للشرب.",
          "التزويد بالطاقة.",
        ]}
      />
      <Para>
        تمر هذه النجدة في إطار تسيير الكارثة عبر مرحلتين : مرحلة الطوارئ ومرحلة التعافي (إعادة التأهيل و/أو البناء)، مع التقييم
        والمراقبة طوال المرحلتين.
      </Para>
      <H3>5.أ. مرحلــــــة الطــــــوارئ</H3>
      <Para>
        يشرف وينسق مديــــــر مركز القيادة العملياتي على مستوى {entite(ctx.niveau)} جل عمليات التكفل بالضحايا في غضون هذه
        المرحلة لتشمل :
      </Para>
      <Liste
        items={[
          "الإنقاذ والنجدة.",
          "التكفل الصحي.",
          "تأمين الموقع وحماية الأشخاص والممتلكات.",
          "التكفل بالإطعام والطاقة.",
          "إحداث محتمل لموقع إسكان آمن.",
          "وضع قاعدة لوجستيكية.",
          "اتصال خاص بالأزمة.",
        ]}
      />
    </>
  );
}

function F05Releve({ ctx }: { ctx: ContexteCanevas }) {
  return (
    <>
      <H3>5.ب. مرحلة التعافي (إعادة التأهيل و/أو البناء)</H3>
      <Para>لا تعني هذه المرحلة إلا الهيئات التقنية المعنية بالتكفل بما يأتي :</Para>
      <Liste
        items={[
          "ضمان استمرار سير الخدمات الأساسية.",
          "مساعدة المنكوبين على العودة إلى الحياة الطبيعية.",
          "تسهيل استئناف الأنشطة الاقتصادية.",
        ]}
      />
      <Para>
        في هذا الصدد تكون هذه المرحلة بقيادة مدير عمليات جديد متخصص في مجال إعادة التأهيل و/أو البناء من تعيين{" "}
        {autoriteLocale(ctx.niveau)}{ctx.niveau === "wilaya" ? "." : " الذي يعلم والي الولاية بذلك."}
      </Para>
      <H3>التقييم والمراقبة طوال المرحلتين</H3>
      {/* Suite 4, tâche 28 : l'évaluation et le contrôle se font pendant tout le plan (décret 19-59, art. 17), sans
          troisième phase : l'application garde deux phases (urgence et relèvement). */}
      <Para>
        التقييم والمراقبة ليسا مرحلة ثالثة : يتمان طوال المخطط، من التفعيل إلى الرفع، في مرحلتي الطوارئ والتعافي (المادة 17
        من المرسوم التنفيذي رقم 19-59). ويشملان تقييم ومراقبة أداء كل مقياس وتدخله في :
      </Para>
      <Liste
        items={[
          "تأثير الكارثة وحجمها.",
          "ترتيب التدخل المتخذ.",
          "الإجراءات العملياتية.",
          "أنظمة الاتصالات.",
          "تحديد الاحتياجات والأولويات.",
        ]}
      />
    </>
  );
}

/* ------------------------------------------------------------------ fiche 06 */

function F06Pcf({ ctx, debut, fin }: { ctx: ContexteCanevas; debut: number; fin: number }) {
  const commune = ctx.niveau !== "wilaya";
  const organismes = commune ? ORGANISMES_COMMUNE : ORGANISMES_WILAYA;
  const modules = ctx.modules.slice(debut, fin).filter((m) => ctx.modulesVus.has(m.numero));
  return (
    <>
      {debut === 0 && (
        <>
          <FicheMark num="06" title="مــــــــركــــــــز القيــــــــادة" />
          <H3>6.أ. تشكيلة مركز القيادة الثابت</H3>
          <Para>
            {commune
              ? "يتولى رئيس المجلس الشعبي البلدي أو ممثله إدارة عمليات النجدة على مستوى البلدية انطلاقا من مركز القيادة الثابت، ويساعده مسؤولو مقاييس التدخل المعنية."
              : "يتولى والي الولاية أو ممثله إدارة عمليات النجدة على مستوى الولاية انطلاقا من مركز القيادة الثابت، ويساعده ممثلو القطاعات والمقاييس المعنية."}
          </Para>
          <H4>6.أ-1. تشكيلة مركز القيادة الثابت في مرحلة الطوارئ</H4>
        </>
      )}
      <div className="canv-table-wrap">
        <table className="canv-table canv-table--org">
          <thead>
            <tr>
              <th>المقياس</th>
              <th>الهيئات المشكلة للمقياس</th>
            </tr>
          </thead>
          <tbody>
            {modules.map((m) => (
              <tr key={m.numero}>
                <th scope="row">
                  {m.numero}. {nomModule(m)}
                </th>
                <td>
                  <ul className="canv-inline-list">
                    {(organismes[m.numero] ?? (m.organismes.length ? m.organismes : [VIDE])).map((o, i) => (
                      <li key={i}>{o}</li>
                    ))}
                  </ul>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {fin >= ctx.modules.length && (
        <Note>
          ملاحظة : يعين السيد {autoriteLocale(ctx.niveau)} رؤساء المقاييس من بين مسؤولي الهيئات المشكلة لكل مقياس، والتي تكون على
          مستوى مركز القيادة الثابت.
        </Note>
      )}
    </>
  );
}

function F06Pco({ ctx }: { ctx: ContexteCanevas }) {
  const commune = ctx.niveau !== "wilaya";
  return (
    <>
      <H3>6.ب. تشكيلة مركز القيادة العملياتي</H3>
      <Para>
        يتولى رئيس وحدة الحماية المدنية قيادة مركز القيادة العملياتي في مرحلة الطوارئ، ويضم ممثلي المقاييس المتدخلة والسلطات
        الأمنية، ويكون في اتصال دائم مع مركز القيادة الثابت. وفي مرحلة التعافي يعين{" "}
        {commune ? "رئيس المجلس الشعبي البلدي" : "والي الولاية"} مديرا للعمليات من بين رؤساء المقاييس المتخصصة.
      </Para>
      <Tableau
        entetes={["المرحلة", "قيادة المركز", "المهام الأساسية"]}
        lignes={[
          ["مرحلة الطوارئ", "رئيس وحدة الحماية المدنية", "قيادة العمليات الميدانية، تنسيق الإنقاذ والإجلاء، تقييم الوضعية ورفع التقارير."],
          ["مرحلة التعافي (إعادة التأهيل و/أو البناء)", "مدير العمليات المعين", "ضمان استمرار الخدمات الأساسية، إعادة الإعمار والتكفل بالمتضررين."],
        ]}
      />
    </>
  );
}

/* ------------------------------------------------------------------ fiche 07 */

function F07Plan({ ctx }: { ctx: ContexteCanevas }) {
  const { a1, a2 } = CANEVAS.fiche07;
  const n = ctx.niveau;
  return (
    <>
      <FicheMark num="07" title="المقيــــــاس" />
      <H3>7.أ. المخطط العملي للمقياس</H3>
      <H4>{a1.titre}</H4>
      <Para>{selon(a1.intro, n)}</Para>
      <Liste items={selon(a1.actions, n)} />
      <Para>{selon(a1.suite, n)}</Para>
      <Liste items={selon(a1.choix, n)} />
      <H4>{a2.titre}</H4>
      <Para>{a2.intro}</Para>
      <Liste items={selon(a2.actions, n)} />
    </>
  );
}

/** Organigramme d'un module : les fonctions du canevas (fiches 07.ج et 09.أ), avec le nom de la personne du poste. */
function Organigramme({ personnes }: { personnes?: (Personne | null)[] }) {
  const postes = CANEVAS.fiche09.postes;
  const boite = (i: number, fort = false) => (
    <div className={`canv-org__box${fort ? " canv-org__box--strong" : ""}`}>
      <strong>{postes[i][1]}</strong>
      <small>{nomComplet(personnes?.[i]) || VIDE}</small>
    </div>
  );
  return (
    <div className="canv-org canv-org--module">
      <div className="canv-org__mid">
        {boite(0, true)}
        {boite(1)}
        {boite(2)}
      </div>
      <div className="canv-org__arrow" aria-hidden="true" />
      <div className="canv-org__groupe">
        <span className="canv-org__label">{CANEVAS.fiche09.centres.pcf}</span>
        <div className="canv-org__mid">
          {boite(3)}
          {boite(6)}
        </div>
      </div>
      <div className="canv-org__arrow" aria-hidden="true" />
      <div className="canv-org__groupe">
        <span className="canv-org__label">{CANEVAS.fiche09.centres.pco}</span>
        {boite(9, true)}
        <div className="canv-org__mid">
          {boite(12)}
          {boite(15)}
          {boite(18)}
          {boite(21)}
        </div>
      </div>
    </div>
  );
}

function F07Chaine({ ctx }: { ctx: ContexteCanevas }) {
  const b = CANEVAS.fiche07.b;
  const n = ctx.niveau;
  return (
    <>
      <H3>7.ب. الجهاز التسلسلي لمخطط المقياس</H3>
      <Para>{b.paragraphe_1}</Para>
      <Organigramme />
      <Para>{selon(b.paragraphe_2, n)}</Para>
      <Liste items={b.liste_1} />
      <Para>{selon(b.paragraphe_3, n)}</Para>
      <Liste items={b.liste_2} />
    </>
  );
}

function F07ChaineModules({ ctx, debut, fin }: { ctx: ContexteCanevas; debut: number; fin: number }) {
  return (
    <div className="canv-missions">
      {ctx.modules
        .slice(debut, fin)
        .filter((m) => ctx.modulesVus.has(m.numero))
        .map((m) => {
          const { fiche } = moduleDe(ctx, m.numero);
          const { postes } = repartirMembres(fiche);
          const page = pageDe(ctx, (p) => p.type === "f09-organigramme" && p.module === m.numero && p.phase === "urgence");
          return (
            <section key={m.numero} className="canv-mission-card">
              <h4>
                {m.numero}. {nomModule(m, fiche)}
              </h4>
              <ol className="canv-missions-list">
                <li>مسؤول المقياس : {nomComplet(postes[0]) || VIDE}</li>
                <li>
                  المستخلفون : {[postes[1], postes[2]].map((p) => nomComplet(p)).filter(Boolean).join(" ؛ ") || VIDE}
                </li>
                <li>المسؤول العملي : {nomComplet(postes[9]) || VIDE}</li>
                {page && <li>الجهاز التسلسلي للمقياس : البطاقة رقم 09-{deux(m.numero)}د (ص {page})</li>}
              </ol>
            </section>
          );
        })}
    </div>
  );
}

function F07Fonctions({ ctx, etape }: { ctx: ContexteCanevas; etape: 1 | 2 | 3 }) {
  const f7 = CANEVAS.fiche07;
  const bloc = etape === 1 ? f7.c1 : etape === 2 ? f7.c2 : f7.c3;
  // Choix de l'application : les trois étapes du canevas sont rattachées aux deux phases (urgence / relèvement),
  // l'évaluation et le contrôle se faisant pendant les deux phases.
  const rattachement =
    etape === 1 ? "مرحلة الطوارئ" : etape === 2 ? "طوال مرحلتي الطوارئ والتعافي" : "مرحلة التعافي";
  return (
    <>
      {etape === 1 && <H3>7.ج. {f7.c_titre}</H3>}
      <H4>
        7.ج.{etape}. {bloc.titre} <span className="canv-muted">({rattachement})</span>
      </H4>
      <Tableau entetes={["الوظيفة", "المهام"]} lignes={selon(bloc.fonctions, ctx.niveau).map(([f, t]) => [f, t])} classe="canv-table--dense" />
    </>
  );
}

function F07Missions({ ctx, modules }: { ctx: ContexteCanevas; modules: number[] }) {
  const premiere = modules[0] === ctx.modules[0]?.numero;
  return (
    <>
      {premiere && <H3>7.د. مهام كل مقياس</H3>}
      <div className="canv-missions">
        {modules
          .filter((n) => ctx.modulesVus.has(n))
          .map((n) => {
            const { module, fiche } = moduleDe(ctx, n);
            const urgence = fiche?.missions ?? [];
            const releve = fiche?.missions_releve ?? [];
            return (
              <section key={n} className="canv-mission-card">
                <h4>
                  {n}. {nomModule(module, fiche)}
                </h4>
                {urgence.length + releve.length === 0 && <p className="canv-note">المهام : {VIDE}</p>}
                {urgence.length > 0 && (
                  <>
                    <p className="canv-note">مرحلة الطوارئ :</p>
                    <ol className="canv-missions-list">
                      {urgence.map((m, i) => (
                        <li key={i}>{m}</li>
                      ))}
                    </ol>
                  </>
                )}
                {releve.length > 0 && (
                  <>
                    <p className="canv-note">مرحلة التعافي :</p>
                    <ol className="canv-missions-list">
                      {releve.map((m, i) => (
                        <li key={i}>{m}</li>
                      ))}
                    </ol>
                  </>
                )}
              </section>
            );
          })}
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ fiche 08 */

function F08({ ctx }: { ctx: ContexteCanevas }) {
  const modules = ctx.modules.filter((m) => ctx.modulesVus.has(m.numero));
  return (
    <>
      <FicheMark num="08" title="تعبئة موارد المقياس" />
      <H3>8-أ. جهاز إنذار مستخدمي المقياس</H3>
      <Tableau
        classe="canv-table--dense"
        entetes={["المقياس", "المكلف بالإنذار 1", "المكلف بالإنذار 2", "الهيئة", "رقم الهاتف"]}
        lignes={modules.map((m) => {
          const { fiche } = moduleDe(ctx, m.numero);
          const resp = fiche && !estVide(fiche.responsable) ? fiche.responsable : null;
          const sup = fiche?.suppleants.find((p) => !estVide(p)) ?? null;
          return [`${m.numero}. ${nomModule(m, fiche)}`, nomComplet(resp), nomComplet(sup), organismeDoc(resp, fiche),
            resp ? resp.telephone || resp.telephone2 : ""];
        })}
      />
      <H3>8-ب. تعبئة موارد المقياس</H3>
      <Tableau
        classe="canv-table--dense"
        entetes={["المقياس", "الموارد البشرية", "الموارد المادية"]}
        lignes={modules.map((m) => {
          const { fiche } = moduleDe(ctx, m.numero);
          const humains = fiche ? Object.values(fiche.moyens_humains ?? {}).reduce((s, v) => s + (Number(v) || 0), 0) : 0;
          const materiel = fiche?.moyens.length ?? 0;
          const page = pageDe(ctx, (p) => p.type === "f09-ressources" && p.module === m.numero && p.phase === "urgence");
          return [
            `${m.numero}. ${nomModule(m, fiche)}`,
            humains > 0 ? `${humains} عون` : "",
            materiel > 0 ? `${materiel} صنف${page ? ` (البطاقة 09-${deux(m.numero)}ج، ص ${page})` : ""}` : "",
          ];
        })}
      />
    </>
  );
}

/* ------------------------------------------------------------------ fiche 09 */

function F09Intro({ ctx }: { ctx: ContexteCanevas }) {
  const lignes = ctx.sommaire.filter((l) => l.section === "09" && l.libelle.startsWith("البطاقة رقم 09-"));
  return (
    <>
      <FicheMark num="09" title="الموارد المسخرة من طرف كل مقياس" />
      <Para>
        لكل مقياس من المقاييس الثلاثة عشر بطاقة 09 خاصة به تحتوي على : معلومات الأعضاء، معلومات مسؤولي الوحدات، الموارد البشرية و
        المادية، الجهاز التسلسلي و الخرائط الخاصة بالمقياس، و للمقاييس المعنية نفس المعلومات في مرحلة إعادة التأهيل و/أو البناء.
      </Para>
      <ol className="canv-toc">
        {lignes.map((l, i) => (
          <li key={i}>
            <span className="canv-toc__line">
              <span className="canv-toc__label">{l.libelle}</span>
              <span className="canv-toc__dots" aria-hidden="true" />
              <span className="canv-toc__page">{l.page}</span>
            </span>
          </li>
        ))}
      </ol>
    </>
  );
}

const lettre = (phase: "urgence" | "releve", urgence: string, releve: string) => (phase === "urgence" ? urgence : releve);

function F09Membres({ ctx, module, phase, centre }: {
  ctx: ContexteCanevas; module: number; phase: "urgence" | "releve"; centre: "pcf" | "pco";
}) {
  const f9 = CANEVAS.fiche09;
  const { module: m, fiche } = moduleDe(ctx, module);
  const num = `09-${deux(module)}`;
  const personnes = phase === "urgence" ? repartirMembres(fiche).postes : [];
  const premiere = centre === "pcf";
  return (
    <>
      {premiere && phase === "urgence" && (
        <h2 className="canv-fiche-title">
          البطاقة رقم {num} : الموارد المسخرة من طرف مقياس {nomModule(m, fiche)}
        </h2>
      )}
      {premiere && (
        <>
          <H4>{phase === "urgence" ? f9.phase_urgence : f9.phase_releve}</H4>
          {phase === "releve" && <Note>{selon(f9.note_releve, ctx.niveau)}</Note>}
        </>
      )}
      <H3>
        {num}
        {lettre(phase, "أ", "ز")}. {f9.titre_a}
        {premiere ? "" : " (تابع)"}
      </H3>
      <div className="canv-table-wrap">
        <table className="canv-table canv-table--dense">
          <thead>
            <tr>
              {f9.colonnes_a.map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {f9.postes.map(([c, poste], i) => {
              if (c !== centre) return null;
              const p = personnes[i] ?? null;
              return (
                <tr key={i}>
                  <td>{ou(nomComplet(p))}</td>
                  <td>{ou(p?.fonction)}</td>
                  <td>{ou(organismeDoc(p, fiche))}</td>
                  <td>{f9.centres[c]}</td>
                  <td>{poste}</td>
                  <td>{VIDE}</td>
                  <td dir="ltr">{ou(p?.telephone_fixe)}</td>
                  <td dir="ltr">{ou(p ? [p.telephone, p.telephone2].filter(Boolean).join(" / ") : "")}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

function F09MembresAutres({ ctx, module, debut, fin }: { ctx: ContexteCanevas; module: number; debut: number; fin: number }) {
  const { fiche } = moduleDe(ctx, module);
  const autres = repartirMembres(fiche).autres.slice(debut, fin);
  return (
    <>
      <H4>
        09-{deux(module)}أ (تابع). أعضاء آخرون مسجلون في بطاقة المقياس، لا يطابق منصبهم أي سطر من النموذج (إضافة من التطبيق)
      </H4>
      <Tableau
        classe="canv-table--dense"
        entetes={["الاسم و اللقب", "الوظيفة", "الهيئة", "العنوان", "هاتف المكتب", "الهاتف النقال"]}
        lignes={autres.map((p) => [nomComplet(p), p.fonction, organismeDoc(p, fiche), VIDE, p.telephone_fixe ?? "",
          [p.telephone, p.telephone2].filter(Boolean).join(" / ")])}
      />
    </>
  );
}

function F09Unites({ ctx, module, phase }: { ctx: ContexteCanevas; module: number; phase: "urgence" | "releve" }) {
  const f9 = CANEVAS.fiche09;
  const { module: m } = moduleDe(ctx, module);
  const unites = phase === "urgence" && m && m.organismes.length ? m.organismes : [VIDE, VIDE];
  return (
    <>
      <H3>
        09-{deux(module)}
        {lettre(phase, "ب", "س")}. {f9.titre_b}
      </H3>
      <div className="canv-table-wrap">
        <table className="canv-table canv-table--dense">
          <thead>
            <tr>
              {f9.colonnes_b.map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {unites.flatMap((u, i) =>
              f9.roles_b.map((role, j) => (
                <tr key={`${i}-${j}`}>
                  {j === 0 && <td rowSpan={f9.roles_b.length}>{u}</td>}
                  <td>
                    {role} {VIDE}
                  </td>
                  {f9.colonnes_b.slice(2).map((c) => (
                    <td key={c}>{VIDE}</td>
                  ))}
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}

const CLE_HUMAINS: ["cadre" | "maitrise" | "execution", string][] = [
  ["cadre", "إطار"],
  ["maitrise", "عون تحكم"],
  ["execution", "عون تنفيذ"],
];
const NUMEROS_GRILLE = 18;

function Grille({ titre, colonnes, valeurs, debut }: {
  titre: string; colonnes: string[]; valeurs: (number | null)[]; debut: number;
}) {
  const total = valeurs.reduce<number>((s, v) => s + (v ?? 0), 0);
  return (
    <>
      <H4>{titre}</H4>
      <div className="canv-table-wrap">
        <table className="canv-table canv-grille">
          <thead>
            <tr>
              <th rowSpan={2}>{colonnes[0]}</th>
              <th colSpan={NUMEROS_GRILLE}>{colonnes[1]}</th>
              <th rowSpan={2}>{colonnes[2]}</th>
            </tr>
            <tr>
              {Array.from({ length: NUMEROS_GRILLE }, (_, i) => (
                <th key={i}>{debut + i + 1}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>{VIDE}</td>
              {Array.from({ length: NUMEROS_GRILLE }, (_, i) => (
                <td key={i}>{valeurs[i] ?? ""}</td>
              ))}
              <td>{total > 0 ? total : VIDE}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </>
  );
}

function F09Ressources({ ctx, module, phase, debut, fin }: {
  ctx: ContexteCanevas; module: number; phase: "urgence" | "releve"; debut: number; fin: number;
}) {
  const f9 = CANEVAS.fiche09;
  const { fiche } = moduleDe(ctx, module);
  const num = `09-${deux(module)}`;
  const ref = `${num}${lettre(phase, "ب", "س")}`;
  const l = lettre(phase, "ج", "ش");
  const humains = phase === "urgence" && fiche ? CLE_HUMAINS.map(([k]) => fiche.moyens_humains?.[k] || null) : [];
  const moyens = phase === "urgence" && fiche ? fiche.moyens.slice(debut, fin) : [];
  return (
    <>
      {debut === 0 && (
        <>
          <H3>
            {num}
            {l}. {f9.titre_c} {ref}
          </H3>
          <Grille titre={`${num}${l}.1. ${f9.titre_c1} ${ref}`} colonnes={f9.colonnes_c1} valeurs={humains} debut={0} />
          <p className="canv-cle">
            {f9.cle} : {phase === "urgence" ? CLE_HUMAINS.map(([, t], i) => `${i + 1} = ${t}`).join(" ، ") : VIDE}
          </p>
        </>
      )}
      <Grille titre={`${num}${l}.2. ${f9.titre_c2} ${ref}${debut > 0 ? " (تابع)" : ""}`} colonnes={f9.colonnes_c2}
        valeurs={moyens.map((x) => x.quantite)} debut={debut} />
      <div className="canv-cle">
        {f9.cle} :
        {moyens.length === 0 ? (
          ` ${VIDE}`
        ) : (
          <ol className="canv-cle__liste" start={debut + 1}>
            {moyens.map((x, i) => (
              <li key={i}>
                {x.designation} ({NATURES_AR[x.nature] ?? x.nature}، {x.etat === "disponible" ? "متوفر" : "غير متوفر"}
                {x.localisation ? `، ${x.localisation}` : ""})
              </li>
            ))}
          </ol>
        )}
      </div>
    </>
  );
}

function F09Organigramme({ ctx, module, phase }: { ctx: ContexteCanevas; module: number; phase: "urgence" | "releve" }) {
  const { fiche } = moduleDe(ctx, module);
  return (
    <>
      <H3>
        09-{deux(module)}
        {lettre(phase, "د", "ص")}. {CANEVAS.fiche09.titre_d}
      </H3>
      <Organigramme personnes={phase === "urgence" ? repartirMembres(fiche).postes : undefined} />
    </>
  );
}

function F09Cartes({ ctx, module }: { ctx: ContexteCanevas; module: number }) {
  const f9 = CANEVAS.fiche09;
  const { module: m, fiche } = moduleDe(ctx, module);
  return (
    <>
      <H3>
        09-{deux(module)}ر. {f9.titre_r}
      </H3>
      <Para>{f9.texte_r}</Para>
      <div className="canv-map-vide">{VIDE}</div>
      {!f9.modules_releve.includes(module) && (
        <Note>
          مقياس {nomModule(m, fiche)} {selon(f9.note_sans_releve, ctx.niveau)}
        </Note>
      )}
    </>
  );
}

/** L4 (tâche C) : moyens de l'inventaire du module à signaler (indisponibles, jamais contrôlés ou contrôlés depuis plus
 * longtemps que le délai réglé par l'administrateur). Le délai et cette liste sont des choix de l'application ; le
 * décret 19-59 (art. 46 al. 3) demande que les ressources recensées soient « disponibles et opérationnelles à tout
 * moment » ; il ne parle ni de contrôle ni de fréquence. Plan figé (approuvé pour plus tard ou archivé) : pas de liste,
 * donc pas de feuille. */
function F09Signales({ ctx, module, debut, fin }: { ctx: ContexteCanevas; module: number; debut: number; fin: number }) {
  const liste = (ctx.doc?.moyens_a_signaler ?? []).filter((x) => x.module_numero === module);
  const calcule = ctx.doc?.moyens_calcules_le;
  return (
    <>
      <H4>
        09-{deux(module)} (إضافة من التطبيق). الموارد غير المتوفرة أو غير المراقبة في الآجال
      </H4>
      {debut === 0 && (
        <Note>
          {ctx.doc?.fige_le ? "نسخة مجمدة عند المصادقة على المخطط : " : ""}حسب الجرد في تاريخ {dateAr(calcule)} : الوسائل غير المتوفرة، والتي لم تُراقب أبدا، والتي مرّ على آخر مراقبة لها أكثر من{" "}
          {ctx.doc?.controle_moyens_mois ?? 6} أشهر (المرسوم 19-59، المادة 46 ؛ المدة اختيار من التطبيق).
        </Note>
      )}
      <Tableau
        classe="canv-table--dense"
        entetes={["الوسيلة", "الطبيعة", "العدد", "الموقع", "السبب", "آخر مراقبة"]}
        lignes={liste.slice(debut, fin).map((x) => [x.designation, NATURES_AR[x.type] ?? x.type, x.quantite, x.commune,
          RAISONS_AR[x.raison], x.controle_le ? dateAr(x.controle_le) : "أبدا"])}
      />
    </>
  );
}

/* ------------------------------------------------------------------ wilaya : fiche 10, réserves */

function ReservesCanevas() {
  const r = CANEVAS.reserves.wilaya;
  return (
    <>
      <FicheMark num="10" title={r.titre} />
      {r.tableaux.map((t) => (
        <div key={t.titre}>
          <H4>{t.titre}</H4>
          <Tableau classe="canv-table--dense" entetes={t.colonnes} lignes={lignesVides(3, t.colonnes.length)} />
        </div>
      ))}
    </>
  );
}

function Reserves({ ctx, debut, fin }: { ctx: ContexteCanevas; debut: number; fin: number }) {
  const lignes = (ctx.doc?.reserves ?? []).slice(debut, fin);
  return (
    <>
      <H4>الاحتياطات المسجلة في التطبيق (إضافة من التطبيق){debut > 0 ? " (تابع)" : ""}</H4>
      {debut === 0 && (
        <Note>
          لا يسجل التطبيق جانب الاحتياطي (الإيواء، الإسعافات العينية، التكفل الطبي) : تُذكر هنا كما أُدخلت
          {ctx.doc?.fige_le ? ` في تاريخ المصادقة على المخطط (${dateAr(ctx.doc.fige_le)})` : ""}.
        </Note>
      )}
      <Tableau
        classe="canv-table--dense"
        entetes={["النوع", "العدد", "مكان التواجد", "الحالة"]}
        lignes={lignes.map((r) => [r.designation, r.quantite, traduireContenu("ar", r.commune),
          r.etat === "disponible" ? "متوفر" : r.etat === "indisponible" ? "غير متوفر" : r.etat])}
      />
    </>
  );
}

/* ------------------------------------------------------------------ approbation et visa */

/** Suite 7, tâche 51 : cachet et signature figés au moment de l'acte, à la place de la case de signature, avec nom,
 *  qualité et date de l'acte. Sans image, la case reste vide (« …… ») : rien n'est inventé. Écran d'abord : à
 *  l'impression, seuls le nom, la qualité et la date sont repris pour l'instant. */
function CachetActeCase({ plan, acte, ctx, secours = "" }: {
  plan: PlanOrsec;
  acte: ActeCachet;
  ctx: ContexteCanevas;
  /** Plan approuvé ou visé avant cette tâche (pas de copie figée) : ce qui était affiché avant. */
  secours?: string;
}) {
  const copie: CachetActe | undefined = (ctx.plan.cachets ?? plan.cachets ?? []).find((c) => c.acte === acte);
  const ecran = !ctx.impression;
  const cachet = useImageDuPlan(plan.id, acte, "cachet", ecran && !!copie?.cachet);
  const signature = useImageDuPlan(plan.id, acte, "signature", ecran && !!copie?.signature);
  if (!copie) return <>{secours || VIDE}</>;
  const qui = `${qualiteAr(copie.role_code)}، ${traduireContenu("ar", copie.territoire)} : ${copie.nom}، بتاريخ ${dateAr(copie.le)}`;
  return (
    <div className="canv-cachet">
      <span>{qui}</span>
      {cachet ? <img src={cachet} alt={`ختم ${copie.nom}`} /> : <span aria-label="الختم">{VIDE}</span>}
      {signature ? <img src={signature} alt={`إمضاء ${copie.nom}`} /> : <span aria-label="الإمضاء">{VIDE}</span>}
    </div>
  );
}

function ScanLien({ plan, quoi, tr }: { plan: PlanOrsec; quoi: "plan" | "visa"; tr: ContexteCanevas["tr"] }) {
  const le = quoi === "plan" ? plan.scan_plan_le : plan.scan_visa_le;
  return (
    <button type="button" className="pro-link" onClick={() => void redactionApi.scan(plan, quoi)}>
      {tr("فتح النسخة", "Ouvrir le scan")}{le ? ` (${le.slice(0, 10)})` : ""}
    </button>
  );
}

/** Complément de la tâche 51 : acte signé joint par l'autorité (lien à l'écran, « ✔ » à l'impression). */
function ActeJoint({ plan, quoi, ctx }: { plan: PlanOrsec; quoi: ActeScan; ctx: ContexteCanevas }) {
  const le = plan.scans_actes?.[quoi];
  if (!le) return null;
  if (ctx.impression) return <>✔</>;
  return (
    <button type="button" className="pro-link" onClick={() => void redactionApi.scanActe(plan, quoi)}>
      {ctx.tr("فتح النسخة", "Ouvrir le scan")} ({le.slice(0, 10)})
    </button>
  );
}

function ApprobationPieces({ ctx }: { ctx: ContexteCanevas }) {
  const plan = ctx.doc?.plan ?? ctx.plan;
  const commission = ctx.doc?.commission ?? null;
  const assemblee = ctx.niveau === "wilaya" ? "المجلس الشعبي الولائي" : "المجلس الشعبي البلدي";
  const lignes: [string, ReactNode][] = [
    ["المخطط", `${plan.reference} · النسخة ${plan.version}`],
    ["الأمين العام (رئيس اللجنة)", (ctx.doc?.secretaires_generaux ?? []).join(" ؛ ")],
    ["محضر اللجنة", commission
      ? `اجتماع ${dateAr(commission.date_reunion)} (${commission.lieu})، أُقفل المحضر في ${dateAr(commission.pv_clos_le)}${commission.pv_clos_par ? ` من طرف ${commission.pv_clos_par}` : ""}، الحاضرون ${commission.presents}/${commission.convoques}`
      : ""],
    ["المداولة", plan.deliberation_numero && plan.deliberation_date
      ? `مداولة ${assemblee} رقم ${plan.deliberation_numero} بتاريخ ${dateAr(plan.deliberation_date)}` : ""],
    // Complément de la tâche 51 : la délibération de l'APC est visée par le chef de daïra (tutelle). L'application n'a
    // pas de compte de daïra : la case reste « …… » (choix de l'application, aucun rôle ajouté).
    ...(ctx.niveau === "commune" ? [["تأشيرة رئيس الدائرة على المداولة (الوصاية)", VIDE] as [string, ReactNode]] : []),
    ["المصادقة", plan.decide_par && plan.arrete_numero
      ? `${autoriteLocale(ctx.niveau)}، ${plan.decide_par}، قرار رقم ${plan.arrete_numero} بتاريخ ${dateAr(plan.decide_le)}` : ""],
    ["الختم والإمضاء", <CachetActeCase key="approbation" plan={plan} acte="approbation" ctx={ctx} />],
    ["نسخة المخطط الموقعة والمختومة", plan.scan_plan && !ctx.impression ? <ScanLien key="plan" plan={plan} quoi="plan" tr={ctx.tr} /> : plan.scan_plan ? "✔" : ""],
  ];
  // Complément de la tâche 51 : scans des actes signés du dossier, joints par l'autorité.
  for (const quoi of ACTES_SCAN) lignes.push([ACTES_SCAN_AR[quoi], <ActeJoint key={quoi} plan={plan} quoi={quoi} ctx={ctx} />]);
  if (ctx.niveau === "commune") {
    lignes.push(["نسخة المخطط المؤشر عليه", plan.scan_visa && !ctx.impression ? <ScanLien key="visa" plan={plan} quoi="visa" tr={ctx.tr} /> : plan.scan_visa ? "✔" : ""]);
  }
  return (
    <>
      <FicheMark num={numeroFiche("approbation", ctx.niveau)} title={CANEVAS.approbation.titre} />
      <Liste items={selon(CANEVAS.approbation.pieces, ctx.niveau)} />
      <div className="canv-table-wrap">
        <table className="canv-table">
          <tbody>
            {lignes.map(([cle, valeur]) => (
              <tr key={cle}>
                <th scope="row">{cle}</th>
                <td>{ou(valeur)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function ApprobationDesignations({ ctx }: { ctx: ContexteCanevas }) {
  const designations = (ctx.doc?.designations ?? []).filter((d) => ctx.modulesVus.has(d.module_numero));
  const bascules = (ctx.doc?.bascules ?? []).filter((b) => ctx.modulesVus.has(b.module_numero));
  const nom = (n: number) => nomModule(ctx.modules.find((m) => m.numero === n));
  return (
    <>
      <H3>{selon(CANEVAS.approbation.pieces, ctx.niveau)[1]}</H3>
      <Tableau
        classe="canv-table--dense"
        entetes={["المقياس", "المسؤول المعين", "الصفة", "عيّنه", "بتاريخ"]}
        lignes={designations.length
          ? designations.map((d) => [`${d.module_numero}. ${nom(d.module_numero)}`, d.nom_complet,
            `مدير المقياس رقم ${d.module_numero} (مركز القيادة الثابت)`, d.designe_par ?? "", dateAr(d.designe_le)])
          : lignesVides(1, 5)}
      />
      {bascules.length > 0 && (
        <>
          <H4>تولي المستخلف الأول القيادة خلال السداسي (إضافة من التطبيق)</H4>
          <Tableau
            classe="canv-table--dense"
            entetes={["بتاريخ", "المقياس", "المسؤول السابق", "المسؤول الجديد (المستخلف الأول)", "السبب", "بقرار من"]}
            lignes={bascules.map((b) => [dateAr(b.faite_le), `${b.module_numero}. ${nom(b.module_numero)}`, b.ancien_nom,
              b.nouveau_nom, `${MOTIFS_BASCULE_AR[b.motif] ?? b.motif_libelle}${b.precision ? ` — ${b.precision}` : ""}`, b.par])}
          />
        </>
      )}
    </>
  );
}

function ApprobationVisa({ ctx }: { ctx: ContexteCanevas }) {
  const a = CANEVAS.approbation;
  const plan = ctx.doc?.plan ?? ctx.plan;
  // Décret 19-59, art. 10 : visa du wali sur le plan communal. Suite 7, tâche 51 : la case porte le cachet et la
  // signature figés au visa (vide sans image). Complément (dossier réel) : case du wali, puis, EN DERNIER, case
  // « أمانة مخطط تنظيم النجدة للبلدية : رئيس وحدة الحماية المدنية » (directeur du module 1 de la commune).
  const secretariat = (ctx.plan.cachets ?? plan.cachets ?? []).find((c) => c.acte === "secretariat");
  const visas: ReactNode[][] = ctx.niveau === "commune"
    ? [
      [plan.vise_le ? dateAr(plan.vise_le) : "", (
        <div key="visa">
          <strong>الوالي</strong>
          {plan.vise_le ? <CachetActeCase plan={plan} acte="visa" ctx={ctx} secours={plan.vise_par ?? ""} /> : <div>{VIDE}</div>}
        </div>
      )],
      [secretariat ? dateAr(secretariat.le) : "", (
        <div key="secretariat">
          <strong>{CASE_SECRETARIAT_AR}</strong>
          <CachetActeCase plan={plan} acte="secretariat" ctx={ctx} />
        </div>
      )],
    ] : [
      // Suite 8, tâche 57 : plan de wilaya, le secrétariat signe en dernier, après l'approbation du wali.
      [secretariat ? dateAr(secretariat.le) : "", (
        <div key="secretariat">
          <strong>{CASE_SECRETARIAT_WILAYA_AR}</strong>
          <CachetActeCase plan={plan} acte="secretariat" ctx={ctx} />
        </div>
      )],
    ];
  // Tableau « التحيين » : une ligne par version approuvée définitivement, d'après les versions du plan.
  const majs: ReactNode[][] = (plan.mises_a_jour ?? []).map((m) => {
    const l = ligneMiseAJour(m);
    return [l.fiches, dateAr(m.le), l.revision, l.modification];
  });
  return (
    <>
      <H3>{a.visa.titre}</H3>
      <Tableau entetes={a.visa.colonnes} lignes={[...visas, ...lignesVides(Math.max(1, 6 - visas.length), 2)]} />
      <H3>{a.mise_a_jour.titre}</H3>
      <Tableau entetes={a.mise_a_jour.colonnes}
        lignes={[...majs, ...lignesVides(Math.max(1, 8 - majs.length), a.mise_a_jour.colonnes.length)]} />
    </>
  );
}

/* ------------------------------------------------------------------ annexes */

function AnnexesEtude({ ctx }: { ctx: ContexteCanevas }) {
  const n = numeroFiche("annexes", ctx.niveau);
  const numeros = new Set(ctx.modules.map((m) => m.numero));
  const liste = (cle: string) =>
    [...(ctx.table.get(cle) ?? [])].filter((x) => numeros.has(x)).sort((a, b) => a - b).join("، ") || VIDE;
  return (
    <>
      <FicheMark num={n} title={CANEVAS.annexes.titre} />
      <Liste items={selon(CANEVAS.annexes.comprend, ctx.niveau)} />
      <H3>
        {n}أ. {selon(CANEVAS.annexes.a, ctx.niveau)}
      </H3>
      <Tableau
        classe="canv-table--dense"
        entetes={["طبيعة الكارثة", "المقاييس (الطوارئ)", "المقاييس (التعافي)", "المواقع المعرضة في التراب"]}
        lignes={ctx.types.map((t) => [t.libelle, liste(`urgence|${t.code}`), liste(`rehabilitation|${t.code}`),
          ctx.zones.filter((z) => z.type_code === t.code).map((z) => traduireContenu("ar", z.libelle)).join(" ؛ ")])}
      />
    </>
  );
}

/** Suite 13, tâche 100 (décret 19-59, art. 9) : la synthèse écrite par le secrétaire général, dans sa langue, puis le
 *  document joint (une image est imprimée ; un PDF est cité, à joindre au plan imprimé). */
function AnnexesSynthese({ ctx, debut, fin, premiere, document }: {
  ctx: ContexteCanevas;
  debut: number;
  fin: number;
  premiere: boolean;
  document: boolean;
}) {
  return (
    <>
      {premiere && <H4>خلاصة تحليل الأخطار</H4>}
      {document ? (
        ctx.syntheseImage ? (
          <img className="canv-synthese-image" src={ctx.syntheseImage} alt="خلاصة تحليل الأخطار (وثيقة مرفقة)" />
        ) : (
          <p className="canv-para">الخلاصة مرفقة بالمخطط في وثيقة مستقلة.</p>
        )
      ) : (
        <p className="canv-para canv-synthese" dir="auto">{(ctx.preparation?.synthese ?? "").slice(debut, fin).trim()}</p>
      )}
    </>
  );
}

function AnnexesAlerte({ ctx, typeCode }: { ctx: ContexteCanevas; typeCode: string }) {
  const n = numeroFiche("annexes", ctx.niveau);
  const type = ctx.typesConsignes.find((t) => t.code === typeCode);
  const premier = !typeCode || ctx.typesConsignes[0]?.code === typeCode;
  return (
    <>
      {premier && (
        <H3>
          {n}ب. {CANEVAS.annexes.b}
        </H3>
      )}
      {type ? (
        <>
          <H4>{type.libelle}</H4>
          <p className="canv-muted">التعليمات المسجلة في التطبيق لهذا النوع من الكوارث (كما أدخلت، بالفرنسية) :</p>
          <p className="canv-para canv-texte-fr" dir="ltr" lang="fr">
            {type.consignes}
          </p>
        </>
      ) : (
        <div className="canv-map-vide">{VIDE}</div>
      )}
    </>
  );
}

function AnnexesIntervention({ ctx }: { ctx: ContexteCanevas }) {
  const r = ctx.inondation;
  return (
    <>
      <H4>مخطط التدخل : الفيضانات</H4>
      <p className="canv-muted">مخطط التدخل المسجل في التطبيق (كما سُلّم، بالفرنسية) :</p>
      {!r ? (
        <div className="canv-map-vide">{VIDE}</div>
      ) : (
        <div className="canv-texte-fr" dir="ltr" lang="fr">
          <p className="canv-para">
            <strong>{r.source}</strong>
          </p>
          <ul className="canv-list">
            {r.declencheurs.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
          {r.phases.map((p) => (
            <div key={p.code} className="canv-annexe-phase">
              <p className="canv-para">
                <strong>{p.titre}</strong> — {p.consigne}
              </p>
              <ul className="canv-list canv-list--compacte">
                {p.actions.map((a) => (
                  <li key={a.code}>{a.libelle}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ aiguillage */

function Contenu({ page, ctx }: { page: PageCanevas; ctx: ContexteCanevas }) {
  switch (page.type) {
    case "couverture": return <Couverture ctx={ctx} />;
    case "note": return <NoteImportante ctx={ctx} />;
    case "sommaire": return <Sommaire ctx={ctx} debut={page.debut} fin={page.fin} />;
    case "presentation": return <Presentation ctx={ctx} />;
    case "territoire": return <Territoire ctx={ctx} />;
    case "f01-carte": return <F01Carte ctx={ctx} />;
    case "f01-type": return <F01Type ctx={ctx} typeCode={page.typeCode} />;
    case "f01-autres": return <F01Autres />;
    case "f01-historique": return <F01Historique ctx={ctx} debut={page.debut} fin={page.fin} derniere={page.derniere} />;
    case "f02": return <F02 ctx={ctx} phase={page.phase} />;
    case "f03": return <F03 ctx={ctx} phase={page.phase} />;
    case "f04-structure": return <F04Structure ctx={ctx} />;
    case "f04-activation": return <F04Activation ctx={ctx} />;
    case "f05-urgence": return <F05Urgence ctx={ctx} />;
    case "f05-releve": return <F05Releve ctx={ctx} />;
    case "f06-pcf": return <F06Pcf ctx={ctx} debut={page.debut} fin={page.fin} />;
    case "f06-pco": return <F06Pco ctx={ctx} />;
    case "f07-plan": return <F07Plan ctx={ctx} />;
    case "f07-chaine": return <F07Chaine ctx={ctx} />;
    case "f07-chaine-modules": return <F07ChaineModules ctx={ctx} debut={page.debut} fin={page.fin} />;
    case "f07-fonctions": return <F07Fonctions ctx={ctx} etape={page.etape} />;
    case "f07-missions": return <F07Missions ctx={ctx} modules={page.modules} />;
    case "f08": return <F08 ctx={ctx} />;
    case "f09-intro": return <F09Intro ctx={ctx} />;
    case "f09-membres": return <F09Membres ctx={ctx} module={page.module} phase={page.phase} centre={page.centre} />;
    case "f09-membres-autres": return <F09MembresAutres ctx={ctx} module={page.module} debut={page.debut} fin={page.fin} />;
    case "f09-unites": return <F09Unites ctx={ctx} module={page.module} phase={page.phase} />;
    case "f09-ressources":
      return <F09Ressources ctx={ctx} module={page.module} phase={page.phase} debut={page.debut} fin={page.fin} />;
    case "f09-organigramme": return <F09Organigramme ctx={ctx} module={page.module} phase={page.phase} />;
    case "f09-cartes": return <F09Cartes ctx={ctx} module={page.module} />;
    case "f09-signales": return <F09Signales ctx={ctx} module={page.module} debut={page.debut} fin={page.fin} />;
    case "reserves-canevas": return <ReservesCanevas />;
    case "reserves": return <Reserves ctx={ctx} debut={page.debut} fin={page.fin} />;
    case "approbation-pieces": return <ApprobationPieces ctx={ctx} />;
    case "approbation-designations": return <ApprobationDesignations ctx={ctx} />;
    case "approbation-visa": return <ApprobationVisa ctx={ctx} />;
    case "annexes-etude": return <AnnexesEtude ctx={ctx} />;
    case "annexes-synthese": return <AnnexesSynthese ctx={ctx} debut={page.debut} fin={page.fin} premiere={page.premiere} document={page.derniere} />;
    case "annexes-alerte": return <AnnexesAlerte ctx={ctx} typeCode={page.typeCode} />;
    case "annexes-intervention": return <AnnexesIntervention ctx={ctx} />;
  }
}

/** Une feuille A4 du plan, avec son numéro de page imprimé (aucun pour la couverture, la note et le sommaire). */
export function FeuilleCanevas({ page, ctx }: { page: PageCanevas; ctx: ContexteCanevas }) {
  const classe = page.type === "couverture" ? "canv-sheet--couverture" : undefined;
  return (
    <Feuille numero={page.numero} classe={classe}>
      <Contenu page={page} ctx={ctx} />
    </Feuille>
  );
}

