// Consultation du plan ORSEC : reproduction en HTML/CSS du canevas officiel, toujours en arabe (RTL),
// comme le document de la DGPC, quelle que soit la langue de l'interface (seuls les boutons, le filtre et
// le sommaire de navigation suivent la langue de l'interface). Deux phases : urgence puis relèvement. Le canevas communal et celui de wilaya reprennent les
// cartes 01 à 11 du document de la DGPC ; les parties propres au territoire (responsables, missions,
// ressources) sont alimentées par les fiches remises par les directeurs de module.

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { I18nContext, translate, useI18n, type I18nContextValue, type Lang } from "../../../application/i18n";
import { traduireContenu } from "../../../application/i18n/contenu";
import { useReferentiel } from "../../../application/orsec";
import { usePlansOrsec, useZonesRisque } from "../../../application/sprint3";
import { useAsync } from "../../../application/useAsync";
import { redactionApi } from "../../../data/sprint3Api";
import type { Module, ModuleParType, TypeCatastrophe } from "../../../domain/orsec";
import { NIVEAUX } from "../../../domain/orsec";
import {
  estVide,
  type BasculeDoc,
  type CommissionDoc,
  type DesignationDoc,
  type Fiche,
  type MoyenSignale,
  type Personne,
  type PlanOrsec,
  MOTIFS_RETRAIT_HISTORIQUE,
  type BilanHistorique,
  type MotifRetraitHistorique,
} from "../../../domain/redaction";
import type { ZoneRisque } from "../../../domain/risques";
import { btn, useSpace } from "../space";
import TexteDictable from "../../components/TexteDictable";
import { Badge, Empty, PageHead, ProMap, type MapZone, type Tone } from "../ui";
import { MAP_COLORS } from "../../couleurs";

/* ------------------------------------------------------------------ sections */

type CanevasKey = "intro" | "01" | "02" | "03" | "04" | "05" | "06" | "07" | "08" | "09" | "10" | "11";

type CanevasSection = {
  key: CanevasKey;
  num: string;
  ar: string;
  fr: string;
  page: number;
};

const SECTIONS: CanevasSection[] = [
  { key: "intro", num: "—", ar: "مدخل المخطط", fr: "Présentation, références légales et territoire", page: 1 },
  { key: "01", num: "01", ar: "الخرائط", fr: "Cartographie et risques", page: 3 },
  { key: "02", num: "02", ar: "جدول توزيع المقاييس حسب طبيعة الكارثة", fr: "Modules par catastrophe et par phase", page: 4 },
  { key: "03", num: "03", ar: "معلومات حول مسؤول المقياس ومستخلفه", fr: "Responsables des modules et suppléants", page: 7 },
  { key: "04", num: "04", ar: "هيكل مخطط تنظيم النجدة", fr: "Organisation et activation du plan", page: 9 },
  { key: "05", num: "05", ar: "آلية سير مخطط تنظيم النجدة", fr: "Mécanisme d'exécution des secours", page: 12 },
  { key: "06", num: "06", ar: "مركز القيادة", fr: "Centre de commandement", page: 13 },
  { key: "07", num: "07", ar: "المقياس", fr: "Plan d'action de chaque module", page: 19 },
  { key: "08", num: "08", ar: "تعبئة موارد المقياس", fr: "Mobilisation des ressources", page: 27 },
  { key: "09", num: "09", ar: "الموارد المسخرة من طرف كل مقياس", fr: "Ressources par module", page: 28 },
  { key: "10", num: "10", ar: "الملاحق الإدارية", fr: "Délibérations, arrêtés et décisions", page: 205 },
  { key: "11", num: "11", ar: "الملحقات", fr: "Annexes techniques", page: 214 },
];

const ETAT_PLAN_TONE: Record<PlanOrsec["etat"], Tone> = {
  en_redaction: "warning",
  soumis: "info",
  vise_attente: "info",
  approuve: "success",
  en_vigueur: "success",
  archive: "neutral",
};

/* ------------------------------------------------------------------ libellés arabes */

const TYPES_AR: Record<string, string> = {
  C1: "الزلازل والأخطار الجيولوجية",
  C2: "الفيضانات",
  C3: "الأخطار المناخية",
  C4: "حرائق الغابات",
  C5: "الأخطار الصناعية والطاقوية",
  C6: "الأخطار الإشعاعية والنووية",
  C7: "الأخطار المرتبطة بصحة الإنسان",
  C8: "الأخطار المرتبطة بصحة الحيوان والنبات",
  C9: "أشكال التلوث",
  C10: "التجمعات البشرية الكبرى",
};

const TYPES_FR: Record<string, string> = {
  C1: "Séismes et risques géologiques",
  C2: "Inondations",
  C3: "Risques climatiques",
  C4: "Incendies de forêt",
  C5: "Risques industriels et énergétiques",
  C6: "Risques radiologiques et nucléaires",
  C7: "Risques liés à la santé humaine",
  C8: "Risques liés à la santé animale et végétale",
  C9: "Formes de pollution",
  C10: "Grands rassemblements de population",
};

const NATURES_AR: Record<string, string> = {
  vehicule: "وسيلة نقل",
  engin: "عتاد أشغال",
  materiel: "عتاد ومعدات",
  equipe: "فريق تدخل",
  medical: "وسيلة طبية",
};

/** L4 (tâche C) : pourquoi un moyen de l'inventaire est signalé à la fiche 09 (choix de l'application). */
const RAISONS_SIGNALEMENT: Record<MoyenSignale["raison"], [string, string]> = {
  indisponible: ["غير متوفرة", "Indisponible"],
  jamais_controle: ["لم تُراقب أبدا", "Jamais contrôlé"],
  controle_depasse: ["تجاوزت آجال المراقبة", "Contrôle dépassé"],
};

const NATURES_FR: Record<string, string> = {
  vehicule: "Véhicule",
  engin: "Engin de travaux",
  materiel: "Matériel et équipement",
  equipe: "Équipe d'intervention",
  medical: "Moyen médical",
};

const CATEGORIES_AR: Record<string, string> = {
  cadre: "إطار",
  maitrise: "عون تحكم",
  execution: "عون تنفيذ",
};

