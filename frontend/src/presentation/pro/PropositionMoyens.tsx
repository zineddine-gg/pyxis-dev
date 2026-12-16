// Suite 7, tâche 50 : « Proposition de l'IA » pour le PCO (agents de son module, tâches, renforts d'autres modules).
// L'IA conseille, le PCO décide : il coche ou décoche chaque ligne, change un nombre ou un nom dans des listes
// prédéfinies, puis valide. La validation passe par les mêmes contrôles que l'envoi à la main (côté serveur).
import { useState } from "react";
import { propositionActions, useDerniereProposition, useReferentielProposition } from "../../application/propositionMoyens";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import {
  AGENTS_PAR_LIGNE_MAX,
  PRECISION_AVIS_MAX,
  libelle,
  retraitsParMotif,
  type PropositionMoyens,
  type ReferentielProposition,
  type TacheProposee,
} from "../../domain/propositionMoyens";
import TexteDictable from "../components/TexteDictable";
import { Field } from "./ui";
import { useToast } from "./useToast";
import "./propositionMoyens.css";

const REPLIS = ["desactivee", "trop_lent", "injoignable", "reponse_non_conforme"];

type LigneRenfort = { module_id: number; coche: boolean; agents: number; moyens: { type: string; quantite: number; coche: boolean }[] };

function plage(max: number): number[] {
  return Array.from({ length: Math.max(1, max) }, (_, i) => i + 1);
}

