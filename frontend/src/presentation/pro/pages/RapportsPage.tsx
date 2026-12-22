// Rapports de levée (EQ02-140, 141) : le destinataire (wali, ministre) et l'autorité qui a levé le plan
// consultent le rapport détaillé dans une fenêtre, et le téléchargent en PDF.

import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { useRapportsExercice } from "../../../application/exercices";
import { useI18n } from "../../../application/i18n";
import { noterTransmissionRapport, useRapport, useRapports } from "../../../application/sprint3";
import { errorMessage } from "../../../application/useAsync";
import { rapportsApi, type SyntheseIaRapport } from "../../../data/sprint3Api";
import { CHAMPS_COMPTE_RENDU, dureeLisible, type CompteRendu, type ContenuRapport, type Rapport, type RapportResume } from "../../../domain/redaction";
import TexteTraduisible from "../../components/TexteTraduisible";
import { formatDate, formatDateTime } from "../../format";
import { nomEtTitre } from "../autorite";
import { destinataireRapport } from "../destinataireRapport";
import { ConseilsIA } from "../ConseilsIA";
import { FinExercice, RapportExercicePopup } from "../rapportExercice";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Drawer, Dl, Empty, Field, PageHead, Panel } from "../ui";

export default function RapportsPage() {
  const { t, lang } = useI18n();
  const space = useSpace();
  const [params, setParams] = useSearchParams();
  // Fermer retire le numéro de l'adresse : la même notification rouvre alors son rapport.
  const oublier = (cle: "id" | "exercice") => {
    if (!params.has(cle)) return;
    const reste = new URLSearchParams(params);
    reste.delete(cle);
    setParams(reste, { replace: true });
  };
  const rapports = useRapports();
  // Rapport demandé par un lien (notification) : suivi aussi quand la page est déjà ouverte.
  const demande = Number(params.get("id")) || null;
  const [ouvert, setOuvert] = useState<number | null>(demande);
  const [demandeVue, setDemandeVue] = useState(demande);
  if (demande !== demandeVue) {
    setDemandeVue(demande);
    if (demande) setOuvert(demande);
  }
  const rows = rapports.data ?? [];

  return (
    <div className="rc-page">
      <PageHead title={t("s3.rap.title")} lead={t("s3.rap.leadShort")} />
      <details className="pro-plus">
        <summary>{t("ux3.moreDetails")}</summary>
        <p className="pro-sub">{t("s3.rap.lead")}</p>
      </details>
      {rapports.error && <p className="pro-banner tone-danger is-compact">{rapports.error}</p>}
      {rapports.data && rows.length === 0 && <Empty>{t("s3.rap.empty")}</Empty>}
      {rows.length > 0 && (
        <Panel flush>
          <div className={`${space}-table-wrap`}>
            <table className={`${space}-table`}>
              <thead>
                <tr>
                  <th>{t("s3.rap.plan")}</th>
                  <th>{t("s3.rap.author")} → {t("s3.rap.to")}</th>
                  <th>{t("s3.rap.date")}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <Ligne key={r.id} rapport={r} lang={lang} onOpen={() => setOuvert(r.id)} />
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
      {ouvert && (
        <RapportPopup
          key={ouvert}
          id={ouvert}
          onClose={() => {
            setOuvert(null);
            oublier("id");
          }}
        />
      )}
      <RapportsExercice demande={Number(params.get("exercice")) || null} onFerme={() => oublier("exercice")} />
    </div>
  );
}

/** Suite 13, tâche 102 (décret 19-59, art. 48) : rapports des exercices finis, même sans plan déclenché. */
function RapportsExercice({ demande, onFerme }: { demande: number | null; onFerme: () => void }) {
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const rapports = useRapportsExercice();
  const [ouvert, setOuvert] = useState<number | null>(demande);
  // Rapport demandé par un lien (notification) : suivi au changement, pendant le rendu.
  const [demandeVue, setDemandeVue] = useState(demande);
  if (demande !== demandeVue) {
    setDemandeVue(demande);
    setOuvert(demande);
  }
  const rows = rapports.data ?? [];
  return (
    <>
      {rapports.error && <p className="pro-banner tone-danger is-compact">{rapports.error}</p>}
      {rows.length > 0 && (
        <Panel title={t("s13.ex.rapports")} flush>
          <p className="pro-sub">{t("s13.ex.rapportsAide")}</p>
          <div className={`${space}-table-wrap`}>
            <table className={`${space}-table`}>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.exercice_id}>
                    <td><strong>{r.reference}</strong> · {t(`zr.type.${r.type_code}`)} · {tc(r.territoire)}</td>
                    <td>
                      <FinExercice fin={r.fin} />{" "}
                      {r.a_transmettre && <Badge tone="warning">{t("s13.ex.aTransmettre")}</Badge>}
                    </td>
                    <td>{r.note !== null ? t("s13.ex.note", { note: r.note }) : t("s13.ex.sansNote")}</td>
                    <td>{r.termine_le ? formatDateTime(r.termine_le, lang) : "—"}</td>
                    <td>
                      <button type="button" className={btn(space, "soft", true)} onClick={() => setOuvert(r.exercice_id)}>
                        {t("s3.rap.open")}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
      {ouvert && (
        <RapportExercicePopup
          key={ouvert}
          exerciceId={ouvert}
          onClose={() => {
            setOuvert(null);
            onFerme();
          }}
        />
      )}
    </>
  );
}

function Ligne({ rapport: r, lang, onOpen }: { rapport: RapportResume; lang: string; onOpen: () => void }) {
  const { t, tc } = useI18n();
  const space = useSpace();
  return (
    <tr>
      <td>
        <strong>{r.reference}</strong> · {r.plan} {r.exercice && <Badge tone="info">{t("s3.exercise")}</Badge>}
      </td>
      <td>
        {r.auteur} → {destinataireRapport(t, tc, r)}{" "}
        {r.sans_destinataire && (
          <Badge tone={r.transmis_le ? "success" : "warning"}>
            {r.transmis_le ? t("s13.rap.transmis", { date: formatDate(r.transmis_le, lang) }) : t("s13.rap.aTransmettre")}
          </Badge>
        )}
      </td>
      <td>{formatDateTime(r.cree_le, lang)}</td>
      <td>
        <button type="button" className={btn(space, "soft", true)} onClick={onOpen}>
          {t("s3.rap.open")}
        </button>
      </td>
    </tr>
  );
}

function RapportPopup({ id, onClose }: { id: number; onClose: () => void }) {
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const { fail } = useToast();
  const rapport = useRapport(id);
  const r = rapport.data;
  const [synthese, setSynthese] = useState<SyntheseIaRapport | null>(null);
  const [aiPending, setAiPending] = useState(false);

  async function genererSynthese() {
    if (!r || aiPending) return;
    setAiPending(true);
    try {
      const res = await rapportsApi.syntheseIa(r.id, lang === "ar" ? "ar" : "fr");
      setSynthese(res);
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setAiPending(false);
    }
  }

  return (
    <Drawer
      title={r ? `${t("s3.cr.general")} ${r.reference} — ${r.plan}` : t("s3.loading")}
      onClose={onClose}
      footer={
        r && (
          <div className={`${space}-actions`}>
            <button type="button" className={btn(space)} onClick={onClose}>
              {t("s3.close")}
            </button>
            <button
              type="button"
              className={btn(space, "soft")}
              disabled={aiPending}
              onClick={() => void genererSynthese()}
            >
              {aiPending ? t("s3.rap.aiGenerating") : t("s3.rap.aiBtn")}
            </button>
            <button
              type="button"
              className={btn(space, "primary")}
              onClick={() => rapportsApi.pdf(r.id, r.reference).catch((err) => fail(errorMessage(err)))}
            >
              {t("s3.rap.pdf")}
            </button>
          </div>
        )
      }
    >
      {rapport.error && <p className="pro-banner tone-danger is-compact">{rapport.error}</p>}
      {synthese && (
        <Panel title={t("s3.rap.aiTitle")}>
          <p className="pro-banner tone-info is-compact">{t("s3.rap.aiNotice")}</p>
          <p className="s3-prose" dir="auto">{synthese.synthese}</p>
          {synthese.points_cles.length > 0 && (
            <>
              <strong>{t("s3.rap.aiPoints")}</strong>
              <ul className="s3-prose">
                {synthese.points_cles.map((p, idx) => <li key={idx} dir="auto">{p}</li>)}
              </ul>
            </>
          )}
          {synthese.recommandations.length > 0 && (
            <>
              <strong>{t("s3.rap.aiReco")}</strong>
              <ul className="s3-prose">
                {synthese.recommandations.map((rec, idx) => <li key={idx} dir="auto">{rec}</li>)}
              </ul>
            </>
          )}
        </Panel>
      )}
      {r?.sans_destinataire && <Transmission key={r.transmis_le ?? ""} rapport={r} />}
      {r && <ContenuRapportVue contenu={r.contenu} destinataire={destinataireRapport(t, tc, r)} />}
      {/* Suite 6, tâche 44 : leçons à tirer après la levée, proposées par l'IA (aide à la décision). */}
      {r && <ConseilsIA key={`cia-rap-${r.id}`} planId={r.plan_id} exercice={r.exercice} cas={["apres_levee", ...(r.exercice ? (["apres_exercice"] as const) : [])]} />}
      {r && r.comptes_rendus.length > 0 && <ComptesRendusVue comptes={r.comptes_rendus} />}
    </Drawer>
  );
}

/** Suite 13, tâche 103 (décret 19-59, art. 48) : le destinataire n'a pas de compte. L'autorité du plan transmet le rapport
 *  elle-même et note la date ; les autres lecteurs voient où il en est. */
function Transmission({ rapport: r }: { rapport: Rapport }) {
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  // Jour d'Alger (UTC+1), comme le serveur.
  const [aujourdhui] = useState(() => new Date(Date.now() + 3_600_000).toISOString().slice(0, 10));
  const [jour, setJour] = useState(r.transmis_le ?? aujourdhui);
  const [pending, setPending] = useState(false);
  const cree = new Date(new Date(r.cree_le).getTime() + 3_600_000).toISOString().slice(0, 10);

  async function noter(e: FormEvent) {
    e.preventDefault();
    setPending(true);
    try {
      await noterTransmissionRapport(r.id, jour);
      notify(t("s13.rap.note"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className={`pro-callout ${r.transmis_le ? "tone-success" : "tone-warning"}`} role="status">
      <p>
        {r.transmis_le
          ? t("s13.rap.dejaTransmis", { qui: destinataireRapport(t, tc, r), date: formatDate(r.transmis_le, lang), par: r.transmis_par ?? "—" })
          : t(r.peut_noter_transmission ? "s13.rap.sansCompte" : "s13.rap.sansCompteLu", { qui: destinataireRapport(t, tc, r) })}
      </p>
      {r.peut_noter_transmission && (
        <form className="s3-start" onSubmit={noter}>
          <Field label={t("s13.rap.date")}>
            <input className="pro-input" type="date" required min={cree} max={aujourdhui} value={jour} onChange={(e) => setJour(e.target.value)} />
          </Field>
          <button type="submit" className={btn(space, "soft", true)} disabled={pending || jour === r.transmis_le}>
            {t(r.transmis_le ? "s13.rap.corriger" : "s13.rap.noter")}
          </button>
        </form>
      )}
    </div>
  );
}

/** Rapport général : comptes rendus des PCF des modules engagés, phase par phase (urgence, relèvement). */
function ComptesRendusVue({ comptes }: { comptes: CompteRendu[] }) {
  const { t } = useI18n();
  const remis = comptes.filter((c) => c.etat === "remis").length;
  // Le serveur les trie déjà : urgence d'abord, puis relèvement.
  const phases = [...new Set(comptes.map((c) => c.phase))];
  return (
    <div className="s3-rapport">
      <h3>{t("s3.cr.section", { done: remis, total: comptes.length })}</h3>
      {phases.map((ph) => {
        const crs = comptes.filter((c) => c.phase === ph);
        const cle = `s3.cr.phase.${ph}`;
        const libelle = t(cle) === cle ? crs[0].phase_libelle : t(cle);
        return (
          <section key={ph}>
            <h4>
              {t("s3.cr.phase")} : {libelle} ({crs.filter((c) => c.etat === "remis").length}/{crs.length})
            </h4>
            {crs.map((c) => (
              <CompteRenduDetail key={c.id} c={c} />
            ))}
          </section>
        );
      })}
    </div>
  );
}

function CompteRenduDetail({ c }: { c: CompteRendu }) {
  const i18n = useI18n();
  const { t } = i18n;
  return (
        // Fermés par défaut : le badge « remis » et le rédacteur restent visibles dans le résumé.
        <details className="s3-cr">
          <summary>
            <strong>M{c.module_numero} · {i18n.tc(c.module_nom)}</strong>{" "}
            <Badge tone={c.etat === "remis" ? "success" : "warning"}>
              {c.etat === "remis" ? t("s3.cr.state.remis") : t("s3.cr.pending")}
            </Badge>{" "}
            {/* Le PCF qui a rédigé, avec son vrai titre (« Directeur de la Santé et de la Population »). */}
            <span className="pro-sub">{c.redacteur ? nomEtTitre(i18n, c.redacteur, c.autorite) : t("s3.cr.noPcf")}</span>
          </summary>
          {CHAMPS_COMPTE_RENDU.filter((champ) => c[champ]).map((champ) => (
            <TexteTraduisible key={champ} className="s3-prose" avant={<strong>{t(`s3.cr.f.${champ}`)} : </strong>} texte={c[champ]} />
          ))}
        </details>
  );
}

function d(value: string | null | undefined, lang: string): string {
  return value ? formatDateTime(value, lang) : "—";
}

function ContenuRapportVue({ contenu: c, destinataire }: { contenu: ContenuRapport; destinataire: string }) {
  const { t, lang } = useI18n();
  const p = c.plan;
  return (
    <div className="s3-rapport">
      {c.exercice && (
        <p className="pro-banner tone-info is-compact">
          [EXERCICE]
          {c.exercice_programme && ` ${t("ex.rapportDe", { date: formatDate(c.exercice_programme.date_prevue, lang) })}`}
        </p>
      )}
      {c.bilan_exercice && (
        <p className="pro-callout">
          {t("ne.rapport", {
            note: c.bilan_exercice.note, chaine: c.bilan_exercice.chaine, modules: c.bilan_exercice.modules,
            autorite: c.bilan_exercice.autorite,
          })}{" "}
          {lang === "ar" ? c.bilan_exercice.commentaire_ar || c.bilan_exercice.commentaire_fr : c.bilan_exercice.commentaire_fr}
        </p>
      )}
      <h3>{t("s3.rap.plan")}</h3>
      <Dl
        items={[
          [t("s3.rap.to"), destinataire],
          [t("s3.rap.type"), `${p.type_code} — ${p.type_nom}`],
          [t("s3.rap.origin"), p.origine ?? "—"],
          [t("s3.rap.reason"), <TexteTraduisible key="motif" as="div" texte={p.motif} />],
          [t("s3.rap.triggered"), `${p.declenche_par} · ${d(p.declenche_le, lang)}`],
          [t("s3.rap.lifted"), `${p.leve_par ?? "—"} · ${d(p.leve_le, lang)}`],
          [t("s3.rap.liftReason"), p.motif_levee ? <TexteTraduisible key="levee" as="div" texte={p.motif_levee} /> : "—"],
          [t("s3.rap.total"), dureeLisible(p.duree_minutes, lang)],
          ...(c.plan_englobant ? ([[t("s3.rap.includedBy"), c.plan_englobant]] as [string, string][]) : []),
        ]}
      />

      <h3>{t("s3.rap.interventions")}</h3>
      <p>{t("s3.rap.interventionsCount", { n: c.interventions.total, h: c.interventions.hors_controle })}</p>
      {c.interventions.appuis.length > 0 && (
        <p className="pro-sub">
          {t("s3.rap.supports")} : {c.interventions.appuis.map((a) => `${a.module} (${a.etat})`).join(", ")}
        </p>
      )}

      {/* Le reste du rapport : un bloc fermé par rubrique. */}
      <details className="pro-plus">
        <summary>{t("s3.rap.phases")}</summary>
        <div className="rc-table-wrap">
          <table className="rc-table">
            <thead>
              <tr><th>{t("s3.rap.phase")}</th><th>{t("s3.rap.start")}</th><th>{t("s3.rap.end")}</th><th>{t("s3.rap.duration")}</th></tr>
            </thead>
            <tbody>
              {c.phases.map((ph) => (
                <tr key={`${ph.phase}-${ph.debut}`}>
                  <td>{ph.libelle}</td><td>{d(ph.debut, lang)}</td><td>{d(ph.fin, lang)}</td><td>{dureeLisible(ph.duree_minutes, lang)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      <details className="pro-plus">
        <summary>{t("s3.rap.modules")}</summary>
        <p className="pro-sub">
          {t("s3.rap.called")} : {c.effectifs.appeles} · {t("s3.rap.present")} : {c.effectifs.confirmes} · {t("s3.rap.unavailable")} : {c.effectifs.indisponibles}
        </p>
        <div className="rc-table-wrap">
          <table className="rc-table">
            <thead>
              <tr>
                <th>{t("s3.rap.module")}</th>
                <th>{t("s3.rap.mobilised")}</th><th>{t("s3.rap.engaged")}</th><th>{t("s3.rap.released")}</th><th>{t("s3.rap.duration")}</th>
                <th>{t("s3.rap.called")}</th><th>{t("s3.rap.present")}</th>
              </tr>
            </thead>
            <tbody>
              {c.modules.map((m) => (
                <tr key={m.numero}>
                  <td>M{m.numero} · {m.nom}</td><td>{d(m.mobilise_le, lang)}</td>
                  <td>{m.etat === "attente" ? t("s3.rap.stayedWaiting") : d(m.engage_le ?? m.mobilise_le, lang)}</td>
                  <td>{d(m.libere_le, lang)}</td>
                  <td>{dureeLisible(m.duree_minutes, lang)}</td><td>{m.appeles}</td><td>{m.confirmes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      <details className="pro-plus">
        <summary>{t("s3.rap.alerts")} ({c.alertes.length})</summary>
        {c.alertes.length === 0 ? (
          <p className="pro-sub">{t("s3.none")}</p>
        ) : (
          <ul className="pro-list">
            {c.alertes.map((a) => (
              <li key={`${a.territoire}-${a.debut}`}>
                <strong>{a.territoire}</strong> · {a.raison} · {d(a.debut, lang)} → {d(a.levee, lang)}
              </li>
            ))}
          </ul>
        )}
      </details>
      {c.plans_englobes.length > 0 && (
        <details className="pro-plus">
          <summary>{t("s3.rap.included")} ({c.plans_englobes.length})</summary>
          <ul className="pro-list">
            {c.plans_englobes.map((pe) => (
              <li key={pe.reference}>{pe.reference} · {pe.libelle} ({pe.etat})</li>
            ))}
          </ul>
        </details>
      )}

      {/* Suite, tâche 8 : registre des décisions des PCF (comme la section du PDF, avec la précision dictée). */}
      {c.decisions_pcf && (
        <details className="pro-plus">
          <summary>{t("dpcf.rap.title", { n: c.decisions_pcf.length })}</summary>
          {c.decisions_pcf.length === 0 ? (
            <p className="pro-sub">{t("dpcf.vide")}</p>
          ) : (
            <ul className="pro-list">
              {c.decisions_pcf.map((dc, i) => (
                <li key={`${dc.date}-${i}`}>
                  {dc.precision ? (
                    <TexteTraduisible as="div" avant={<strong>{t(`dpcf.motif.${dc.motif_code}`)} : </strong>}
                      texte={dc.precision} />
                  ) : (
                    <strong>{t(`dpcf.motif.${dc.motif_code}`)}</strong>
                  )}
                  <small>
                    {d(dc.date, lang)} · {t("mp.auteur", { n: dc.module, nom: dc.fonction })} ·{" "}
                    {t("dpcf.concernes", { liste: dc.modules.map((n) => t("dpcf.module", { n })).join(", ") })}
                  </small>
                </li>
              ))}
            </ul>
          )}
        </details>
      )}

      {/* L4 (tâche C) : registre des réquisitions de l'autorité, mis à jour par une restitution faite après la levée. */}
      {c.requisitions && (
        <details className="pro-plus">
          <summary>{t("req.rap.title", { n: c.requisitions.length })}</summary>
          <p className="pro-sub">{t("req.rap.lead")}</p>
          {c.requisitions.length === 0 ? (
            <p className="pro-sub">{t("req.none")}</p>
          ) : (
            <ul className="pro-list">
              {c.requisitions.map((r) => (
                <li key={r.id}>
                  <strong>
                    {r.quantite} × {t(`req.cat.${r.nature}.${r.categorie}`)} : {r.designation}
                  </strong>{" "}
                  · {t("req.col.proprietaire")} : {r.proprietaire} · {t("req.col.arrete")} : {r.reference_arrete}
                  <br />
                  <small>
                    {t(`req.m.${r.motif_code}`)} · {t("req.periode", { debut: d(r.debut, lang), fin: d(r.fin_prevue, lang) })} ·{" "}
                    {r.restitue_le
                      ? t("req.returned", {
                          date: d(r.restitue_le, lang),
                          etat: r.etat_retour_code ? t(`req.e.${r.etat_retour_code}`) : "",
                        }) + (r.etat_retour_precision ? ` (${r.etat_retour_precision})` : "")
                      : t("req.notReturned")}
                  </small>
                </li>
              ))}
            </ul>
          )}
        </details>
      )}

      {/* L5 : suivi des mesures de relèvement (décret 19-59, art. 18 ; loi 24-04, art. 80), comme la section du PDF. */}
      {c.releve && (
        <details className="pro-plus">
          <summary>{t("l5.rap.title")}</summary>
          {c.releve.length === 0 ? (
            <p className="pro-sub">{t("l5.rap.none")}</p>
          ) : (
            c.releve.map((m) => {
              const cle = `l5.releve.mesure.${m.code}`;
              const titre = t(cle) === cle ? m.libelle : t(cle);
              return (
                <section key={m.code}>
                  <h4>{titre}</h4>
                  {/* Suite 13, tâche 104 : mesure restée sans module jusqu'à la levée. */}
                  {m.modules.length === 0 && <p className="pro-sub">{t("s13.mr.nonAttribuee")}</p>}
                  <ul className="pro-list">
                    {m.modules.map((s) => (
                      <li key={s.numero}>
                        <strong>M{s.numero} · {lang === "ar" && s.nom_arabe ? s.nom_arabe : s.nom}</strong> ·{" "}
                        {t(`l5.releve.etat.${s.etat}`)}
                        {s.designe ? ` · ${t("s13.mr.designe")}` : ""}
                        {s.maj_le ? ` · ${d(s.maj_le, lang)}` : ""}
                        {s.commentaire && (
                          <>
                            <br />
                            <small>{s.commentaire}</small>
                          </>
                        )}
                      </li>
                    ))}
                  </ul>
                </section>
              );
            })
          )}
        </details>
      )}

      {/* L3 : évacuations signalées « non faites » par la Protection civile (comme la section du PDF). */}
      {c.anomalies_evacuation && (
        <details className="pro-plus">
          <summary>{t("l3.rap.title", { n: c.anomalies_evacuation.length })}</summary>
          {c.anomalies_evacuation.length === 0 ? (
            <p className="pro-sub">{t("l3.ano.none")}</p>
          ) : (
            <ul className="pro-list">
              {c.anomalies_evacuation.map((a) => (
                <li key={a.reference}>
                  <strong>
                    {a.reference} · {a.nature_code ? t(`l3.ano.nature.${a.nature_code}`) : a.nature}
                  </strong>{" "}
                  · {a.evacuation}
                  {a.territoire ? ` · ${a.territoire}` : ""}
                  <br />
                  <small>
                    {a.motif_code ? t(`l3.ano.motif.${a.motif_code}`) : a.motif} · {d(a.signalee_le, lang)} ·{" "}
                    {a.traitee_le
                      ? t("l3.rap.traitee", {
                          date: d(a.traitee_le, lang),
                          motif: a.traitement_code ? t(`l3.ano.traitement.${a.traitement_code}`) : a.traitement,
                        })
                      : t("l3.rap.nonTraitee")}
                  </small>
                </li>
              ))}
            </ul>
          )}
        </details>
      )}

      <details className="pro-plus">
        <summary>{t("s3.rap.timeline")}</summary>
        <ol className="s3-timeline">
          {c.chronologie.map((e, i) => (
            <li key={i}>
              <time>{d(e.date, lang)}</time>
              <span><strong>{e.action}</strong> — {e.acteur}</span>
            </li>
          ))}
        </ol>
      </details>
    </div>
  );
}
