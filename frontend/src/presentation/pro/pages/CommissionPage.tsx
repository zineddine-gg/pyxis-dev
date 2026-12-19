// Commission du plan ORSEC (OC-12 C1, D27), en étapes :
// 1. le secrétaire général convoque la commission : date et heure, lieu (lieux proposés ou dictée), ordre du jour
//    (points prédéfinis, précision dictée) ; chaque directeur désigné d'un module du territoire est prévenu ; en ouvrant
//    la convocation, il en accuse réception (ou par « J'ai pris connaissance ») ;
// 2. pointage : chaque directeur clique « Je suis présent », de 30 minutes avant l'heure de la réunion jusqu'à la
//    clôture ; le secrétaire général voit présents et absents en direct (rechargement toutes les 10 secondes) ;
// 3. chaque module présent dépose ses remarques (phrases proposées, dictée, fiche du plan visée au choix) ;
// 4. le secrétariat (module 1, Protection civile, art. 8) rédige le brouillon du procès-verbal (phrases proposées,
//    dictée) et peut pointer un directeur présent ; le secrétaire général le relit, le corrige et le clôt à partir de
//    l'heure de la réunion, ou annule la réunion (motif proposé, précision dictée) ;
// 5. le plan n'est soumis qu'avec un procès-verbal clos pour sa version (le serveur le vérifie).
// Aucun vote ni position « d'accord / pas d'accord » : aucun texte ne le prévoit. Le secrétaire général, les directeurs
// du territoire, le président de l'APC et le wali lisent les réunions et le procès-verbal. Une notification de la
// commission ouvre l'écran sur sa réunion (?reunion=), un lien de la rédaction sur son plan (?plan=).

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { commissionActions, useCommission, usePlanDeReunion, usePlansCommission } from "../../../application/commission";
import { useI18n } from "../../../application/i18n";
import { errorMessage } from "../../../application/useAsync";
import { can } from "../../../domain/auth";
import {
  LIEU_MAX,
  LIEU_MIN,
  MOTIF_MAX,
  MOTIF_MIN,
  MOTIFS_ANNULATION,
  PHRASES_PV,
  POINT_AUTRE,
  PRECISION_ODJ_MAX,
  REMARQUE_MAX,
  REMARQUE_MIN,
  TEXTE_PV_MAX,
  TEXTE_PV_MIN,
  ajouterPhrase,
  parModule,
  texteValide,
  type Commission,
  type EtatReunion,
  type FicheCommission,
  type ModuleCommission,
  type MotifAnnulation,
  type PlanCommission,
  type PointOrdreDuJour,
  type ProcesVerbal,
  type Remarque,
  type Reunion,
} from "../../../domain/commission";
import TexteDictable from "../../components/TexteDictable";
import { formatDateTime } from "../../format";
import { texteBlocageCommission } from "../commissionLibelles";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Dl, Drawer, Empty, Field, PageHead, Panel, type Tone } from "../ui";
import { useConfirmer } from "../useConfirmer";

const ETAT_REUNION_TONE: Record<EtatReunion, Tone> = {
  convoquee: "warning",
  pv_clos: "success",
  annulee: "neutral",
};

/** Lieux proposés à la convocation (libellés dans i18n) ; le lieu reste modifiable et dictable. */
const LIEUX = ["apc", "wilaya", "pc", "daira"] as const;
/** Débuts de remarque proposés (libellés dans i18n), ajoutés au texte d'un clic. */
const PHRASES_REMARQUE = ["moyens", "effectifs", "numeros", "missions", "coordination", "fiche"] as const;

type T = (key: string, vars?: Record<string, string | number>) => string;
/** Nom d'un module dans la langue de l'écran (nom arabe renvoyé par le serveur). */
type NomModule = (m: ModuleCommission) => string;

/** Libellé traduit d'un point de l'ordre du jour (à défaut, celui du serveur). */
function libellePoint(t: T, code: string, points: PointOrdreDuJour[]): string {
  const cle = `com.odj.${code}`;
  const traduit = t(cle);
  return traduit !== cle ? traduit : points.find((p) => p.code === code)?.libelle ?? code;
}

