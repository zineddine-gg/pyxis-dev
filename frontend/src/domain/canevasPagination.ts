// Suite 3, tâche 20 : plan des pages du document du plan ORSEC (écran de consultation et impression A4).
//
// Le document est une suite de feuilles A4 ; chaque feuille est une page imprimée. Les numéros de page et la table
// des matières sont calculés ici, à partir des données du plan, au lieu d'être écrits en dur : le sommaire donne donc
// les vrais numéros des pages imprimées. Ordre et numérotation des fiches : ceux du canevas ORSEC 2022
// (references/canevas/) ; la commune a 11 fiches (10 approbation et visa, 11 annexes), la wilaya 12 (10 réserves
// stratégiques, 11 approbation et visa, 12 annexes).
//
// Choix de l'application : la couverture, la note importante et le sommaire ne sont pas numérotés (comme dans le
// canevas, où la page 1 est « أ. وصف لشكل المخطط ») ; les tableaux longs sont coupés en plusieurs feuilles avec le
// nombre de lignes par feuille fixé ci-dessous (valeurs prudentes pour tenir sur une page A4).
//
// Ce fichier n'importe rien (fonctions pures) : backend/tests/test_suite3_canevas.py l'exécute avec Node.

export type NiveauCanevas = "commune" | "wilaya";

export type SectionCanevas =
  | "intro" | "01" | "02" | "03" | "04" | "05" | "06" | "07" | "08" | "09"
  | "reserves" | "approbation" | "annexes";

export type PhaseFeuille = "urgence" | "releve";

export type FeuilleCanevas =
  | { type: "couverture" }
  | { type: "note" }
  | { type: "sommaire"; debut: number; fin: number }
  | { type: "presentation" }
  | { type: "territoire" }
  | { type: "f01-carte" }
  | { type: "f01-type"; typeCode: string | null }
  | { type: "f01-autres" }
  | { type: "f01-historique"; debut: number; fin: number; derniere: boolean }
  | { type: "f02"; phase: PhaseFeuille }
  | { type: "f03"; phase: PhaseFeuille }
  | { type: "f04-structure" }
  | { type: "f04-activation"; partie: "alerte" | "declenchement" }
  | { type: "f05-urgence" }
  | { type: "f05-releve" }
  | { type: "f06-pcf"; debut: number; fin: number }
  | { type: "f06-pco" }
  | { type: "f07-plan" }
  | { type: "f07-chaine" }
  | { type: "f07-chaine-modules"; debut: number; fin: number }
  | { type: "f07-fonctions"; etape: 1 | 2 | 3 }
  | { type: "f07-missions"; modules: number[] }
  | { type: "f08" }
  | { type: "f09-intro" }
  | { type: "f09-membres"; module: number; phase: PhaseFeuille; centre: "pcf" | "pco" }
  | { type: "f09-membres-autres"; module: number; debut: number; fin: number }
  | { type: "f09-unites"; module: number; phase: PhaseFeuille }
  | { type: "f09-ressources"; module: number; phase: PhaseFeuille; debut: number; fin: number }
  | { type: "f09-organigramme"; module: number; phase: PhaseFeuille }
  | { type: "f09-cartes"; module: number }
  | { type: "f09-signales"; module: number; debut: number; fin: number }
  | { type: "reserves-canevas" }
  | { type: "reserves"; debut: number; fin: number }
  | { type: "approbation-pieces" }
  | { type: "approbation-designations" }
  | { type: "approbation-visa" }
  | { type: "annexes-etude" }
  | { type: "annexes-synthese"; debut: number; fin: number; premiere: boolean; derniere: boolean }
  | { type: "annexes-alerte"; typeCode: string }
  | { type: "annexes-intervention" };

/** Une feuille du document : son contenu, sa fiche, son numéro de page imprimé (null : feuille non numérotée). */
export type PageCanevas = FeuilleCanevas & { section: SectionCanevas; numero: number | null };

export type LigneSommaire = { section: SectionCanevas; libelle: string; page: number; sous: boolean };