export default function PropositionMoyensBloc({ signalementId }: { signalementId: number }) {
  const { t } = useI18n();
  const derniere = useDerniereProposition(signalementId);
  const ref = useReferentielProposition();
  // La dernière proposition lue au serveur, remplacée par celle que le PCO vient de demander, valider ou noter.
  const [locale, setP] = useState<PropositionMoyens | null>(null);
  const p = locale ?? derniere.data ?? null;
  const [pending, setPending] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function proposer() {
    setPending(true);
    setErr(null);
    try {
      setP(await propositionActions.proposer(signalementId));
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="pro-suggestion is-wide prop-moyens" aria-label={t("s7.pm.titre")}>
      <h3 className="op-h3">{t("s7.pm.titre")}</h3>
      <p className="pro-banner tone-info is-compact prop-moyens__bandeau">{t("s7.pm.bandeau")}</p>
      {p?.statut !== "validee" && (
        <button type="button" className="rc-btn rc-btn--soft rc-btn--small" disabled={pending} onClick={() => void proposer()}>
          {pending ? t("s7.pm.preparation") : p ? t("s7.pm.nouvelle") : t("s7.pm.preparer")}
        </button>
      )}
      {err && <p className="pro-banner tone-danger is-compact">{err}</p>}
      {p && ref.data && <Proposition key={p.id} p={p} refs={ref.data} onChange={setP} />}
    </section>
  );
}

function Proposition({ p, refs, onChange }: { p: PropositionMoyens; refs: ReferentielProposition; onChange: (p: PropositionMoyens) => void }) {
  const { t, lang } = useI18n();
  const { notify } = useToast();
  const [agents, setAgents] = useState<{ id: number; coche: boolean }[]>(p.agents.map((a) => ({ id: a.agent_id, coche: true })));
  const [taches, setTaches] = useState<(TacheProposee & { coche: boolean })[]>(p.taches.map((x) => ({ ...x, coche: true })));
  const [renforts, setRenforts] = useState<LigneRenfort[]>(
    p.renforts.map((r) => ({ module_id: r.module_id, coche: true, agents: r.agents, moyens: r.moyens.map((m) => ({ ...m, coche: true })) })),
  );
  const [pending, setPending] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const nomLibre = (id: number) => p.agents_libres.find((a) => a.agent_id === id);
  const choisis = new Set(agents.map((a) => a.id));
  const restants = p.agents_libres.filter((a) => !choisis.has(a.agent_id));
  const nbCoches = agents.filter((a) => a.coche).length + taches.filter((x) => x.coche).length + renforts.filter((r) => r.coche).length;

  async function valider() {
    setPending(true);
    setErr(null);
    try {
      const v = await propositionActions.valider(p.id, {
        agents: agents.filter((a) => a.coche).map((a) => a.id),
        taches: taches.filter((x) => x.coche).map(({ code, priorite }) => ({ code, priorite })),
        renforts: renforts
          .filter((r) => r.coche)
          .map((r) => ({ module_id: r.module_id, agents: r.agents, moyens: r.moyens.filter((m) => m.coche).map(({ type, quantite }) => ({ type, quantite })) })),
      });
      onChange(v);
      notify(t("s7.pm.envoye"));
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  const retraits = retraitsParMotif(p.retirees);
  return (
    <div className="prop-moyens__corps" aria-live="polite">
      <p className="prop-moyens__badges">
        {p.exercice && <span className="prop-moyens__badge is-exercice">{t("s7.pm.exercice")}</span>}
        {p.mode === "regles" && <span className="prop-moyens__badge">{t("s7.pm.sansIa")}</span>}
        {p.mode === "regles" && p.repli && (
          <span className="pro-sources">{t(REPLIS.includes(p.repli) ? `s7.pm.repli.${p.repli}` : "s7.pm.repli.injoignable")}</span>
        )}
      </p>

      {p.statut === "insuffisante" && (
        <div className="pro-banner tone-warning is-compact">
          <strong>{t("s7.pm.insuffisant")}</strong>
          <ul className="pro-list">
            {p.manques.map((m) => (
              <li key={m}>{libelle(refs.manques, m, lang)}</li>
            ))}
          </ul>
        </div>
      )}
      {retraits.length > 0 && (
        <p className="pro-sources">
          {t("s7.pm.retirees", { n: p.retirees.length })}{" "}
          {retraits.map(([motif, n]) => `${n} × ${libelle(refs.motifs_retrait, motif, lang)}`).join(" · ")}
        </p>
      )}

      {p.statut === "validee" ? (
        <Resultat p={p} />
      ) : (
        p.statut === "proposee" && (
          <>
            <h4 className="prop-moyens__h4">{t("s7.pm.agents")}</h4>
            {agents.length === 0 && <p className="pro-sub">{t("s7.pm.aucunAgent")}</p>}
            <ul className="prop-moyens__lignes">
              {agents.map((a, i) => {
                const info = nomLibre(a.id);
                return (
                  <li key={`${i}-${a.id}`}>
                    <label className="prop-moyens__coche">
                      <input
                        type="checkbox"
                        checked={a.coche}
                        onChange={(e) => setAgents((l) => l.map((x, j) => (j === i ? { ...x, coche: e.target.checked } : x)))}
                      />
                      <span className="sr-only">{t("s7.pm.garder")}</span>
                    </label>
                    <select
                      className="pro-input"
                      aria-label={t("s7.pm.nomAgent")}
                      value={a.id}
                      onChange={(e) => setAgents((l) => l.map((x, j) => (j === i ? { ...x, id: Number(e.target.value) } : x)))}
                    >
                      {[info, ...restants].filter(Boolean).map((x) => (
                        <option key={x!.agent_id} value={x!.agent_id}>
                          {x!.nom}
                          {x!.distance_km !== null ? ` · ${t("s7.pm.km", { d: x!.distance_km.toLocaleString(lang) })}` : ""}
                        </option>
                      ))}
                    </select>
                  </li>
                );
              })}
            </ul>
            {restants.length > 0 && agents.length < AGENTS_PAR_LIGNE_MAX && (
              <button
                type="button"
                className="rc-btn rc-btn--soft rc-btn--small"
                onClick={() => setAgents((l) => [...l, { id: restants[0].agent_id, coche: true }])}
              >
                {t("s7.pm.ajouterAgent")}
              </button>
            )}
            <p className="pro-sources">{t("s7.pm.agentsAide", { n: p.agents_libres.length })}</p>

            <h4 className="prop-moyens__h4">{t("s7.pm.taches")}</h4>
            <ul className="prop-moyens__lignes">
              {taches.map((x, i) => (
                <li key={x.code}>
                  <label className="prop-moyens__coche">
                    <input
                      type="checkbox"
                      checked={x.coche}
                      onChange={(e) => setTaches((l) => l.map((y, j) => (j === i ? { ...y, coche: e.target.checked } : y)))}
                    />
                    <span>{libelle(refs.taches, x.code, lang)}</span>
                  </label>
                  <select
                    className="pro-input"
                    aria-label={t("s7.pm.priorite")}
                    value={x.priorite}
                    onChange={(e) => setTaches((l) => l.map((y, j) => (j === i ? { ...y, priorite: Number(e.target.value) } : y)))}
                  >
                    {refs.priorites.map((pr) => (
                      <option key={pr.code} value={pr.code}>
                        {lang === "ar" ? pr.ar : pr.fr}
                      </option>
                    ))}
                  </select>
                </li>
              ))}
            </ul>

            {renforts.length > 0 && (
              <>
                <h4 className="prop-moyens__h4">{t("s7.pm.renforts")}</h4>
                <p className="pro-sources">{t("s7.pm.renfortsAide")}</p>
                <ul className="prop-moyens__lignes">
                  {renforts.map((r, i) => {
                    const info = p.renforts.find((x) => x.module_id === r.module_id)!;
                    const maj = (f: (x: LigneRenfort) => LigneRenfort) => setRenforts((l) => l.map((y, j) => (j === i ? f(y) : y)));
                    return (
                      <li key={r.module_id} className="prop-moyens__renfort">
                        <label className="prop-moyens__coche">
                          <input type="checkbox" checked={r.coche} onChange={(e) => maj((y) => ({ ...y, coche: e.target.checked }))} />
                          <span>
                            {t("s7.pm.module", { n: info.module_numero, nom: lang === "ar" && info.module_nom_ar ? info.module_nom_ar : info.module_nom })}
                          </span>
                        </label>
                        <select
                          className="pro-input"
                          aria-label={t("s7.pm.nbAgents")}
                          value={r.agents}
                          onChange={(e) => maj((y) => ({ ...y, agents: Number(e.target.value) }))}
                        >
                          {plage(Math.max(10, info.agents)).map((n) => (
                            <option key={n} value={n}>
                              {t("s7.pm.nAgents", { n })}
                            </option>
                          ))}
                        </select>
                        {r.moyens.map((m, k) => (
                          <span key={m.type} className="prop-moyens__moyen">
                            <label className="prop-moyens__coche">
                              <input
                                type="checkbox"
                                checked={m.coche}
                                onChange={(e) => maj((y) => ({ ...y, moyens: y.moyens.map((z, q) => (q === k ? { ...z, coche: e.target.checked } : z)) }))}
                              />
                              <span>{libelle(refs.types_moyen, m.type, lang)}</span>
                            </label>
                            <select
                              className="pro-input"
                              aria-label={t("s7.pm.quantite")}
                              value={m.quantite}
                              onChange={(e) =>
                                maj((y) => ({ ...y, moyens: y.moyens.map((z, q) => (q === k ? { ...z, quantite: Number(e.target.value) } : z)) }))
                              }
                            >
                              {plage(info.moyens[k]?.quantite ?? 1).map((n) => (
                                <option key={n} value={n}>
                                  {n}
                                </option>
                              ))}
                            </select>
                          </span>
                        ))}
                        {info.missions.length > 0 && (
                          <p className="pro-sources">{t("s7.pm.missions", { m: info.missions.map((x) => x.texte).join(" · ") })}</p>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </>
            )}

            {err && <p className="pro-banner tone-danger is-compact">{err}</p>}
            <button type="button" className="rc-btn rc-btn--primary" disabled={pending || nbCoches === 0} onClick={() => void valider()}>
              {pending ? t("s7.pm.envoi") : t("s7.pm.valider", { n: nbCoches })}
            </button>
            <p className="pro-sources">{t("s7.pm.rienSansClic")}</p>
          </>
        )
      )}
      <Avis p={p} refs={refs} onChange={onChange} />
    </div>
  );
}

function Resultat({ p }: { p: PropositionMoyens }) {
  const { t } = useI18n();
  const renforts = p.resultat?.renforts ?? [];
  return (
    <div className="pro-banner tone-success is-compact">
      <p>{t("s7.pm.valide")}</p>
      {renforts.map((r) => (
        <p key={r.module_numero} className="pro-sources">
          {t(r.etat === "a_valider" ? "s7.pm.renfortPcf" : "s7.pm.renfortEnvoye", { n: r.module_numero })}
        </p>
      ))}
    </div>
  );
}

function Avis({ p, refs, onChange }: { p: PropositionMoyens; refs: ReferentielProposition; onChange: (p: PropositionMoyens) => void }) {
  const { t, lang } = useI18n();
  const { notify } = useToast();
  const [avis, setAvis] = useState<"utile" | "pas_utile" | null>(null);
  const [motif, setMotif] = useState("");
  const [precision, setPrecision] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  if (p.avis && !avis) {
    return (
      <p className="pro-sources">
        {t("s7.pm.avisDonne", { avis: t(`s7.pm.avis.${p.avis}`), motif: libelle(refs.motifs_avis[p.avis], p.avis_motif ?? "", lang) })}
      </p>
    );
  }

  async function enregistrer() {
    if (!avis || !motif) {
      setErr(t("s7.pm.avisChoisir"));
      return;
    }
    if (motif === "autre" && precision.trim().length < 3) {
      setErr(t("s7.pm.avisPreciser"));
      return;
    }
    setPending(true);
    setErr(null);
    try {
      onChange(await propositionActions.avis(p.id, avis, motif, precision.trim()));
      setAvis(null);
      notify(t("s7.pm.avisEnregistre"));
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="prop-moyens__avis pro-form">
      <h4 className="prop-moyens__h4">{t("s7.pm.avisTitre")}</h4>
      <div className="prop-moyens__choix" role="group" aria-label={t("s7.pm.avisTitre")}>
        {(["utile", "pas_utile"] as const).map((code) => (
          <button
            key={code}
            type="button"
            className={`rc-btn ${avis === code ? "rc-btn--primary" : "rc-btn--soft"} rc-btn--small`}
            aria-pressed={avis === code}
            onClick={() => {
              setAvis(code);
              setMotif("");
            }}
          >
            {t(`s7.pm.avis.${code}`)}
          </button>
        ))}
      </div>
      {avis && (
        <>
          <Field label={t("s7.pm.avisMotif")} wide>
            <select className="pro-input" value={motif} onChange={(e) => setMotif(e.target.value)}>
              <option value="">{t("s7.pm.avisChoisirMotif")}</option>
              {refs.motifs_avis[avis].map((m) => (
                <option key={m.code} value={m.code}>
                  {lang === "ar" ? m.ar : m.fr}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t("s7.pm.avisPrecision")} wide>
            <TexteDictable value={precision} onChange={setPrecision} maxLength={PRECISION_AVIS_MAX} rows={2} />
          </Field>
          {err && <p className="pro-banner tone-danger is-compact">{err}</p>}
          <button type="button" className="rc-btn rc-btn--primary rc-btn--small" disabled={pending} onClick={() => void enregistrer()}>
            {t("s7.pm.avisEnregistrer")}
          </button>
        </>
      )}
    </div>
  );
}
