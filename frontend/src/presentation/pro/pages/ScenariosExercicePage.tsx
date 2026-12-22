// [IA1] Scénarios d'exercice ORSEC générés par l'IA locale (décret 19-59 art. 47, loi 24-04).
// Lié à L6 (EQ02-455) : validation humaine obligatoire, mention « EXERCICE » permanente, aucune alerte réelle.

import { useEffect, useState, type FormEvent } from "react";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { nomType } from "../../../application/libelles";
import { usePlansActifs, useReferentiel } from "../../../application/orsec";
import { errorMessage } from "../../../application/useAsync";
import { can } from "../../../domain/auth";
import {
  scenariosExerciceApi,
  type EvenementSimulation,
  type ScenarioExercice,
  type SimulationExercice,
} from "../../../data/scenariosExerciceApi";
import { formatDateTime } from "../../format";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Drawer, Empty, Field, PageHead, Panel } from "../ui";
import "./ScenariosExercicePage.css";
import { useConfirmer } from "../useConfirmer";

const MENTION_AR = "تمرين — محاكاة تدريبية فقط (لا يُرسل أي إشعار حقيقي)";

export default function ScenariosExercicePage() {
  const confirmer = useConfirmer();
  const { t, lang } = useI18n();
  const isAr = lang === "ar";
  const { user } = useAuth();
  const peutGererScenarios = can(user, "assistant:documents_gerer");
  const space = useSpace();
  const { notify, fail } = useToast();

  const [items, setItems] = useState<ScenarioExercice[]>([]);
  const [simulations, setSimulations] = useState<SimulationExercice[]>([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [selected, setSelected] = useState<ScenarioExercice | null>(null);
  const [selectedSim, setSelectedSim] = useState<SimulationExercice | null>(null);
  const plansActifs = usePlansActifs();
  const plansExercice = (plansActifs.data ?? []).filter((p) => p.exercice);

  const [typeRisque, setTypeRisque] = useState("C2");
  // Types officiels C1 à C10 du référentiel ; le libellé envoyé à l'IA et enregistré est celui du serveur.
  const types = useReferentiel().data?.types ?? [];
  const typeChoisi = types.find((ty) => ty.code === typeRisque);
  const [territoire, setTerritoire] = useState(user?.territoire_nom ?? "El Kseur");
  const [niveau, setNiveau] = useState<"commune" | "wilaya">(
    user?.territoire_niveau === "wilaya" ? "wilaya" : "commune"
  );
  const [duree, setDuree] = useState(3);

  async function charger() {
    setLoading(true);
    try {
      const [sc, sims] = await Promise.all([
        peutGererScenarios ? scenariosExerciceApi.list() : Promise.resolve([]),
        scenariosExerciceApi.listerSimulations(),
      ]);
      setItems(sc);
      setSimulations(sims);
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void charger();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function generer() {
    if (!territoire.trim() || !typeChoisi || generating) return;
    setGenerating(true);
    try {
      const created = await scenariosExerciceApi.generer({
        type_risque: `${typeChoisi.code} - ${typeChoisi.libelle}`,
        territoire: territoire.trim(),
        niveau,
        duree_heures: duree,
        langue: isAr ? "ar" : "fr",
      });
      setItems((prev) => [created, ...prev]);
      setSelected(created);
      notify(
        isAr
          ? "تم إنشاء مسودة تمرين محاكاة (بانتظار المصادقة البشرية)."
          : "Scénario d'exercice généré en brouillon (validation humaine requise)."
      );
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setGenerating(false);
    }
  }

  async function valider(scenario: ScenarioExercice, approuver: boolean, commentaire: string) {
    try {
      const updated = await scenariosExerciceApi.valider(scenario.id, approuver, commentaire);
      setItems((prev) => prev.map((it) => (it.id === updated.id ? updated : it)));
      setSelected(updated);
      notify(
        approuver
          ? isAr ? "تمت المصادقة على سيناريو التمرين." : "Scénario d'exercice validé."
          : isAr ? "تم رفض سيناريو التمرين." : "Scénario d'exercice rejeté."
      );
    } catch (err) {
      fail(errorMessage(err));
    }
  }

  async function supprimer({ id, titre }: ScenarioExercice) {
    if (!(await confirmer(isAr ? `حذف السيناريو « ${titre} »؟` : `Supprimer le scénario « ${titre} » ?`))) return;
    try {
      await scenariosExerciceApi.supprimer(id);
      setItems((prev) => prev.filter((it) => it.id !== id));
      if (selected?.id === id) setSelected(null);
    } catch (err) {
      fail(errorMessage(err));
    }
  }

  async function lancerSimulation(
    scenario: ScenarioExercice,
    vitesse: "demo" | "accelere" | "temps_reel",
    planId: number | null,
  ) {
    try {
      const sim = await scenariosExerciceApi.lancerSimulation(scenario.id, { plan_id: planId, vitesse });
      setSimulations((prev) => [sim, ...prev]);
      setSelected(null);
      setSelectedSim(sim);
      notify(
        isAr
          ? `[تمرين] أُطلقت المحاكاة ${sim.reference} (لم يُرسل أي إشعار حقيقي).`
          : `[EXERCICE] Simulation ${sim.reference} lancée (aucune notification réelle envoyée).`
      );
    } catch (err) {
      fail(errorMessage(err));
    }
  }

  function majSimulation(updated: SimulationExercice) {
    setSimulations((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
    setSelectedSim(updated);
  }

  return (
    <div className="rc-page scex-page">
      <PageHead
        title={isAr ? "سيناريوهات التمارين بالذكاء الاصطناعي" : "Scénarios d'exercice IA"}
        lead={
          isAr
            ? "توليد سيناريوهات محاكاة ORSEC مؤقتة حسب المقاييس استناداً إلى المرسوم 19-59 والقانون 24-04 (المصادقة البشرية إلزامية)."
            : "Génération de scénarios d'exercice ORSEC minutés par module à partir du plan ORSEC, du décret 19-59 (art. 47) et de la loi 24-04."
        }
      />

      <div className="scex-warning-banner" role="note">
        <span className="scex-pill-ex">{isAr ? "تمرين" : "EXERCICE"}</span>
        <span>
          {isAr
            ? "تمرين محاكاة فقط — لا يُطلق أي إنذار حقيقي، وتتطلب كل مسودة مصادقة بشرية صريحة."
            : "SIMULATION UNIQUEMENT — Aucune alerte réelle n'est déclenchée. Chaque scénario reste en brouillon jusqu'à validation humaine."}
        </span>
      </div>

      {peutGererScenarios && (
      <Panel title={isAr ? "توليد سيناريو تمرين جديد" : "Générer un nouveau scénario d'exercice"}>
        <div className="pro-form scex-form">
          <Field label={isAr ? "نوع الخطر" : "Type de risque"}>
            <select value={typeRisque} onChange={(e) => setTypeRisque(e.target.value)}>
              {types.map((ty) => (
                <option key={ty.code} value={ty.code}>
                  {ty.code} — {nomType(t, lang, ty.code, ty.libelle)}
                </option>
              ))}
            </select>
          </Field>
          <Field label={isAr ? "الإقليم (بلدية / ولاية)" : "Territoire (Commune / Wilaya)"}>
            <input
              type="text"
              value={territoire}
              onChange={(e) => setTerritoire(e.target.value)}
              placeholder="Ex. El Kseur, Béjaïa"
            />
          </Field>
          <Field label={isAr ? "المستوى" : "Niveau"}>
            <select value={niveau} onChange={(e) => setNiveau(e.target.value as "commune" | "wilaya")}>
              <option value="commune">{isAr ? "بلدي" : "Communal"}</option>
              <option value="wilaya">{isAr ? "ولائي" : "Wilaya"}</option>
            </select>
          </Field>
          <Field label={isAr ? "المدة (ساعات)" : "Durée prévue (heures)"}>
            <select value={duree} onChange={(e) => setDuree(Number(e.target.value))}>
              <option value={2}>2 h</option>
              <option value={3}>3 h</option>
              <option value={4}>4 h</option>
              <option value={6}>6 h</option>
            </select>
          </Field>
        </div>
        <div className={`${space}-actions`} style={{ marginTop: 14 }}>
          <button
            type="button"
            className={btn(space, "primary")}
            disabled={generating || !territoire.trim() || !typeChoisi}
            onClick={() => void generer()}
          >
            {generating
              ? isAr ? "جارٍ إعداد السيناريو…" : "Génération du scénario IA…"
              : isAr ? "توليد سيناريو تمرين بالذكاء الاصطناعي" : "Générer un scénario d'exercice IA"}
          </button>
        </div>
      </Panel>
      )}

      {peutGererScenarios && (
      <Panel title={`${isAr ? "السيناريوهات المقترحة" : "Scénarios d'exercice générés"} (${items.length})`} flush>
        {loading ? (
          <div className="scex-empty">…</div>
        ) : items.length === 0 ? (
          <Empty>
            {isAr
              ? "لا يوجد أي سيناريو تمرين بعد. اختر نوع الخطر والإقليم لتوليد أول سيناريو."
              : "Aucun scénario d'exercice généré pour le moment. Choisissez un risque et un territoire ci-dessus."}
          </Empty>
        ) : (
          <div className="rc-table-wrap">
            <table className="rc-table">
              <thead>
                <tr>
                  <th>{isAr ? "السيناريو" : "Scénario"}</th>
                  <th>{isAr ? "الخطر" : "Risque"}</th>
                  <th>{isAr ? "الإقليم" : "Territoire"}</th>
                  <th>{isAr ? "المصادر" : "Sources"}</th>
                  <th>{isAr ? "الحالة" : "Statut"}</th>
                  <th>{isAr ? "التاريخ" : "Date"}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((it) => (
                  <tr key={it.id}>
                    <td>
                      <span className="scex-pill-ex scex-pill-sm">{isAr ? "تمرين" : "EXERCICE"}</span>{" "}
                      <strong>{it.titre.replace(/^\[EXERCICE\]\s*/i, "")}</strong>
                    </td>
                    <td>{it.type_risque}</td>
                    <td>{it.territoire}</td>
                    <td>{it.sources.length}</td>
                    <td>
                      <Badge
                        tone={
                          it.statut === "valide" ? "success" : it.statut === "rejete" ? "danger" : "warning"
                        }
                      >
                        {it.statut === "valide"
                          ? isAr ? "مصادق عليه" : "Validé"
                          : it.statut === "rejete"
                          ? isAr ? "مرفوض" : "Rejeté"
                          : isAr ? "مسودة (بانتظار المصادقة)" : "Brouillon (à valider)"}
                      </Badge>
                    </td>
                    <td>{formatDateTime(it.cree_le, lang)}</td>
                    <td>
                      <div className="scex-row-actions">
                        <button
                          type="button"
                          className={btn(space, "soft", true)}
                          onClick={() => setSelected(it)}
                        >
                          {isAr ? "عرض" : "Ouvrir"}
                        </button>
                        {it.statut === "valide" && (
                          <button
                            type="button"
                            className={btn(space, "primary", true)}
                            onClick={() => void lancerSimulation(it, "accelere", plansExercice[0]?.id ?? null)}
                            title={isAr ? "إطلاق المحاكاة التدريبية [تمرين]" : "Lancer la simulation d'entraînement [EXERCICE]"}
                          >
                            {isAr ? "▶ محاكاة" : "▶ Simuler"}
                          </button>
                        )}
                        <button
                          type="button"
                          className={btn(space, undefined, true)}
                          onClick={() => void supprimer(it)}
                          title={isAr ? "حذف" : "Supprimer"}
                        >
                          ✕
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
      )}

      <Panel
        title={isAr ? `جلسات المحاكاة والتدريب [EXERCICE] (${simulations.length})` : `Simulations d'entraînement [EXERCICE] (${simulations.length})`}
      >
        <p className="pro-sub" style={{ marginTop: 0 }}>
          {isAr
            ? "يُدرج الذكاء الاصطناعي أحداث السيناريو في أوقاتها، ويرد المستخدمون حسب المقياس، ثم يُقيّم (الآجال، المقاييس المنسية) دون أي إشعار حقيقي."
            : "L'IA joue les événements du scénario aux bonnes heures, les utilisateurs répondent par module, puis l'IA note (délais, modules oubliés) sans aucune notification réelle."}
        </p>
        {simulations.length === 0 ? (
          <Empty>
            {isAr
              ? "لم تُطلق أي محاكاة تدريبية. صادق أولاً على سيناريو ثم اضغط على « ▶ محاكاة »."
              : "Aucune simulation d'entraînement lancée. Validez d'abord un scénario ci-dessus puis cliquez sur « ▶ Simuler »."}
          </Empty>
        ) : (
          <div className="scex-table-wrap">
            <table className="pro-table scex-table">
              <thead>
                <tr>
                  <th>{isAr ? "المرجع" : "Référence"}</th>
                  <th>{isAr ? "السيناريو [تمرين]" : "Scénario [EXERCICE]"}</th>
                  <th>{isAr ? "الحالة" : "Statut"}</th>
                  <th>{isAr ? "التقدم" : "Avancement"}</th>
                  <th>{isAr ? "تقييم الذكاء الاصطناعي" : "Note IA"}</th>
                  <th>{isAr ? "تاريخ الإطلاق" : "Lancée le"}</th>
                  <th>{isAr ? "الإجراء" : "Action"}</th>
                </tr>
              </thead>
              <tbody>
                {simulations.map((s) => {
                  const envoyes = s.evenements.filter((e) => e.statut === "envoye").length;
                  return (
                    <tr key={s.id}>
                      <td>
                        <span className="scex-pill-ex scex-pill-sm">{isAr ? "تمرين" : "EXERCICE"}</span> <strong>{s.reference}</strong>
                      </td>
                      <td>
                        {s.scenario_titre.replace(/^\[EXERCICE\]\s*/i, "")}
                        {s.plan_reference && <span className="pro-sub"> · {s.plan_reference}</span>}
                      </td>
                      <td>
                        <Badge tone={s.statut === "terminee" ? "success" : "info"}>
                          {s.statut === "terminee"
                            ? isAr ? "منتهية (الحصيلة جاهزة)" : "Terminée (bilan prêt)"
                            : isAr ? "جارية" : "En cours"}
                        </Badge>
                      </td>
                      <td>
                        {envoyes}/{s.evenements.length} {isAr ? "مراحل" : "étape(s)"}
                      </td>
                      <td>
                        {s.bilan_ia ? (
                          <Badge tone={s.bilan_ia.note_sur_20 >= 12 ? "success" : "warning"}>
                            {s.bilan_ia.note_sur_20} / 20
                          </Badge>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>{formatDateTime(s.lancee_le, lang)}</td>
                      <td>
                        <button
                          type="button"
                          className={btn(space, "soft", true)}
                          onClick={async () => {
                            try {
                              const fresh = await scenariosExerciceApi.detailSimulation(s.id);
                              majSimulation(fresh);
                            } catch (err) {
                              fail(errorMessage(err));
                            }
                          }}
                        >
                          {s.statut === "terminee"
                            ? isAr ? "عرض الحصيلة" : "Voir le bilan IA"
                            : isAr ? "تنفيذ / رد" : "Jouer / Répondre"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {selected && (
        <ScenarioDetailDrawer
          scenario={selected}
          isAr={isAr}
          lang={lang}
          plansExercice={plansExercice}
          onClose={() => setSelected(null)}
          onValidate={valider}
          onLaunchSim={lancerSimulation}
        />
      )}

      {selectedSim && (
        <SimulationDrawer
          simulation={selectedSim}
          peutPiloter={peutGererScenarios}
          onClose={() => setSelectedSim(null)}
          onUpdated={majSimulation}
        />
      )}
    </div>
  );
}

function ScenarioDetailDrawer({
  scenario,
  isAr,
  lang,
  plansExercice,
  onClose,
  onValidate,
  onLaunchSim,
}: {
  scenario: ScenarioExercice;
  isAr: boolean;
  lang: string;
  plansExercice: { id: number; reference: string; libelle: string }[];
  onClose: () => void;
  onValidate: (s: ScenarioExercice, approuver: boolean, commentaire: string) => Promise<void>;
  onLaunchSim: (s: ScenarioExercice, vitesse: "demo" | "accelere" | "temps_reel", planId: number | null) => Promise<void>;
}) {
  const space = useSpace();
  const [commentaire, setCommentaire] = useState(scenario.commentaire_validation ?? "");
  const [vitesse, setVitesse] = useState<"demo" | "accelere" | "temps_reel">("accelere");
  const [planExId, setPlanExId] = useState<number | null>(plansExercice[0]?.id ?? null);
  const [pending, setPending] = useState(false);
  const c = scenario.contenu || {};
  const etapes = c.deroule_minute ?? [];
  const resultats = c.resultats_attendus_globaux ?? [];

  async function decider(approuver: boolean) {
    setPending(true);
    try {
      await onValidate(scenario, approuver, commentaire);
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={scenario.titre}
      onClose={onClose}
      footer={
        scenario.statut === "brouillon" ? (
          <div className={`${space}-actions`}>
            <button
              type="button"
              className={btn(space)}
              disabled={pending}
              onClick={() => void decider(false)}
            >
              {isAr ? "رفض" : "Rejeter"}
            </button>
            <button
              type="button"
              className={btn(space, "primary")}
              disabled={pending}
              onClick={() => void decider(true)}
            >
              {isAr ? "المصادقة على السيناريو" : "Valider le scénario"}
            </button>
          </div>
        ) : scenario.statut === "valide" ? (
          <div className={`${space}-actions`} style={{ flexWrap: "wrap", gap: "0.5rem" }}>
            <select
              className="pro-input"
              aria-label={isAr ? "سرعة المحاكاة" : "Vitesse de la simulation"}
              value={vitesse}
              onChange={(e) => setVitesse(e.target.value as "demo" | "accelere" | "temps_reel")}
              style={{ width: "auto" }}
            >
              <option value="accelere">{isAr ? "مسرّعة (1 ثا = 1 د محاكاة)" : "Accéléré (1 s = 1 min simulée)"}</option>
              <option value="demo">{isAr ? "خطوة بخطوة (إدراج يدوي)" : "Pas à pas (injection manuelle)"}</option>
              <option value="temps_reel">{isAr ? "الوقت الحقيقي (1 د = 1 د)" : "Temps réel (1 min = 1 min)"}</option>
            </select>
            {plansExercice.length > 0 && (
              <select
                className="pro-input"
                aria-label={isAr ? "مخطط التمرين المرتبط" : "Plan EXERCICE associé"}
                value={planExId ?? ""}
                onChange={(e) => setPlanExId(Number(e.target.value) || null)}
                style={{ width: "auto" }}
              >
                <option value="">{isAr ? "دون مخطط مرتبط (محاكاة مستقلة)" : "Sans plan associé (simulation autonome)"}</option>
                {plansExercice.map((p) => (
                  <option key={p.id} value={p.id}>
                    {isAr ? "[تمرين]" : "[EXERCICE]"} {p.reference} — {p.libelle}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              className={btn(space, "primary")}
              disabled={pending}
              onClick={async () => {
                setPending(true);
                try {
                  await onLaunchSim(scenario, vitesse, planExId);
                } finally {
                  setPending(false);
                }
              }}
            >
              {isAr ? "▶ إطلاق المحاكاة [تمرين]" : "▶ Lancer la simulation [EXERCICE]"}
            </button>
          </div>
        ) : undefined
      }
    >
      <div className="scex-warning-banner" role="note">
        <span className="scex-pill-ex">{isAr ? "تمرين" : "EXERCICE"}</span>
        <span>{isAr ? MENTION_AR : scenario.mention_exercice}</span>
      </div>

      <div className="scex-meta">
        <span><strong>{isAr ? "الخطر :" : "Risque :"}</strong> {scenario.type_risque}</span>
        <span><strong>{isAr ? "الإقليم :" : "Territoire :"}</strong> {scenario.territoire} ({isAr ? (scenario.niveau === "wilaya" ? "ولائي" : "بلدي") : scenario.niveau})</span>
        <span><strong>{isAr ? "المدة :" : "Durée :"}</strong> {scenario.duree_heures} h</span>
        <Badge
          tone={scenario.statut === "valide" ? "success" : scenario.statut === "rejete" ? "danger" : "warning"}
        >
          {scenario.statut === "valide"
            ? `${isAr ? "مصادق عليه من طرف" : "Validé par"} ${scenario.valide_par ?? ""}`
            : scenario.statut === "rejete"
            ? `${isAr ? "مرفوض من طرف" : "Rejeté par"} ${scenario.valide_par ?? ""}`
            : isAr ? "بانتظار المصادقة البشرية" : "En attente de validation humaine"}
        </Badge>
      </div>

      {c.objectif_pedagogique && (
        <section className="scex-block" dir="auto">
          <h4>{isAr ? "الهدف البيداغوجي (المادة 47)" : "Objectif pédagogique (art. 47)"}</h4>
          <p>{c.objectif_pedagogique}</p>
        </section>
      )}

      {c.contexte_initial && (
        <section className="scex-block" dir="auto">
          <h4>{isAr ? "السياق الأولي للتمرين" : "Contexte initial"}</h4>
          <p>{c.contexte_initial}</p>
        </section>
      )}

      {etapes.length > 0 && (
        <section className="scex-block" dir="auto">
          <h4>{isAr ? "التسلسل الزمني والأحداث حسب المقاييس" : "Déroulé minuté et événements par module"}</h4>
          <div className="scex-timeline">
            {etapes.map((et, idx) => (
              <div key={idx} className="scex-step">
                <div className="scex-step-head">
                  <span className="scex-time">{et.horaire}</span>
                  <Badge tone="info">{et.phase}</Badge>
                </div>
                <p className="scex-step-event">{et.evenement}</p>
                <div className="scex-modules">
                  {et.modules_impliques.map((m, mIdx) => (
                    <span key={mIdx} className="scex-module-chip">{m}</span>
                  ))}
                </div>
                <ul className="scex-actions-list">
                  {et.actions_a_jouer.map((act, aIdx) => (
                    <li key={aIdx}>{act}</li>
                  ))}
                </ul>
                <p className="scex-expected">
                  <strong>{isAr ? "النتيجة المنتظرة :" : "Résultat attendu :"}</strong> {et.resultat_attendu}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}

      {resultats.length > 0 && (
        <section className="scex-block" dir="auto">
          <h4>{isAr ? "النتائج المنتظرة الإجمالية" : "Résultats attendus globaux (RETEX)"}</h4>
          <ul className="scex-actions-list">
            {resultats.map((r, idx) => (
              <li key={idx}>{r}</li>
            ))}
          </ul>
        </section>
      )}

      {scenario.sources.length > 0 && (
        <section className="scex-block">
          <h4>{isAr ? "المصادر الرسمية المعتمدة" : "Sources officielles citées"}</h4>
          <div className="scex-modules">
            {scenario.sources.map((src) => (
              <span key={src} className="scex-source-chip">{src}</span>
            ))}
          </div>
        </section>
      )}

      {scenario.statut === "brouillon" ? (
        <section className="scex-block">
          <Field label={isAr ? "ملاحظة المصادقة (اختياري)" : "Commentaire de validation humaine (optionnel)"} wide>
            <textarea
              rows={2}
              value={commentaire}
              onChange={(e) => setCommentaire(e.target.value)}
              placeholder={
                isAr
                  ? "أضف ملاحظة قبل المصادقة أو الرفض…"
                  : "Ajoutez une remarque avant de valider ou rejeter ce scénario…"
              }
            />
          </Field>
        </section>
      ) : (
        scenario.valide_le && (
          <p className="pro-sub">
            {isAr ? "تم القرار بتاريخ" : "Décision enregistrée le"} {formatDateTime(scenario.valide_le, lang)}
            {scenario.commentaire_validation ? ` — « ${scenario.commentaire_validation} »` : ""}
          </p>
        )
      )}
    </Drawer>
  );
}

/** IA4 : Drawer de simulation d'entraînement en direct + Bilan RETEX IA. */
function SimulationDrawer({
  simulation,
  peutPiloter,
  onClose,
  onUpdated,
}: {
  simulation: SimulationExercice;
  peutPiloter: boolean;
  onClose: () => void;
  onUpdated: (s: SimulationExercice) => void;
}) {
  const isAr = useI18n().lang === "ar";
  const space = useSpace();
  const { user } = useAuth();
  const { notify, fail } = useToast();
  const [busy, setBusy] = useState(false);

  const restants = simulation.evenements.filter((e) => e.statut === "programme").length;
  const bilan = simulation.bilan_ia;

  async function actualiser() {
    setBusy(true);
    try {
      onUpdated(await scenariosExerciceApi.detailSimulation(simulation.id));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function injecterSuivant() {
    setBusy(true);
    try {
      const updated = await scenariosExerciceApi.injecterSuivant(simulation.id);
      onUpdated(updated);
      notify(
        isAr
          ? "[تمرين] أُدرج الحدث التالي في المحاكاة (0 إشعار حقيقي)."
          : "[EXERCICE] Événement suivant injecté dans la simulation (0 notification réelle)."
      );
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function cloturer() {
    setBusy(true);
    try {
      const updated = await scenariosExerciceApi.cloturerSimulation(simulation.id);
      onUpdated(updated);
      notify(
        isAr
          ? `[تمرين] أُعدّت الحصيلة: النقطة ${updated.bilan_ia?.note_sur_20 ?? "-"}/20.`
          : `[EXERCICE] Bilan IA généré : note ${updated.bilan_ia?.note_sur_20 ?? "-"}/20.`
      );
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Drawer
      title={`${isAr ? "[تمرين]" : "[EXERCICE]"} ${simulation.reference} — ${simulation.scenario_titre.replace(/^\[EXERCICE\]\s*/i, "")}`}
      onClose={onClose}
      footer={
        simulation.statut === "en_cours" ? (
          <div className={`${space}-actions`} style={{ flexWrap: "wrap", gap: "0.5rem" }}>
            <button type="button" className={btn(space, "soft")} disabled={busy} onClick={() => void actualiser()}>
              {isAr ? "تحديث الساعة" : "Actualiser l'horloge"}
            </button>
            {peutPiloter && restants > 0 && (
              <button type="button" className={btn(space, "soft")} disabled={busy} onClick={() => void injecterSuivant()}>
                {isAr
                  ? `إدراج الحدث التالي (المتبقي: ${restants})`
                  : `Injecter l'événement suivant (${restants} restant${restants > 1 ? "s" : ""})`}
              </button>
            )}
            {peutPiloter && (
              <button type="button" className={btn(space, "primary")} disabled={busy} onClick={() => void cloturer()}>
                {busy
                  ? isAr ? "جارٍ التقييم…" : "Évaluation IA…"
                  : isAr ? "إنهاء وتقييم بالذكاء الاصطناعي" : "Clôturer et noter avec l'IA"}
              </button>
            )}
          </div>
        ) : undefined
      }
    >
      <div className="scex-warning-banner" role="note">
        <span className="scex-pill-ex">{isAr ? "تمرين" : "EXERCICE"}</span>
        <span>
          {isAr ? MENTION_AR : simulation.mention_exercice} ·{" "}
          {isAr ? "الإشعارات الحقيقية المرسلة:" : "Notifications réelles envoyées :"}{" "}
          <strong>{simulation.notifications_reelles_envoyees}</strong>
        </span>
      </div>

      <div className="scex-meta">
        <span><strong>{isAr ? "الخطر:" : "Risque :"}</strong> {simulation.type_risque}</span>
        <span><strong>{isAr ? "الإقليم:" : "Territoire :"}</strong> {simulation.territoire}</span>
        {simulation.plan_reference && <span><strong>{isAr ? "المخطط [تمرين]:" : "Plan [EXERCICE] :"}</strong> {simulation.plan_reference}</span>}
        <Badge tone={simulation.statut === "terminee" ? "success" : "info"}>
          {simulation.statut === "terminee"
            ? isAr ? "منتهية — الحصيلة متوفرة" : "Terminée — Bilan IA disponible"
            : isAr ? "المحاكاة جارية" : "Simulation en cours"}
        </Badge>
      </div>

      {bilan && (
        <section
          className="scex-block"
          style={{
            padding: "1rem",
            borderRadius: "10px",
            background: "rgba(37, 99, 235, 0.06)",
            border: "1px solid rgba(37, 99, 235, 0.25)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
            <h4 style={{ margin: 0 }}>{isAr ? "[تمرين] الحصيلة والتقييم بالذكاء الاصطناعي" : "[EXERCICE] Bilan et notation IA (RETEX)"}</h4>
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <Badge tone={bilan.note_sur_20 >= 12 ? "success" : "warning"}>{isAr ? "النقطة:" : "Note :"} {bilan.note_sur_20} / 20</Badge>
              <Badge tone="info">{isAr ? "المقاييس:" : "Modules :"} {bilan.taux_participation_modules_pct} %</Badge>
              {bilan.delai_moyen_minutes !== null && (
                <Badge tone="neutral">{isAr ? "متوسط الأجل:" : "Délai moyen :"} {bilan.delai_moyen_minutes} {isAr ? "د" : "min"}</Badge>
              )}
            </div>
          </div>

          <p style={{ margin: "0.6rem 0" }}><strong>{bilan.appreciation_globale}</strong> — {bilan.synthese}</p>

          {bilan.modules_oublies.length > 0 && (
            <p className="pro-banner tone-warning is-compact" style={{ margin: "0.5rem 0" }}>
              <strong>{isAr ? "المقاييس المنسية:" : "Module(s) oublié(s) :"}</strong> {bilan.modules_oublies.join(", ")}
            </p>
          )}

          <div style={{ display: "grid", gap: "0.6rem", marginTop: "0.6rem" }}>
            <div>
              <strong>{isAr ? "نقاط القوة:" : "Points forts :"}</strong>
              <ul className="scex-actions-list">
                {bilan.points_forts.map((p, i) => <li key={i}>{p}</li>)}
              </ul>
            </div>
            <div>
              <strong>{isAr ? "ما نقص (الآجال / النسيان):" : "Ce qui a manqué (délais / oublis) :"}</strong>
              <ul className="scex-actions-list">
                {bilan.ce_qui_a_manque.map((m, i) => <li key={i}>{m}</li>)}
              </ul>
            </div>
            <div>
              <strong>{isAr ? "التوصيات:" : "Recommandations :"}</strong>
              <ul className="scex-actions-list">
                {bilan.recommandations.map((r, i) => <li key={i}>{r}</li>)}
              </ul>
            </div>
          </div>

          {bilan.sources.length > 0 && (
            <div style={{ marginTop: "0.6rem" }}>
              <strong>{isAr ? "المصادر المذكورة:" : "Sources citées :"}</strong>
              <div className="scex-modules" style={{ marginTop: "0.3rem" }}>
                {bilan.sources.map((src) => <span key={src} className="scex-source-chip">{src}</span>)}
              </div>
            </div>
          )}
        </section>
      )}

      <section className="scex-block">
        <h4>{isAr ? "أحداث السيناريو وردود المشاركين [تمرين]" : "Événements du scénario et réponses des participants [EXERCICE]"}</h4>
        <div className="scex-timeline">
          {simulation.evenements.map((ev) => (
            <div key={ev.id} className="scex-step" style={{ opacity: ev.statut === "programme" ? 0.6 : 1 }}>
              <div className="scex-step-head">
                <span className="scex-time">{ev.horaire}</span>
                <Badge tone="info">{ev.phase}</Badge>
                <Badge tone={ev.statut === "envoye" ? "success" : "neutral"}>
                  {ev.statut === "envoye"
                    ? isAr ? "مُدرج [تمرين]" : "Injecté [EXERCICE]"
                    : isAr ? "مبرمج" : "Programmé"}
                </Badge>
              </div>
              <p className="scex-step-event">{ev.evenement}</p>
              <div className="scex-modules">
                {ev.modules_attendus.map((m, idx) => <span key={idx} className="scex-module-chip">{m}</span>)}
              </div>
              {ev.actions_a_jouer.length > 0 && (
                <ul className="scex-actions-list">
                  {ev.actions_a_jouer.map((a, idx) => <li key={idx}>{a}</li>)}
                </ul>
              )}
              <p className="scex-expected">
                <strong>{isAr ? "النتيجة المنتظرة:" : "Résultat attendu :"}</strong> {ev.resultat_attendu}
              </p>

              {ev.reponses.length > 0 && (
                <div style={{ marginTop: "0.5rem", display: "grid", gap: "0.35rem" }}>
                  {ev.reponses.map((r) => (
                    <div
                      key={r.id}
                      style={{
                        padding: "0.45rem 0.65rem",
                        borderRadius: "6px",
                        background: "rgba(16, 185, 129, 0.08)",
                        border: "1px solid rgba(16, 185, 129, 0.25)",
                        fontSize: "0.88rem",
                      }}
                    >
                      <strong>{r.module_code}</strong> · {r.auteur} ·{" "}
                      <span className="pro-sub">{isAr ? "الأجل:" : "délai :"} {r.delai_reponse_minutes} {isAr ? "د" : "min"}</span>
                      <div>{r.action_realisee}</div>
                    </div>
                  ))}
                </div>
              )}

              {simulation.statut === "en_cours" && ev.statut === "envoye" && (
                <ReponseEvenementForm
                  simulationId={simulation.id}
                  evenement={ev}
                  defaultModule={
                    user?.module_numero
                      ? `M${user.module_numero}`
                      : ev.modules_attendus[0] || "M1 - Secours"
                  }
                  seulModule={user?.role_code === "responsable_module" || user?.role_code === "directeur_module"}
                  onSubmitted={onUpdated}
                />
              )}
            </div>
          ))}
        </div>
      </section>
    </Drawer>
  );
}

function ReponseEvenementForm({
  simulationId,
  evenement,
  defaultModule,
  seulModule,
  onSubmitted,
}: {
  simulationId: number;
  evenement: EvenementSimulation;
  defaultModule: string;
  /** PCO et PCF : ils répondent seulement pour leur module (contrôlé aussi par le serveur). */
  seulModule: boolean;
  onSubmitted: (s: SimulationExercice) => void;
}) {
  const isAr = useI18n().lang === "ar";
  const space = useSpace();
  const { notify, fail } = useToast();
  const [moduleCode, setModuleCode] = useState(defaultModule);
  const [action, setAction] = useState("");
  const [sending, setSending] = useState(false);

  async function envoyer(e: FormEvent) {
    e.preventDefault();
    if (action.trim().length < 3 || sending) return;
    setSending(true);
    try {
      const updated = await scenariosExerciceApi.repondreSimulation(simulationId, evenement.id, {
        module_code: moduleCode,
        action_realisee: action.trim(),
      });
      onSubmitted(updated);
      setAction("");
      notify(isAr ? `[تمرين] سُجّل الرد باسم ${moduleCode}.` : `[EXERCICE] Réponse enregistrée pour ${moduleCode}.`);
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setSending(false);
    }
  }

  return (
    <form onSubmit={(e) => void envoyer(e)} style={{ marginTop: "0.6rem", display: "grid", gap: "0.4rem" }}>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
        <select
          className="pro-input"
          aria-label={isAr ? "المقياس الذي يرد" : "Module qui répond"}
          value={moduleCode}
          onChange={(e) => setModuleCode(e.target.value)}
          style={{ width: "auto" }}
        >
          {(seulModule ? [defaultModule] : Array.from(new Set([defaultModule, ...evenement.modules_attendus, "M1 - Secours", "M2 - Sécurité", "M3 - Santé", "M4 - Communication", "M7 - Hébergement", "M8 - Travaux publics", "PCF / Coordination"]))).map(
            (m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ),
          )}
        </select>
        <input
          type="text"
          className="pro-input"
          style={{ flex: 1, minWidth: "14rem" }}
          value={action}
          onChange={(e) => setAction(e.target.value)}
          placeholder={isAr ? "[تمرين] صف ردك / العمل المنجز…" : "[EXERCICE] Décrivez votre réponse / action réalisée…"}
          required
          minLength={3}
        />
        <button type="submit" className={btn(space, "primary", true)} disabled={sending || action.trim().length < 3}>
          {sending ? (isAr ? "جارٍ الإرسال…" : "Envoi…") : isAr ? "رد" : "Répondre"}
        </button>
      </div>
    </form>
  );
}