export type DonneesCanevas = {
  niveau: NiveauCanevas;
  /** Modules 1 à 13 (numéro et nom arabe du canevas). */
  modules: { numero: number; nom: string }[];
  /** Natures de risque des zones du territoire (fiche 01 : une carte par nature), dans l'ordre d'affichage. */
  typesZones: { code: string; libelle: string }[];
  /** Nombre de catastrophes passées (fiche 01, 1.د). */
  historique: number;
  /** Fiche 07, 7.د : nombre de lignes de missions par module (urgence + relèvement). */
  missions: Record<number, number>;
  /** Fiche 09 : membres de la fiche qui ne correspondent à aucun poste du canevas, par module. */
  membresAutres: Record<number, number>;
  /** Fiche 09 : lignes de moyens matériels de la fiche, par module. */
  moyens: Record<number, number>;
  /** Fiche 09 (ajout de l'application, L4) : moyens de l'inventaire à signaler, par module. */
  signales: Record<number, number>;
  /** Wilaya, fiche 10 : réserves enregistrées dans l'application. */
  reserves: number;
  /** Annexes (suite 13, tâche 100) : synthèse de l'analyse des risques, écrite ou jointe par le secrétaire général. */
  synthese?: { texte: string; piece: boolean };
  /** Annexes : natures de catastrophe qui ont des consignes enregistrées (une feuille par nature). */
  typesConsignes: { code: string; libelle: string }[];
  /** Annexes : plan d'intervention « Inondation » enregistré dans l'application à joindre. */
  interventionInondation: boolean;
};

// Lignes par feuille (choix de l'application, prudents pour une page A4).
export const LIGNES_SOMMAIRE = 30;
export const LIGNES_HISTORIQUE = 12;
export const MODULES_ORGANISMES_PCF = 7;
export const MODULES_CHAINE = 7;
export const LIGNES_MISSIONS = 28;
export const LIGNES_MEMBRES_AUTRES = 14;
export const LIGNES_MOYENS = 18;
export const LIGNES_SIGNALES = 14;
export const LIGNES_RESERVES = 20;
/** Synthèse des risques : caractères par feuille, un retour à la ligne comptant pour une ligne entière. */
export const CARACTERES_SYNTHESE = 1900;
export const CARACTERES_LIGNE = 85;

/** Modules qui ont des fiches de la phase de relèvement (ز س ش ص) dans le canevas 2022. */
export const MODULES_RELEVE = [4, 6, 7, 8, 9, 11, 12, 13];

/** Numéro de fiche selon le niveau : la wilaya a une fiche 10 « réserves stratégiques » que la commune n'a pas. */
export function numeroFiche(section: SectionCanevas, niveau: NiveauCanevas): string {
  if (section === "reserves") return "10";
  if (section === "approbation") return niveau === "wilaya" ? "11" : "10";
  if (section === "annexes") return niveau === "wilaya" ? "12" : "11";
  return section === "intro" ? "—" : section;
}

/** Fiches du niveau, dans l'ordre du canevas. */
export function sectionsDuNiveau(niveau: NiveauCanevas): SectionCanevas[] {
  const base: SectionCanevas[] = ["intro", "01", "02", "03", "04", "05", "06", "07", "08", "09"];
  return niveau === "wilaya" ? [...base, "reserves", "approbation", "annexes"] : [...base, "approbation", "annexes"];
}

function tranches(total: number, parFeuille: number): [number, number][] {
  if (total <= 0) return [[0, 0]];
  const out: [number, number][] = [];
  for (let debut = 0; debut < total; debut += parFeuille) out.push([debut, Math.min(total, debut + parFeuille)]);
  return out;
}

/** Coupe un texte long en morceaux qui tiennent chacun sur une feuille, à la fin d'une ligne ou d'un mot. */
export function couperTexte(texte: string, parFeuille = CARACTERES_SYNTHESE): [number, number][] {
  const out: [number, number][] = [];
  let debut = 0;
  while (debut < texte.length) {
    let fin = debut;
    let poids = 0;
    let coupe = -1;
    let ligne = 0;
    while (fin < texte.length && poids < parFeuille) {
      if (texte[fin] === "\n") {
        poids += CARACTERES_LIGNE - (ligne % CARACTERES_LIGNE);
        ligne = 0;
        coupe = fin + 1;
      } else {
        poids += 1;
        ligne += 1;
        if (texte[fin] === " ") coupe = fin + 1;
      }
      fin += 1;
    }
    if (fin < texte.length && coupe > debut) fin = coupe;
    out.push([debut, fin]);
    debut = fin;
  }
  return out;
}

const deux = (n: number) => String(n).padStart(2, "0");

