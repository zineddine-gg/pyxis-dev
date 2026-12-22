// Plan ORSEC du territoire, écran du secrétaire général (et de l'autorité qui l'approuve), en étapes :
// 1. rédiger le plan et désigner le directeur (PCF) de chaque module ; 2. chaque directeur remplit sa fiche
// (agents mobilisables, moyens matériels) ; 3. le secrétaire général valide les fiches ; 4. il soumet le plan, une fois
// le procès-verbal de la commission clos (OC-12 C1, D27 : écran Commission) ; 5. l'autorité l'approuve par arrêté : il
// entre en vigueur.
// OC-10 : pendant la préparation (un mois et demi avant l'échéance), le plan peut être rédigé pour le prochain
// semestre ; approuvé, il entre en vigueur le jour de la bascule (état « approuvé »).

import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useEtatCycle } from "../../../application/designations";
import { useI18n } from "../../../application/i18n";
import { redactionActions, useControles, useFiche, usePlanOrsec, usePlansOrsec } from "../../../application/sprint3";
import { errorMessage } from "../../../application/useAsync";
import { redactionApi } from "../../../data/sprint3Api";
import { can } from "../../../domain/auth";
import { jjmmaaaa, type EtatCycle } from "../../../domain/designations";
import { ACTES_SCAN, type ActeScan, type PlanOrsec } from "../../../domain/redaction";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import { formatDateTime } from "../../format";
import { nomEtTitre } from "../autorite";
import { texteBlocageCommission } from "../commissionLibelles";
import { libellePeriode } from "../designationsLibelles";
import { ReasonDialog } from "../dialogs";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Drawer, Empty, Field, Meter, PageHead, Panel, RaisonBouton, Stepper, type Tone } from "../ui";
import { FicheVue } from "./FicheModulePage";
import { ETAT_FICHE_TONE } from "../etatsRedaction";
import { ConseilsIA } from "../ConseilsIA";
import { useConfirmer } from "../useConfirmer";
import PreparationPlan from "../PreparationPlan";

const ETAT_PLAN_TONE: Record<PlanOrsec["etat"], Tone> = {
  en_redaction: "warning",
  soumis: "info",
  vise_attente: "info",
  approuve: "success",
  en_vigueur: "success",
  archive: "neutral",
};