export default function CommissionPage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const plans = usePlansCommission(user ?? null);
  const liste = plans.data ?? [];
  const planDemande = Number(params.get("plan")) || null;
  const reunionDemandee = Number(params.get("reunion")) || null;
  // Lien d'une notification : seul l'identifiant de la réunion est connu, on cherche son plan.
  const cle = liste.map((p) => p.id).join(",");
  const recherche = usePlanDeReunion(planDemande ? null : reunionDemandee, liste.map((p) => p.id));
  const rechercheFinie = !!plans.data && !recherche.loading && recherche.data?.cle === cle;
  const enRecherche = !planDemande && !!reunionDemandee && !rechercheFinie && !plans.error;
  const introuvable = !planDemande && !!reunionDemandee && rechercheFinie && recherche.data?.planId === null;
  const planId = planDemande ?? recherche.data?.planId ?? (enRecherche ? null : liste[0]?.id ?? null);
  const plan = liste.find((p) => p.id === planId) ?? null;
  const territoire = plan?.territoire ?? user?.territoire_nom ?? "";

  return (
    <div className="rc-page">
      <PageHead
        title={territoire ? t("com.titleOf", { t: territoire }) : t("com.title")}
        lead={t("com.lead")}
        leadPlus={<p>{t("com.leadPlus")}</p>}
      />
      {plans.error && <p className="pro-banner tone-danger is-compact">{plans.error}</p>}
      {plans.data && liste.length === 0 && <Empty>{t("com.noPlan")}</Empty>}
      {introuvable && <p className="pro-banner tone-warning is-compact">{t("com.notFound")}</p>}
      {enRecherche && <p className="pro-sub">{t("s3.loading")}</p>}
      {liste.length > 1 && planId !== null && (
        <div className="pro-form">
          <Field label={t("com.plan")}>
            <select className="pro-input" value={planId} onChange={(e) => setParams({ plan: e.target.value })}>
              {liste.map((p) => (
                <option key={p.id} value={p.id}>{libellePlan(t, p)}</option>
              ))}
            </select>
          </Field>
        </div>
      )}
      {planId !== null && <CommissionDuPlan key={planId} planId={planId} focus={reunionDemandee} />}
    </div>
  );
}

function libellePlan(t: T, p: PlanCommission): string {
  const etat = t(`s3.red.state.${p.etat}`);
  const version = p.version !== null ? ` · ${t("com.planVersion", { v: p.version })}` : "";
  return `${p.territoire ?? p.libelle}${version} · ${etat}`;
}

function CommissionDuPlan({ planId, focus }: { planId: number; focus: number | null }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { user } = useAuth();
  const commission = useCommission(planId);
  const [convoquer, setConvoquer] = useState(false);
  const c = commission.data;
  // Une erreur de rechargement (suivi en direct) ne fait pas disparaître l'écran ni les saisies en cours.
  if (!c) return commission.error ? <p className="pro-banner tone-danger is-compact">{commission.error}</p> : null;

  const nom: NomModule = (m) => (lang === "ar" && m.module_nom_arabe) || m.module_nom;
  const sg = can(user, "plan_orsec:coordonner");
  const reunions = [...c.reunions].sort((a, b) => b.numero - a.numero);
  // En vue : la réunion demandée (notification), sinon celle qui est ouverte, sinon la dernière.
  const principale =
    reunions.find((r) => r.id === focus) ?? reunions.find((r) => r.etat === "convoquee") ?? reunions[0] ?? null;
  const autres = reunions.filter((r) => r !== principale);

  return (
    <>
      {commission.error && <p className="pro-banner tone-warning is-compact">{commission.error}</p>}
      {c.plan_etat === "en_redaction" &&
        (c.blocage ? (
          <div className="pro-callout tone-warning" role="status">
            <strong>{t("com.blocked")}</strong>
            <p>{texteBlocageCommission({ t, lang }, c.blocage_raison, c.blocage)}</p>
          </div>
        ) : (
          <p className="pro-banner tone-success is-compact" role="status">
            {t("com.free")}{" "}
            {sg && <Link className="pro-link" to={`/pro/redaction?id=${planId}`}>{t("s3.red.title")}</Link>}
          </p>
        ))}
      {c.peut_convoquer && (
        <div className="s3-actions">
          <button type="button" className={btn(space, "primary")} onClick={() => setConvoquer(true)}>{t("com.convene")}</button>
        </div>
      )}
      {reunions.length === 0 && <Empty>{t("com.empty")}</Empty>}
      {principale && <ReunionVue key={principale.id} reunion={principale} commission={c} nom={nom} sg={sg} />}
      {autres.length > 0 && (
        <details className="pro-plus">
          <summary>{t("com.previous", { n: autres.length })}</summary>
          {autres.map((r) => (
            <ReunionVue key={r.id} reunion={r} commission={c} nom={nom} sg={sg} />
          ))}
        </details>
      )}
      {convoquer && <ConvocationDialog commission={c} onClose={() => setConvoquer(false)} />}
    </>
  );
}