/** Plan des feuilles et table des matières, numéros de page compris. */
export function paginer(d: DonneesCanevas): { pages: PageCanevas[]; sommaire: LigneSommaire[] } {
  const entite = d.niveau === "wilaya" ? "الولاية" : "البلدية";
  const corps: { feuille: FeuilleCanevas; section: SectionCanevas; entrees: { libelle: string; sous: boolean }[] }[] = [];
  const ajouter = (section: SectionCanevas, feuille: FeuilleCanevas, ...entrees: [string, boolean][]) =>
    corps.push({ feuille, section, entrees: entrees.map(([libelle, sous]) => ({ libelle, sous })) });

  // Présentation (pages 1 et 2 du canevas).
  ajouter("intro", { type: "presentation" }, ["أ. وصف لشكل المخطط", false], ["ب. المراجع القانونية", false]);
  ajouter("intro", { type: "territoire" }, [`ج. تقديم ${entite}`, false]);

  // Fiche 01 : carte générale, une carte par nature de risque, autres cartes, historique.
  ajouter("01", { type: "f01-carte" }, ["البطاقات", false], ["بطاقة رقم 01 : الخرائط", false], [`1.أ. خريطة ${entite}`, true]);
  const natures = d.typesZones.length ? d.typesZones : [null];
  natures.forEach((t, i) =>
    ajouter("01", { type: "f01-type", typeCode: t?.code ?? null },
      ...(i === 0 ? [[`1.ب. خرائط موضوعية لتوزيع الأخطار في ${entite}`, true] as [string, boolean]] : []),
      ...(t ? [[`خريطة : ${t.libelle}`, true] as [string, boolean]] : [])));
  ajouter("01", { type: "f01-autres" }, ["1.ج. خرائط أخرى", true]);
  const histo = tranches(d.historique, LIGNES_HISTORIQUE);
  histo.forEach(([debut, fin], i) =>
    ajouter("01", { type: "f01-historique", debut, fin, derniere: i === histo.length - 1 },
      ...(i === 0 ? [["1.د. تاريخ الكوارث في الإقليم", true] as [string, boolean]] : [])));

  // Fiche 02 : une matrice par phase.
  ajouter("02", { type: "f02", phase: "urgence" }, ["بطاقة رقم 02 : جدول توزيع المقاييس حسب طبيعة الكارثة", false],
    ["2.أ. مرحلة الطوارئ", true]);
  ajouter("02", { type: "f02", phase: "releve" }, ["2.ب. مرحلة التعافي (إعادة التأهيل و/أو البناء)", true]);

  // Fiche 03 : responsables, urgence puis relèvement.
  ajouter("03", { type: "f03", phase: "urgence" }, ["بطاقة رقم 03 : معلومات حول مسؤول المقياس و مستخلفه لكافة المقاييس المتدخلة", false],
    ["03أ. مرحلة الطوارئ", true]);
  ajouter("03", { type: "f03", phase: "releve" }, ["03ب. مرحلة إعادة التأهيل و/أو البناء", true]);

  // Fiches 04 à 06.
  ajouter("04", { type: "f04-structure" }, [`بطاقة رقم 04 : هيكل مخطط تنظيم النجدة`, false], ["4.أ. الهيكل التنظيمي", true]);
  // Suite 13, tâche 99 : texte complet du canevas, sur deux feuilles (alerte, puis déclenchement et levée).
  ajouter("04", { type: "f04-activation", partie: "alerte" }, ["4.ب. آلية تفعيل المخطط", true]);
  ajouter("04", { type: "f04-activation", partie: "declenchement" }, ["4.ج. آلية وضع حد للمخطط", true]);
  ajouter("05", { type: "f05-urgence" }, ["بطاقة رقم 05 : آلية سير مخطط تنظيم النجدة", false]);
  ajouter("05", { type: "f05-releve" });
  tranches(d.modules.length, MODULES_ORGANISMES_PCF).forEach(([debut, fin], i) =>
    ajouter("06", { type: "f06-pcf", debut, fin },
      ...(i === 0 ? [["بطاقة رقم 06 : مركز القيادة", false], ["6.أ. مركز القيادة الثابت", true]] as [string, boolean][] : [])));
  ajouter("06", { type: "f06-pco" }, ["6.ب. مركز القيادة العملياتي", true]);

  // Fiche 07 : plan opérationnel, chaîne hiérarchique, missions des fonctions (textes du canevas), missions des modules.
  ajouter("07", { type: "f07-plan" }, ["بطاقة رقم 07 : المقياس", false], ["7.أ. المخطط العملي للمقياس", true]);
  ajouter("07", { type: "f07-chaine" }, ["7.ب. الجهاز التسلسلي لمخطط المقياس", true]);
  tranches(d.modules.length, MODULES_CHAINE).forEach(([debut, fin]) => ajouter("07", { type: "f07-chaine-modules", debut, fin }));
  ajouter("07", { type: "f07-fonctions", etape: 1 }, ["7.ج. مهام كل الوظائف المعينة ضمن الجهاز التسلسلي للمقياس", true]);
  ajouter("07", { type: "f07-fonctions", etape: 2 });
  ajouter("07", { type: "f07-fonctions", etape: 3 });
  // 7.د : modules regroupés tant que leurs missions tiennent dans une feuille (un module trop long a sa feuille).
  const groupes: number[][] = [];
  let courant: number[] = [];
  let lignes = 0;
  for (const m of d.modules) {
    const n = Math.max(2, (d.missions[m.numero] ?? 0) + 2);
    if (courant.length && lignes + n > LIGNES_MISSIONS) {
      groupes.push(courant);
      courant = [];
      lignes = 0;
    }
    courant.push(m.numero);
    lignes += n;
  }
  if (courant.length || groupes.length === 0) groupes.push(courant);
  groupes.forEach((modules, i) =>
    ajouter("07", { type: "f07-missions", modules }, ...(i === 0 ? [["7.د. مهام كل مقياس", true] as [string, boolean]] : [])));

  // Fiche 08.
  ajouter("08", { type: "f08" }, ["بطاقة رقم 08 : تعبئة موارد المقياس", false]);

  // Fiche 09 : les 13 sous-fiches, toujours présentes, avec les parties du canevas.
  ajouter("09", { type: "f09-intro" }, ["بطاقة رقم 09 : الموارد المسخرة من طرف كل مقياس", false]);
  for (const m of d.modules) {
    const num = `09-${deux(m.numero)}`;
    ajouter("09", { type: "f09-membres", module: m.numero, phase: "urgence", centre: "pcf" },
      [`البطاقة رقم ${num} : الموارد المسخرة من طرف مقياس ${m.nom}`, false],
      [`${num}أ. معلومات حول كل الأعضاء المعنيين بالمقياس`, true]);
    ajouter("09", { type: "f09-membres", module: m.numero, phase: "urgence", centre: "pco" });
    const autres = d.membresAutres[m.numero] ?? 0;
    if (autres > 0) {
      tranches(autres, LIGNES_MEMBRES_AUTRES).forEach(([debut, fin]) =>
        ajouter("09", { type: "f09-membres-autres", module: m.numero, debut, fin }));
    }
    ajouter("09", { type: "f09-unites", module: m.numero, phase: "urgence" }, [`${num}ب. معلومات حول مسؤولي الوحدات`, true]);
    tranches(d.moyens[m.numero] ?? 0, LIGNES_MOYENS).forEach(([debut, fin], i) =>
      ajouter("09", { type: "f09-ressources", module: m.numero, phase: "urgence", debut, fin },
        ...(i === 0 ? [[`${num}ج. الموارد البشرية و المادية`, true] as [string, boolean]] : [])));
    ajouter("09", { type: "f09-organigramme", module: m.numero, phase: "urgence" }, [`${num}د. الجهاز التسلسلي لمخطط المقياس`, true]);
    ajouter("09", { type: "f09-cartes", module: m.numero }, [`${num}ر. خرائط خاصة بالمقياس`, true]);
    const signales = d.signales[m.numero] ?? 0;
    if (signales > 0) {
      tranches(signales, LIGNES_SIGNALES).forEach(([debut, fin]) =>
        ajouter("09", { type: "f09-signales", module: m.numero, debut, fin }));
    }
    if (MODULES_RELEVE.includes(m.numero)) {
      ajouter("09", { type: "f09-membres", module: m.numero, phase: "releve", centre: "pcf" },
        [`${num}ز. معلومات حول كل الأعضاء المعنيين بالمقياس (إعادة التأهيل و/أو البناء)`, true]);
      ajouter("09", { type: "f09-membres", module: m.numero, phase: "releve", centre: "pco" });
      ajouter("09", { type: "f09-unites", module: m.numero, phase: "releve" }, [`${num}س. معلومات حول مسؤولي الوحدات`, true]);
      ajouter("09", { type: "f09-ressources", module: m.numero, phase: "releve", debut: 0, fin: 0 },
        [`${num}ش. الموارد البشرية و المادية`, true]);
      ajouter("09", { type: "f09-organigramme", module: m.numero, phase: "releve" }, [`${num}ص. الجهاز التسلسلي لمخطط المقياس`, true]);
    }
  }

  // Wilaya : fiche 10, réserves stratégiques.
  // Wilaya : fiche 10, tableaux du canevas, puis les réserves enregistrées dans l'application (s'il y en a).
  if (d.niveau === "wilaya") {
    ajouter("reserves", { type: "reserves-canevas" }, ["بطاقة رقم 10 : الاحتياطات الإستراتيجية للولاية", false]);
    if (d.reserves > 0) {
      tranches(d.reserves, LIGNES_RESERVES).forEach(([debut, fin]) => ajouter("reserves", { type: "reserves", debut, fin }));
    }
  }

  // Approbation et visa (commune 10, wilaya 11).
  const nApprob = numeroFiche("approbation", d.niveau);
  ajouter("approbation", { type: "approbation-pieces" }, [`بطاقة رقم ${nApprob} : المصادقة على المخطط و التأشيرة`, false]);
  ajouter("approbation", { type: "approbation-designations" }, ["قرار تعيين مسؤولي مقاييس التدخل", true]);
  ajouter("approbation", { type: "approbation-visa" }, ["التأشيرة و التحيين", true]);

  // Annexes (commune 11, wilaya 12).
  const nAnnexes = numeroFiche("annexes", d.niveau);
  ajouter("annexes", { type: "annexes-etude" }, [`بطاقة رقم ${nAnnexes} : الملحقات`, false],
    [`${nAnnexes}أ. الدراسة التحليلية الملخصة للأخطار`, true]);
  // Suite 13, tâche 100 : la synthèse elle-même (texte coupé en feuilles, puis le document joint).
  if (d.synthese && (d.synthese.texte || d.synthese.piece)) {
    const morceaux = d.synthese.texte ? couperTexte(d.synthese.texte) : [];
    morceaux.forEach(([debut, fin], i) =>
      ajouter("annexes", { type: "annexes-synthese", debut, fin, premiere: i === 0, derniere: false }));
    if (d.synthese.piece) {
      ajouter("annexes", { type: "annexes-synthese", debut: 0, fin: 0, premiere: morceaux.length === 0, derniere: true });
    }
  }
  const consignes = d.typesConsignes.length ? d.typesConsignes : [null];
  consignes.forEach((t, i) =>
    ajouter("annexes", t ? { type: "annexes-alerte", typeCode: t.code } : { type: "annexes-alerte", typeCode: "" },
      ...(i === 0 ? [[`${nAnnexes}ب. مخططات الإنذار لكل خطر وكيفية إعلام السكان وتهيئتهم`, true] as [string, boolean]] : []),
      ...(t ? [[t.libelle, true] as [string, boolean]] : [])));
  if (d.interventionInondation) ajouter("annexes", { type: "annexes-intervention" }, ["مخطط التدخل : الفيضانات", true]);

  // Numérotation : la première feuille du corps est la page 1.
  const sommaire: LigneSommaire[] = [];
  const corpsNumerote: PageCanevas[] = corps.map((c, i) => {
    for (const e of c.entrees) sommaire.push({ section: c.section, libelle: e.libelle, page: i + 1, sous: e.sous });
    return { ...c.feuille, section: c.section, numero: i + 1 };
  });
  const tete: PageCanevas[] = [
    { type: "couverture", section: "intro", numero: null },
    { type: "note", section: "intro", numero: null },
    ...tranches(sommaire.length, LIGNES_SOMMAIRE).map(([debut, fin]): PageCanevas =>
      ({ type: "sommaire", debut, fin, section: "intro", numero: null })),
  ];
  return { pages: [...tete, ...corpsNumerote], sommaire };
}

/** Première page imprimée de chaque fiche (navigation de l'écran). */
export function premieresPages(pages: PageCanevas[]): Partial<Record<SectionCanevas, number>> {
  const out: Partial<Record<SectionCanevas, number>> = {};
  for (const p of pages) if (p.numero !== null && out[p.section] === undefined) out[p.section] = p.numero;
  return out;
}

/** Une feuille est-elle montrée avec le filtre de l'écran (module ou recherche) ? À l'impression, toutes le sont.
 * `modules` : numéros des modules dans l'ordre (pour les feuilles qui en couvrent une tranche). */
export function feuilleVisible(page: PageCanevas, vus: Set<number>, modules: number[], impression: boolean): boolean {
  if (impression) return true;
  if ("module" in page) return vus.has(page.module);
  if (page.type === "f07-missions") return page.modules.some((n) => vus.has(n));
  if (page.type === "f06-pcf" || page.type === "f07-chaine-modules") {
    return modules.slice(page.debut, page.fin).some((n) => vus.has(n));
  }
  return true;
}
