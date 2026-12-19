// OC-10 (D10, D17) : le secrétaire général (de la wilaya pour le plan de wilaya, de la commune pour le plan communal)
// désigne le directeur (PCF) de chacun des 13 modules, parmi les comptes existants. Écran par étapes : 1. le semestre
// (en cours, ou le prochain pendant la préparation) ; 2. les 13 modules avec le titre réel du directeur ; 3. une
// fenêtre pour choisir la personne parmi les comptes proposés par le serveur, remplacer ou retirer (motif). Les
// refus du serveur (règles de la désignation) s'affichent tels quels.

import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { designationActions, useEtatCycle, useUnites } from "../../../application/designations";
import { useI18n } from "../../../application/i18n";
import { errorMessage } from "../../../application/useAsync";
import {
  definitive,
  jjmmaaaa,
  MOTIF_MIN,
  MOTIFS_BASCULE,
  PRECISION_BASCULE_MAX,
  retirable,
  type Designation,
  type MotifBascule,
  type PeriodeCode,
  type Reprise,
  type Unite,
} from "../../../domain/designations";
import TexteDictable from "../../components/TexteDictable";
import { ReasonDialog } from "../dialogs";
import { ChoixPersonne, PersonneDesignee, ResultatReprise } from "../designationsBits";
import { courtPeriode, libellePeriode } from "../designationsLibelles";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Drawer, Field, PageHead, Panel } from "../ui";
import "../renforts.css";
import "./designations.css";