type VueProps = { reunion: Reunion; commission: Commission; nom: NomModule; sg: boolean };

function ReunionVue({ reunion: r, commission: c, nom, sg }: VueProps) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const [annuler, setAnnuler] = useState(false);
  const [reconvoquer, setReconvoquer] = useState(false);
  const ouverte = r.etat === "convoquee";
  const points = r.points_odj.length > 0
    ? r.points_odj.map((code) => libellePoint(t, code, c.points_odj)).join(" ; ") + (r.precision_odj ? `. ${r.precision_odj}` : "")
    : r.ordre_du_jour;

  return (
    <Panel
      title={`${t("com.meeting", { n: r.numero })} — ${formatDateTime(r.date_reunion, lang)}`}
      action={<Badge tone={ETAT_REUNION_TONE[r.etat]}>{t(`com.state.${r.etat}`)}</Badge>}
    >
      <Dl
        items={[
          [t("com.place"), r.lieu],
          [t("com.agenda"), points],
          [t("com.convenedBy"), `${r.convoquee_par} · ${formatDateTime(r.convoquee_le, lang)}`],
          ...(ouverte ? [[t("com.checkInFrom"), formatDateTime(r.pointage_des, lang)] as [string, string]] : []),
        ]}
      />
      {r.etat === "annulee" && r.motif_annulation && (
        <p className="pro-banner tone-info is-compact">{t("com.cancelReason")} : {r.motif_annulation}</p>
      )}
      {r.mon_module_id !== null && ouverte && <MaConvocation reunion={r} commission={c} />}
      {ouverte && <Presences reunion={r} nom={nom} fiches={c.fiches} />}
      {ouverte && <Remarques reunion={r} remarques={r.remarques} nom={nom} />}
      {ouverte && r.peut_rediger_pv && !sg && <RedactionPv key={`s${r.id}`} reunion={r} mode="secretariat" />}
      {ouverte && sg && (
        <>
          {r.absents.length > 0 && (
            <p className="pro-banner tone-warning is-compact">
              {t("com.absentsBlock", { liste: r.absents.map((n) => t("com.moduleN", { n })).join(", ") })}
            </p>
          )}
          <RedactionPv key={`g${r.id}`} reunion={r} mode="sg" />
          <div className="s3-actions">
            {r.peut_reconvoquer && (
              <button type="button" className={btn(space)} onClick={() => setReconvoquer(true)}>{t("com.reconvene")}</button>
            )}
            {r.peut_annuler && (
              <button type="button" className={btn(space)} onClick={() => setAnnuler(true)}>{t("com.cancel")}</button>
            )}
          </div>
        </>
      )}
      {r.etat === "pv_clos" && r.pv && <ProcesVerbalVue pv={r.pv} points={c.points_odj} nom={nom} />}
      {annuler && <AnnulationDialog reunion={r} onClose={() => setAnnuler(false)} />}
      {reconvoquer && <ReconvocationDialog reunion={r} onClose={() => setReconvoquer(false)} />}
    </Panel>
  );
}

