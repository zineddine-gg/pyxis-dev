// OC-10 : écrans des semestres ORSEC.
// - Historique (D15, EQ02-351) : secrétaire général, président de l'APC, wali, administrateur. Étapes : le territoire
//   (wali et administrateur), le semestre, puis le plan ORSEC et les plans déclenchés du semestre, les rappels et
//   signalements, et, module par module, les personnes avec le rôle qu'elles avaient à l'époque.
// - Plans en retard (D14, administrateur) : plans non remis, équipes reconduites, bascules reportées, par semestre.
// - Horloge de démonstration (administrateur, seulement si le serveur est lancé avec DEMO_HORLOGE=true) : avancer au
//   prochain semestre applique la vraie règle de bascule ; revenir à la date réelle ne défait rien.

import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import {
  horlogeActions,
  useAvis,
  useEtatCycle,
  useHistoriqueDesignations,
  useHorloge,
  usePeriodesHistorique,
} from "../../../application/designations";
import { useI18n } from "../../../application/i18n";
import { useReferentiel, useTerritoires } from "../../../application/orsec";
import { errorMessage } from "../../../application/useAsync";
import { can } from "../../../domain/auth";
import { jjmmaaaa, TYPES_RETARD, type ActionHorloge, type Avis, type PeriodeHistorique, type RapportBascule } from "../../../domain/designations";
import { formatDateTime } from "../../format";
import { PersonneDesignee } from "../designationsBits";
import { courtPeriode, libellePeriode } from "../designationsLibelles";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Chips, Dl, Empty, Field, PageHead, Panel, type Tone } from "../ui";
import "./designations.css";
import { useConfirmer } from "../useConfirmer";

const AVIS_TONE: Record<Avis["type"], Tone> = {
  rappel_preparation: "info",
  plan_en_retard: "danger",
  reconduction: "warning",
  bascule_reportee: "warning",
};

/** Étape « semestre » : un bouton par semestre connu (le plus récent d'abord), le semestre en cours signalé. */
function ChoixSemestre({
  periodes,
  enCoursId,
  value,
  onChange,
}: {
  periodes: PeriodeHistorique[];
  enCoursId: number | undefined;
  value: number | null;
  onChange: (id: number) => void;
}) {
  const i18n = useI18n();
  const { t } = i18n;
  if (periodes.length === 0) return <Empty>{t("des.hist.empty")}</Empty>;
  return (
    <Chips<string>
      label={t("des.step.semestre")}
      value={value ? String(value) : ""}
      onChange={(v) => onChange(Number(v))}
      options={periodes.map((p) => {
        const nom = courtPeriode(i18n, p.periode);
        return { value: String(p.periode.id), label: p.periode.id === enCoursId ? t("cycle.enCours", { p: nom }) : nom };
      })}
    />
  );
}

function AvisLigne({ a }: { a: Avis }) {
  const { t, tc, lang } = useI18n();
  return (
    <li className="des-avis">
      <span className="des-avis__head">
        <Badge tone={a.regle ? "success" : AVIS_TONE[a.type]}>{t(`des.avis.type.${a.type}`)}</Badge>
        <strong>{tc(a.territoire_nom)}</strong>
        <small>{formatDateTime(a.cree_le, lang)}</small>
        {a.type !== "rappel_preparation" && (
          <Badge tone={a.regle ? "success" : "neutral"}>
            {a.regle && a.regle_le ? t("des.retard.regle", { date: formatDateTime(a.regle_le, lang) }) : t("des.retard.ouvert")}
          </Badge>
        )}
      </span>
      <span>{a.message}</span>
      {a.modules.length > 0 && <small className="pro-sub">{t("des.avis.modules", { liste: a.modules.join(", ") })}</small>}
    </li>
  );
}

/* ------------------------------------------------------------------ */
/* Historique                                                          */
/* ------------------------------------------------------------------ */