export default function RedactionPage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const [params] = useSearchParams();
  const plans = usePlansOrsec();
  const coordonne = can(user, "plan_orsec:coordonner");
  const rows = plans.data ?? [];
  // Le plan affiché : celui demandé, sinon celui en cours, sinon le plan en vigueur.
  const [choix, setChoix] = useState<number | null>(Number(params.get("id")) || null);
  const courant =
    rows.find((p) => p.id === choix) ??
    // Le wali voit d'abord un plan communal qui attend son visa (décret 19-59, art. 10).
    rows.find((p) => p.peut_viser) ??
    rows.find((p) => p.etat === "en_redaction" || p.etat === "soumis" || p.etat === "vise_attente") ??
    rows.find((p) => p.etat === "approuve") ??
    rows.find((p) => p.etat === "en_vigueur") ??
    null;
  const enCours = rows.some((p) => p.etat === "en_redaction" || p.etat === "soumis" || p.etat === "vise_attente");
  const autres = rows.filter((p) => p.id !== courant?.id);
  const territoire = user?.territoire_nom ?? "";
  const etatCycle = useEtatCycle(user);
  const cycle = etatCycle.data;
  // Tant que l'état du semestre n'est pas arrivé, on ne sait pas encore quel plan ouvrir (en cours ou prochain).
  const cycleEnChargement = cycle === undefined && !etatCycle.error;

  return (
    <div className="rc-page">
      <PageHead
        title={coordonne ? t("s3.red.titleOf", { t: territoire }) : t("s3.red.titleAuth")}
        lead={coordonne ? t("s3.red.leadShort") : t("s3.red.leadAuthShort")}
      />
      {!coordonne && (
        <details className="pro-plus">
          <summary>{t("ux3.moreDetails")}</summary>
          <p className="pro-sub">{t("s3.red.leadAuth")}</p>
        </details>
      )}
      {plans.error && <p className="pro-banner tone-danger is-compact">{plans.error}</p>}
      {coordonne && plans.data && !enCours && <Demarrer revision={rows.some((p) => p.etat === "en_vigueur")} cycle={cycle ?? null}
        cycleEnChargement={cycleEnChargement}
        prochainApprouve={rows.some((p) => p.etat === "approuve")} />}
      {plans.data && rows.length === 0 && !coordonne && <Empty>{t("s3.red.empty")}</Empty>}
      {courant && <PlanDetail key={courant.id} id={courant.id} focusFiche={Number(params.get("fiche")) || null} />}
      {autres.length > 0 && (
        <details className="s3-versions">
          <summary>{t("s3.red.otherVersions", { n: autres.length })}</summary>
          <ul>
            {autres.map((p) => (
              <li key={p.id}>
                <button type="button" className="pro-link" onClick={() => setChoix(p.id)}>
                  {p.territoire} · {t("s3.red.version", { v: p.version })}
                </button>{" "}
                <Badge tone={ETAT_PLAN_TONE[p.etat]}>{t(`s3.red.state.${p.etat}`)}</Badge>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

/** Veille d'une date AAAA-MM-JJ (calcul en UTC, sans décalage horaire). */
function veille(iso: string): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - 1);
  return d.toISOString().slice(0, 10);
}

/** Point de départ : un seul bouton, « Rédiger le plan ORSEC », et ce qui va se passer. */
function Demarrer({ revision, cycle, cycleEnChargement, prochainApprouve }: {
  revision: boolean;
  cycle: EtatCycle | null;
  cycleEnChargement: boolean;
  prochainApprouve: boolean;
}) {
  const i18n = useI18n();
  const { t } = i18n;
  const space = useSpace();
  const { notify } = useToast();
  const [echeance, setEcheance] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  // OC-10 : pendant la préparation, le plan se rédige d'abord pour le prochain semestre (sauf s'il est déjà approuvé).
  const peutPreparer = !!cycle?.fenetre_ouverte && !prochainApprouve;
  const [choixPeriode, setChoixPeriode] = useState<"en_cours" | "prochaine" | null>(null);
  const periode = choixPeriode ?? (peutPreparer ? "prochaine" : "en_cours");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setPending(true);
    setErreur(null);
    try {
      await redactionActions.ouvrir(echeance || null, periode);
      notify(t("s3.red.opened"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Panel title={revision ? t("s3.red.revise") : t("s3.red.open")}>
      <ol className="s3-steps">
        <li>{t("s3.red.step1")}</li>
        <li>{t("s3.red.step2")}</li>
        <li>{t("s3.red.step3")}</li>
        <li>{t("s3.red.step4")}</li>
      </ol>
      <form className="s3-start" onSubmit={submit}>
        {cycle && peutPreparer && (
          <Field label={t("des.red.periode")}>
            <select className="pro-input" value={periode} onChange={(e) => setChoixPeriode(e.target.value as "en_cours" | "prochaine")}>
              <option value="prochaine">
                {t("des.red.choix.prochaine", { periode: libellePeriode(i18n, cycle.prochaine), date: jjmmaaaa(cycle.prochaine.echeance) })}
              </option>
              <option value="en_cours">{t("des.red.choix.en_cours", { periode: libellePeriode(i18n, cycle.en_cours) })}</option>
            </select>
          </Field>
        )}
        <Field label={t("s3.red.deadline")}>
          {/* Mêmes bornes que le serveur : pas avant aujourd'hui ; plan du prochain semestre : avant le jour de la bascule. */}
          <input className="pro-input" type="date" value={echeance} onChange={(e) => setEcheance(e.target.value)}
            min={cycle?.aujourdhui} max={cycle && periode === "prochaine" ? veille(cycle.prochaine.debut) : undefined} />
        </Field>
        <button type="submit" className={btn(space, "primary")} disabled={pending || cycleEnChargement}>
          {cycle && periode === "prochaine"
            ? t("des.red.openNext", { periode: libellePeriode(i18n, cycle.prochaine) })
            : revision ? t("s3.red.revise") : t("s3.red.open")}
        </button>
      </form>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
    </Panel>
  );
}

function PlanDetail({ id, focusFiche }: { id: number; focusFiche: number | null }) {
  const confirmer = useConfirmer();
  const i18n = useI18n();
  const { t, lang } = i18n;
  const space = useSpace();
  const { notify, fail } = useToast();
  const { user } = useAuth();
  // L'autorité (qui approuve) voit un écran allégé ; le parcours du secrétaire général reste inchangé.
  const autorite = !can(user, "plan_orsec:coordonner");
  const plan = usePlanOrsec(id);
  const controles = useControles(id);
  const [fiche, setFiche] = useState<number | null>(focusFiche);
  const [dialog, setDialog] = useState<"relance" | "approuver" | "renvoyer" | "viser" | null>(null);
  // Fiche demandée par un lien (notification) : suivie au changement, pendant le rendu (suite, tâche 11).
  const [focusVu, setFocusVu] = useState(focusFiche);
  if (focusFiche !== focusVu) {
    setFocusVu(focusFiche);
    setFiche(focusFiche);
  }
  const p = plan.data;
  if (plan.error) return <p className="pro-banner tone-danger is-compact">{plan.error}</p>;
  if (!p) return null;

  const listeRapports = (
    <ul>
      {(p.rapports ?? []).map((r) => (
        <li key={r.id}>
          {r.reference} — {r.plan_reference} ({r.type}){r.exercice && ` · ${t("s3.red.exercise")}`} ·{" "}
          {formatDateTime(r.cree_le, lang)}
        </li>
      ))}
    </ul>
  );
  const total = p.fiches.length;
  const n = (etat: string) => p.fiches.filter((f) => f.etat === etat).length;
  const validees = n("validee");
  const sansDirecteur = p.fiches.filter((f) => !f.redacteur_id).length;
  // Seuls les contrôles bloquants empêchent la soumission ; les autres sont des avertissements.
  const echecs = (controles.data ?? []).filter((c) => !c.ok && c.bloquant);
  const etapes = [t("s3.red.st.designer"), t("s3.red.st.remplir"), t("s3.red.st.valider"), t("s3.red.st.soumettre"), t("s3.red.st.vigueur")];
  const etape =
    p.etat === "en_vigueur" || p.etat === "archive" || p.etat === "approuve" ? etapes[4]
    : p.etat === "soumis" || p.etat === "vise_attente" ? etapes[3]
    : validees === total ? etapes[3]
    : n("remise") > 0 || validees > 0 ? etapes[2]
    : sansDirecteur > 0 ? etapes[0]
    : etapes[1];

  async function viser() {
    if (!p || !(await confirmer(t("s3.red.visaConfirm")))) return;
    try {
      await redactionActions.viser(p.id);
      notify(t("s3.red.visaDone"));
      setDialog(null);
    } catch (err) {
      fail(errorMessage(err));
    }
  }

  async function soumettre() {
    try {
      await redactionActions.soumettre(id);
      notify(t("s3.red.submitted"));
    } catch (err) {
      fail(errorMessage(err));
    }
  }

  const exportPdf = (
    <button type="button" className={btn(space)} onClick={() => redactionApi.exportPdf(p).catch((e) => fail(errorMessage(e)))}>
      {t("s3.red.exportPdf")}
    </button>
  );
  // OC-12 C1 (D27) : réunions de la commission et procès-verbal (exigé avant la soumission).
  const lienCommission = (
    <Link className={btn(space)} to={`/pro/commission?plan=${p.id}`}>{t("com.openLink")}</Link>
  );
  // Raison traduite à partir de son code (français ou arabe) ; la phrase du serveur ne sert que de repli.
  const blocageCommission =
    p.etat === "en_redaction" ? texteBlocageCommission(i18n, p.commission_blocage_raison, p.commission_blocage ?? null) : null;
  const tableFiches = (
    <Panel title={t("s3.red.sheets")} flush>
      <div className="rc-table-wrap">
        <table className="rc-table s3-modules">
          <thead>
            <tr><th>{t("s3.rap.module")}</th><th>{t("s3.red.writer")}</th><th>{t("s3.red.state")}</th><th /></tr>
          </thead>
          <tbody>
            {p.fiches.map((f) => (
              <tr key={f.id}>
                <td><strong>{f.module_numero}.</strong> {lang === "ar" && f.module_nom_arabe ? f.module_nom_arabe : f.module_nom}</td>
                {/* Le PCF désigné et le vrai titre de l'autorité du module (en infobulle pendant le choix). */}
                <td title={f.autorite ? i18n.tc(f.autorite) : undefined}>
                  {p.peut_coordonner && f.etat !== "validee" ? (
                    <ChoixPcf ficheId={f.id} actuel={f.redacteur_id} futur={!!p.plan_futur} />
                  ) : (
                    // Ancien plan : le rédacteur avec le rôle qu'il avait à l'époque (OC-10, D15).
                    f.redacteur ? (
                      p.etat === "archive" && f.redacteur_libelle_epoque
                        ? `${f.redacteur} · ${f.redacteur_libelle_epoque}`
                        : nomEtTitre(i18n, f.redacteur, f.autorite)
                    ) : <span className="pro-sub">{t("s3.red.noWriter")}</span>
                  )}
                </td>
                <td>
                  <Badge tone={ETAT_FICHE_TONE[f.etat]}>{t(`s3.fiche.state.${f.etat}`)}</Badge>
                  {f.etat !== "a_remplir" && <small className="pro-sub"> {t("s3.red.agentsCount", { n: f.nb_agents })}</small>}
                </td>
                <td>
                  <button type="button" className={btn(space, p.peut_coordonner && f.etat === "remise" ? "primary" : "soft", true)}
                    onClick={() => setFiche(f.id)}>
                    {p.peut_coordonner && f.etat === "remise" ? t("s3.red.review") : t("s3.rap.open")}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );

  return (
    <>
      <Panel
        title={p.periode ? `${p.libelle} — ${libellePeriode(i18n, p.periode)}` : p.libelle}
        action={<Badge tone={ETAT_PLAN_TONE[p.etat]}>{t(`s3.red.state.${p.etat}`)}</Badge>}
      >
        <Stepper steps={etapes} current={etape} />

        {/* OC-10 : plan du prochain semestre (préparé pendant la fenêtre ; en vigueur le jour de la bascule). */}
        {p.plan_futur && p.periode && (
          <p className={`pro-banner ${p.etat === "approuve" ? "tone-success" : "tone-info"} is-compact`}>
            {t(p.etat === "approuve" ? "des.red.approuve" : "des.red.futur", {
              periode: libellePeriode(i18n, p.periode),
              date: jjmmaaaa(p.periode.debut),
            })}
          </p>
        )}

        {p.etat === "en_redaction" && (
          <div className="s3-progress">
            <Meter value={validees} max={Math.max(1, total)} tone={validees === total ? "success" : "warning"} />
            <span>
              {t("s3.red.progressFull", { v: validees, r: n("remise"), a: n("a_remplir") + n("a_corriger"), total })}
            </span>
          </div>
        )}
        {p.etat === "en_redaction" && p.motif_renvoi && (
          <p className="pro-banner tone-warning is-compact">{t("s3.red.returned", { motif: p.motif_renvoi })}</p>
        )}
        {/* Suite 6, tâche 44 : conseils de l'IA pour la rédaction du plan ORSEC (la PC propose, l'autorité décide). */}
        {p.etat === "en_redaction" && p.peut_coordonner && <ConseilsIA key={`cia-orsec-${p.id}`} planOrsecId={p.id} cas={["plan_orsec"]} />}
        {/* OC-12 C1 (D27) : pas de soumission sans procès-verbal clos de la commission (motif donné par le serveur). */}
        {blocageCommission && (
          <div className="pro-callout tone-warning" role="status">
            <strong>{t("com.blocked")}</strong>
            <p>{blocageCommission}</p>
            <p>
              <Link className="pro-link" to={`/pro/commission?plan=${p.id}`}>{t("com.redaction.open")}</Link>
            </p>
          </div>
        )}
        {p.etat === "soumis" && p.soumis_le && (
          <p className="pro-banner tone-info is-compact">{t("s3.red.waitingApproval", { date: formatDateTime(p.soumis_le, lang) })}</p>
        )}
        {p.etat === "vise_attente" && (
          <p className="pro-banner tone-info is-compact">
            {t("s3.red.waitingVisa", { n: p.arrete_numero ?? "—", who: p.decide_par ?? "", date: p.decide_le ? formatDateTime(p.decide_le, lang) : "" })}
          </p>
        )}
        {p.etat === "en_vigueur" && (
          <p className="pro-banner tone-success is-compact">
            {t("s3.red.inForce", { n: p.arrete_numero ?? "—", date: p.en_vigueur_le ? formatDateTime(p.en_vigueur_le, lang) : "" })}
          </p>
        )}
        {p.verrouille && p.etat !== "archive" && (
          <p className="pro-banner tone-neutral is-compact">
            {p.vise_le
              ? t("s3.red.lockedVisa", { who: p.decide_par ?? "", date: p.decide_le ? formatDateTime(p.decide_le, lang) : "",
                  wali: p.vise_par ?? "", visa: formatDateTime(p.vise_le, lang) })
              : t("s3.red.locked", { who: p.decide_par ?? "", date: p.decide_le ? formatDateTime(p.decide_le, lang) : "" })}
          </p>
        )}
        {p.etat === "en_vigueur" && p.revision_avant && (
          <div className="pro-callout">
            <p>
              {t("s3.red.revision", { date: formatDateTime(p.revision_avant, lang) })}
              {p.prochain_rappel && ` ${t("s3.red.nextReminder", { date: formatDateTime(p.prochain_rappel, lang) })}`}
            </p>
            {p.rapports && p.rapports.length > 0 ? (
              autorite ? (
                <details className="pro-plus">
                  <summary>{t("s3.red.reportsLinked", { n: p.rapports.length })}</summary>
                  {listeRapports}
                </details>
              ) : (
                <>
                  <p>{t("s3.red.reports", { n: p.rapports.length })}</p>
                  {listeRapports}
                </>
              )
            ) : (
              <p>{t("s3.red.noReports")}</p>
            )}
          </div>
        )}

        <div className="s3-actions">
          {p.peut_coordonner && (
            <>
              <button type="button" className={btn(space)} onClick={() => setDialog("relance")}>{t("s3.red.remind")}</button>
              {lienCommission}
              <button type="button" className={btn(space, "primary")}
                disabled={validees < total || echecs.length > 0 || blocageCommission !== null}
                title={validees < total ? t("s3.red.submitHint") : blocageCommission ?? undefined} onClick={() => void soumettre()}>
                {t("s3.red.submit")}
              </button>
              <RaisonBouton
                texte={validees < total ? t("s3.red.submitHint") : echecs.length > 0 ? t("s3.red.submitEchecs") : blocageCommission}
              />
            </>
          )}
          {p.peut_viser && (
            <button type="button" className={btn(space, "primary")} onClick={() => setDialog("viser")}>{t("s3.red.visa")}</button>
          )}
          {p.peut_approuver && (
            <>
              <button type="button" className={btn(space)} onClick={() => setDialog("renvoyer")}>{t("s3.red.sendBack")}</button>
              <button type="button" className={btn(space, "primary")} onClick={() => setDialog("approuver")}>{t("s3.red.approve")}</button>
            </>
          )}
          {p.etat !== "en_redaction" && !autorite && (
            <>
              {lienCommission}
              {exportPdf}
            </>
          )}
        </div>
        {/* Complément de la tâche 51 : scans des actes signés du dossier d'approbation, joints par l'autorité. */}
        {(p.peut_deposer_scan_acte || Object.keys(p.scans_actes ?? {}).length > 0) && <ActesSignes plan={p} />}
        {/* Pour l'autorité, l'export et la commission sont secondaires : la décision (approuver / renvoyer) reste seule
            en vue. */}
        {autorite && (
          <details className="pro-plus pro-plus--actions">
            <summary>{t("ux3.moreActions")}</summary>
            <div className="s3-actions">
              {lienCommission}
              {p.etat !== "en_redaction" && exportPdf}
            </div>
          </details>
        )}
      </Panel>

      {/* Suite 13, tâche 100 : zones à risque, historique et synthèse des risques, avant la soumission. */}
      {(p.peut_coordonner || p.peut_approuver) && <PreparationPlan key={`prep-${p.id}`} plan={p} />}

      {autorite ? (
        <details className="pro-plus">
          <summary>{t("s3.red.sheetsCount", { v: validees, total })}</summary>
          {tableFiches}
        </details>
      ) : tableFiches}

      {controles.data && p.etat === "en_redaction" && (
        <details className="s3-controls" open={validees === total}>
          <summary>
            {t("s3.red.checks")} — {echecs.length === 0 ? t("s3.red.checksOk") : t("s3.red.checksKo", { n: echecs.length })}
          </summary>
          <ul className="s3-checks">
            {controles.data.map((c) => (
              <li key={c.code} className={c.ok ? "is-ok" : c.bloquant ? "is-ko" : "is-warn"}>
                <span className="s3-checks__mark" aria-hidden="true">{c.ok ? "✓" : c.bloquant ? "✗" : "!"}</span>
                <span>
                  {/* Suite 5 : libellé traduit d'après le code du contrôle ; libellé du serveur pour un code inconnu. */}
                  {t(`cc.${c.code}`) === `cc.${c.code}` ? c.libelle : t(`cc.${c.code}`)}
                  {!c.ok && !c.bloquant && <small> ({t("s3.red.warning")})</small>}
                  {!c.ok && <small> — {(lang === "ar" && c.details_ar ? c.details_ar : c.details).slice(0, 3).join(lang === "ar" ? "؛ " : " ; ")}{c.nombre > 3 ? ` (+${c.nombre - 3})` : ""}</small>}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}

      {fiche && <FichePopup id={fiche} onClose={() => setFiche(null)} />}
      {dialog === "relance" && <RelanceDialog plan={p} onClose={() => setDialog(null)} />}
      {dialog === "approuver" && <ApprobationDialog plan={p} onClose={() => setDialog(null)} />}
      {dialog === "viser" && <VisaDialog plan={p} onConfirm={() => void viser()} onClose={() => setDialog(null)} />}
      {dialog === "renvoyer" && (
        <ReasonDialog
          title={t("s3.red.sendBack")}
          label={t("s3.red.sendBackLabel")}
          confirmLabel={t("s3.red.sendBack")}
          onConfirm={async (motif) => {
            await redactionActions.decider(p.id, false, undefined, motif);
            notify(t("s3.red.sentBack"));
          }}
          onClose={() => setDialog(null)}
        />
      )}
    </>
  );
}

function FichePopup({ id, onClose }: { id: number; onClose: () => void }) {
  const { t, tc } = useI18n();
  const { user } = useAuth();
  const coordonne = can(user, "plan_orsec:coordonner");
  const space = useSpace();
  const { notify, fail } = useToast();
  const fiche = useFiche(id);
  const [renvoi, setRenvoi] = useState(false);
  const f = fiche.data;

  return (
    <>
      <Drawer
        title={f ? `${t("s3.fiche.title", { n: f.module_numero })} — ${tc(f.module_nom)}` : t("s3.loading")}
        onClose={onClose}
        footer={
          (f?.peut_revoir || f?.peut_valider) && (
            <div className={`${space}-actions`}>
              {f.peut_revoir && <button type="button" className={btn(space)} onClick={() => setRenvoi(true)}>{t("s3.red.toFix")}</button>}
              {f.peut_valider && (
                <button
                  type="button"
                  className={btn(space, "primary")}
                  onClick={async () => {
                    try {
                      await redactionActions.revoir(f.id, true);
                      notify(t("s3.red.validated"));
                      onClose();
                    } catch (err) {
                      fail(errorMessage(err));
                    }
                  }}
                >
                  {t("s3.red.validate")}
                </button>
              )}
            </div>
          )
        }
      >
        {fiche.error && <p className="pro-banner tone-danger is-compact">{fiche.error}</p>}
        {f && coordonne && !f.peut_modifier && f.etat !== "validee" && (
          <p className="pro-banner tone-info is-compact">{t("s3.red.sgReadOnly")}</p>
        )}
        {f && <FicheVue key={`${f.id}-${f.etat}`} fiche={f} />}
      </Drawer>
      {renvoi && f && (
        <ReasonDialog
          title={t("s3.red.toFix")}
          label={t("s3.red.toFixLabel")}
          confirmLabel={t("s3.red.toFix")}
          onConfirm={async (commentaire) => {
            await redactionActions.revoir(f.id, false, commentaire);
            notify(t("s3.red.toFixDone"));
            onClose();
          }}
          onClose={() => setRenvoi(false)}
        />
      )}
    </>
  );
}

function RelanceDialog({ plan, onClose }: { plan: PlanOrsec; onClose: () => void }) {
  const i18n = useI18n();
  const { t } = i18n;
  const space = useSpace();
  const { notify } = useToast();
  const [message, setMessage] = useState(t("s3.red.remindDefault"));
  const [erreur, setErreur] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      const relancees = await redactionActions.relancer(plan.id, message);
      notify(t("s3.red.remindDone", { n: relancees.length }));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    }
  }

  return (
    <Drawer
      title={t("s3.red.remindTitle")}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="submit" form="relance-form" className={btn(space, "primary")}>{t("s3.red.remind")}</button>
        </div>
      }
    >
      <form id="relance-form" className="pro-form" onSubmit={submit}>
        <Field label={t("s3.red.remindLabel")} wide>
          <PhrasesRapides groupe="relanceFiches" value={message} onChange={setMessage} maxLength={1000} />
          <TexteDictable rows={4} maxLength={1000} value={message} onChange={setMessage} />
        </Field>
        <ul className="pro-list is-wide">
          {plan.fiches.filter((f) => f.etat === "a_remplir" || f.etat === "a_corriger").map((f) => (
            <li key={f.id}>M{f.module_numero} · {f.redacteur ? nomEtTitre(i18n, f.redacteur, f.autorite) : t("s3.red.noWriter")}</li>
          ))}
        </ul>
        {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
      </form>
    </Drawer>
  );
}

/** L5 : scan signé et cacheté (PDF, JPEG ou PNG, 10 Mo au plus), déposé tout de suite ; le serveur contrôle le type,
 *  le contenu, la taille et les droits. Un nouveau dépôt remplace l'ancien. */
function ScanSigne({ plan, quoi }: { plan: PlanOrsec; quoi: "plan" | "visa" }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { fail } = useToast();
  const [envoi, setEnvoi] = useState(false);
  const depose = quoi === "plan" ? plan.scan_plan : plan.scan_visa;
  const le = quoi === "plan" ? plan.scan_plan_le : plan.scan_visa_le;

  async function deposer(fichier: File | undefined) {
    if (!fichier) return;
    setEnvoi(true);
    try {
      await redactionActions.deposerScan(plan.id, quoi, fichier);
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <>
      <Field label={t(quoi === "plan" ? "l5.scan.plan" : "l5.scan.visa")} hint={t("l5.scan.hint")}>
        <input className="pro-input" type="file" accept="application/pdf,image/jpeg,image/png" disabled={envoi}
          onChange={(e) => {
            const fichier = e.target.files?.[0];
            e.target.value = ""; // le même fichier peut être choisi de nouveau après une erreur
            void deposer(fichier);
          }} />
      </Field>
      {depose && le && (
        <p className="pro-muted">
          {t("l5.scan.deposited", { date: formatDateTime(le, lang) })}{" "}
          <button type="button" className={btn(space, "soft", true)} onClick={() => void redactionApi.scan(plan, quoi)}>{t("l5.scan.open")}</button>
        </p>
      )}
    </>
  );
}

/** Complément de la tâche 51 : actes signés du dossier (délibération, arrêté de désignation des responsables des 13
 *  modules, arrêté d'approbation). Seule la délibération est obligatoire pour approuver (suite 13, tâche 100) ; l'autorité les joint du dépôt pour approbation jusqu'à l'archivage. */
function ActesSignes({ plan }: { plan: PlanOrsec }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { fail } = useToast();
  const [envoi, setEnvoi] = useState<ActeScan | null>(null);

  async function deposer(quoi: ActeScan, fichier: File | undefined) {
    if (!fichier) return;
    setEnvoi(quoi);
    try {
      await redactionActions.deposerScanActe(plan.id, quoi, fichier);
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setEnvoi(null);
    }
  }

  return (
    <details className="pro-plus">
      <summary>{t("s7.da.actes")} ({Object.keys(plan.scans_actes ?? {}).length}/{ACTES_SCAN.length})</summary>
      <p className="pro-sub">{t("s7.da.actesAide")}</p>
      {ACTES_SCAN.map((quoi) => {
        const le = plan.scans_actes?.[quoi];
        return (
          <div key={quoi}>
            {plan.peut_deposer_scan_acte && (
              <Field label={t(`s7.da.${quoi}`)}>
                <input className="pro-input" type="file" accept="application/pdf,image/jpeg,image/png" disabled={envoi !== null}
                  onChange={(e) => {
            const fichier = e.target.files?.[0];
            e.target.value = ""; // le même fichier peut être choisi de nouveau après une erreur
            void deposer(quoi, fichier);
          }} />
              </Field>
            )}
            {le && (
              <p className="pro-muted">
                {!plan.peut_deposer_scan_acte && <>{t(`s7.da.${quoi}`)} · </>}
                {t("l5.scan.deposited", { date: formatDateTime(le, lang) })}{" "}
                <button type="button" className={btn(space, "soft", true)} onClick={() => void redactionApi.scanActe(plan, quoi)}>
                  {t("l5.scan.open")}
                </button>
              </p>
            )}
          </div>
        );
      })}
    </details>
  );
}

/** Jour AAAA-MM-JJ à l'heure d'Alger (UTC+1, sans heure d'été). */
function jourAlger(d: Date): string {
  return new Date(d.getTime() + 3_600_000).toISOString().slice(0, 10);
}

/** Suite 13, tâche 100 : scan de la délibération, demandé au moment d'approuver (même dépôt que « Actes signés »). */
function ScanDeliberation({ plan }: { plan: PlanOrsec }) {
  const { t, lang } = useI18n();
  const { fail } = useToast();
  const [envoi, setEnvoi] = useState(false);
  const le = plan.scans_actes?.deliberation;

  async function deposer(fichier: File | undefined) {
    if (!fichier) return;
    setEnvoi(true);
    try {
      await redactionActions.deposerScanActe(plan.id, "deliberation", fichier);
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <>
      <Field label={t("s13.prep.deliberationScan")} hint={t("l5.scan.hint")}>
        <input className="pro-input" type="file" accept="application/pdf,image/jpeg,image/png" disabled={envoi}
          onChange={(e) => {
            const fichier = e.target.files?.[0];
            e.target.value = ""; // le même fichier peut être choisi de nouveau après une erreur
            void deposer(fichier);
          }} />
      </Field>
      {le && <p className="pro-muted">{t("l5.scan.deposited", { date: formatDateTime(le, lang) })}</p>}
    </>
  );
}

function ApprobationDialog({ plan, onClose }: { plan: PlanOrsec; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const { data } = usePlanOrsec(plan.id);
  const courant = data ?? plan;
  const [arrete, setArrete] = useState("");
  const [deliberation, setDeliberation] = useState("");
  const [dateDeliberation, setDateDeliberation] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [aujourdhui] = useState(() => jourAlger(new Date()));
  // Suite 13, tâche 100 : l'assemblée délibère sur cette version du plan, donc pas avant son ouverture (même jour que
  // le serveur : heure d'Alger).
  const ouverture = jourAlger(new Date(plan.ouvert_le));

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!courant.scan_plan) {
      setErreur(t("l5.scan.required"));
      return;
    }
    // Suite 13, tâche 100 : la délibération elle-même est jointe.
    if (!courant.scans_actes?.deliberation) {
      setErreur(t("s13.prep.deliberationManque"));
      return;
    }
    try {
      await redactionActions.decider(plan.id, true, arrete, undefined, { numero: deliberation, date: dateDeliberation });
      notify(t("s3.red.approved"));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    }
  }

  return (
    <Drawer
      title={`${t("s3.red.approve")} — ${plan.libelle}`}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="submit" form="approbation-form" className={btn(space, "primary")}>{t("s3.red.approve")}</button>
        </div>
      }
    >
      <form id="approbation-form" className="pro-form" onSubmit={submit}>
        <Field label={t(plan.niveau === "commune" ? "l5.deliberation.numeroApc" : "l5.deliberation.numeroApw")}>
          <input className="pro-input" required maxLength={40} value={deliberation} onChange={(e) => setDeliberation(e.target.value)} placeholder="07/2026" autoFocus />
        </Field>
        <Field label={t("l5.deliberation.date")} hint={t("s13.prep.deliberationDate", { date: jjmmaaaa(ouverture) })}>
          <input className="pro-input" type="date" required min={ouverture} max={aujourdhui} value={dateDeliberation} onChange={(e) => setDateDeliberation(e.target.value)} />
        </Field>
        <Field label={t("s3.red.decreeNumber")}>
          <input className="pro-input" required maxLength={40} value={arrete} onChange={(e) => setArrete(e.target.value)} placeholder="07/2026" />
        </Field>
        <ScanDeliberation plan={courant} />
        <ScanSigne plan={courant} quoi="plan" />
        {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
      </form>
    </Drawer>
  );
}

/** L5 : le wali dépose le scan du plan visé, signé et cacheté, puis vise. */
function VisaDialog({ plan, onConfirm, onClose }: { plan: PlanOrsec; onConfirm: () => void; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { data } = usePlanOrsec(plan.id);
  const courant = data ?? plan;
  return (
    <Drawer
      title={`${t("s3.red.visa")} — ${plan.libelle}`}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="button" className={btn(space, "primary")} disabled={!courant.scan_visa} onClick={onConfirm}>{t("s3.red.visa")}</button>
        </div>
      }
    >
      <div className="pro-form">
        {courant.deliberation_numero && courant.deliberation_date && (
          <p className="pro-muted">{t("l5.deliberation.recap", { numero: courant.deliberation_numero, date: jjmmaaaa(courant.deliberation_date) })}</p>
        )}
        <ScanSigne plan={courant} quoi="visa" />
        {!courant.scan_visa && <p className="pro-banner tone-warning is-compact is-wide">{t("l5.scan.visaRequired")}</p>}
      </div>
    </Drawer>
  );
}

/** Le secrétaire général désigne le directeur (PCF) qui remplit la fiche du module ; il est notifié. */
function ChoixPcf({ ficheId, actuel, futur }: { ficheId: number; actuel: number | null; futur: boolean }) {
  const { t } = useI18n();
  const { notify, fail } = useToast();
  const [candidats, setCandidats] = useState<{ id: number; nom_complet: string }[] | null>(null);
  useEffect(() => {
    redactionApi.pcf(ficheId).then(setCandidats, () => setCandidats([]));
  }, [ficheId]);
  if (candidats === null) return <span className="pro-sub">…</span>;
  // OC-10 : le directeur n'est plus créé par l'administrateur, il se désigne dans l'écran Désignations (même semestre).
  if (candidats.length === 0) {
    return (
      <span className="pro-sub">
        {t("s3.red.noPcf")}{" "}
        <Link className="pro-link" to={`/pro/designations?periode=${futur ? "prochaine" : "en_cours"}`}>{t("s3.red.noPcfLink")}</Link>
      </span>
    );
  }
  return (
    <select
      className="pro-input s3-select"
      aria-label={t("s3.red.writer")}
      value={actuel ?? ""}
      onChange={async (e) => {
        const id = Number(e.target.value);
        if (!id) return;
        try {
          await redactionActions.designer(ficheId, id);
          notify(t("s3.red.designated"));
        } catch (err) {
          fail(errorMessage(err));
        }
      }}
    >
      <option value="">{t("s3.red.choosePcf")}</option>
      {candidats.map((c) => (
        <option key={c.id} value={c.id}>{c.nom_complet}</option>
      ))}
    </select>
  );
}