export default function DesignationsPage() {
  const i18n = useI18n();
  const { t, tc, lang } = i18n;
  const space = useSpace();
  const { user } = useAuth();
  const { notify, fail } = useToast();
  const [params, setParams] = useSearchParams();
  const etat = useEtatCycle(user);
  const demande = params.get("periode");
  const periode: PeriodeCode | null = demande === "en_cours" || demande === "prochaine" ? demande : null;
  const e = etat.data;
  // « prochaine » seulement pendant la préparation (le serveur refuse sinon, 422).
  const periodeValide = periode === "prochaine" && e && !e.fenetre_ouverte ? null : periode;
  const unites = useUnites(e ? periodeValide : null);
  const [choix, setChoix] = useState<Unite | null>(null);
  const [retrait, setRetrait] = useState<Designation | null>(null);
  const [bascule, setBascule] = useState<Unite | null>(null);
  const [reprise, setReprise] = useState<Reprise | null>(null);
  const [pending, setPending] = useState(false);

  const lieu = user?.territoire_nom ? tc(user.territoire_nom) : "";
  const niveau = user?.territoire_niveau === "wilaya" ? "wilaya" : "commune";
  const lieuComplet = niveau === "wilaya" ? t("des.lieu.wilaya", { nom: lieu }) : lieu;
  const periodeInfo = e ? (periodeValide === "prochaine" ? e.prochaine : e.en_cours) : null;
  const rows = unites.data ?? [];
  const bloque = rows.some((u) => u.bloque);
  const planFige = rows.find((u) => u.plan_fige)?.plan_fige ?? null;

  const choisir = (code: PeriodeCode) => {
    setReprise(null);
    setParams({ periode: code }, { replace: true });
  };

  async function reprendre() {
    setPending(true);
    try {
      setReprise(await designationActions.reprendre());
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="rc-page">
      <PageHead title={t("des.sg.title")} lead={t("des.sg.lead")} leadPlus={<p>{t("des.sg.plus")}</p>} />
      {etat.error && <p className="pro-banner tone-danger is-compact">{etat.error}</p>}

      {e && (
        <Panel title={t("des.step.semestre")}>
          <div className="des-semestres" role="radiogroup" aria-label={t("des.step.semestre")}>
            <label className={`pro-choice des-semestre${periodeValide === "en_cours" ? " is-active" : ""}`}>
              <input type="radio" name="des-periode" checked={periodeValide === "en_cours"} onChange={() => choisir("en_cours")} />
              <span>
                {t("des.sem.enCours", { periode: libellePeriode(i18n, e.en_cours) })}
                <small>{t("des.sem.enCours.sub")}</small>
              </span>
            </label>
            {e.fenetre_ouverte ? (
              <label className={`pro-choice des-semestre${periodeValide === "prochaine" ? " is-active" : ""}`}>
                <input type="radio" name="des-periode" checked={periodeValide === "prochaine"} onChange={() => choisir("prochaine")} />
                <span>
                  {t("des.sem.prochaine", { periode: libellePeriode(i18n, e.prochaine), date: jjmmaaaa(e.prochaine.echeance) })}
                  <small>{t("des.sem.prochaine.sub", { date: jjmmaaaa(e.prochaine.echeance) })}</small>
                </span>
              </label>
            ) : (
              <p className="pro-sub">
                {t("des.sem.fermee", { periode: libellePeriode(i18n, e.prochaine), date: jjmmaaaa(e.prochaine.fenetre_debut) })}
              </p>
            )}
          </div>
        </Panel>
      )}

      {periodeValide && periodeInfo && (
        <Panel
          // Suite 10 (lot C, P2) : où en est la désignation, d'un coup d'œil (« 9/13 désignés »).
          title={`${t("des.step.modules", { periode: libellePeriode(i18n, periodeInfo) })} · ${t("p2.desCompteur", {
            n: rows.filter((u) => !!u.directeur).length,
            total: rows.length,
          })}`}
          action={
            periodeValide === "prochaine" ? (
              <button
                type="button"
                className={btn(space, "soft", true)}
                title={t("des.sg.reprendreHint")}
                disabled={pending}
                onClick={() => void reprendre()}
              >
                {t("des.sg.reprendre", { periode: courtPeriode(i18n, e?.en_cours) })}
              </button>
            ) : undefined
          }
        >
          {unites.error && <p className="pro-banner tone-danger is-compact">{unites.error}</p>}
          {bloque && <p className="pro-banner tone-warning is-compact">{t("des.sg.bloque", { lieu: lieuComplet })}</p>}
          {planFige && <p className="pro-banner tone-neutral is-compact">{t("des.planFige")}</p>}
          {reprise && <ResultatReprise reprise={reprise} onClose={() => setReprise(null)} />}
          <ul className="des-modules">
            {rows.map((u) => {
              const d = u.directeur;
              // Poste occupé pendant un plan déclenché : ni remplacement ni retrait (le serveur refuse, 409).
              const fige = !!d && u.bloque && d.etat !== "prevue";
              return (
                <li key={u.module_id} className="des-module">
                  <div className="des-module__head">
                    <span className="des-module__num">{u.numero}</span>
                    <span className="des-module__titre">
                      <strong>{tc(u.titre_directeur)}</strong>
                      <small>{lang === "ar" && u.nom_arabe ? u.nom_arabe : u.nom}</small>
                    </span>
                  </div>
                  <div className="des-module__body">
                    {d ? (
                      <PersonneDesignee d={d} showLibelle={false} />
                    ) : (
                      <Badge tone="warning">{t("des.aDesigner")}</Badge>
                    )}
                    {d && (
                      <small className="pro-sub">
                        {u.suppleants.length > 0
                          ? t("des.sg.suppleants", { noms: u.suppleants.map((s) => s.nom_complet).join(", ") })
                          : t("des.sg.noSupp")}
                      </small>
                    )}
                  </div>
                  <div className="des-module__actions">
                    {planFige ? null : d && definitive(d) ? (
                      <small className="pro-sub">{t("des.definitive")}</small>
                    ) : (
                      <button
                        type="button"
                        className={btn(space, "primary", true)}
                        disabled={fige}
                        onClick={() => setChoix(u)}
                      >
                        {t("des.designer")}
                      </button>
                    )}
                    {d && retirable(d) && (
                      <button type="button" className={btn(space, "soft", true)} disabled={fige} onClick={() => setRetrait(d)}>
                        {t("des.retirer")}
                      </button>
                    )}
                    {/* Seule exception à l'équipe figée : le directeur en fonction ne peut plus exercer. Visible même
                        quand le plan du semestre est approuvé ; le serveur contrôle tout. */}
                    {d && (d.etat === "en_vigueur" || d.etat === "reconduite") && (
                      <>
                        <button type="button" className={btn(space, "soft", true)} onClick={() => setBascule(u)}>
                          {t("des.bas.bouton")}
                        </button>
                        {/* Suite 10, décision 8 : seul le passage au suppléant n° 1 existe ; on montre en clair à qui il
                            passerait (avant : seulement dans une info-bulle). Rien d'autre ne change. */}
                        <small className="pro-sub des-module__n1">
                          {u.suppleant_n1 ? t("des.bas.n1", { nom: u.suppleant_n1.nom_complet }) : t("des.bas.sansSuppleant")}
                        </small>
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </Panel>
      )}

      {choix && periodeValide && periodeInfo && (
        <ChoixPersonne
          titre={t(choix.directeur ? "des.cand.title.remplacer" : "des.cand.title.directeur", { n: choix.numero })}
          role="directeur_module"
          periode={periodeValide}
          periodeInfo={periodeInfo}
          moduleId={choix.module_id}
          lieu={lieuComplet}
          remplace={choix.directeur}
          onClose={() => setChoix(null)}
        />
      )}
      {retrait && (
        <ReasonDialog
          title={t("des.ret.title", { nom: retrait.nom_complet })}
          label={t("des.ret.label")}
          phrases="retraitDesignation"
          hint={t("des.ret.hint")}
          confirmLabel={t("des.retirer")}
          minLength={MOTIF_MIN}
          danger
          onConfirm={async (motif) => {
            const d = await designationActions.retirer(retrait.id, motif);
            notify(t("des.toast.retire", { nom: d.nom_complet }));
          }}
          onClose={() => setRetrait(null)}
        />
      )}
      {bascule?.directeur && (
        <BasculeDialog
          unite={bascule}
          directeur={bascule.directeur}
          onDone={(message) => notify(message)}
          onClose={() => setBascule(null)}
        />
      )}
    </div>
  );
}

/** Le directeur ne peut plus exercer : motif prédéfini (puces), précision facultative (dictée), confirmation explicite
 *  du nom du suppléant n° 1 qui prend le commandement. Sans suppléant en fonction, rien n'est possible. */
function BasculeDialog({ unite, directeur, onDone, onClose }: {
  unite: Unite;
  directeur: Designation;
  onDone: (message: string) => void;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const [motif, setMotif] = useState<MotifBascule | null>(null);
  const [precision, setPrecision] = useState("");
  const [confirme, setConfirme] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const n1 = unite.suppleant_n1 ?? null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!n1) return;
    if (!motif) {
      setError(t("des.bas.choisirMotif"));
      return;
    }
    if (!confirme) {
      setError(t("des.bas.cocher"));
      return;
    }
    setPending(true);
    setError(null);
    try {
      const b = await designationActions.basculerSuppleant(directeur.id, motif, precision.trim() || null);
      onDone(t("des.toast.bascule", { nouveau: b.nouveau_nom, ancien: b.ancien_nom, n: b.module_numero }));
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("des.bas.title", { n: unite.numero, nom: directeur.nom_complet })}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>
            {t("common.cancel")}
          </button>
          {n1 && (
            <button type="submit" form="bascule-form" className={btn(space, "danger")} disabled={pending || !motif || !confirme}>
              {t("des.bas.valider")}
            </button>
          )}
        </div>
      }
    >
      <form id="bascule-form" className="pro-form" onSubmit={submit} noValidate>
        <p className="pro-sub is-wide">{t("des.bas.intro")}</p>
        {!n1 ? (
          <p className="pro-banner tone-warning is-compact is-wide">{t("des.bas.sansSuppleant")}</p>
        ) : (
          <>
            <Field label={t("des.bas.motif")} wide>
              <div className="renfort-suggestions" role="group" aria-label={t("des.bas.motif")}>
                {MOTIFS_BASCULE.map((code) => (
                  <button key={code} type="button" className={motif === code ? "is-active" : ""} aria-pressed={motif === code} onClick={() => setMotif(code)}>
                    {t(`des.bas.motif.${code}`)}
                  </button>
                ))}
              </div>
            </Field>
            <Field label={t("des.bas.precision")} hint={t("des.bas.precisionHint")} wide>
              <TexteDictable rows={3} maxLength={PRECISION_BASCULE_MAX} value={precision} onChange={setPrecision} />
            </Field>
            <p className="pro-banner tone-neutral is-compact is-wide">{t("des.bas.confirmation", { nom: n1.nom_complet, n: unite.numero })}</p>
            <label className={`pro-choice is-wide${confirme ? " is-active" : ""}`}>
              <input type="checkbox" checked={confirme} onChange={() => setConfirme((v) => !v)} />
              <span>{t("des.bas.confirmer", { nom: n1.nom_complet })}</span>
            </label>
          </>
        )}
        {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
      </form>
    </Drawer>
  );
}