/** Ce que voit le directeur d'un module : accusé de lecture (automatique à l'ouverture), pointage, ses remarques. */
function MaConvocation({ reunion: r, commission: c }: { reunion: Reunion; commission: Commission }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState(false);
  const lectureEnvoyee = useRef(false);
  const mienne = r.convocations.find((x) => x.module_id === r.mon_module_id) ?? null;

  // La convocation est ouverte à l'écran : accusé de lecture envoyé une fois.
  useEffect(() => {
    if (!r.peut_accuser_lecture || lectureEnvoyee.current) return;
    lectureEnvoyee.current = true;
    commissionActions.lecture(r.plan_id, r.id).catch(() => {
      lectureEnvoyee.current = false;
    });
  }, [r.peut_accuser_lecture, r.plan_id, r.id]);

  async function agir(action: () => Promise<unknown>, message: string) {
    setPending(true);
    try {
      await action();
      notify(message);
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="pro-callout">
      <strong>{t("com.myConvocation", { n: mienne?.module_numero ?? "—" })}</strong>
      <p>
        {mienne?.lue_le ? t("com.readOn", { date: formatDateTime(mienne.lue_le, lang) }) : t("com.notReadYet")}
        {" · "}
        {mienne?.present_le ? t("com.presentAt", { date: formatDateTime(mienne.present_le, lang) }) : t("com.notCheckedIn")}
      </p>
      <div className="s3-actions">
        {r.peut_accuser_lecture && (
          <button type="button" className={btn(space)} disabled={pending}
            onClick={() => void agir(() => commissionActions.lecture(r.plan_id, r.id), t("com.readSaved"))}>
            {t("com.acknowledge")}
          </button>
        )}
        {!r.je_suis_present && (
          <button type="button" className={btn(space, "primary")} disabled={pending || !r.peut_pointer}
            onClick={() => void agir(() => commissionActions.presence(r.plan_id, r.id), t("com.checkedIn"))}>
            {t("com.checkIn")}
          </button>
        )}
      </div>
      {!r.je_suis_present && !r.pointage_ouvert && (
        <p className="pro-sub">{t("com.checkInHint", { date: formatDateTime(r.pointage_des, lang) })}</p>
      )}
      {r.peut_remarquer ? (
        <RemarqueForm reunion={r} commission={c} />
      ) : (
        !r.je_suis_present && <p className="pro-sub">{t("com.remarkAfterCheckIn")}</p>
      )}
    </div>
  );
}

/** Remarque d'un module présent : phrases proposées, dictée, fiche du plan visée (liste des fiches). */
function RemarqueForm({ reunion: r, commission: c }: { reunion: Reunion; commission: Commission }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [texte, setTexte] = useState("");
  const [fiche, setFiche] = useState<number | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!texteValide(texte, REMARQUE_MIN, REMARQUE_MAX)) {
      setErreur(t("com.fieldLength", { champ: t("com.remark"), min: REMARQUE_MIN }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await commissionActions.remarque(r.plan_id, r.id, { texte: texte.trim(), fiche_id: fiche });
      notify(t("com.remarkSaved"));
      setTexte("");
      setFiche(null);
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form" onSubmit={submit}>
      <Field label={t("com.remarkSheet")}>
        <select className="pro-input" value={fiche ?? ""} onChange={(e) => setFiche(Number(e.target.value) || null)}>
          <option value="">{t("com.remarkGeneral")}</option>
          {c.fiches.map((f) => (
            <option key={f.id} value={f.id}>
              {t("com.sheetOf", { n: f.module_numero })} — {(lang === "ar" && f.module_nom_arabe) || f.module_nom}
            </option>
          ))}
        </select>
      </Field>
      <div className="is-wide">
        <p className="pro-field__label">{t("com.phrasesHint")}</p>
        <div className="renfort-suggestions">
          {PHRASES_REMARQUE.map((code) => (
            <button key={code} type="button" onClick={() => setTexte((v) => ajouterPhrase(v, t(`com.remarkPhrase.${code}`)))}>
              <span>{t(`com.remarkPhrase.${code}`)}</span>
            </button>
          ))}
        </div>
      </div>
      <Field label={t("com.remark")} hint={t("com.remarkHint", { min: REMARQUE_MIN })} wide>
        <TexteDictable rows={3} maxLength={REMARQUE_MAX} value={texte} onChange={setTexte} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending}>{t("com.addRemark")}</button>
      </div>
    </form>
  );
}

/** Convocations des modules : directeur prévenu, lecture, présence (en direct pendant la réunion). */
function Presences({ reunion: r, nom, fiches }: { reunion: Reunion; nom: NomModule; fiches: FicheCommission[] }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState<number | null>(null);

  // Le secrétariat (Protection civile, art. 8) tient les présences : il pointe un directeur présent dans la salle.
  async function pointerPour(moduleId: number, numero: number) {
    const fiche = fiches.find((f) => f.module_id === moduleId);
    if (!fiche) return;
    setPending(moduleId);
    try {
      await commissionActions.pointerPour(r.plan_id, r.id, fiche.id);
      notify(t("com.checkedInFor", { n: numero }));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(null);
    }
  }

  return (
    <>
      <h3>{t("com.attendance", { n: r.presents, total: r.convocations.length })}</h3>
      <p className="pro-sub">{t("com.secretariatIs", { qui: r.secretariat })}</p>
      <div className="rc-table-wrap">
        <table className="rc-table">
          <thead>
            <tr>
              <th>{t("com.module")}</th>
              <th>{t("com.director")}</th>
              <th>{t("com.convocation")}</th>
              <th>{t("com.presence")}</th>
            </tr>
          </thead>
          <tbody>
            {r.convocations.map((cv) => (
              <tr key={cv.module_id}>
                <td><strong>{cv.module_numero}.</strong> {nom(cv)}</td>
                <td>{cv.directeur ?? <span className="pro-sub">{t("com.noDirector")}</span>}</td>
                <td>
                  {!cv.convoque && !cv.lue_le ? (
                    <Badge tone="neutral">{t("com.notConvened")}</Badge>
                  ) : cv.lue_le ? (
                    <Badge tone="info">{t("com.read", { date: formatDateTime(cv.lue_le, lang) })}</Badge>
                  ) : (
                    <Badge tone="warning">{t("com.received")}</Badge>
                  )}
                </td>
                <td>
                  {cv.present_le ? (
                    <Badge tone="success">{t("com.present", { date: formatDateTime(cv.present_le, lang) })}</Badge>
                  ) : (
                    <>
                      <Badge tone="neutral">{t("com.absent")}</Badge>
                      {r.peut_pointer_pour && cv.convoque && (
                        <>
                          {" "}
                          <button type="button" className={btn(space, undefined, true)} disabled={pending !== null}
                            onClick={() => void pointerPour(cv.module_id, cv.module_numero)}>
                            {t("com.checkInFor")}
                          </button>
                        </>
                      )}
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** Remarques des modules présents, regroupées par module ; le module qui l'a déposée la retire avant la clôture. */
function Remarques({ reunion: r, remarques, nom }: { reunion: Reunion; remarques: Remarque[]; nom: NomModule }) {
  const confirmer = useConfirmer();
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();

  async function retirer(id: number) {
    if (!(await confirmer(t("com.removeRemarkConfirm")))) return;
    try {
      await commissionActions.retirerRemarque(r.plan_id, r.id, id);
      notify(t("com.remarkRemoved"));
    } catch (err) {
      fail(errorMessage(err));
    }
  }

  return (
    <>
      <h3>{t("com.remarks", { n: remarques.length })}</h3>
      {remarques.length === 0 ? (
        <p className="pro-sub">{t("com.noRemarks")}</p>
      ) : (
        parModule(remarques).map(({ module, lignes }) => (
          <div key={module.module_id}>
            <h4>{module.module_numero}. {nom(module)}</h4>
            <ul className="pro-list is-wide">
              {lignes.map((m) => (
                <li key={m.id}>
                  {m.fiche_module_numero !== null && <strong>{t("com.sheetOf", { n: m.fiche_module_numero })} : </strong>}
                  {m.texte}
                  <small className="pro-sub"> — {m.auteur}, {formatDateTime(m.creee_le, lang)}</small>
                  {m.peut_retirer && (
                    <>
                      {" "}
                      <button type="button" className={btn(space, undefined, true)} onClick={() => void retirer(m.id)}>
                        {t("com.removeRemark")}
                      </button>
                    </>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))
      )}
    </>
  );
}

/** Texte du procès-verbal (décret 19-59, art. 8 ; OC-15). Mode « secretariat » : le directeur du module 1 (Protection
 * civile) rédige et enregistre le brouillon (phrases proposées, dictée). Mode « sg » : le secrétaire général relit le
 * brouillon, le corrige au besoin et clôt le PV. */
function RedactionPv({ reunion: r, mode }: { reunion: Reunion; mode: "secretariat" | "sg" }) {
  const confirmer = useConfirmer();
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const brouillon = r.texte_pv ?? "";
  const [texte, setTexte] = useState(brouillon);
  // Dernière version du brouillon reçue du serveur : si le secrétariat la change pendant que l'écran est ouvert,
  // le texte suit tant qu'on ne l'a pas retouché ; sinon on prévient avant de clore (pas de perte silencieuse).
  const [vu, setVu] = useState(brouillon);
  const [brouillonChange, setBrouillonChange] = useState(false);
  if (brouillon !== vu) {
    setVu(brouillon);
    if (texte === vu) setTexte(brouillon);
    else setBrouillonChange(true);
  }
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const modifie = texte.trim() !== brouillon.trim();

  async function enregistrer() {
    setPending(true);
    setErreur(null);
    try {
      await commissionActions.textePv(r.plan_id, r.id, texte.trim());
      notify(t("com.draftSaved"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  async function cloturer() {
    if (!texteValide(texte, TEXTE_PV_MIN, TEXTE_PV_MAX)) {
      setErreur(t("com.fieldLength", { champ: t("com.pvText"), min: TEXTE_PV_MIN }));
      return;
    }
    if (brouillonChange && modifie && !(await confirmer(t("com.draftChangedConfirm")))) return;
    if (!(await confirmer(t("com.closeConfirm")))) return;
    setPending(true);
    setErreur(null);
    try {
      await commissionActions.cloturer(r.plan_id, r.id, texte.trim());
      notify(t("com.closed"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="pro-callout" aria-label={t("com.pvText")}>
      <h3>{t("com.pvText")}</h3>
      <p className="pro-sub">
        {mode === "secretariat" ? t("com.secretariatDraft") : r.texte_pv ? t("com.sgReview") : t("com.noDraftYet")}
      </p>
      {mode === "sg" && brouillonChange && modifie && (
        <p className="pro-banner tone-warning is-compact">{t("com.draftChanged")}</p>
      )}
      <p className="pro-field__label">{t("com.phrasesHint")}</p>
      <div className="renfort-suggestions">
        {PHRASES_PV.map((code) => (
          <button key={code} type="button" onClick={() => setTexte((v) => ajouterPhrase(v, t(`com.pvPhrase.${code}`)))}>
            <span>{t(`com.pvPhrase.${code}`)}</span>
          </button>
        ))}
      </div>
      <div className="pro-form">
        <Field label={t("com.pvText")} hint={t("com.pvTextHint", { min: TEXTE_PV_MIN })} wide>
          <TexteDictable rows={6} maxLength={TEXTE_PV_MAX} value={texte} onChange={setTexte} />
        </Field>
      </div>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
      <div className="s3-actions">
        {mode === "secretariat" && (
          <button type="button" className={btn(space, "primary")} disabled={pending || !modifie} onClick={() => void enregistrer()}>
            {t("com.saveDraft")}
          </button>
        )}
        {mode === "sg" && r.texte_pv && modifie && (
          <button type="button" className={btn(space)} disabled={pending} onClick={() => { setTexte(brouillon); setBrouillonChange(false); }}>
            {t("com.takeDraft")}
          </button>
        )}
        {mode === "sg" && (
          <button type="button" className={btn(space, "primary")} disabled={pending || !r.peut_cloturer} onClick={() => void cloturer()}>
            {t("com.close")}
          </button>
        )}
      </div>
      {mode === "sg" && !r.peut_cloturer && (
        <p className="pro-sub">
          {r.absents.length > 0 ? t("com.closeHintAll") : t("com.closeHintTime", { date: formatDateTime(r.date_reunion, lang) })}
        </p>
      )}
    </section>
  );
}

/** Procès-verbal clos : tel que figé à la clôture (base légale renvoyée par le serveur). */
function ProcesVerbalVue({ pv, points, nom }: { pv: ProcesVerbal; points: PointOrdreDuJour[]; nom: NomModule }) {
  const { t, lang } = useI18n();
  const presents = pv.presents ?? [];
  const absents = pv.absents ?? [];
  const remarques = pv.remarques ?? [];
  const odj = pv.points_odj && pv.points_odj.length > 0
    ? pv.points_odj.map((code) => libellePoint(t, code, points)).join(" ; ") + (pv.precision_odj ? `. ${pv.precision_odj}` : "")
    : pv.ordre_du_jour;
  return (
    <section className="pro-callout" aria-label={t("com.pv")}>
      <h3>{t("com.pv")}</h3>
      <Dl
        items={[
          [t("com.pv.plan"), `${pv.plan} — ${t("com.planVersion", { v: pv.version })} (${pv.plan_reference})`],
          [t("com.pv.president"), pv.president],
          [t("com.pv.secretariat"), pv.secretariat],
          [t("com.pv.date"), pv.date_reunion ? formatDateTime(pv.date_reunion, lang) : "—"],
          [t("com.pv.place"), pv.lieu],
          [t("com.pv.agenda"), odj],
        ]}
      />
      <h4>{t("com.pv.present", { n: presents.length })}</h4>
      {presents.length === 0 ? (
        <p>{t("com.pv.none")}</p>
      ) : (
        <ul className="pro-list is-wide">
          {presents.map((m) => (
            <li key={m.module_id}>
              <strong>{m.module_numero}.</strong> {nom(m)}
              {m.directeur && ` — ${m.directeur}`}
              {m.present_le && ` (${formatDateTime(m.present_le, lang)})`}
            </li>
          ))}
        </ul>
      )}
      <h4>{t("com.pv.absent", { n: absents.length })}</h4>
      <p>
        {absents.length === 0
          ? t("com.pv.none")
          : absents.map((m) => `${m.module_numero}. ${nom(m)}${m.convocation_lue ? ` (${t("com.pv.readNotPresent")})` : ""}`).join(" ; ")}
      </p>
      <h4>{t("com.pv.remarks", { n: remarques.length })}</h4>
      {remarques.length === 0 ? (
        <p>{t("com.pv.none")}</p>
      ) : (
        parModule(remarques).map(({ module, lignes }) => (
          <div key={module.module_id}>
            <strong>{module.module_numero}. {nom(module)}</strong>
            <ul className="pro-list is-wide">
              {lignes.map((m) => (
                <li key={m.id}>
                  {m.fiche_module_numero !== null && `${t("com.sheetOf", { n: m.fiche_module_numero })} : `}
                  {m.texte}
                </li>
              ))}
            </ul>
          </div>
        ))
      )}
      <h4>{t("com.pvText")}</h4>
      <p style={{ whiteSpace: "pre-line" }}>{pv.texte || t("com.pv.none")}</p>
      {pv.clos_par && pv.clos_le && <p>{t("com.pv.closedBy", { who: pv.clos_par, date: formatDateTime(pv.clos_le, lang) })}</p>}
      <p className="pro-sub">
        <strong>{t("com.pv.legal")} :</strong> {pv.base_legale}
      </p>
    </section>
  );
}

/** Annulation par le secrétaire général : motif proposé, précision dictée (obligatoire pour « autre »). */
function AnnulationDialog({ reunion: r, onClose }: { reunion: Reunion; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [motif, setMotif] = useState<MotifAnnulation | null>(null);
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!motif) {
      setErreur(t("com.cancelChoose"));
      return;
    }
    if (motif === "autre" && !texteValide(precision, MOTIF_MIN, MOTIF_MAX)) {
      setErreur(t("com.fieldLength", { champ: t("com.precision"), min: MOTIF_MIN }));
      return;
    }
    const libelle = t(`com.cancelMotif.${motif}`);
    const texte = precision.trim() ? `${libelle} : ${precision.trim()}` : libelle;
    setPending(true);
    setErreur(null);
    try {
      await commissionActions.annuler(r.plan_id, r.id, texte.slice(0, MOTIF_MAX));
      notify(t("com.cancelled"));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={`${t("com.cancel")} — ${t("com.meeting", { n: r.numero })}`}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="submit" form="annulation-form" className={btn(space, "danger")} disabled={pending}>{t("com.cancel")}</button>
        </div>
      }
    >
      <form id="annulation-form" className="pro-form" onSubmit={submit}>
        <div className="pro-choice-grid is-wide" role="radiogroup" aria-label={t("com.cancelReason")}>
          {MOTIFS_ANNULATION.map((code) => (
            <label key={code} className={`pro-choice${motif === code ? " is-active" : ""}`}>
              <input type="radio" name="com-annulation" checked={motif === code} onChange={() => setMotif(code)} />
              <span>{t(`com.cancelMotif.${code}`)}</span>
            </label>
          ))}
        </div>
        <Field label={t("com.precision")} hint={motif === "autre" ? t("com.precisionRequired", { min: MOTIF_MIN }) : t("com.optional")} wide>
          <TexteDictable rows={3} maxLength={MOTIF_MAX} value={precision} onChange={setPrecision} />
        </Field>
        {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
      </form>
    </Drawer>
  );
}

/** Le secrétaire général convoque la commission : date et heure (heure d'Algérie), lieu (proposé ou dicté), points de
 *  l'ordre du jour (liste prédéfinie) et précision dictée. */
/** Modules absents : la réunion est annulée et la commission convoquée à nouveau (même ordre du jour). */
function ReconvocationDialog({ reunion: r, onClose }: { reunion: Reunion; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [date, setDate] = useState("");
  const [lieu, setLieu] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!date) {
      setErreur(t("com.dateRequired"));
      return;
    }
    if (lieu.trim() && !texteValide(lieu, LIEU_MIN, LIEU_MAX)) {
      setErreur(t("com.fieldLength", { champ: t("com.place"), min: LIEU_MIN }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await commissionActions.reconvoquer(r.plan_id, r.id, date, lieu.trim() || null);
      notify(t("com.reconvened"));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("com.reconvene")}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="submit" form="reconvocation-form" className={btn(space, "primary")} disabled={pending}>
            {t("com.reconvene")}
          </button>
        </div>
      }
    >
      <form id="reconvocation-form" className="pro-form" onSubmit={submit}>
        <p className="pro-sub is-wide">{t("com.reconveneHint", { liste: r.absents.map((n) => t("com.moduleN", { n })).join(", ") })}</p>
        <Field label={t("com.date")} hint={t("com.dateHint")}>
          <input className="pro-input" type="datetime-local" required value={date} onChange={(e) => setDate(e.target.value)} autoFocus />
        </Field>
        <div className="is-wide">
          <p className="pro-field__label">{t("com.placeSuggestions")}</p>
          <div className="renfort-suggestions">
            {LIEUX.map((code) => (
              <button key={code} type="button" className={lieu === t(`com.lieu.${code}`) ? "is-active" : ""}
                aria-pressed={lieu === t(`com.lieu.${code}`)} onClick={() => setLieu(t(`com.lieu.${code}`))}>
                <span>{t(`com.lieu.${code}`)}</span>
              </button>
            ))}
          </div>
        </div>
        <Field label={t("com.place")} hint={t("com.placeSame", { lieu: r.lieu })} wide>
          <TexteDictable rows={1} maxLength={LIEU_MAX} value={lieu} onChange={setLieu} />
        </Field>
        {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
      </form>
    </Drawer>
  );
}

function ConvocationDialog({ commission: c, onClose }: { commission: Commission; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [date, setDate] = useState("");
  const [lieu, setLieu] = useState("");
  const [points, setPoints] = useState<string[]>(["examen_projet"]);
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const autre = points.includes(POINT_AUTRE);

  function basculer(code: string) {
    setPoints((liste) => (liste.includes(code) ? liste.filter((p) => p !== code) : [...liste, code]));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!date) {
      setErreur(t("com.dateRequired"));
      return;
    }
    if (!texteValide(lieu, LIEU_MIN, LIEU_MAX)) {
      setErreur(t("com.fieldLength", { champ: t("com.place"), min: LIEU_MIN }));
      return;
    }
    if (points.length === 0) {
      setErreur(t("com.agendaChoose"));
      return;
    }
    if (autre && !texteValide(precision, MOTIF_MIN, PRECISION_ODJ_MAX)) {
      setErreur(t("com.fieldLength", { champ: t("com.precision"), min: MOTIF_MIN }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await commissionActions.convoquer(c.plan_id, {
        date_reunion: date, lieu: lieu.trim(), points, precision: precision.trim() || null,
      });
      notify(t("com.convened"));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("com.conveneTitle")}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="submit" form="convocation-form" className={btn(space, "primary")} disabled={pending}>
            {t("com.convene")}
          </button>
        </div>
      }
    >
      <form id="convocation-form" className="pro-form" onSubmit={submit}>
        <Field label={t("com.date")} hint={t("com.dateHint")}>
          <input className="pro-input" type="datetime-local" required value={date} onChange={(e) => setDate(e.target.value)} autoFocus />
        </Field>
        <div className="is-wide">
          <p className="pro-field__label">{t("com.placeSuggestions")}</p>
          <div className="renfort-suggestions">
            {LIEUX.map((code) => (
              <button key={code} type="button" className={lieu === t(`com.lieu.${code}`) ? "is-active" : ""}
                aria-pressed={lieu === t(`com.lieu.${code}`)} onClick={() => setLieu(t(`com.lieu.${code}`))}>
                <span>{t(`com.lieu.${code}`)}</span>
              </button>
            ))}
          </div>
        </div>
        <Field label={t("com.place")} wide>
          <TexteDictable rows={1} maxLength={LIEU_MAX} value={lieu} onChange={setLieu} />
        </Field>
        <div className="is-wide">
          <p className="pro-field__label">{t("com.agenda")}</p>
          <div className="pro-choice-grid" role="group" aria-label={t("com.agenda")}>
            {c.points_odj.map((p) => (
              <label key={p.code} className={`pro-choice${points.includes(p.code) ? " is-active" : ""}`}>
                <input type="checkbox" checked={points.includes(p.code)} onChange={() => basculer(p.code)} />
                <span>{libellePoint(t, p.code, c.points_odj)}</span>
              </label>
            ))}
          </div>
        </div>
        <Field label={t("com.precision")} hint={autre ? t("com.precisionRequired", { min: MOTIF_MIN }) : t("com.optional")} wide>
          <TexteDictable rows={3} maxLength={PRECISION_ODJ_MAX} value={precision} onChange={setPrecision} />
        </Field>
        {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
      </form>
    </Drawer>
  );
}