const CATEGORIES_FR: Record<string, string> = {
  cadre: "Cadre",
  maitrise: "Agent de maîtrise",
  execution: "Agent d'exécution",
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

const ORGANISMES_COMMUNE_FR: Record<number, string[]> = {
  1: ["Unité de la Protection civile du secteur d'intervention"],
  2: [
    "Brigade de la Gendarmerie nationale du secteur d'intervention",
    "Sûreté de la daïra",
    "Délégation de la sûreté publique de la daïra",
  ],
  3: [
    "Direction de la Santé et de la Population",
    "Direction de l'établissement de santé de proximité / établissement hospitalier",
    "Service de l'hygiène et de la propreté publique",
    "Subdivision des services agricoles (services vétérinaires)",
  ],
  4: ["Secrétariat général de la commune", "Radio locale"],
  5: ["Vice-président de l'Assemblée populaire communale", "Service des affaires sociales de la commune"],
  6: ["Vice-président de l'Assemblée populaire communale", "Agence Sonelgaz au niveau de la commune"],
  7: [
    "Vice-président de l'Assemblée populaire communale",
    "Direction ou service de l'urbanisme et de l'aménagement du territoire de la commune",
  ],
  8: ["Vice-président de l'Assemblée populaire communale", "Subdivision des travaux publics"],
  9: [
    "Vice-président de l'Assemblée populaire communale",
    "Service ou subdivision des ressources en eau",
    "Établissement Algérienne des Eaux au niveau de la commune",
    "Service ou subdivision du commerce au niveau de la commune",
  ],
  10: [
    "Vice-président de l'Assemblée populaire communale",
    "Service de la comptabilité et du budget de la commune",
    "Conservation des forêts au niveau de la commune",
  ],
  11: ["Algérie Télécom au niveau de la commune"],
  12: ["Vice-président de l'Assemblée populaire communale"],
  13: [
    "Vice-président de l'Assemblée populaire communale",
    "Service de l'organisation, des affaires générales et des statistiques de la commune",
  ],
};

const ORGANISMES_WILAYA_FR: Record<number, string[]> = {
  1: ["Direction de la Protection civile de la wilaya", "Unités rattachées au niveau de la wilaya"],
  2: [
    "Commandement de la Gendarmerie nationale de la wilaya",
    "Sûreté de la wilaya",
    "Direction générale de la Sûreté nationale",
  ],
  3: [
    "Direction de la Santé et de la Population de la wilaya",
    "Établissements hospitaliers publics",
    "Direction de l'Environnement",
    "Direction des services agricoles (services vétérinaires)",
  ],
  4: ["Direction de l'information et de la communication", "Radio régionale", "Secrétariat général de la wilaya"],
  5: [
    "Direction du Commerce",
    "Direction de l'action sociale et de la solidarité",
    "Direction des affaires religieuses et des wakfs",
    "Croissant-Rouge algérien",
  ],
  6: ["Direction de l'Énergie", "Sonelgaz", "Sonatrach"],
  7: [
    "Direction du Logement",
    "Direction de la Jeunesse et des Sports",
    "Direction du Tourisme",
    "Direction de l'Éducation",
    "Direction de la Formation professionnelle",
    "Direction des affaires religieuses",
    "Direction des œuvres universitaires",
  ],
  8: ["Direction des Travaux publics", "Direction des Ressources en eau"],
  9: ["Direction des Ressources en eau", "Algérienne des Eaux", "Direction du Commerce"],
  10: [
    "Direction de l'Administration locale",
    "Conservation des forêts",
    "Présidents des Assemblées populaires communales",
  ],
  11: [
    "Direction des communications de la wilaya",
    "Direction de la Poste et des Télécommunications et des technologies de l'information et de la numérisation",
  ],
  12: ["Direction des Transports"],
  13: [
    "Direction de la Programmation et du suivi budgétaire",
    "Direction des Domaines",
    "Trésorerie de la wilaya",
    "Direction de l'Urbanisme, de l'Architecture et de la Construction",
    "Direction des Travaux publics",
  ],
};

/* ------------------------------------------------------------------ utilitaires */

/** Le plan ORSEC se lit toujours en arabe (langue du canevas officiel), même si l'interface est en français :
 * tout ce qui est rendu à l'intérieur (fiches, dates, libellés, carte) passe en arabe. */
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

function useDoc(): {
  ar: boolean;
  lang: Lang;
  tc: (text: string) => string;
  tr: (ar: string, fr: string) => string;
} {
  const { lang, tc } = useI18n();
  const ar = lang === "ar";
  return { ar, lang, tc, tr: (arabic, french) => (ar ? arabic : french) };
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

function sectionCourante(value: string | null): CanevasKey {
  return SECTIONS.some((s) => s.key === value) ? (value as CanevasKey) : "intro";
}

function typeLabel(type: TypeCatastrophe, ar: boolean): string {
  const labels = ar ? TYPES_AR : TYPES_FR;
  return labels[type.code] ?? type.libelle;
}

function typeListe(referentiel: TypeCatastrophe[], ar: boolean): { code: string; libelle: string }[] {
  if (referentiel.length > 0) return referentiel.map((t) => ({ code: t.code, libelle: typeLabel(t, ar) }));
  return Object.entries(ar ? TYPES_AR : TYPES_FR).map(([code, libelle]) => ({ code, libelle }));
}

function libelleModule(module: Module | undefined, fiche: Fiche | undefined, ar: boolean): string {
  if (module) return ar ? module.nom_arabe || module.nom : module.nom || module.nom_arabe;
  if (fiche) return ar ? fiche.module_nom_arabe || fiche.module_nom : fiche.module_nom || fiche.module_nom_arabe;
  return "";
}

/** Organisme d'une personne de fiche : le serveur met par défaut le nom (français) du module quand le compte n'a
 * pas d'organisme ; dans le document arabe, on n'affiche alors rien (pointillés), comme à la fiche 09. */
function organismeDoc(p: Personne | undefined, fiche: Fiche | undefined): string | undefined {
  if (!p?.organisme) return undefined;
  return fiche && (p.organisme === fiche.module_nom || p.organisme === fiche.module_nom_arabe) ? undefined : p.organisme;
}

function dateDoc(value: string | null | undefined, ar: boolean): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(ar ? "ar-DZ" : "fr-FR", { day: "2-digit", month: "2-digit", year: "numeric" }).format(date);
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

/** Texte comparable : minuscules, sans accents ni signes diacritiques arabes. */
function normaliser(texte: string | null | undefined): string {
  return (texte ?? "").normalize("NFD").replace(/[\u0300-\u036f\u064b-\u065f]/g, "").toLowerCase().trim();
}

/** Ce que la recherche parcourt dans une fiche : personnes, fonctions, téléphones, missions, moyens. */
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

function nomComplet(p?: Personne | null): string {
  if (!p || estVide(p)) return "";
  return `${p.prenom ?? ""} ${p.nom ?? ""}`.trim();
}

function annee(plan: PlanOrsec): string {
  const source = plan.decide_le ?? plan.en_vigueur_le ?? plan.ouvert_le ?? plan.echeance;
  const date = source ? new Date(source) : null;
  return date && !Number.isNaN(date.getTime()) ? String(date.getFullYear()) : String(new Date().getFullYear());
}

function dots(children?: ReactNode): ReactNode {
  return children || <span className="canv-dots">……………………………………</span>;
}

/* ------------------------------------------------------------------ contenus bilingues */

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

const LOIS_FR = [
  "Loi n° 84-09 du 04/02/1984 relative à l'organisation territoriale du pays, modifiée et complétée.",
  "Loi n° 03-10 du 19/07/2003 relative à la protection de l'environnement dans le cadre du développement durable.",
  "Loi n° 04-20 du 25/12/2004 relative à la prévention des risques majeurs et à la gestion des catastrophes dans le cadre du développement durable.",
  "Loi n° 10-11 du 22/06/2011 relative à la commune.",
  "Loi n° 07-12 du 21/02/2012 relative à la wilaya.",
  "Loi n° 02-19 du 17/07/2019 relative aux règles générales de prévention des risques d'incendie et de panique.",
  "Décret n° 85-232 du 25/08/1985 relatif à la prévention des risques de catastrophes.",
  "Décret exécutif n° 90-402 du 15/12/1990 portant organisation et gestion du Fonds des catastrophes naturelles et des risques naturels et technologiques majeurs, modifié et complété.",
  "Décret exécutif n° 04-181 du 24 juin 2004 portant création d'une commission de liaison liée aux risques naturels et technologiques majeurs.",
  "Décret exécutif n° 11-194 du 22/05/2011 portant missions, organisation et fonctionnement de la Délégation nationale aux risques majeurs.",
  "Décret exécutif n° 19-59 du 02/02/2019 fixant les modalités d'élaboration et de gestion des plans d'organisation des secours.",
  "Arrêté ministériel du 19/01/2021 du ministère de l'Intérieur fixant la composition de la commission de wilaya et de la commission communale chargées de l'élaboration des plans d'organisation des secours en cas de catastrophe.",
  "Arrêté ministériel du 19/01/2021 du ministère de l'Intérieur fixant le guide relatif aux modalités d'élaboration des plans d'organisation des secours de la wilaya, de la commune et du site sensible.",
];

const CARTES_RISQUES_AR = [
  "خرائط خاصة بمخاطر الزلازل والمخاطر الجيولوجية.",
  "خرائط خاصة بمخاطر الفيضانات.",
  "خرائط خاصة بحرائق الغابات.",
  "خرائط خاصة بالمخاطر الصناعية والطاقوية.",
  "خرائط خاصة بالمخاطر المرتبطة بصحة الإنسان.",
  "خرائط خاصة بالمخاطر المرتبطة بصحة الحيوان والنبات.",
  "خرائط خاصة بالأخطار المناخية.",
  "خرائط خاصة بالأخطار الإشعاعية والنووية.",
  "خرائط خاصة بالمخاطر المرتبطة بالتلوث الجوي، الأرضي، البحري والمائي.",
  "خرائط خاصة بالتجمعات البشرية الهامة.",
];

const CARTES_RISQUES_FR = [
  "Cartes relatives aux risques sismiques et géologiques.",
  "Cartes relatives aux risques d'inondation.",
  "Cartes relatives aux incendies de forêt.",
  "Cartes relatives aux risques industriels et énergétiques.",
  "Cartes relatives aux risques liés à la santé humaine.",
  "Cartes relatives aux risques liés à la santé animale et végétale.",
  "Cartes relatives aux risques climatiques.",
  "Cartes relatives aux risques radiologiques et nucléaires.",
  "Cartes relatives aux risques liés à la pollution atmosphérique, terrestre, marine et aquatique.",
  "Cartes relatives aux grands rassemblements de population.",
];

const CARTES_AUTRES_AR = [
  "خريطة شبكة الطرق البرية والسكة الحديدية ومختلف الهياكل القاعدية الخاصة بالنقل.",
  "خريطة توزيع السكان.",
  "خريطة خاصة بالمواقع الحساسة.",
  "المنشآت الصحية (العمومية والخاصة).",
  "المنشآت التربوية.",
  "خريطة تبين حدود محيط الإنذار للسكان ونقاط التجمع للسكان.",
];

const CARTES_AUTRES_FR = [
  "Carte du réseau routier, ferroviaire et des différentes infrastructures de transport.",
  "Carte de répartition de la population.",
  "Carte des sites sensibles.",
  "Les établissements de santé (publics et privés).",
  "Les établissements scolaires.",
  "Carte indiquant les limites du périmètre d'alerte de la population et les points de rassemblement.",
];

const ANNEXES_ADMIN_AR = [
  "محضر المداولة للمجلس الشعبي البلدي.",
  "قرار تعيين مسؤولي مقاييس التدخل لمخطط تنظيم النجدة للبلدية.",
  "قرار المصادقة على مخطط تنظيم النجدة للبلدية.",
  "قرار والي الولاية بالمصادقة على مخطط تنظيم النجدة للبلدية.",
  "المراسلات المتعلقة بإعداد المخطط وتحيينه.",
  "محاضر الاجتماعات والورشات التنسيقية.",
];

const ANNEXES_ADMIN_FR = [
  "Procès-verbal de délibération de l'Assemblée populaire communale.",
  "Décision de désignation des responsables des modules d'intervention du plan d'organisation des secours de la commune.",
  "Décision d'approbation du plan d'organisation des secours de la commune.",
  "Décision du wali de la wilaya approuvant le plan d'organisation des secours de la commune.",
  "Correspondances relatives à l'élaboration et à la mise à jour du plan.",
  "Procès-verbaux des réunions et ateliers de coordination.",
];

const ANNEXES_TECH_AR = [
  "كل مخططات التدخل ضد الأخطار التي تهدد البلدية.",
  "الدراسة التحليلية الملخصة للأخطار المعرضة لها البلدية.",
  "قوائم الموارد البشرية والمادية المتوفرة على مستوى البلدية.",
  "خرائط المواقع الحساسة ومحيط الإنذار ونقاط التجمع.",
  "قوائم الاتصال بالمسؤولين والهيئات المعنية.",
  "مختلف الوثائق التقنية والخرائط المقدمة من طرف رؤساء المقاييس.",
];

const ANNEXES_TECH_FR = [
  "Toutes les cartes d'intervention contre les risques menaçant la commune.",
  "L'étude analytique synthétique des risques auxquels est exposée la commune.",
  "Les listes des ressources humaines et matérielles disponibles au niveau de la commune.",
  "Les cartes des sites sensibles, du périmètre d'alerte et des points de rassemblement.",
  "Les listes de contacts des responsables et organismes concernés.",
  "Les différents documents techniques et cartes fournis par les directeurs de module.",
];

/* ------------------------------------------------------------------ petits blocs */

function Sheet({ page, children }: { page?: number | null; children: ReactNode }) {
  return (
    <article className="canv-sheet">
      <div className="canv-sheet__inner">{children}</div>
      {page ? <div className="canv-sheet__page">{page}</div> : null}
    </article>
  );
}

function FicheMark({ num, title }: { num: string; title: string }) {
  const { tr } = useDoc();
  return (
    <>
      <div className="canv-mark" aria-hidden="true">
        <span className="canv-mark__word">{tr("البطاقة", "FICHE")}</span>
        <span className="canv-mark__num">{tr(`رقم ${num}`, `N° ${num}`)}</span>
      </div>
      <h2 className="canv-fiche-title">{tr(`بطاقة رقم ${num} : ${title}`, `Fiche n° ${num} : ${title}`)}</h2>
    </>
  );
}

function H2({ letter, children }: { letter?: string; children: ReactNode }) {
  return (
    <h2 className="canv-h2">
      {letter && <span className="canv-h2__letter">{letter}.</span>} {children}
    </h2>
  );
}

function H3({ children }: { children: ReactNode }) {
  return <h3 className="canv-h3">{children}</h3>;
}

function Liste({ items }: { items: ReactNode[] }) {
  return (
    <ul className="canv-list">
      {items.map((item, i) => (
        <li key={i}>{item}</li>
      ))}
    </ul>
  );
}

/* ------------------------------------------------------------------ couverture */

function Couverture({ plan }: { plan: PlanOrsec }) {
  const { ar, tc, tr } = useDoc();
  const territoire = tc(plan.territoire);
  const wilaya = plan.niveau === "wilaya" ? territoire : "……………………";
  const entite = plan.niveau === "wilaya" ? tr("للولايـــــــة", "DE LA WILAYA") : tr("للبلدية", "DE LA COMMUNE");
  return (
    <Sheet>
      <div className="canv-cover">
        <div className="canv-cover__head">
          <p>{tr("الجمهورية الجزائرية الديمقراطية الشعبية", "République Algérienne Démocratique et Populaire")}</p>
          <p>
            {tr(
              "وزارة الداخلية والجماعات المحلية والتهيئة العمرانية",
              "Ministère de l'Intérieur, des Collectivités Locales et de l'Aménagement du Territoire",
            )}
          </p>
          <p>{tr("المديرية العامة للحماية المدنية", "Direction Générale de la Protection Civile")}</p>
          <p>
            {ar
              ? `مديرية الحماية المدنية لولاية ${wilaya}`
              : plan.niveau === "wilaya"
                ? `Direction de la Protection Civile de la wilaya de ${territoire}`
                : "Direction de la Protection Civile"}
          </p>
        </div>

        <div className="canv-cover__title">
          <h1>
            {tr("مخطط", "PLAN")}
            <br />
            {tr("تنظيـــــــم النجدة", "D'ORGANISATION DES SECOURS")} {entite}
          </h1>
          <p className="canv-cover__territory">{territoire}</p>
          <p className="canv-cover__ref">
            {tr("المرجع", "Référence")} : <span dir="ltr">{plan.reference}</span>
          </p>
        </div>

        <div className="canv-cover__seal">
          <span>{tr("الولاية رقم", "Wilaya n°")} {plan.wilaya_numero ?? "……"}</span>
          <span>{plan.wilaya_nom ? tc(plan.wilaya_nom) : "……………"}</span>
        </div>

        <div className="canv-cover__foot">
          <p>{tr("سنـــــة", "ANNÉE")}</p>
          <p className="canv-cover__year">{annee(plan)}</p>
          <p className="canv-cover__version">{tr(`النسخة رقم ${plan.version}`, `Version n° ${plan.version}`)}</p>
        </div>
      </div>
    </Sheet>
  );
}

/* ------------------------------------------------------------------ مدخل المخطط */

function Presentation({ plan }: { plan: PlanOrsec }) {
  const { ar, tr } = useDoc();
  const deEntite = plan.niveau === "wilaya" ? tr("للولاية", "de la wilaya") : tr("للبلدية", "de la commune");

  return (
    <Sheet page={1}>
      <H2 letter={tr("أ", "A")}>{tr("وصف شكل المخطط :", "Description de la présentation du plan :")}</H2>
      <p className="canv-para">
        {tr(
          `يقدم مخطط تنظيم النجدة ${deEntite} في مصنف بلون أزرق من أجل سهولة تحيينه، يجب أن تكون البطاقات والخرائط المحتواة بداخله بحجم أ4 (210 مم × 297 مم) أو أ3 (297 مم × 420 مم) موضوعة داخل حافظات بلاستيكية.`,
          `Le plan d'organisation des secours ${deEntite} est présenté dans un classeur bleu pour faciliter sa mise à jour. Les fiches et cartes qu'il contient doivent être au format A4 (210 mm × 297 mm) ou A3 (297 mm × 420 mm), placées dans des pochettes plastiques.`,
        )}
      </p>
      <p className="canv-para">
        {tr(
          "يجب أن تظهر على الواجهة الأمامية الخارجية لغلاف المخطط وكذا على جانبه المعلومات التالية :",
          "Les informations suivantes doivent figurer sur la couverture extérieure du plan ainsi que sur son côté :",
        )}
      </p>
      <Liste
        items={
          ar
            ? [
                "الرأسيـة.",
                "اسم الولاية ورقمها ومديرية الحماية المدنية للولاية ذاتها كأمانة مخطط تنظيم النجدة.",
                "سنة الإعداد.",
                "ترافق المخطط نسخة رقمية.",
              ]
            : [
                "Le sens vertical.",
                "Le nom et le numéro de la wilaya ainsi que la direction de la Protection civile de la wilaya, secrétariat du plan d'organisation des secours.",
                "L'année d'élaboration.",
                "Une version numérique accompagne le plan.",
              ]
        }
      />

      <H2 letter={tr("ب", "B")}>{tr("المراجــــــــع القانونيــــــــة :", "Références légales :")}</H2>
      <ol className="canv-laws">
        {(ar ? LOIS_AR : LOIS_FR).map((loi, i) => (
          <li key={i}>{loi}</li>
        ))}
      </ol>
    </Sheet>
  );
}

function PresentationTerritoire({ plan }: { plan: PlanOrsec }) {
  const { ar, tc, tr } = useDoc();
  const { t } = useI18n();
  const entite = plan.niveau === "wilaya" ? tr("الولاية", "la wilaya") : tr("البلدية", "la commune");
  const entiteL = plan.niveau === "wilaya" ? "للولاية" : "للبلدية";
  const collectivites = plan.niveau === "wilaya" ? tr("الولايات", "wilayas") : tr("البلديات", "communes");
  return (
    <Sheet page={2}>
      <H2 letter={tr("ج", "C")}>{tr(`تقديــــــــم ${entite} :`, `Présentation de ${entite} :`)}</H2>
      <ol className="canv-laws">
        {ar ? (
          <>
            <li>الجغرافيا.</li>
            <li>النسمة وتوزيعها عبر تراب {entite}.</li>
            <li>التنظيم الإداري {entiteL}.</li>
            <li>ملخص تحليلي حول الأخطار المعرضة لها {entite} وكذا الأخطار المشتركة مع {collectivites} المجاورة.</li>
          </>
        ) : (
          <>
            <li>La géographie.</li>
            <li>La population et sa répartition sur le territoire de {entite}.</li>
            <li>L'organisation administrative de {entite}.</li>
            <li>Une synthèse analytique des risques auxquels est exposée {entite} ainsi que des risques partagés avec les {collectivites} voisines.</li>
          </>
        )}
      </ol>

      <div className="canv-box">
        <h3 className="canv-box__title">{tr("بطاقة تعريف النسخة المعروضة", "Fiche d'identité de la version consultée")}</h3>
        <div className="canv-table-wrap">
          <table className="canv-table">
          <tbody>
            <tr>
              <th>{tr("المرجع", "Référence")}</th>
              <td>{plan.reference}</td>
              <th>{tr("الإصدار", "Version")}</th>
              <td>{plan.version}</td>
            </tr>
            <tr>
              <th>{tr("التراب", "Territoire")}</th>
              <td>{tc(plan.territoire)}</td>
              <th>{tr("المستوى", "Niveau")}</th>
              <td>{tr(plan.niveau === "wilaya" ? "ولاية" : "بلدية", NIVEAUX[plan.niveau])}</td>
            </tr>
            <tr>
              <th>{tr("الحالة", "État")}</th>
              <td>
                <Badge tone={ETAT_PLAN_TONE[plan.etat]}>{t(`s3.red.state.${plan.etat}`)}</Badge>
              </td>
              <th>{tr("سنة الإعداد", "Année d'élaboration")}</th>
              <td>{annee(plan)}</td>
            </tr>
            <tr>
              <th>{tr("رقم قرار المصادقة", "N° de l'arrêté d'approbation")}</th>
              <td>{plan.arrete_numero ?? "—"}</td>
              <th>{tr("تاريخ السريان", "Date d'entrée en vigueur")}</th>
              <td>{dateDoc(plan.en_vigueur_le, ar)}</td>
            </tr>
            <tr>
              <th>{tr("المصادق عليه من", "Approuvé par")}</th>
              <td>{plan.decide_par ?? "—"}</td>
              <th>{tr("أجل المراجعة", "Échéance de révision")}</th>
              <td>{dateDoc(plan.echeance, ar)}</td>
            </tr>
          </tbody>
          </table>
        </div>
      </div>
    </Sheet>
  );
}

/* ------------------------------------------------------------------ الفهرس */

type SommaireLigne = { key: CanevasKey; label: string; page: number; sub?: boolean };

function sommaire(plan: PlanOrsec, ar: boolean): SommaireLigne[] {
  const entite = plan.niveau === "wilaya" ? (ar ? "الولاية" : "la wilaya") : ar ? "البلدية" : "la commune";
  if (!ar) {
    return [
      { key: "intro", label: "A. Description de la présentation du plan", page: 1 },
      { key: "intro", label: "B. Références légales", page: 1 },
      { key: "intro", label: `C. Présentation de ${entite}`, page: 2 },
      { key: "01", label: "Les fiches", page: 3 },
      { key: "01", label: "Fiche n° 01 : Les cartes", page: 3 },
      { key: "01", label: `1.a. Carte de ${entite}`, page: 3, sub: true },
      { key: "01", label: "1.b. Cartes thématiques de répartition des risques", page: 3, sub: true },
      { key: "01", label: "1.c. Autres cartes", page: 3, sub: true },
      { key: "01", label: "1.d. Historique des catastrophes du territoire", page: 3, sub: true },
      { key: "02", label: "Fiche n° 02 : Tableau de répartition des modules selon la nature de la catastrophe", page: 4 },
      { key: "02", label: "2.a. Phase d'urgence", page: 4, sub: true },
      { key: "02", label: "2.b. Phase de relèvement (réhabilitation et/ou reconstruction)", page: 5, sub: true },
      { key: "03", label: "Fiche n° 03 : Informations sur le responsable du module et son suppléant", page: 7 },
      { key: "04", label: "Fiche n° 04 : Structure du plan d'organisation des secours", page: 9 },
      { key: "05", label: "Fiche n° 05 : Mécanisme de fonctionnement du plan d'organisation des secours", page: 12 },
      { key: "06", label: "Fiche n° 06 : Centre de commandement", page: 13 },
      { key: "07", label: "Fiche n° 07 : Le module", page: 19 },
      { key: "08", label: "Fiche n° 08 : Mobilisation des ressources du module", page: 27 },
      { key: "09", label: "Fiche n° 09 : Ressources mobilisées par chaque module", page: 28 },
      { key: "10", label: "Fiche n° 10 : Annexes administratives", page: 205 },
      { key: "11", label: "Fiche n° 11 : Annexes", page: 214 },
    ];
  }
  return [
    { key: "intro", label: "أ. وصف شكل المخطط", page: 1 },
    { key: "intro", label: "ب. المراجع القانونية", page: 1 },
    { key: "intro", label: `ج. تقديم ${entite}`, page: 2 },
    { key: "01", label: "البطاقات", page: 3 },
    { key: "01", label: "بطاقة رقم 01 : الخرائط", page: 3 },
    { key: "01", label: `1.أ. خريطة ${entite}`, page: 3, sub: true },
    { key: "01", label: "1.ب. خرائط موضوعية لتوزيع الأخطار", page: 3, sub: true },
    { key: "01", label: "1.ج. خرائط أخرى", page: 3, sub: true },
    { key: "01", label: "1.د. تاريخ الكوارث في الإقليم", page: 3, sub: true },
    { key: "02", label: "بطاقة رقم 02 : جدول توزيع المقاييس حسب طبيعة الكارثة", page: 4 },
    { key: "02", label: "2.أ. مرحلة الطوارئ", page: 4, sub: true },
    { key: "02", label: "2.ب. مرحلة التعافي (إعادة التأهيل و/أو البناء)", page: 5, sub: true },
    { key: "03", label: "بطاقة رقم 03 : معلومات حول مسؤول المقياس ومستخلفه", page: 7 },
    { key: "04", label: "بطاقة رقم 04 : هيكل مخطط تنظيم النجدة", page: 9 },
    { key: "05", label: "بطاقة رقم 05 : آلية سير مخطط تنظيم النجدة", page: 12 },
    { key: "06", label: "بطاقة رقم 06 : مركز القيادة", page: 13 },
    { key: "07", label: "بطاقة رقم 07 : المقياس", page: 19 },
    { key: "08", label: "بطاقة رقم 08 : تعبئة موارد المقياس", page: 27 },
    { key: "09", label: "بطاقة رقم 09 : الموارد المسخرة من طرف كل مقياس", page: 28 },
    { key: "10", label: "بطاقة رقم 10 : الملاحق الإدارية", page: 205 },
    { key: "11", label: "بطاقة رقم 11 : الملحقات", page: 214 },
  ];
}

function Sommaire({ plan, onAller }: { plan: PlanOrsec; onAller: (key: CanevasKey) => void }) {
  const { ar, tr } = useDoc();
  return (
    <Sheet>
      <h2 className="canv-toc__title">{tr("الفهــــــــــــرس", "SOMMAIRE")}</h2>
      <ol className="canv-toc">
        {sommaire(plan, ar).map((ligne, i) => (
          <li key={i} className={ligne.sub ? "is-sub" : undefined}>
            <button type="button" className="canv-toc__line" onClick={() => onAller(ligne.key)}>
              <span className="canv-toc__label">{ligne.label}</span>
              <span className="canv-toc__dots" aria-hidden="true" />
              <span className="canv-toc__page">{ligne.page}</span>
            </button>
          </li>
        ))}
      </ol>
    </Sheet>
  );
}

/* ------------------------------------------------------------------ البطاقة 01 */

/** Fiche 01 : carte du territoire avec les zones à risque connues de l'application (et les plans ONS quand ils existent). */
function CarteZones({ plan, zones }: { plan: PlanOrsec; zones: ZoneRisque[] }) {
  const { tc, tr } = useDoc();
  const placees = zones.filter((z) => z.latitude !== null && z.longitude !== null);
  const cercles: MapZone[] = placees.map((z) => ({
    id: `z${z.id}`,
    pos: [z.latitude as number, z.longitude as number],
    radius: z.rayon_m ?? 800,
    color: z.niveau === "eleve" ? MAP_COLORS.danger : MAP_COLORS.warning,
    label: tc(z.libelle),
    sub: z.type_libelle ? tc(z.type_libelle) : undefined,
    solid: true,
  }));
  const centre: [number, number] | undefined =
    plan.latitude != null && plan.longitude != null ? [plan.latitude, plan.longitude] : undefined;
  if (!centre && cercles.length === 0) {
    return <p className="canv-note">{tr("لا تتوفر خريطة لهذا التراب في التطبيق بعد.", "Aucune carte de ce territoire n'est encore disponible dans l'application.")}</p>;
  }
  return (
    <figure className="canv-map">
      <ProMap points={[]} zones={cercles} height={340} center={centre} zoom={centre ? 12 : 10} fit={!centre && cercles.length > 0} />
      <figcaption className="canv-note">
        {tr(
          "خريطة التراب والمواقع المعرضة للخطر المسجلة في التطبيق؛ تُعرض مخططات الديوان الوطني للإحصائيات عند توفرها (زر الطبقات).",
          "Carte du territoire et des sites à risque enregistrés dans l'application ; les plans ONS s'affichent quand ils existent (bouton des couches).",
        )}
      </figcaption>
    </figure>
  );
}

/* ------------------------------------------------------------------ L5 : historique des catastrophes (fiche 01) */

const CHIFFRES_BILAN = ["deces", "blesses", "disparus", "sinistres", "heberges"] as const;
const CHIFFRES_LIBELLES: Record<(typeof CHIFFRES_BILAN)[number], [string, string]> = {
  deces: ["وفيات", "décès"],
  blesses: ["جرحى", "blessés"],
  disparus: ["مفقودون", "disparus"],
  sinistres: ["منكوبون", "sinistrés"],
  heberges: ["مؤوون", "hébergés"],
};

/** Catastrophes passées du territoire : plans levés de l'application (rapports de levée, automatique) et événements
 *  d'avant l'application, saisis par le secrétaire général (date, type, gravité, bilan, précision dictée). */
/** Libellés (arabe, français) des motifs de retrait, comme MOTIFS_RETRAIT côté serveur. */
const MOTIFS_RETRAIT_LIBELLES: Record<MotifRetraitHistorique, [string, string]> = {
  doublon: ["حدث مسجل مرتين", "Événement saisi en double"],
  erreur_saisie: ["خطأ في الإدخال (التاريخ أو النوع أو الحصيلة)", "Erreur de saisie (date, type ou bilan)"],
  hors_territoire: ["حدث وقع خارج الإقليم", "Événement survenu hors du territoire"],
  non_confirme: ["حدث غير مؤكد من مصدر رسمي", "Événement non confirmé par une source officielle"],
  autre: ["سبب آخر", "Autre motif"],
};

function HistoriqueCatastrophesFiche({ plan, types, impression }: {
  plan: PlanOrsec; types: { code: string; libelle: string }[]; impression: boolean;
}) {
  const { ar, tc, tr } = useDoc();
  const space = useSpace();
  const [version, setVersion] = useState(0);
  const etat = useAsync(() => redactionApi.historique(plan.id), [plan.id, version]);
  const [ouvert, setOuvert] = useState(false);
  const [date, setDate] = useState("");
  const [type, setType] = useState("");
  const [gravite, setGravite] = useState<"normale" | "critique">("normale");
  const [bilan, setBilan] = useState<Record<string, string>>({});
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [aujourdhui] = useState(() => new Date().toISOString().slice(0, 10));
  // Correction L5-2 : retrait par motif prédéfini et précision dictée, plus de texte libre seul.
  const [retrait, setRetrait] = useState<number | null>(null);
  const [motifRetrait, setMotifRetrait] = useState<MotifRetraitHistorique>("doublon");
  const [precisionRetrait, setPrecisionRetrait] = useState("");
  const [erreurRetrait, setErreurRetrait] = useState<string | null>(null);
  const lignes = etat.data?.lignes ?? [];

  const resumeBilan = (b: BilanHistorique | null) =>
    b ? CHIFFRES_BILAN.filter((k) => typeof b[k] === "number").map((k) => `${b[k]} ${tr(...CHIFFRES_LIBELLES[k])}`).join(", ") || "—" : "—";

  async function ajouter(e: React.FormEvent) {
    e.preventDefault();
    setErreur(null);
    const chiffres = Object.fromEntries(
      CHIFFRES_BILAN.filter((k) => bilan[k] !== undefined && bilan[k] !== "").map((k) => [k, Number(bilan[k])]),
    );
    try {
      await redactionApi.ajouterHistorique(plan.id, {
        date_evenement: date, type_code: type, gravite, bilan: Object.keys(chiffres).length ? chiffres : null,
        precision: precision.trim() || null,
      });
      setOuvert(false);
      setDate(""); setType(""); setGravite("normale"); setBilan({}); setPrecision("");
      setVersion((v) => v + 1);
    } catch (err) {
      setErreur(err instanceof Error ? err.message : String(err));
    }
  }

  async function retirer(e: React.FormEvent) {
    e.preventDefault();
    if (!retrait) return;
    setErreurRetrait(null);
    try {
      await redactionApi.retirerHistorique(plan.id, retrait, motifRetrait, precisionRetrait.trim());
      setRetrait(null); setMotifRetrait("doublon"); setPrecisionRetrait("");
      setVersion((v) => v + 1);
    } catch (err) {
      setErreurRetrait(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <>
      <H3>{tr("1.د. تاريخ الكوارث في الإقليم :", "1.d. Historique des catastrophes du territoire :")}</H3>
      <div className="canv-table-wrap">
        <table className="canv-table">
          <thead>
            <tr>
              <th>{tr("التاريخ", "Date")}</th>
              <th>{tr("النوع", "Type")}</th>
              <th>{tr("الخطورة", "Gravité")}</th>
              <th>{tr("الحصيلة", "Bilan")}</th>
              <th>{tr("المصدر", "Source")}</th>
              {!impression && <th />}
            </tr>
          </thead>
          <tbody>
            {lignes.length === 0 && (
              <tr><td colSpan={impression ? 5 : 6}>{etat.loading ? "…" : tr("لا توجد كارثة مسجلة.", "Aucune catastrophe enregistrée.")}</td></tr>
            )}
            {lignes.map((l) => (
              <tr key={`${l.source}-${l.id}`}>
                <td>{dateDoc(l.date, ar)}</td>
                <td>{(ar ? TYPES_AR : TYPES_FR)[l.type_code] ?? tc(l.type_libelle)}{l.territoire !== plan.territoire ? ` (${tc(l.territoire)})` : ""}</td>
                <td>{l.gravite === "critique" ? tr("حرجة", "critique") : tr("عادية", "normale")}</td>
                <td>{resumeBilan(l.bilan)}{l.precision ? <><br />{l.precision}</> : null}</td>
                <td>{l.source === "rapport" ? `${tr("تقرير الرفع", "Rapport de levée")} ${l.reference ?? ""}` : tr("حدث سابق مسجل", "Événement antérieur saisi")}</td>
                {!impression && (
                  <td>
                    {l.peut_retirer && (
                      <button type="button" className={btn(space, "soft", true)} onClick={() => { setRetrait(l.id); setErreurRetrait(null); }}>{tr("سحب", "Retirer")}</button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!impression && retrait !== null && (
        <form className="pro-form" onSubmit={(e) => void retirer(e)} dir={ar ? "rtl" : "ltr"}>
          <label className="pro-field">
            <span className="pro-field__label">{tr("سبب السحب", "Motif du retrait")}</span>
            <select className="pro-input" value={motifRetrait} onChange={(e) => setMotifRetrait(e.target.value as MotifRetraitHistorique)}>
              {MOTIFS_RETRAIT_HISTORIQUE.map((m) => <option key={m} value={m}>{tr(...MOTIFS_RETRAIT_LIBELLES[m])}</option>)}
            </select>
          </label>
          <label className="pro-field is-wide">
            <span className="pro-field__label">
              {motifRetrait === "autre" ? tr("توضيح (إملاء، إلزامي)", "Précision (dictée, obligatoire)") : tr("توضيح (إملاء)", "Précision (dictée)")}
            </span>
            <TexteDictable rows={2} maxLength={1000} value={precisionRetrait} onChange={setPrecisionRetrait} required={motifRetrait === "autre"} />
          </label>
          {erreurRetrait && <p className="pro-banner tone-danger is-compact is-wide">{erreurRetrait}</p>}
          <div className={`${space}-actions`}>
            <button type="button" className={btn(space)} onClick={() => setRetrait(null)}>{tr("إلغاء", "Annuler")}</button>
            <button type="submit" className={btn(space, "danger")}>{tr("سحب الحدث", "Retirer l'événement")}</button>
          </div>
        </form>
      )}
      {!impression && etat.data?.peut_saisir && !ouvert && (
        <button type="button" className={btn(space, "soft", true)} onClick={() => setOuvert(true)}>
          + {tr("تسجيل حدث سابق", "Saisir un événement antérieur")}
        </button>
      )}
      {!impression && ouvert && (
        <form className="pro-form" onSubmit={(e) => void ajouter(e)} dir={ar ? "rtl" : "ltr"}>
          <label className="pro-field">
            <span className="pro-field__label">{tr("التاريخ", "Date")}</span>
            <input className="pro-input" type="date" required min="1900-01-01" max={aujourdhui} value={date} onChange={(e) => setDate(e.target.value)} />
          </label>
          <label className="pro-field">
            <span className="pro-field__label">{tr("النوع", "Type")}</span>
            <select className="pro-input" required value={type} onChange={(e) => setType(e.target.value)}>
              <option value="" />
              {types.map((t) => <option key={t.code} value={t.code}>{tc(t.libelle)}</option>)}
            </select>
          </label>
          <label className="pro-field">
            <span className="pro-field__label">{tr("الخطورة", "Gravité")}</span>
            <select className="pro-input" value={gravite} onChange={(e) => setGravite(e.target.value as "normale" | "critique")}>
              <option value="normale">{tr("عادية", "normale")}</option>
              <option value="critique">{tr("حرجة", "critique")}</option>
            </select>
          </label>
          {CHIFFRES_BILAN.map((k) => (
            <label key={k} className="pro-field">
              <span className="pro-field__label">{tr(...CHIFFRES_LIBELLES[k])}</span>
              <input className="pro-input" type="number" min={0} max={1000000} value={bilan[k] ?? ""}
                onChange={(e) => setBilan({ ...bilan, [k]: e.target.value })} />
            </label>
          ))}
          <label className="pro-field is-wide">
            <span className="pro-field__label">{tr("توضيح (إملاء)", "Précision (dictée)")}</span>
            <TexteDictable rows={2} maxLength={1000} value={precision} onChange={setPrecision} />
          </label>
          {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
          <div className={`${space}-actions`}>
            <button type="button" className={btn(space)} onClick={() => setOuvert(false)}>{tr("إلغاء", "Annuler")}</button>
            <button type="submit" className={btn(space, "primary")}>{tr("تسجيل", "Enregistrer")}</button>
          </div>
        </form>
      )}
    </>
  );
}

/** L5 : ouvrir un scan signé (lecture contrôlée par le serveur, droits de lecture du plan). */
function ScanLien({ plan, quoi }: { plan: PlanOrsec; quoi: "plan" | "visa" }) {
  const { tr } = useDoc();
  const le = quoi === "plan" ? plan.scan_plan_le : plan.scan_visa_le;
  return (
    <button type="button" className="pro-link" onClick={() => void redactionApi.scan(plan, quoi)}>
      {tr("فتح النسخة", "Ouvrir le scan")}{le ? ` (${le.slice(0, 10)})` : ""}
    </button>
  );
}

function FicheCartographie({ plan, zones, types, impression }: {
  plan: PlanOrsec; zones: ZoneRisque[]; types: { code: string; libelle: string }[]; impression: boolean;
}) {
  const { ar, tc, tr } = useDoc();
  const entite = plan.niveau === "wilaya" ? tr("الولاية", "la wilaya") : tr("البلدية", "la commune");
  const deEntite = plan.niveau === "wilaya" ? tr("للولاية", "de la wilaya") : tr("للبلدية", "de la commune");
  return (
    <Sheet page={3}>
      <FicheMark num="01" title={tr("الخــرائــــــــــــط", "LES CARTES")} />
      <H3>{tr(`1.أ. خريطة ${entite} :`, `1.a. Carte de ${entite} :`)}</H3>
      <p className="canv-para">
        {tr(
          `تدرج في المخطط خريطة عامة ${deEntite} تبين التقسيم الإداري، شبكة الطرق، التجمعات السكانية والمواقع الحساسة، وتكون مرجعا لتحديد مجال التدخل.`,
          `Une carte générale ${deEntite} est insérée dans le plan : elle indique le découpage administratif, le réseau routier, les agglomérations et les sites sensibles, et sert de référence pour délimiter le champ d'intervention.`,
        )}
      </p>
      <H3>{tr(`1.ب. خرائط موضوعية لتوزيع الأخطار في ${entite} :`, `1.b. Cartes thématiques de répartition des risques dans ${entite} :`)}</H3>
      <p className="canv-para">
        {tr(
          `على أساس ما جاء به الملخص التحليلي حول الأخطار المعرضة لها ${entite} وكذا الأخطار المشتركة مع التراب المجاور، يتم إدراج مختلف الخرائط الخاصة بالمخاطر المعرضة لها ${entite} :`,
          `Sur la base de la synthèse analytique des risques auxquels est exposée ${entite} et des risques partagés avec le territoire voisin, les différentes cartes des risques sont insérées :`,
        )}
      </p>
      <Liste items={ar ? CARTES_RISQUES_AR : CARTES_RISQUES_FR} />
      <CarteZones plan={plan} zones={zones} />
      <H3>{tr("1.ج. خرائط أخرى :", "1.c. Autres cartes :")}</H3>
      <Liste items={ar ? CARTES_AUTRES_AR : CARTES_AUTRES_FR} />
      <p className="canv-note">
        {tr(
          "ملاحظة : كل رئيس مقياس ملزم بتزويد أمانة المخطط بالخرائط المتعلقة باختصاصات هيئته أو بالأخطار الكبرى حسب مهامه في المخطط (نسخة ورقية وأخرى رقمية).",
          "Remarque : chaque directeur de module est tenu de fournir au secrétariat du plan les cartes relevant de son domaine de compétence ou des risques majeurs selon ses missions dans le plan (version papier et version numérique).",
        )}
      </p>

      {zones.length > 0 && (
        <div className="canv-table-wrap">
          <table className="canv-table">
            <thead>
              <tr>
                <th>{tr("الموقع المعرض للخطر", "Site exposé au risque")}</th>
                <th>{tr("طبيعة الخطر", "Nature du risque")}</th>
                <th>{tr("البلدية", "Commune")}</th>
                <th>{tr("المستوى", "Niveau")}</th>
              </tr>
            </thead>
            <tbody>
              {zones.map((z) => {
                const libelleType =
                  (ar ? TYPES_AR : TYPES_FR)[z.type_code ?? ""] ??
                  (z.type_libelle ? tc(z.type_libelle) : z.type_code) ??
                  "—";
                return (
                  <tr key={z.id}>
                    <td>{tc(z.libelle)}</td>
                    <td>{libelleType}</td>
                    <td>{tc(z.communes[0] ?? z.territoire ?? "—")}</td>
                    <td>{tc(z.niveau_libelle)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {/* L5 (décret 19-59, art. 9 : historicité des risques) : ajout de l'application après les rubriques du canevas,
          numéroté 1.د pour ne pas renuméroter le canevas. */}
      <HistoriqueCatastrophesFiche plan={plan} types={types} impression={impression} />
    </Sheet>
  );
}

/* ------------------------------------------------------------------ البطاقة 02 */

function Matrice({
  titre,
  phase,
  modules,
  types,
  marks,
}: {
  titre: string;
  phase: "urgence" | "rehabilitation";
  modules: Module[];
  types: { code: string; libelle: string }[];
  marks: Map<string, Set<number>>;
}) {
  const { ar, tr } = useDoc();
  return (
    <div className="canv-matrix-block">
      <H3>{titre}</H3>
      <div className="canv-matrix-wrap">
        <table className="canv-matrix">
          <thead>
            <tr>
              <th className="canv-matrix__corner">{tr("تعيين المقاييس", "Désignation des modules")}</th>
              {types.map((t) => (
                <th key={t.code}>{t.libelle}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {modules.map((m) => (
              <tr key={m.numero}>
                <th scope="row">
                  {m.numero}. {libelleModule(m, undefined, ar)}
                </th>
                {types.map((t) => {
                  const marque = marks.get(`${phase}|${t.code}`)?.has(m.numero) ?? false;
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
    </div>
  );
}

function FicheMesures({
  modules,
  types,
  table,
}: {
  modules: Module[];
  types: { code: string; libelle: string }[];
  table: Map<string, Set<number>>;
}) {
  const { tr } = useDoc();
  return (
    <Sheet page={4}>
      <FicheMark num="02" title={tr("جدول توزيع المقاييس حسب طبيعة الكارثة", "Tableau de répartition des modules selon la nature de la catastrophe")} />
      <p className="canv-para">
        {tr(
          "يحدد هذا الجدول المقاييس المتدخلة حسب طبيعة الكارثة، وتوزع على مرحلتين : مرحلة الطوارئ ومرحلة التعافي (إعادة التأهيل و/أو البناء). ويتم التقييم والمراقبة طوال المرحلتين.",
          "Ce tableau détermine les modules intervenants selon la nature de la catastrophe. Ils sont répartis en deux phases : la phase d'urgence et la phase de relèvement (réhabilitation et/ou reconstruction). L'évaluation et le contrôle se font tout au long des deux phases.",
        )}
      </p>
      <Matrice titre={tr("2.أ. مرحلة الطوارئ", "2.a. Phase d'urgence")} phase="urgence" modules={modules} types={types} marks={table} />
      <Matrice
        titre={tr("2.ب. مرحلة التعافي (إعادة التأهيل و/أو البناء)", "2.b. Phase de relèvement (réhabilitation et/ou reconstruction)")}
        phase="rehabilitation"
        modules={modules}
        types={types}
        marks={table}
      />
      <p className="canv-note">
        {tr(
          "✱ : المقياس معني بالتدخل في المرحلة والطبيعة المحددتين. تُستكمل الخلايا الفارغة عند تحيين المخطط.",
          "✱ : le module est concerné par l'intervention dans la phase et la nature indiquées. Les cellules vides sont complétées lors de la mise à jour du plan.",
        )}
      </p>
    </Sheet>
  );
}

/* ------------------------------------------------------------------ البطاقة 03 */

function FicheResponsables({ fiches, modules }: { fiches: Fiche[]; modules: Module[] }) {
  const { ar, tr } = useDoc();
  const parNumero = new Map(modules.map((m) => [m.numero, m]));
  const fichesTriees = [...fiches].sort((a, b) => a.module_numero - b.module_numero);
  const lignes: { numero: number; fiche?: Fiche }[] =
    fichesTriees.length > 0
      ? fichesTriees.map((f) => ({ numero: f.module_numero, fiche: f }))
      : modules.map((m) => ({ numero: m.numero }));

  return (
    <Sheet page={7}>
      <FicheMark
        num="03"
        title={tr(
          "معلومات حول مسؤول المقياس ومستخلفه لكافة المقاييس المتدخلة",
          "Informations sur le responsable du module et son suppléant pour tous les modules intervenants",
        )}
      />
      <H3>
        {tr(
          "03-أ. معلومات حول مسؤول المقياس ومستخلفه لكافة المقاييس المتدخلة أثناء مرحلة الطوارئ",
          "03-a. Informations sur le responsable du module et son suppléant pour tous les modules intervenants pendant la phase d'urgence",
        )}
      </H3>
      <div className="canv-table-wrap">
        <table className="canv-table canv-table--resp">
          <thead>
            <tr>
              <th>{tr("المقياس", "Module")}</th>
              <th>{tr("المسؤول (الاسم واللقب)", "Responsable (nom et prénom)")}</th>
              <th>{tr("الهيئة", "Organisme")}</th>
              <th>{tr("الهاتف", "Téléphone")}</th>
              <th>{tr("المستخلف (الاسم واللقب)", "Suppléant (nom et prénom)")}</th>
              <th>{tr("الهاتف", "Téléphone")}</th>
            </tr>
          </thead>
          <tbody>
            {lignes.map(({ numero, fiche }) => {
              const module = parNumero.get(numero);
              const responsable = fiche?.responsable;
              const suppleant = fiche?.suppleants?.[0];
              return (
                <tr key={numero}>
                  <th scope="row">
                    {numero}. {libelleModule(module, fiche, ar)}
                  </th>
                  <td>{dots(nomComplet(responsable))}</td>
                  <td>{dots(organismeDoc(responsable, fiche))}</td>
                  <td>{dots(responsable?.telephone || responsable?.telephone2)}</td>
                  <td>{dots(nomComplet(suppleant))}</td>
                  <td>{dots(suppleant?.telephone || suppleant?.telephone2)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <H3>
        {tr(
          "03-ب. معلومات حول مسؤول المقياس ومستخلفه لكافة المقاييس المتدخلة أثناء مرحلة التعافي (إعادة التأهيل و/أو البناء)",
          "03-b. Informations sur le responsable du module et son suppléant pour tous les modules intervenants pendant la phase de relèvement (réhabilitation et/ou reconstruction)",
        )}
      </H3>
      <p className="canv-para">
        {tr(
          "في مرحلة التعافي (إعادة التأهيل و/أو البناء)، يعين السيد رئيس المجلس الشعبي البلدي لإدارة مركز القيادة العملياتي أحد رؤساء المقاييس المتدخلة المتخصصين في مجال إعادة التأهيل و/أو البناء، وتبقى نفس معلومات الاتصال المدرجة في الجدول أعلاه سارية ما لم يُبلّغ عن تغيير.",
          "Pendant la phase de relèvement (réhabilitation et/ou reconstruction), le président de l'Assemblée populaire communale désigne pour diriger le centre de commandement opérationnel l'un des directeurs de modules intervenantes spécialisés dans la réhabilitation et/ou la reconstruction. Les mêmes coordonnées figurant dans le tableau ci-dessus restent valables sauf changement signalé.",
        )}
      </p>
      <p className="canv-note">
        {tr(
          `المقاييس الغائبة لا تشارك في مرحلة التعافي، ويبقى رئيس المجلس الشعبي البلدي السلطة الأولى في ${fiches.length > 0 ? "بلديته" : "ترابه"} ويملك كل الصلاحيات في حجز المقاييس لفائدة هذه المرحلة إن ارتأى ذلك.`,
          `Les modules absents ne participent pas à la phase de relèvement. Le président de l'Assemblée populaire communale reste la première autorité de ${fiches.length > 0 ? "sa commune" : "son territoire"} et dispose de tous les pouvoirs pour réquisitionner des modules au profit de cette phase s'il le juge nécessaire.`,
        )}
      </p>
    </Sheet>
  );
}

/* ------------------------------------------------------------------ البطاقة 04 */

function FicheOrganisation({ plan }: { plan: PlanOrsec }) {
  const { tr } = useDoc();
  const commune = plan.niveau !== "wilaya";
  return (
    <Sheet page={9}>
      <FicheMark num="04" title={tr("هيكل مخطط تنظيم النجدة", "Structure du plan d'organisation des secours")} />
      <H3>{tr("4.أ. الهيكل التنظيمي لمخطط تنظيم النجدة", "4.a. Structure organisationnelle du plan d'organisation des secours")}</H3>
      <div className="canv-org">
        <div className="canv-org__side">
          {tr("خلية يقظة على مستوى الدوائر الوزارية الممثلة", "Cellule de veille au niveau des secteurs ministériels représentés")}
        </div>
        <div className="canv-org__line" />
        <div className="canv-org__top">
          <span className="canv-org__label">{tr("السلطة المحلية", "Autorité locale")}</span>
          <strong>{commune ? tr("رئيس المجلس الشعبي البلدي", "Président de l'Assemblée populaire communale") : tr("والي الولاية", "Wali de la wilaya")}</strong>
          <small>{commune ? tr("السلطة الأولى في البلدية", "Autorité première dans la commune") : tr("السلطة الأولى في الولاية", "Autorité première dans la wilaya")}</small>
        </div>
        <div className="canv-org__arrow" aria-hidden="true" />
        <div className="canv-org__mid">
          <div className="canv-org__box">
            <strong>{tr("خلية اليقظة", "Cellule de veille")}</strong>
            <small>{tr("على مستوى الولاية", "au niveau de la wilaya")}</small>
          </div>
          <div className="canv-org__box canv-org__box--soft">
            <strong>{tr("المنظومة المحلية", "Dispositif local")}</strong>
            <small>{tr("التنسيق مع المصالح المحلية", "Coordination avec les services locaux")}</small>
          </div>
        </div>
        <div className="canv-org__arrow" aria-hidden="true" />
        <div className="canv-org__box canv-org__box--strong">
          <strong>{tr("مركز القيادة الثابت", "Centre de commandement fixe")}</strong>
          <small>
            {commune ? tr("مقر البلدية", "Siège de la commune") : tr("مقر الولاية", "Siège de la wilaya")} —{" "}
            {tr("السيد ………………………", "M. ………………………")}
          </small>
        </div>
        <div className="canv-org__arrow" aria-hidden="true" />
        <div className="canv-org__box canv-org__box--strong">
          <strong>{tr("مركز القيادة العملياتي", "Centre de commandement opérationnel")}</strong>
          <small>{tr("رئاسة وحدة الحماية المدنية", "Direction de l'unité de la Protection civile")}</small>
        </div>
        <div className="canv-org__arrow" aria-hidden="true" />
        <div className="canv-org__box">
          <strong>{tr("قواعد الإمداد اللوجستيكي للمقاييس", "Bases d'approvisionnement logistique des modules")}</strong>
          <small>{tr("الموارد البشرية والمادية المحقمة في الميدان", "Ressources humaines et matérielles engagées sur le terrain")}</small>
        </div>
      </div>

      <H3>{tr("4.ب. آلية تفعيل المخطط", "4.b. Mécanisme d'activation du plan")}</H3>
      <h4 className="canv-h4">{tr("4.ب-1. حالة التأهب", "4.b-1. État d'alerte")}</h4>
      <p className="canv-para">
        {tr(
          "يوضع مخطط تنظيم النجدة في حالة تأهب من قبل السلطة المحلية في الحالات الآتية :",
          "Le plan d'organisation des secours est mis en état d'alerte par l'autorité locale dans les cas suivants :",
        )}
      </p>
      <Liste
        items={[
          tr("التهديد بوقوع كارثة.", "La menace d'une catastrophe."),
          tr(
            "إطلاق مخطط أو عدة مخططات لتنظيم النجدة للمواقع الحساسة على مستوى إقليم البلدية.",
            "Le déclenchement d'un ou de plusieurs plans d'organisation des secours de sites sensibles sur le territoire de la commune.",
          ),
          tr("إطلاق مخطط أو عدة مخططات داخلية للتدخل.", "Le déclenchement d'un ou de plusieurs plans internes d'intervention."),
          tr(
            "إطلاق مخطط تنظيم النجدة لبلدية أو عدة بلديات مجاورة.",
            "Le déclenchement du plan d'organisation des secours d'une ou de plusieurs communes voisines.",
          ),
        ]}
      />
      <p className="canv-para">{tr("عند تلقيه الخبر المؤكد :", "À la réception de l'information confirmée :")}</p>
      <Liste
        items={[
          tr("يعين المقاييس المعنية بالكارثة (البطاقة رقم 02).", "Il désigne les modules concernés par la catastrophe (fiche n° 02)."),
          tr(
            "يضع في حالة تأهب مسؤولي المقاييس المعنية (البطاقة رقم 03).",
            "Il met en état d'alerte les responsables des modules concernés (fiche n° 03).",
          ),
          tr(
            "يسارع رئيس وحدة الحماية المدنية بمكان الكارثة كمدير للعمليات.",
            "Le chef de l'unité de la Protection civile se rend sur les lieux de la catastrophe comme directeur des opérations.",
          ),
          tr(
            "يستعلم من طرف مسؤولي المقاييس حول الإجراءات المتخذة.",
            "Il s'enquiert auprès des responsables des modules des dispositions prises.",
          ),
          tr("يحيط السيد الوالي علما بذلك.", "Il en informe M. le Wali."),
        ]}
      />
      <h4 className="canv-h4">{tr("4.ب-2. حالة الانطلاق", "4.b-2. État de déclenchement")}</h4>
      <p className="canv-para">
        {tr(
          "يعلن عن حالة الانطلاق عند التأكد من وقوع الكارثة وتجاوز الإمكانيات المحلية، ويتم تفعيل المخطط بصفة رسمية، وتشرع المقاييس المعنية في تنفيذ مهامها تحت قيادة مركز القيادة العملياتي.",
          "L'état de déclenchement est annoncé lorsque la catastrophe est confirmée et que les moyens locaux sont dépassés. Le plan est alors officiellement activé et les modules concernés commencent à exécuter leurs missions sous la direction du centre de commandement opérationnel.",
        )}
      </p>
      <h4 className="canv-h4">{tr("4.ج. آلية رفع العد", "4.c. Mécanisme de levée")}</h4>
      <p className="canv-para">
        {tr(
          "يرفع العد بعد التأكد من زوال الخطر واستقرار الوضعية، ويتم الإعلان عن ذلك من قبل السلطة المحلية، مع إعداد الحصيلة النهائية وتقييم التدخل من قبل المقاييس المعنية.",
          "La levée intervient après confirmation de la disparition du danger et de la stabilisation de la situation. Elle est annoncée par l'autorité locale, avec l'établissement du bilan final et l'évaluation de l'intervention par les modules concernés.",
        )}
      </p>
      <p className="canv-note">
        {tr(
          "أنظر الفقرة 6.ب. تشكيلة مركز القيادة العملياتي، ومرحلة التعافي في جدولها (ص 18).",
          "Voir le paragraphe 6.b. Composition du centre de commandement opérationnel, phase de relèvement dans son tableau (p. 18).",
        )}
      </p>
    </Sheet>
  );
}

/* ------------------------------------------------------------------ البطاقة 05 */

function FicheMecanisme({ plan }: { plan: PlanOrsec }) {
  const { tr } = useDoc();
  const entite = plan.niveau === "wilaya" ? tr("الولاية", "la wilaya") : tr("البلدية", "la commune");
  return (
    <Sheet page={12}>
      <FicheMark
        num="05"
        title={
          plan.niveau === "wilaya"
            ? tr("آلية سير مخطط تنظيم النجدة الولائي", "Mécanisme de fonctionnement du plan d'organisation des secours de la wilaya")
            : tr("آلية سير مخطط تنظيم النجدة البلدي", "Mécanisme de fonctionnement du plan d'organisation des secours de la commune")
        }
      />
      <p className="canv-para">
        {tr(
          "تنظم عمليات النجدة ويخطط لها بطريقة تسمح بالتكفل من خلالها بأقسام التدخلات التالية على أساس الأولوية :",
          "Les opérations de secours sont organisées et planifiées de manière à prendre en charge les domaines d'intervention suivants, par ordre de priorité :",
        )}
      </p>
      <Liste
        items={[
          tr("إنقاذ الأشخاص ونجدتهم.", "Le sauvetage et la prise en charge des personnes."),
          tr("إقامة أماكن الإيواء المؤقتة والمؤمنة.", "L'installation de lieux d'hébergement provisoires et sécurisés."),
          tr("التسيير الرشيد للإعانات.", "La gestion rationnelle des aides."),
          tr("أمن وصحة المنكوبين وممتلكاتهم.", "La sécurité et la santé des sinistrés et de leurs biens."),
          tr("التزويد بالماء الصالح للشرب.", "L'alimentation en eau potable."),
          tr("التزويد بالطاقة.", "L'alimentation en énergie."),
        ]}
      />
      <p className="canv-para">
        {tr(
          "تمر هذه النجدة في إطار تسيير الكارثة عبر مرحلتين : مرحلة الطوارئ ومرحلة التعافي (إعادة التأهيل و/أو البناء)، مع التقييم والمراقبة طوال المرحلتين.",
          "Ces secours s'inscrivent dans la gestion de la catastrophe en deux phases : la phase d'urgence et la phase de relèvement (réhabilitation et/ou reconstruction), avec une évaluation et un contrôle tout au long des deux phases.",
        )}
      </p>

      <H3>{tr("5.أ. مرحلــــــة الطــــــوارئ", "5.a. Phase d'urgence")}</H3>
      <p className="canv-para">
        {tr(
          `يشرف وينسق مديــــــر مركز القيادة العملياتي على مستوى ${entite} جل عمليات التكفل بالضحايا في غضون هذه المرحلة لتشمل :`,
          `Le directeur du centre de commandement opérationnel au niveau de ${entite} supervise et coordonne l'ensemble des opérations de prise en charge des victimes durant cette phase, notamment :`,
        )}
      </p>
      <Liste
        items={[
          tr("الإنقاذ والنجدة.", "Le sauvetage et les secours."),
          tr("التكفل الصحي.", "La prise en charge sanitaire."),
          tr("تأمين الموقع وحماية الأشخاص والممتلكات.", "La sécurisation du site et la protection des personnes et des biens."),
          tr("التكفل بالإطعام والطاقة.", "La prise en charge de l'alimentation et de l'énergie."),
          tr("إحداث محتمل لموقع إسكان آمن.", "La création éventuelle d'un site d'hébergement sûr."),
          tr("وضع قاعدة لوجستيكية.", "La mise en place d'une base logistique."),
          tr("اتصال خاص بالأزمة.", "Une communication spécifique à la crise."),
        ]}
      />

      <H3>{tr("5.ب. مرحلة التعافي (إعادة التأهيل و/أو البناء)", "5.b. Phase de relèvement (réhabilitation et/ou reconstruction)")}</H3>
      <p className="canv-para">
        {tr(
          "لا تعني هذه المرحلة إلا الهيئات التقنية المعنية بالتكفل بما يأتي :",
          "Cette phase ne concerne que les organismes techniques chargés de :",
        )}
      </p>
      <Liste
        items={[
          tr("ضمان استمرار سير الخدمات الأساسية.", "Garantir la continuité des services essentiels."),
          tr("مساعدة المنكوبين على العودة إلى الحياة الطبيعية.", "Aider les sinistrés à retrouver une vie normale."),
          tr("تسهيل استئناف الأنشطة الاقتصادية.", "Faciliter la reprise des activités économiques."),
        ]}
      />
      <p className="canv-para">
        {tr(
          "في هذا الصدد تكون هذه المرحلة بقيادة مدير عمليات جديد متخصص في مجال إعادة التأهيل و/أو البناء من تعيين رئيس المجلس الشعبي البلدي الذي يعلم والي الولاية بذلك.",
          "À cet égard, cette phase est dirigée par un nouveau directeur des opérations spécialisé dans la réhabilitation et/ou la reconstruction, désigné par le président de l'Assemblée populaire communale, qui en informe le wali de la wilaya.",
        )}
      </p>

      <H3>{tr("التقييم والمراقبة طوال المرحلتين", "Évaluation et contrôle tout au long des deux phases")}</H3>
      <p className="canv-para">
        {tr(
          "التقييم والمراقبة ليسا مرحلة مستقلة : يتم طوال مرحلتي الطوارئ والتعافي تقييم ومراقبة أداء كل مقياس وتدخله لتشمل :",
          "L'évaluation et le contrôle ne forment pas une phase à part : pendant les phases d'urgence et de relèvement, le fonctionnement de chaque module et son intervention sont évalués et contrôlés, notamment :",
        )}
      </p>
      <Liste
        items={[
          tr("تأثير الكارثة وحجمها.", "L'impact et l'ampleur de la catastrophe."),
          tr("ترتيب التدخل المتخذ.", "L'organisation de l'intervention engagée."),
          tr("الإجراءات العملياتية.", "Les dispositions opérationnelles."),
          tr("أنظمة الاتصالات.", "Les systèmes de communication."),
          tr("تحديد الاحتياجات والأولويات.", "L'identification des besoins et des priorités."),
        ]}
      />
    </Sheet>
  );
}

/* ------------------------------------------------------------------ البطاقة 06 */

function FicheCommandement({ plan, modules }: { plan: PlanOrsec; modules: Module[] }) {
  const { ar, tr } = useDoc();
  const commune = plan.niveau !== "wilaya";
  const organismes = commune
    ? ar
      ? ORGANISMES_COMMUNE
      : ORGANISMES_COMMUNE_FR
    : ar
      ? ORGANISMES_WILAYA
      : ORGANISMES_WILAYA_FR;
  return (
    <Sheet page={13}>
      <FicheMark num="06" title={tr("مــــــــركــــــــز القيــــــــادة", "CENTRE DE COMMANDEMENT")} />
      <H3>{tr("6.أ. تشكيلة مركز القيادة الثابت", "6.a. Composition du centre de commandement fixe")}</H3>
      <p className="canv-para">
        {commune
          ? tr(
              "يتولى رئيس المجلس الشعبي البلدي أو ممثله إدارة عمليات النجدة على مستوى البلدية انطلاقا من مركز القيادة الثابت، ويساعده رئيس المجلس الشعبي البلدي أو ممثله لمسؤولي مقاييس التدخل المعنية.",
              "Le président de l'Assemblée populaire communale ou son représentant dirige les opérations de secours au niveau de la commune depuis le centre de commandement fixe, assisté des responsables des modules d'intervention concernées.",
            )
          : tr(
              "يتولى والي الولاية أو ممثله إدارة عمليات النجدة على مستوى الولاية انطلاقا من مركز القيادة الثابت، ويساعده ممثلو القطاعات والمقاييس المعنية.",
              "Le wali de la wilaya ou son représentant dirige les opérations de secours au niveau de la wilaya depuis le centre de commandement fixe, assisté des représentants des secteurs et des modules concernés.",
            )}
      </p>
      <p className="canv-para">
        {commune
          ? tr(
              "رئيس المجلس الشعبي البلدي له الحق في حجز أي مصلحة أو مكتب تابع لإقليم البلدية لصالح السير الحسن لمهام المقاييس.",
              "Le président de l'Assemblée populaire communale a le droit de réquisitionner tout service ou bureau relevant du territoire de la commune pour le bon déroulement des missions des modules.",
            )
          : tr(
              "والي الولاية له الحق في تسخير أي مصلحة أو هيكل تابع لإقليم الولاية لصالح السير الحسن لمهام المقاييس.",
              "Le wali de la wilaya a le droit de réquisitionner tout service ou structure relevant du territoire de la wilaya pour le bon déroulement des missions des modules.",
            )}
      </p>

      <H3>
        {tr(
          "6.أ-1. تشكيلة مركز القيادة الثابت في مرحلة الطوارئ",
          "6.a-1. Composition du centre de commandement fixe pendant la phase d'urgence",
        )}
      </H3>
      <div className="canv-table-wrap">
        <table className="canv-table canv-table--org">
          <thead>
            <tr>
              <th>{tr("المقياس", "Module")}</th>
              <th>{tr("الهيئات المشكلة للمقياس", "Organismes composant le module")}</th>
            </tr>
          </thead>
          <tbody>
            {modules.map((m) => (
              <tr key={m.numero}>
                <th scope="row">
                  {m.numero}. {libelleModule(m, undefined, ar)}
                </th>
                <td>
                  <ul className="canv-inline-list">
                    {(organismes[m.numero] ?? [m.organismes.join(ar ? "، " : ", ")]).map((o, i) => (
                      <li key={i}>{o}</li>
                    ))}
                  </ul>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="canv-note">
        {tr(
          "ملاحظة : يعين السيد رئيس المجلس الشعبي البلدي رؤساء المقاييس من بين مسؤولي الهيئات المشكلة لكل مقياس، والتي تكون على مستوى مركز القيادة الثابت. ويتولى رئيس المجلس الشعبي البلدي قيادة مركز القيادة الثابت في مرحلة الطوارئ، وتشمل مهام مركز القيادة الثابت : تقييم الوضعية في الميدان، تنسيق التدخلات، ومتابعة تنفيذ قرارات السلطة المحلية.",
          "Remarque : le président de l'Assemblée populaire communale désigne les directeurs de modules parmi les responsables des organismes composant chaque module, au niveau du centre de commandement fixe. Il dirige le centre de commandement fixe pendant la phase d'urgence. Ses missions comprennent : l'évaluation de la situation sur le terrain, la coordination des interventions et le suivi de l'exécution des décisions de l'autorité locale.",
        )}
      </p>

      <H3>{tr("6.ب. تشكيلة مركز القيادة العملياتي", "6.b. Composition du centre de commandement opérationnel")}</H3>
      <p className="canv-para">
        {tr(
          `يتولى رئيس وحدة الحماية المدنية قيادة مركز القيادة العملياتي في مرحلة الطوارئ، ويضم ممثلي المقاييس المتدخلة والسلطات الأمنية، ويكون في اتصال دائم مع مركز القيادة الثابت. وفي مرحلة التعافي يعين ${commune ? "رئيس المجلس الشعبي البلدي" : "والي الولاية"} مديرا للعمليات من بين رؤساء المقاييس المتخصصة.`,
          `Le chef de l'unité de la Protection civile dirige le centre de commandement opérationnel pendant la phase d'urgence. Il réunit les représentants des modules intervenants et les autorités de sécurité, et reste en liaison permanente avec le centre de commandement fixe. Pendant la phase de relèvement, ${commune ? "le président de l'Assemblée populaire communale" : "le wali de la wilaya"} désigne un directeur des opérations parmi les directeurs des modules spécialisés.`,
        )}
      </p>
      <div className="canv-table-wrap">
        <table className="canv-table">
          <thead>
            <tr>
              <th>{tr("المرحلة", "Phase")}</th>
              <th>{tr("قيادة المركز", "Direction du centre")}</th>
              <th>{tr("المهام الأساسية", "Missions principales")}</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>{tr("مرحلة الطوارئ", "Phase d'urgence")}</td>
              <td>{tr("رئيس وحدة الحماية المدنية", "Chef de l'unité de la Protection civile")}</td>
              <td>
                {tr(
                  "قيادة العمليات الميدانية، تنسيق الإنقاذ والإجلاء، تقييم الوضعية ورفع التقارير.",
                  "Direction des opérations sur le terrain, coordination du sauvetage et de l'évacuation, évaluation de la situation et transmission des rapports.",
                )}
              </td>
            </tr>
            <tr>
              <td>{tr("مرحلة التعافي (إعادة التأهيل و/أو البناء)", "Phase de relèvement (réhabilitation et/ou reconstruction)")}</td>
              <td>{tr("مدير العمليات المعين", "Directeur des opérations désigné")}</td>
              <td>
                {tr(
                  "ضمان استمرار الخدمات الأساسية، إعادة الإعمار والتكفل بالمتضررين.",
                  "Garantir la continuité des services essentiels, la reconstruction et la prise en charge des sinistrés.",
                )}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </Sheet>
  );
}

/* ------------------------------------------------------------------ البطاقة 07 */

function FicheMissions({ fiches, modules }: { fiches: Fiche[]; modules: Module[] }) {
  const { ar, tr } = useDoc();
  const parNumero = new Map(modules.map((m) => [m.numero, m]));
  const fichesTriees = [...fiches].sort((a, b) => a.module_numero - b.module_numero);
  return (
    <Sheet page={19}>
      <FicheMark num="07" title={tr("المقيــــــاس", "LE MODULE")} />
      <H3>{tr("7.أ. المخطط العملي للمقياس", "7.a. Plan opérationnel du module")}</H3>
      <p className="canv-para">
        {tr(
          "يتضمن المخطط العملي لكل مقياس إجراءات التأهب، إجراءات الانطلاق، ومهام كل الوظائف المعينة ضمن الجهاز التسلسلي للمقياس، حسب المرحلتين : الطوارئ والتعافي.",
          "Le plan opérationnel de chaque module comprend les dispositions de préparation, les dispositions de déclenchement et les missions de chaque fonction désignée au sein de la chaîne hiérarchique du module, selon les deux phases : urgence et relèvement.",
        )}
      </p>
      <H3>{tr("7.ب. الجهاز التسلسلي لمخطط المقياس", "7.b. Chaîne hiérarchique du plan du module")}</H3>
      <div className="canv-missions">
        {fichesTriees.map((f) => {
          const responsable = nomComplet(f.responsable);
          const suppleants = f.suppleants.filter((p) => !estVide(p));
          return (
            <section key={`h${f.id}`} className="canv-mission-card">
              <h4>
                {f.module_numero}. {libelleModule(parNumero.get(f.module_numero), f, ar)}
              </h4>
              <ol className="canv-missions-list">
                <li>
                  {tr("المسؤول : ", "Responsable : ")}
                  {responsable ? `${responsable}${f.responsable.fonction ? ` — ${f.responsable.fonction}` : ""}` : "……………………"}
                </li>
                <li>
                  {tr("المستخلفون : ", "Suppléants : ")}
                  {suppleants.length ? suppleants.map((p) => `${nomComplet(p)}${p.fonction ? ` (${p.fonction})` : ""}`).join(" ; ") : "……………………"}
                </li>
                <li>
                  {tr("الأعوان المجندون : ", "Agents mobilisables : ")}
                  {f.membres.filter((p) => !estVide(p)).length || "……"}
                </li>
              </ol>
            </section>
          );
        })}
      </div>
      <H3>{tr("7.ج. مهام كل الوظائف المعينة ضمن الجهاز التسلسلي", "7.c. Missions de chaque fonction désignée dans la chaîne hiérarchique")}</H3>
      <p className="canv-para">
        {tr(
          "تُحدد مهام كل وظيفة حسب المرحلتين : مرحلة الطوارئ ومرحلة التعافي (إعادة التأهيل و/أو البناء).",
          "Les missions de chaque fonction sont fixées selon les deux phases : urgence et relèvement (réhabilitation et/ou reconstruction).",
        )}
      </p>
      <div className="canv-table-wrap">
        <table className="canv-table">
          <thead>
            <tr>
              <th>{tr("المقياس", "Module")}</th>
              <th>{tr("الوظيفة", "Fonction")}</th>
              <th>{tr("مرحلة الطوارئ", "Urgence")}</th>
              <th>{tr("التعافي", "Relèvement")}</th>
            </tr>
          </thead>
          <tbody>
            {fichesTriees.flatMap((f) => {
              const fonctions = [...new Set([f.responsable, ...f.suppleants, ...f.membres].filter((p) => !estVide(p)).map((p) => p.fonction).filter(Boolean))];
              return (fonctions.length ? fonctions : ["……………"]).map((fonction, i) => (
                <tr key={`${f.id}-${i}`}>
                  <td>{i === 0 ? f.module_numero : ""}</td>
                  <td>{fonction}</td>
                  <td>……………</td>
                  <td>……………</td>
                </tr>
              ));
            })}
          </tbody>
        </table>
      </div>
      <H3>{tr("7.د. مهام كل مقياس", "7.d. Missions de chaque module")}</H3>
      {fichesTriees.length === 0 && (
        <p className="canv-note">
          {tr(
            "لم تودع أي بطاقة بعد. تُدرج هنا مهام كل مقياس بمجرد استلامها من طرف مسؤول المقياس.",
            "Aucune fiche n'a encore été déposée. Les missions de chaque module sont insérées ici dès réception par le responsable du module.",
          )}
        </p>
      )}
      <div className="canv-missions">
        {fichesTriees.map((f) => {
          const module = parNumero.get(f.module_numero);
          return (
            <section key={f.id} className="canv-mission-card">
              <h4>
                {f.module_numero}. {libelleModule(module, f, ar)}
              </h4>
              {f.missions.length + (f.missions_releve?.length ?? 0) > 0 ? (
                <>
                  {/* L5 : missions groupées par phase, urgence puis relèvement (textes inchangés). */}
                  {f.missions.length > 0 && (
                    <>
                      <p className="canv-note">{tr("مرحلة الطوارئ :", "Phase d'urgence :")}</p>
                      <ol className="canv-missions-list">
                        {f.missions.map((mission, i) => (
                          <li key={i}>{mission}</li>
                        ))}
                      </ol>
                    </>
                  )}
                  {(f.missions_releve?.length ?? 0) > 0 && (
                    <>
                      <p className="canv-note">{tr("مرحلة التعافي :", "Phase de relèvement :")}</p>
                      <ol className="canv-missions-list">
                        {(f.missions_releve ?? []).map((mission, i) => (
                          <li key={i}>{mission}</li>
                        ))}
                      </ol>
                    </>
                  )}
                </>
              ) : (
                <p className="canv-note">{tr("المهام : ……………………………………………………………………………", "Missions : ……………………………………………………………………………")}</p>
              )}
            </section>
          );
        })}
      </div>
    </Sheet>
  );
}

/* ------------------------------------------------------------------ البطاقة 08 */

function FicheMobilisation({ fiches, modules }: { fiches: Fiche[]; modules: Module[] }) {
  const { ar, tr } = useDoc();
  const parNumero = new Map(modules.map((m) => [m.numero, m]));
  const fichesTriees = [...fiches].sort((a, b) => a.module_numero - b.module_numero);
  const lignes: { numero: number; fiche?: Fiche }[] =
    fichesTriees.length > 0
      ? fichesTriees.map((f) => ({ numero: f.module_numero, fiche: f }))
      : modules.map((m) => ({ numero: m.numero }));

  return (
    <Sheet page={27}>
      <FicheMark num="08" title={tr("تعبئة موارد المقياس", "Mobilisation des ressources du module")} />
      <H3>{tr("8-أ. جهاز إنذار مستخدمي المقياس", "8-a. Dispositif d'alerte des utilisateurs du module")}</H3>
      <div className="canv-table-wrap">
        <table className="canv-table">
          <thead>
            <tr>
              <th>{tr("المقياس", "Module")}</th>
              <th>{tr("المكلف بالإنذار 1", "Chargé de l'alerte 1")}</th>
              <th>{tr("المكلف بالإنذار 2", "Chargé de l'alerte 2")}</th>
              <th>{tr("الهيئة", "Organisme")}</th>
              <th>{tr("وسيلة الإنذار", "Moyen d'alerte")}</th>
              <th>{tr("رقم الهاتف", "N° de téléphone")}</th>
            </tr>
          </thead>
          <tbody>
            {lignes.map(({ numero, fiche }) => {
              const module = parNumero.get(numero);
              const resp = fiche?.responsable;
              const sup = fiche?.suppleants?.[0];
              return (
                <tr key={numero}>
                  <th scope="row">
                    {numero}. {libelleModule(module, fiche, ar)}
                  </th>
                  <td>{dots(nomComplet(resp))}</td>
                  <td>{dots(nomComplet(sup))}</td>
                  <td>{dots(organismeDoc(resp, fiche))}</td>
                  <td>{tr("الهاتف / اللاسلكي", "Téléphone / Radio")}</td>
                  <td>{dots(resp?.telephone || resp?.telephone2)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <H3>{tr("8-ب. تعبئة موارد المقياس", "8-b. Mobilisation des ressources du module")}</H3>
      <div className="canv-table-wrap">
        <table className="canv-table">
          <thead>
            <tr>
              <th>{tr("المقياس", "Module")}</th>
              <th>{tr("الموارد البشرية", "Ressources humaines")}</th>
              <th>{tr("الموارد المادية", "Ressources matérielles")}</th>
            </tr>
          </thead>
          <tbody>
            {lignes.map(({ numero, fiche }) => {
              const module = parNumero.get(numero);
              const humains = fiche
                ? Object.entries(fiche.moyens_humains ?? {}).reduce((n, [, v]) => n + (Number(v) || 0), 0)
                : 0;
              const materiaux = fiche?.moyens ?? [];
              return (
                <tr key={numero}>
                  <th scope="row">
                    {numero}. {libelleModule(module, fiche, ar)}
                  </th>
                  <td>
                    {humains > 0 ? (ar ? `${humains} عون` : `${humains} agent(s)`) : "……………………"}
                    {fiche && fiche.membres.length > 0 && (
                      <span className="canv-muted">
                        {" "}
                        ({fiche.membres.length} {tr("عضو مسجل", "membre(s) enregistré(s)")})
                      </span>
                    )}
                  </td>
                  <td>
                    {materiaux.length > 0 ? (
                      <ul className="canv-inline-list">
                        {materiaux.map((m, i) => {
                          const nature = (ar ? NATURES_AR : NATURES_FR)[m.nature];
                          return (
                            <li key={i}>
                              {m.designation} — {m.quantite} {nature ? `(${nature})` : ""}
                            </li>
                          );
                        })}
                      </ul>
                    ) : (
                      "……………………"
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Sheet>
  );
}

/* ------------------------------------------------------------------ البطاقة 09 */

function FicheRessources({ fiches, modules, signales = [], mois = 6, calculeLe }: {
  fiches: Fiche[];
  modules: Module[];
  /** L4 (tâche C) : moyens de l'inventaire indisponibles ou non contrôlés à temps (décret 19-59, art. 46 al. 3). */
  signales?: MoyenSignale[];
  mois?: number;
  /** Date du calcul de la liste ; null : non calculée pour ce plan (ni en rédaction ni en vigueur) ; absente : document
   * pas encore chargé. */
  calculeLe?: string | null;
}) {
  const { ar, tr } = useDoc();
  const parNumero = new Map(modules.map((m) => [m.numero, m]));
  const fichesTriees = [...fiches].sort((a, b) => a.module_numero - b.module_numero);
  return (
    <Sheet page={28}>
      <FicheMark num="09" title={tr("الموارد المسخرة من طرف كل مقياس", "Ressources mobilisées par chaque module")} />
      <p className="canv-para">
        {tr(
          "تُدرج في هذه البطاقة، لكل مقياس، الموارد البشرية والمادية المقدمة من طرف الوحدات المذكورة في البطاقة رقم 09-س، مع معلومات الاتصال بالمسؤولين والمستخلفين.",
          "Cette fiche présente, pour chaque module, les ressources humaines et matérielles fournies par les unités mentionnées à la fiche n° 09-c, avec les coordonnées des responsables et des suppléants.",
        )}
      </p>

      {fichesTriees.length === 0 && (
        <p className="canv-note">
          {tr(
            "لم تودع أي بطاقة موارد بعد. تُدرج هنا الموارد بمجرد استلامها من طرف مسؤول المقياس.",
            "Aucune fiche de ressources n'a encore été déposée. Les ressources sont insérées ici dès réception par le responsable du module.",
          )}
        </p>
      )}

      {fichesTriees.map((f) => {
        const module = parNumero.get(f.module_numero);
        const nomModule = libelleModule(module, f, ar);
        const personnes = [f.responsable, ...f.suppleants, ...f.membres].filter((p) => !estVide(p));
        return (
          <section key={f.id} className="canv-resource">
            <h3 className="canv-h3">
              {tr(
                `البطاقة رقم 09-${String(f.module_numero).padStart(2, "0")} : الموارد المسخرة من طرف مقياس ${nomModule}`,
                `Fiche n° 09-${String(f.module_numero).padStart(2, "0")} : Ressources mobilisées par le module ${nomModule}`,
              )}
            </h3>

            <h4 className="canv-h4">
              {tr("1. معلومات حول كل الأعضاء المعنيين بالمقياس", "1. Informations sur tous les membres concernés par le module")}
            </h4>
            <div className="canv-table-wrap">
              <table className="canv-table">
                <thead>
                  <tr>
                    <th>{tr("الاسم واللقب", "Nom et prénom")}</th>
                    <th>{tr("الوظيفة", "Fonction")}</th>
                    <th>{tr("الهيئة", "Organisme")}</th>
                    <th>{tr("هاتف المكتب", "Téléphone de bureau")}</th>
                    <th>{tr("الهاتف النقال", "Téléphone mobile")}</th>
                  </tr>
                </thead>
                <tbody>
                  {personnes.length > 0 ? (
                    personnes.map((p, i) => (
                      <tr key={i}>
                        <td>{nomComplet(p)}</td>
                        <td>{p.fonction || "—"}</td>
                        <td>{p.organisme && p.organisme !== f.module_nom ? p.organisme : "……"}</td>
                        <td dir="ltr">{p.telephone_fixe || "……"}</td>
                        <td dir="ltr">{[p.telephone, p.telephone2].filter(Boolean).join(" / ") || "……"}</td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={5}>……………………………………………………………………………………………………</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <h4 className="canv-h4">
              {tr(
                "2. الموارد البشرية والمادية المقدمة من طرف الوحدات",
                "2. Ressources humaines et matérielles fournies par les unités",
              )}
            </h4>
            <div className="canv-table-wrap">
              <table className="canv-table">
                <thead>
                  <tr>
                    <th>{tr("التعداد", "Effectif")}</th>
                    <th>{tr("الموارد البشرية المتخصصة", "Ressources humaines spécialisées")}</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(f.moyens_humains ?? {}).map(([categorie, nombre]) => (
                    <tr key={categorie}>
                      <td>{nombre}</td>
                      <td>{(ar ? CATEGORIES_AR : CATEGORIES_FR)[categorie] ?? categorie}</td>
                    </tr>
                  ))}
                  {Object.keys(f.moyens_humains ?? {}).length === 0 && (
                    <tr>
                      <td>—</td>
                      <td>…………………………………………</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <div className="canv-table-wrap">
              <table className="canv-table">
                <thead>
                  <tr>
                    <th>{tr("الموارد المادية المتخصصة", "Ressources matérielles spécialisées")}</th>
                    <th>{tr("الطبيعة", "Nature")}</th>
                    <th>{tr("العدد", "Nombre")}</th>
                    <th>{tr("الحالة", "État")}</th>
                    <th>{tr("الموقع", "Localisation")}</th>
                  </tr>
                </thead>
                <tbody>
                  {f.moyens.length > 0 ? (
                    f.moyens.map((m, i) => (
                      <tr key={i}>
                        <td>{m.designation}</td>
                        <td>{(ar ? NATURES_AR : NATURES_FR)[m.nature] ?? m.nature}</td>
                        <td>{m.quantite}</td>
                        <td>{m.etat === "disponible" ? tr("متوفر", "Disponible") : tr("غير متوفر", "Indisponible")}</td>
                        <td>{m.localisation || "—"}</td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td>…………………………………………</td>
                      <td>—</td>
                      <td>—</td>
                      <td>—</td>
                      <td>—</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <MoyensSignales liste={signales.filter((m) => m.module_numero === f.module_numero)} mois={mois}
              calculeLe={calculeLe} />
          </section>
        );
      })}
    </Sheet>
  );
}

/** L4 (tâche C) : moyens de l'inventaire du module à signaler (indisponibles, jamais contrôlés ou contrôlés depuis plus
 * longtemps que le délai réglé par l'administrateur). Le délai et cette liste sont des choix de l'application ; le
 * décret 19-59 (art. 46 al. 3) demande que les ressources recensées soient « disponibles et opérationnelles à tout
 * moment » ; il ne parle ni de contrôle ni de fréquence. */
function MoyensSignales({ liste, mois, calculeLe }: { liste: MoyenSignale[]; mois: number; calculeLe?: string | null }) {
  const { ar, tr } = useDoc();
  const titre = (
    <h4 className="canv-h4">
      {tr(
        "3. الموارد غير المتوفرة أو غير المراقبة في الآجال",
        "3. Moyens indisponibles ou non contrôlés à temps",
      )}
    </h4>
  );
  if (calculeLe === null) {
    // Plan approuvé pour plus tard ou archivé : figé, la liste du jour n'y figure pas (choix de l'application).
    return (
      <>
        {titre}
        <p className="canv-note">
          {tr(
            "لا يُعدّ هذا الجدول إلا للمخطط قيد التحرير أو الساري المفعول : هذا المخطط مجمّد، ولا تظهر فيه حالة الجرد اليومية.",
            "Ce tableau n'est établi que pour un plan en rédaction ou en vigueur : ce plan est figé, l'état du jour de l'inventaire n'y figure pas.",
          )}
        </p>
      </>
    );
  }
  return (
    <>
      {titre}
      <p className="canv-note">
        {tr(
          `حسب الجرد في تاريخ ${calculeLe ? dateDoc(calculeLe, ar) : "—"} : الوسائل غير المتوفرة، والتي لم تُراقب أبدا، والتي مرّ على آخر مراقبة لها أكثر من ${mois} أشهر (المرسوم 19-59، المادة 46 ؛ المدة اختيار من التطبيق).`,
          `D'après l'inventaire au ${calculeLe ? dateDoc(calculeLe, ar) : "—"} : moyens indisponibles, jamais contrôlés, ou dont le dernier contrôle date de plus de ${mois} mois (décret 19-59, art. 46 ; délai choisi par l'application).`,
        )}
      </p>
      <div className="canv-table-wrap">
        <table className="canv-table">
          <thead>
            <tr>
              <th>{tr("الوسيلة", "Moyen")}</th>
              <th>{tr("الطبيعة", "Nature")}</th>
              <th>{tr("العدد", "Nombre")}</th>
              <th>{tr("الموقع", "Localisation")}</th>
              <th>{tr("السبب", "Raison")}</th>
              <th>{tr("آخر مراقبة", "Dernier contrôle")}</th>
            </tr>
          </thead>
          <tbody>
            {liste.length > 0 ? (
              liste.map((m) => (
                <tr key={m.moyen_id}>
                  <td>{m.designation}</td>
                  <td>{(ar ? NATURES_AR : NATURES_FR)[m.type] ?? m.type}</td>
                  <td>{m.quantite}</td>
                  <td>{m.commune || "—"}</td>
                  <td>{tr(...RAISONS_SIGNALEMENT[m.raison])}</td>
                  <td>{m.controle_le ? dateDoc(m.controle_le, ar) : tr("أبدا", "Jamais")}</td>
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={6}>{tr("لا توجد أي وسيلة يجب ذكرها.", "Aucun moyen à signaler.")}</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ البطاقة 10 */

/** Motifs prédéfinis d'un changement de directeur (arabe, français), pour le document toujours en arabe. */
const MOTIFS_BASCULE_DOC: Record<BasculeDoc["motif"], [string, string]> = {
  deces: ["وفاة", "Décès"],
  cessation_fonctions: ["انتهاء المهام", "Cessation de fonctions"],
  incapacite_durable: ["عجز دائم", "Incapacité durable"],
  mutation: ["نقل خارج الإقليم", "Mutation hors du territoire"],
};

function FicheAnnexesAdmin({ plan, designations, bascules, commission, sgs, modules }: {
  plan: PlanOrsec;
  designations: DesignationDoc[];
  bascules: BasculeDoc[];
  commission: CommissionDoc | null;
  sgs: string[];
  modules: Module[];
}) {
  const { ar, tr } = useDoc();
  const parNumero = new Map(modules.map((m) => [m.numero, m]));
  const autorite = plan.niveau === "wilaya" ? tr("الوالي", "Le wali") : tr("رئيس المجلس الشعبي البلدي", "Le président de l'APC");
  const lignes: [string, ReactNode][] = [
    [tr("المخطط", "Plan"), `${plan.reference} · ${tr("النسخة", "version")} ${plan.version}`],
    [tr("الأمين العام (رئيس اللجنة)", "Secrétaire général (préside la commission)"), sgs.join(" ; ") || "……………"],
    [
      tr("محضر اللجنة", "Procès-verbal de la commission"),
      commission
        ? tr(
            `اجتماع ${dateDoc(commission.date_reunion, ar)} (${commission.lieu})، أُقفل المحضر في ${dateDoc(commission.pv_clos_le, ar)}${commission.pv_clos_par ? ` من طرف ${commission.pv_clos_par}` : ""}، الحاضرون ${commission.presents}/${commission.convoques}`,
            `Réunion du ${dateDoc(commission.date_reunion, ar)} (${commission.lieu}), PV clos le ${dateDoc(commission.pv_clos_le, ar)}${commission.pv_clos_par ? ` par ${commission.pv_clos_par}` : ""}, présents ${commission.presents}/${commission.convoques}`,
          )
        : "……………",
    ],
    [
      tr("المصادقة", "Approbation"),
      plan.decide_par && plan.arrete_numero
        ? tr(`${autorite}، ${plan.decide_par}، قرار رقم ${plan.arrete_numero} بتاريخ ${dateDoc(plan.decide_le, ar)}`,
            `${autorite}, ${plan.decide_par}, arrêté n° ${plan.arrete_numero} du ${dateDoc(plan.decide_le, ar)}`)
        : "……………",
    ],
  ];
  // L5 : délibération de l'APC / APW et scans signés et cachetés (plan approuvé, plan visé).
  const assemblee = plan.niveau === "wilaya" ? tr("المجلس الشعبي الولائي", "l'APW") : tr("المجلس الشعبي البلدي", "l'APC");
  lignes.push([
    tr("المداولة", "Délibération"),
    plan.deliberation_numero && plan.deliberation_date
      ? tr(`مداولة ${assemblee} رقم ${plan.deliberation_numero} بتاريخ ${dateDoc(plan.deliberation_date, ar)}`,
          `Délibération de ${assemblee} n° ${plan.deliberation_numero} du ${dateDoc(plan.deliberation_date, ar)}`)
      : "……………",
  ]);
  lignes.push([
    tr("نسخة المخطط الموقعة والمختومة", "Scan du plan signé et cacheté"),
    plan.scan_plan ? <ScanLien key="plan" plan={plan} quoi="plan" /> : "……………",
  ]);
  if (plan.niveau === "commune") {
    lignes.push([
      tr("نسخة المخطط المؤشر عليه", "Scan du plan visé par le wali"),
      plan.scan_visa ? <ScanLien key="visa" plan={plan} quoi="visa" /> : "……………",
    ]);
  }
  if (plan.niveau === "commune") {
    lignes.push([
      tr("تأشيرة الوالي (المرسوم 19-59، المادة 10)", "Visa du wali (décret 19-59, art. 10)"),
      plan.vise_le ? tr(`${plan.vise_par ?? ""}، بتاريخ ${dateDoc(plan.vise_le, ar)}`, `${plan.vise_par ?? ""}, le ${dateDoc(plan.vise_le, ar)}`)
        : plan.etat === "vise_attente" ? tr("في الانتظار", "En attente") : "……………",
    ]);
  }
  return (
    <Sheet page={205}>
      <FicheMark num="10" title={tr("محضر المداولة والقرارات", "Procès-verbal de délibération et décisions")} />
      <p className="canv-para">
        {tr("تشتمل هذه البطاقة على الوثائق الإدارية التالية :", "Cette fiche comprend les documents administratifs suivants :")}
      </p>
      <Liste items={ar ? ANNEXES_ADMIN_AR : ANNEXES_ADMIN_FR} />
      <H3>{tr("10.أ. المصادقة على المخطط", "10.a. Approbation du plan")}</H3>
      <div className="canv-table-wrap">
        <table className="canv-table">
          <tbody>
            {lignes.map(([cle, valeur]) => (
              <tr key={cle}>
                <th scope="row">{cle}</th>
                <td>{valeur}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <H3>{tr("10.ب. قرارات تعيين مسؤولي المقاييس", "10.b. Décisions de désignation des directeurs de module")}</H3>
      <div className="canv-table-wrap">
        <table className="canv-table">
          <thead>
            <tr>
              <th>{tr("المقياس", "Module")}</th>
              <th>{tr("المسؤول المعين", "Directeur désigné")}</th>
              <th>{tr("الصفة", "Qualité")}</th>
              <th>{tr("عيّنه", "Désigné par")}</th>
              <th>{tr("بتاريخ", "Le")}</th>
            </tr>
          </thead>
          <tbody>
            {designations.length > 0 ? (
              designations.map((d) => (
                <tr key={d.module_numero}>
                  <td>{d.module_numero}. {libelleModule(parNumero.get(d.module_numero), undefined, ar)}</td>
                  <td>{d.nom_complet}</td>
                  {/* Le libellé du serveur est en français : qualité arabe construite à partir du numéro du module. */}
                  <td>{tr(`مدير المقياس رقم ${d.module_numero} (مركز القيادة الثابت)`, d.libelle)}</td>
                  <td>{d.designe_par ?? "……"}</td>
                  <td>{dateDoc(d.designe_le, ar)}</td>
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={5}>……………………………………………………</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {bascules.length > 0 && (
        <>
          <H3>{tr("10.ج. تولي المستخلف الأول القيادة خلال السداسي", "10.c. Suppléant n° 1 ayant pris le commandement en cours de semestre")}</H3>
          <div className="canv-table-wrap">
            <table className="canv-table">
              <thead>
                <tr>
                  <th>{tr("بتاريخ", "Le")}</th>
                  <th>{tr("المقياس", "Module")}</th>
                  <th>{tr("المسؤول السابق", "Ancien directeur")}</th>
                  <th>{tr("المسؤول الجديد (المستخلف الأول)", "Nouveau directeur (suppléant n° 1)")}</th>
                  <th>{tr("السبب", "Motif")}</th>
                  <th>{tr("بقرار من", "Décidé par")}</th>
                </tr>
              </thead>
              <tbody>
                {bascules.map((b, i) => {
                  const [motifAr, motifFr] = MOTIFS_BASCULE_DOC[b.motif] ?? [b.motif_libelle, b.motif_libelle];
                  return (
                    <tr key={`${b.module_numero}-${b.faite_le}-${i}`}>
                      <td>{dateDoc(b.faite_le, ar)}</td>
                      <td>{b.module_numero}. {libelleModule(parNumero.get(b.module_numero), undefined, ar)}</td>
                      <td>{b.ancien_nom}</td>
                      <td>{b.nouveau_nom}</td>
                      <td>{tr(motifAr, motifFr)}{b.precision ? ` — ${b.precision}` : ""}</td>
                      <td>{b.par}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
      <div className="canv-box">
        <p className="canv-para">
          {tr(
            "يُرفق محضر المداولة للمجلس الشعبي البلدي وقرار المصادقة على المخطط بالوثائق التالية، وتُحفظ نسخة أصلية بأمانة المخطط ونسخة رقمية.",
            "Le procès-verbal de délibération de l'Assemblée populaire communale et la décision d'approbation du plan sont accompagnés des documents suivants ; un original est conservé au secrétariat du plan ainsi qu'une version numérique.",
          )}
        </p>
      </div>
    </Sheet>
  );
}

/* ------------------------------------------------------------------ البطاقة 11 */

function FicheAnnexesTech({ types, table, zones, modules }: {
  types: { code: string; libelle: string }[];
  table: Map<string, Set<number>>;
  zones: ZoneRisque[];
  modules: Module[];
}) {
  const { ar, tc, tr } = useDoc();
  const numeros = new Set(modules.map((m) => m.numero));
  const liste = (cle: string) => [...(table.get(cle) ?? [])].filter((n) => numeros.has(n)).sort((a, b) => a - b).join(", ") || "—";
  return (
    <Sheet page={214}>
      <FicheMark num="11" title={tr("الملحقـــــات", "ANNEXES")} />
      <p className="canv-para">{tr("تشمل الملحقات :", "Les annexes comprennent :")}</p>
      <Liste items={ar ? ANNEXES_TECH_AR : ANNEXES_TECH_FR} />
      <H3>{tr("11.أ. مخططات التدخل حسب طبيعة الخطر", "11.a. Plans d'intervention par nature de risque")}</H3>
      <div className="canv-table-wrap">
        <table className="canv-table">
          <thead>
            <tr>
              <th>{tr("طبيعة الكارثة", "Nature de la catastrophe")}</th>
              <th>{tr("المقاييس المجندة (الطوارئ)", "Modules mobilisés (urgence)")}</th>
              <th>{tr("المقاييس (التعافي)", "Modules (relèvement)")}</th>
              <th>{tr("المواقع المعرضة في التراب", "Sites exposés du territoire")}</th>
            </tr>
          </thead>
          <tbody>
            {types.map((t) => {
              const sites = zones.filter((z) => z.type_code === t.code).map((z) => tc(z.libelle));
              return (
                <tr key={t.code}>
                  <td>{t.libelle}</td>
                  <td>{liste(`urgence|${t.code}`)}</td>
                  <td>{liste(`rehabilitation|${t.code}`)}</td>
                  <td>{sites.join(" ; ") || "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="canv-note">
        {tr(
          "تُرقم الملحقات وتُدرج حسب طبيعة الخطر، وتُحيّن كلما تم تحيين المخطط أو استلام وثائق جديدة من طرف المقاييس المعنية.",
          "Les annexes sont numérotées et classées par nature de risque. Elles sont mises à jour à chaque révision du plan ou réception de nouveaux documents des modules concernés.",
        )}
      </p>
    </Sheet>
  );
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
  const section = sectionCourante(params.get("fiche"));
  const fichesKey = plan?.fiches.map((f) => `${f.id}:${f.etat}`).join("|") ?? "";

  // D48 : le plan entier en un appel (fiches lisibles, directeurs désignés, commission, SG).
  const docState = useAsync(() => (plan ? redactionApi.document(plan.id) : Promise.resolve(null)), [plan?.id, fichesKey]);
  const doc = docState.data ?? null;
  const [moduleFiltre, setModuleFiltre] = useState<number | null>(null);
  const [recherche, setRecherche] = useState("");
  const [impression, setImpression] = useState(false);

  const referentiel = useReferentiel();
  const zones = useZonesRisque();

  const fiches = [...(doc?.fiches ?? [])].sort((a, b) => a.module_numero - b.module_numero);
  const modules = referentiel.data?.modules?.length ? referentiel.data.modules : MODULES_FALLBACK;
  // Filtre par module et recherche (numéro, nom, personne, téléphone, fonction, mission, moyen) : fiches 02, 03, 06 à 10.
  const q = normaliser(recherche);
  const filtreActif = moduleFiltre !== null || q !== "";
  const visibles = new Set<number>();
  for (const m of modules) {
    if (moduleFiltre !== null && m.numero !== moduleFiltre) continue;
    const f = fiches.find((x) => x.module_numero === m.numero);
    const textes = [String(m.numero), m.nom, m.nom_arabe, ...(f ? texteFiche(f) : [])];
    if (!q || textes.some((x) => normaliser(x).includes(q))) visibles.add(m.numero);
  }
  const modulesVus = impression || !filtreActif ? modules : modules.filter((m) => visibles.has(m.numero));
  const fichesVues = impression || !filtreActif ? fiches : fiches.filter((f) => visibles.has(f.module_numero));
  const sectionsTrouvees = q ? SECTIONS.filter((s) => normaliser(`${s.num} ${s.fr} ${s.ar}`).includes(q)) : [];
  const rienTrouve = filtreActif && modulesVus.length === 0 && sectionsTrouvees.length === 0;

  useEffect(() => {
    if (!impression || !plan) return;
    const titre = document.title;
    // Nom du PDF proposé par le navigateur : en arabe, comme le document.
    document.title = `${plan.reference} - ${plan.niveau === "wilaya" ? "مخطط تنظيم النجدة للولاية" : "مخطط تنظيم النجدة للبلدية"} - ${traduireContenu("ar", plan.territoire)}`;
    const fin = () => setImpression(false);
    window.addEventListener("afterprint", fin, { once: true });
    const minuteur = window.setTimeout(() => window.print(), 400);
    return () => {
      window.clearTimeout(minuteur);
      window.removeEventListener("afterprint", fin);
      document.title = titre;
    };
  }, [impression, plan]);
  // Le document est toujours en arabe : libellés arabes des types, quelle que soit la langue de l'interface.
  const types = typeListe(referentiel.data?.types ?? [], true);
  const table = marques(referentiel.data?.modules_par_type);
  const zonesDuTerritoire = (zones.data ?? []).filter(
    (z) => !plan || z.territoire_id === plan.territoire_id || z.communes.includes(plan.territoire),
  );

  const meta = SECTIONS.find((s) => s.key === section) ?? SECTIONS[0];
  const niveau = plan?.niveau === "wilaya" ? "wilaya" : "commune";
  const niveauLabel = plan
    ? tr(plan.niveau === "wilaya" ? "ولاية" : "بلدية", plan.niveau === "wilaya" ? "Wilaya" : "Commune")
    : undefined;
  const territoire = plan ? tc(plan.territoire) : "";

  function aller(cle: CanevasKey) {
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
              "تعيد هذه الصفحة إنتاج مخطط تنظيم النجدة الرسمي للبطاقات من 01 إلى 11 في التطبيق. تأتي المسؤوليات والمهام والموارد من البطاقات التي يودعها مسؤولو المقاييس، بينما يصف باقي المحتوى الإطار القانوني والتنظيمي للمخطط.",
              "Cette page reproduit le canevas ORSEC de la DGPC (fiches 01 à 11) dans l'application. Les responsables, les missions et les ressources proviennent des fiches remises par les directeurs de module ; le reste décrit le cadre réglementaire et l'organisation prévus par le canevas.",
            )}
          </p>
        }
        actions={
          plan && (
            <div className="consult-export">
              <button type="button" className={btn(space)} disabled={!doc} onClick={() => setImpression(true)}
                title={tr("يطبع المخطط كاملاً (أو يحفظه بصيغة PDF) كما في النموذج الرسمي", "Imprime tout le plan (ou l'enregistre en PDF), page par page comme le canevas")}>
                {tr("طباعة / PDF", "Imprimer / PDF")}
              </button>
            </div>
          )
        }
      />

      {plans.error && <p className="pro-banner tone-danger is-compact">{plans.error}</p>}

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
                <button key={s.key} type="button" className="pro-link" onClick={() => aller(s.key)}>
                  {s.num !== "—" ? `${s.num} · ` : ""}{ar ? s.ar : s.fr}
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

      {plan && (
        <div className="canv-layout">
          <nav className="canv-nav" aria-label={tr("فهرس مخطط تنظيم النجدة", "Sommaire du canevas ORSEC")}>
            <p className="canv-nav__title">{tr("الفهرس", "Sommaire")}</p>
            {SECTIONS.map((s) => (
              <button
                key={s.key}
                type="button"
                className={`canv-nav__item${s.key === section ? " is-active" : ""}`}
                aria-current={s.key === section ? "page" : undefined}
                onClick={() => aller(s.key)}
              >
                <span className="canv-nav__num">{s.num}</span>
                <span className="canv-nav__text">
                  <strong>{ar ? s.ar : s.fr}</strong>
                  <small>{tr(`ص ${s.page}`, `p. ${s.page}`)}</small>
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
                {meta.num !== "—" ? `البطاقة رقم ${meta.num} · ` : ""}
                {meta.ar} · <span dir="ltr">{plan.reference}</span>
              </p>
            </div>

            {docState.error && <p className="pro-banner tone-danger is-compact">{docState.error}</p>}

            <EnArabe>
            <div className={`canv-document${impression ? " is-printing" : ""}`} dir="rtl" lang="ar">
              {(impression || section === "intro") && (
                <>
                  <Couverture plan={plan} />
                  <Sommaire plan={plan} onAller={aller} />
                  <Presentation plan={plan} />
                  <PresentationTerritoire plan={plan} />
                </>
              )}
              {(impression || section === "01") && <FicheCartographie plan={plan} zones={zonesDuTerritoire} types={types} impression={impression} />}
              {(impression || section === "02") && <FicheMesures modules={modulesVus} types={types} table={table} />}
              {(impression || section === "03") && <FicheResponsables fiches={fichesVues} modules={modulesVus} />}
              {(impression || section === "04") && <FicheOrganisation plan={plan} />}
              {(impression || section === "05") && <FicheMecanisme plan={plan} />}
              {(impression || section === "06") && <FicheCommandement plan={plan} modules={modulesVus} />}
              {(impression || section === "07") && <FicheMissions fiches={fichesVues} modules={modulesVus} />}
              {(impression || section === "08") && <FicheMobilisation fiches={fichesVues} modules={modulesVus} />}
              {(impression || section === "09") && <FicheRessources fiches={fichesVues} modules={modulesVus}
                signales={doc?.moyens_a_signaler ?? []} mois={doc?.controle_moyens_mois ?? 6}
                calculeLe={doc ? (doc.moyens_calcules_le ?? null) : undefined} />}
              {(impression || section === "10") && (
                <FicheAnnexesAdmin plan={doc?.plan ?? plan} designations={(doc?.designations ?? []).filter((d) => modulesVus.some((m) => m.numero === d.module_numero))}
                  bascules={(doc?.bascules ?? []).filter((b) => modulesVus.some((m) => m.numero === b.module_numero))}
                  commission={doc?.commission ?? null} sgs={doc?.secretaires_generaux ?? []} modules={modules} />
              )}
              {(impression || section === "11") && <FicheAnnexesTech types={types} table={table} zones={zonesDuTerritoire} modules={modules} />}
            </div>
            </EnArabe>

            <nav className="canv-pager" aria-label={tr("البطاقة السابقة والتالية", "Fiche précédente et suivante")}>
              {section !== "intro" && (
                <button type="button" className={btn(space)} onClick={() => aller(sectionPrecedente(section))}>
                  {tr("← السابق", "← Précédent")}
                </button>
              )}
              {section !== "11" && (
                <button
                  type="button"
                  className={`${btn(space, "soft", true)} canv-pager__next`}
                  onClick={() => aller(sectionSuivante(section))}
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

function sectionPrecedente(key: CanevasKey): CanevasKey {
  const index = SECTIONS.findIndex((s) => s.key === key);
  return SECTIONS[Math.max(0, index - 1)]?.key ?? "intro";
}

function sectionSuivante(key: CanevasKey): CanevasKey {
  const index = SECTIONS.findIndex((s) => s.key === key);
  return SECTIONS[Math.min(SECTIONS.length - 1, index + 1)]?.key ?? "11";
}