export default function SemestresPage() {
  const i18n = useI18n();
  const { t, tc, lang } = i18n;
  const space = useSpace();
  const { user } = useAuth();
  const large = user?.role_code === "wali" || user?.role_code === "admin";
  const admin = user?.role_code === "admin";
  const wilayaId = user?.territoire_niveau === "wilaya" ? user.territoire_id : null;
  const territoires = useTerritoires();
  const [territoireId, setTerritoireId] = useState<number | null>(null);
  const cible = territoireId ?? user?.territoire_id ?? null;
  const periodes = usePeriodesHistorique(cible);
  const etat = useEtatCycle(user);
  const referentiel = useReferentiel();
  const [periodeId, setPeriodeId] = useState<number | null>(null);
  const [moduleId, setModuleId] = useState<number | null>(null);
  const ligne = periodes.data?.find((p) => p.periode.id === periodeId) ?? null;
  const avis = useAvis({ periode_id: periodeId ?? undefined, territoire_id: cible }, !!ligne);
  const histo = useHistoriqueDesignations({ periode_id: periodeId ?? undefined, module_id: moduleId ?? undefined, territoire_id: cible }, !!ligne && !!moduleId);
  const choixTerritoires = (territoires.data ?? []).filter((x) => x.id === wilayaId || x.parent_id === wilayaId);
  const module = referentiel.data?.modules.find((m) => m.id === moduleId);
  const lirePlan = can(user, "plan_orsec:coordonner", "plan_orsec:approuver");

  return (
    <div className={`${space}-page`}>
      <PageHead title={t("des.hist.title")} lead={t("des.hist.lead")} leadPlus={<p>{t("des.hist.plus")}</p>} />
      {periodes.error && <p className="pro-banner tone-danger is-compact">{periodes.error}</p>}

      <Panel title={t("des.step.semestre")}>
        {large && wilayaId && (
          <Field label={t("des.hist.territoire")}>
            <select className="pro-input" value={cible ?? ""} onChange={(e) => setTerritoireId(Number(e.target.value) || null)}>
              {choixTerritoires.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.type === "wilaya" ? t("des.lieu.wilaya", { nom: tc(x.nom) }) : tc(x.nom)}
                </option>
              ))}
            </select>
          </Field>
        )}
        {periodes.data && (
          <ChoixSemestre periodes={periodes.data} enCoursId={etat.data?.en_cours.id} value={periodeId} onChange={setPeriodeId} />
        )}
      </Panel>

      {ligne && (
        <>
          <Panel title={`${t("des.hist.plan")} — ${libellePeriode(i18n, ligne.periode)}`}>
            {ligne.plan_orsec ? (
              <p className="des-ligne">
                <Badge tone={ligne.plan_orsec.etat === "en_vigueur" ? "success" : ligne.plan_orsec.etat === "archive" ? "neutral" : "info"}>
                  {t(`s3.red.state.${ligne.plan_orsec.etat}`)}
                </Badge>
                <span>
                  {t("des.hist.version", { v: ligne.plan_orsec.version })}
                  {ligne.plan_orsec.arrete_numero && ` · ${t("des.hist.arrete", { n: ligne.plan_orsec.arrete_numero })}`}
                </span>
                {lirePlan && (
                  <Link className={btn(space, "soft", true)} to={`/pro/redaction?id=${ligne.plan_orsec.id}`}>
                    {t("des.hist.ouvrirPlan")}
                  </Link>
                )}
              </p>
            ) : (
              <p className="pro-sub">{t("des.hist.noPlan")}</p>
            )}
            {admin && <p className="pro-sub">{t("des.hist.adminNote")}</p>}

            <h3 className="des-h3">{t("des.hist.declenches")}</h3>
            {ligne.plans_declenches.length === 0 ? (
              <p className="pro-sub">{t("des.hist.noDeclenche")}</p>
            ) : (
              <ul className="pro-list">
                {ligne.plans_declenches.map((p) => (
                  <li key={p.id}>
                    <span>
                      <strong>{p.reference}</strong> {p.libelle}
                      {p.exercice && ` (${t("des.hist.exercice")})`} ·{" "}
                      {p.leve_le ? t("des.hist.leve", { date: formatDateTime(p.leve_le, lang) }) : t("des.hist.enCours")}
                    </span>
                    {p.rapport_id && can(user, "rapport:lire") && (
                      <Link className="pro-link" to={`/pro/rapports?id=${p.rapport_id}`}>
                        {t("des.hist.rapport")}
                      </Link>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          {avis.error && <p className="pro-banner tone-danger is-compact">{avis.error}</p>}
          {avis.data && avis.data.length > 0 && (
            <Panel title={t("des.hist.avis")}>
              <ul className="des-avis-liste">
                {avis.data.map((a) => (
                  <AvisLigne key={a.id} a={a} />
                ))}
              </ul>
            </Panel>
          )}

          <Panel title={t("des.hist.step.module")}>
            <Field label={t("des.hist.module")}>
              <select className="pro-input" value={moduleId ?? ""} onChange={(e) => setModuleId(Number(e.target.value) || null)}>
                <option value="">{t("des.hist.module")}</option>
                {referentiel.data?.modules.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.numero}. {lang === "ar" && m.nom_arabe ? m.nom_arabe : m.nom}
                  </option>
                ))}
              </select>
            </Field>
            {module && histo.error && <p className="pro-banner tone-danger is-compact">{histo.error}</p>}
            {module && histo.data && (
              histo.data.length === 0 ? (
                <Empty>{t("des.hist.noPersonne")}</Empty>
              ) : (
                <div className="des-slots">
                  {histo.data.map((d) => (
                    <PersonneDesignee key={d.id} d={d} />
                  ))}
                </div>
              )
            )}
          </Panel>
        </>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Plans en retard (administrateur)                                    */
/* ------------------------------------------------------------------ */

export function RetardsPage() {
  const i18n = useI18n();
  const { t } = i18n;
  const space = useSpace();
  const { user } = useAuth();
  const periodes = usePeriodesHistorique(null);
  const etat = useEtatCycle(user);
  const [periodeId, setPeriodeId] = useState<number | null>(null);
  const avis = useAvis({ periode_id: periodeId ?? undefined }, !!periodeId);
  const lignes = (avis.data ?? []).filter((a) => TYPES_RETARD.includes(a.type));
  const periode = periodes.data?.find((p) => p.periode.id === periodeId)?.periode;

  return (
    <div className={`${space}-page`}>
      <PageHead title={t("des.retard.title")} lead={t("des.retard.lead")} leadPlus={<p>{t("des.retard.plus")}</p>} />
      {periodes.error && <p className="pro-banner tone-danger is-compact">{periodes.error}</p>}
      <Panel title={t("des.step.semestre")}>
        {periodes.data && (
          <ChoixSemestre periodes={periodes.data} enCoursId={etat.data?.en_cours.id} value={periodeId} onChange={setPeriodeId} />
        )}
      </Panel>
      {periode && (
        <Panel title={libellePeriode(i18n, periode)}>
          {avis.error && <p className="pro-banner tone-danger is-compact">{avis.error}</p>}
          {avis.data && (lignes.length === 0 ? (
            <Empty>{t("des.retard.none")}</Empty>
          ) : (
            <ul className="des-avis-liste">
              {lignes.map((a) => (
                <AvisLigne key={a.id} a={a} />
              ))}
            </ul>
          ))}
        </Panel>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Horloge de démonstration (administrateur)                           */
/* ------------------------------------------------------------------ */

function Liste({ titre, items }: { titre: string; items: ReactNode[] }) {
  if (items.length === 0) return null;
  return (
    <>
      <h3 className="des-h3">{titre}</h3>
      <ul className="pro-list">
        {items.map((item, i) => (
          <li key={i}>{item}</li>
        ))}
      </ul>
    </>
  );
}

function RapportVue({ rapport }: { rapport: RapportBascule }) {
  const { t, tc } = useI18n();
  return (
    <div className="des-rapport">
      {rapport.premier_passage && <p className="pro-sub">{t("des.hor.r.premier")}</p>}
      {!rapport.change && !rapport.premier_passage && <p className="pro-sub">{t("des.hor.r.rien")}</p>}
      {rapport.change && (
        <p className="pro-sub">{t("des.hor.r.compteurs", { t: rapport.terminees, r: rapport.reconduites, x: rapport.retirees })}</p>
      )}
      <Liste titre={t("des.hor.r.entrees")} items={rapport.entrees_en_vigueur} />
      <Liste
        titre={t("des.hor.r.reconductions")}
        items={rapport.reconductions.map((r) => t("des.hor.r.reconduction", { territoire: tc(r.territoire), liste: r.modules.join(", ") }))}
      />
      <Liste titre={t("des.hor.r.reportees")} items={rapport.bascules_reportees.map(tc)} />
      <Liste titre={t("des.hor.r.plansVigueur")} items={rapport.plans_en_vigueur} />
      <Liste titre={t("des.hor.r.plansReportes")} items={rapport.plans_reportes} />
      <Liste titre={t("des.hor.r.plansArchives")} items={rapport.plans_archives} />
      <Liste titre={t("des.hor.r.retards")} items={rapport.retards} />
      <Liste titre={t("des.hor.r.rappels")} items={rapport.rappels} />
      <Liste titre={t("des.hor.r.taches")} items={rapport.agents_avec_tache} />
      <Liste titre={t("des.hor.r.nonReconduits")} items={rapport.non_reconduits} />
    </div>
  );
}

export function HorlogePage() {
  const confirmer = useConfirmer();
  const i18n = useI18n();
  const { t } = i18n;
  const space = useSpace();
  const { notify, fail } = useToast();
  const horloge = useHorloge();
  const h = horloge.data;
  const [resultat, setResultat] = useState<ActionHorloge | null>(null);
  const [pending, setPending] = useState(false);

  async function lancer(action: () => Promise<ActionHorloge>, question: string) {
    if (!(await confirmer(question))) return;
    setPending(true);
    try {
      const r = await action();
      setResultat(r);
      notify(r.message);
    } catch (err) {
      fail(errorMessage(err));
      horloge.reload();
    } finally {
      setPending(false);
    }
  }

  return (
    <div className={`${space}-page`}>
      <PageHead title={t("des.hor.title")} lead={t("des.hor.lead")} />
      {horloge.error && <p className="pro-banner tone-danger is-compact">{horloge.error}</p>}
      {h && !h.active && <Empty>{t("des.hor.off")}</Empty>}
      {h?.active && (
        <>
          <Panel>
            <Dl
              items={[
                [t("des.hor.aujourdhui"), jjmmaaaa(h.aujourdhui)],
                [t("des.hor.enCours"), libellePeriode(i18n, h.en_cours)],
                [t("des.hor.prochaine"), libellePeriode(i18n, h.prochaine)],
              ]}
            />
            <div className="s3-actions">
              <button
                type="button"
                className={btn(space, "primary")}
                disabled={pending}
                onClick={() =>
                  void lancer(
                    () => horlogeActions.avancer(h.prochaine),
                    t("des.hor.avancerConfirm", { date: jjmmaaaa(h.prochaine.debut), periode: libellePeriode(i18n, h.prochaine) }),
                  )
                }
              >
                {t("des.hor.avancer", { periode: libellePeriode(i18n, h.prochaine) })}
              </button>
              {(h.preparation_date || h.date_simulee) && (
              <details className="pro-plus pro-plus--actions">
              <summary>{t("des.hor.details")}</summary>
              {h.preparation_date && (
                <button
                  type="button"
                  className={btn(space)}
                  disabled={pending}
                  onClick={() =>
                    void lancer(
                      () => horlogeActions.preparation(h.prochaine),
                      t("des.hor.preparerConfirm", { date: jjmmaaaa(h.preparation_date), periode: libellePeriode(i18n, h.prochaine) }),
                    )
                  }
                >
                  {t("des.hor.preparer", { date: jjmmaaaa(h.preparation_date) })}
                </button>
              )}
              {h.date_simulee && (
                <button
                  type="button"
                  className={btn(space)}
                  disabled={pending}
                  onClick={() => void lancer(() => horlogeActions.reelle(), t("des.hor.revenirConfirm"))}
                >
                  {t("des.hor.revenir")}
                </button>
              )}
              </details>
              )}
            </div>
          </Panel>
          {resultat && (
            <Panel title={resultat.rapport ? t("des.hor.rapport", { periode: resultat.rapport.periode }) : undefined}>
              <p className="pro-banner tone-info is-compact">{resultat.message}</p>
              {resultat.rapport && (
                <details className="pro-plus">
                  <summary>{t("des.hor.details")}</summary>
                  <RapportVue rapport={resultat.rapport} />
                </details>
              )}
            </Panel>
          )}
        </>
      )}
    </div>
  );
}
