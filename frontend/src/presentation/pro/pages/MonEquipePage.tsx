// OC-10 (D11, D12, D17) : le directeur de module (PCF) compose son équipe : ses deux suppléants (PCO) et ses agents
// (moyens humains), choisis parmi les comptes proposés par le serveur ; ses moyens matériels se recensent dans l'écran
// Moyens existant. Un directeur désigné pour le prochain semestre prépare déjà son équipe (droits de préparation),
// même s'il n'a pas encore de rôle. Écran par étapes : le semestre (s'il y en a deux), puis suppléants, agents, moyens.

import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { designationActions, useMonEquipe } from "../../../application/designations";
import { useI18n } from "../../../application/i18n";
import { errorMessage } from "../../../application/useAsync";
import { can } from "../../../domain/auth";
import {
  jjmmaaaa,
  MOTIF_MIN,
  retirable,
  SUPPLEANTS_MAX,
  type Designation,
  type PeriodeCode,
  type Reprise,
  type RoleDesigne,
} from "../../../domain/designations";
import { lignePcf } from "../autorite";
import { ReasonDialog } from "../dialogs";
import { ChoixPersonne, EtatBadge, PersonneDesignee, ResultatReprise } from "../designationsBits";
import { libellePeriode, lieuUnite } from "../designationsLibelles";
import { useLienPro } from "../espacePlanEtat";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Chips, Empty, PageHead, Panel } from "../ui";
import "./designations.css";

type Etape = "suppleants" | "agents" | "moyens";

export default function MonEquipePage() {
  const i18n = useI18n();
  const { t, tc } = i18n;
  const space = useSpace();
  // Dans l'espace du plan, les liens mènent aux vues de l'espace (sans en sortir) ; sans vue, pas de lien.
  const lien = useLienPro();
  const { user } = useAuth();
  const { notify, fail } = useToast();
  const [params, setParams] = useSearchParams();
  const demande = params.get("periode");
  const periodeDemandee: PeriodeCode | undefined = demande === "en_cours" || demande === "prochaine" ? demande : undefined;
  const equipe = useMonEquipe(periodeDemandee);
  const data = equipe.data;
  // Semestre demandé par un lien qui n'est plus valable (bascule passée ou reportée) : on laisse le serveur choisir.
  useEffect(() => {
    if (periodeDemandee && equipe.error) setParams({}, { replace: true });
  }, [periodeDemandee, equipe.error, setParams]);
  const [etape, setEtape] = useState<Etape>("suppleants");
  const [choix, setChoix] = useState<RoleDesigne | null>(null);
  const [retrait, setRetrait] = useState<Designation | null>(null);
  const [reprise, setReprise] = useState<Reprise | null>(null);
  const [pending, setPending] = useState(false);

  const wilaya = data?.unite.niveau === "wilaya";
  const lieu = data ? lieuUnite(i18n, data.unite.territoire_nom, data.unite.niveau) : "";
  const prochaine = data?.periode_code === "prochaine";
  const date = data ? jjmmaaaa(data.periode.debut) : "";
  /** Pendant un plan déclenché, une désignation active ne se retire pas (le serveur refuse, 409). */
  const fige = (d: Designation) => !!data?.bloque && d.etat !== "prevue";

  /** Nom du semestre de chaque choix : celui affiché, sinon celui que donne le profil (GET /api/auth/me). */
  const nomPeriode = (code: PeriodeCode) => {
    if (data && code === data.periode_code) return libellePeriode(i18n, data.periode);
    const p = code === "en_cours" ? user?.periode_en_cours : user?.designation_prochaine?.periode;
    return p ? libellePeriode(i18n, p) : t(`cycle.periode.${code}`);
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

  const plus = (
    <>
      <p>{t("des.eq.plus")}</p>
      {wilaya && <p>{t("des.eq.plusWilaya")}</p>}
    </>
  );

  return (
    <div className="rc-page">
      <PageHead title={t("des.eq.title")} lead={t("des.eq.lead")} leadPlus={plus} />
      {equipe.error && <p className="pro-banner tone-danger is-compact">{equipe.error}</p>}

      {data && data.periodes_possibles.length > 1 && (
        <Panel title={t("des.step.semestre")}>
          <div className="des-semestres" role="radiogroup" aria-label={t("des.step.semestre")}>
            {data.periodes_possibles.map((code) => (
              <label key={code} className={`pro-choice des-semestre${data.periode_code === code ? " is-active" : ""}`}>
                <input
                  type="radio"
                  name="eq-periode"
                  checked={data.periode_code === code}
                  onChange={() => {
                    setReprise(null);
                    setParams({ periode: code }, { replace: true });
                  }}
                />
                <span>{nomPeriode(code)}</span>
              </label>
            ))}
          </div>
        </Panel>
      )}

      {data && (
        <Panel
          title={`${lignePcf(i18n, data.unite.titre_directeur, data.unite.numero)} — ${lieu}`}
          action={
            prochaine ? (
              <button type="button" className={btn(space, "soft", true)} title={t("des.eq.reprendreHint", { periode: libellePeriode(i18n, data.periode) })}
                disabled={pending} onClick={() => void reprendre()}>
                {t("des.eq.reprendre")}
              </button>
            ) : undefined
          }
        >
          <p className="pro-sub">
            <Badge tone="info">{libellePeriode(i18n, data.periode)}</Badge> <EtatBadge d={data.directeur} />
            {data.directeur.etat === "prevue" && ` ${t("des.eq.prevu", { date })}`}
          </p>
          {data.bloque && <p className="pro-banner tone-warning is-compact">{t("des.eq.bloque")}</p>}
          {data.plan_fige && <p className="pro-banner tone-neutral is-compact">{t("des.planFige")}</p>}
          {reprise && <ResultatReprise reprise={reprise} onClose={() => setReprise(null)} />}

          <Chips<Etape>
            label={t("des.eq.steps")}
            value={etape}
            onChange={setEtape}
            options={[
              { value: "suppleants", label: `1. ${t("des.eq.step.suppleants")}` },
              { value: "agents", label: `2. ${t("des.eq.step.agents")}` },
              { value: "moyens", label: `3. ${t("des.eq.step.moyens")}` },
            ]}
          />

          {etape === "suppleants" && (
            <div className="des-slots">
              {/* Tous les suppléants reçus (une base reprise peut en avoir plus de deux : ils restent visibles et retirables),
                  puis les places libres jusqu'à deux. */}
              {data.suppleants.map((s) => (
                <PersonneDesignee
                  key={s.id}
                  d={s}
                  action={
                    retirable(s) && (
                      <button type="button" className={btn(space, "soft", true)} disabled={fige(s)} onClick={() => setRetrait(s)}>
                        {t("des.retirer")}
                      </button>
                    )
                  }
                />
              ))}
              {/* Équipe maintenue (plan déclenché, bascule reportée) : lecture seule, pas de place à pourvoir. */}
              {!data.bloque && !data.plan_fige && Array.from({ length: Math.max(0, SUPPLEANTS_MAX - data.suppleants.length) }, (_, i) => (
                <div key={`libre-${i}`} className="des-personne is-libre">
                  <span className="des-personne__text">
                    <strong>{t("des.eq.place")}</strong>
                  </span>
                  <span className="des-personne__action">
                    <button type="button" className={btn(space, "primary", true)} onClick={() => setChoix("responsable_module")}>
                      {t("des.eq.choisirSupp")}
                    </button>
                  </span>
                </div>
              ))}
              {data.suppleants.length >= SUPPLEANTS_MAX && <p className="pro-sub">{t("des.eq.suppMax")}</p>}
            </div>
          )}

          {etape === "agents" && (
            <div className="des-slots">
              {!data.bloque && !data.plan_fige && (
                <div className="s3-actions">
                  <button type="button" className={btn(space, "primary", true)} onClick={() => setChoix("agent_module")}>
                    {t("des.eq.ajouterAgent")}
                  </button>
                </div>
              )}
              {data.agents.length === 0 ? (
                <Empty>{t("des.eq.noAgents")}</Empty>
              ) : (
                data.agents.map((a) => (
                  <PersonneDesignee
                    key={a.id}
                    d={a}
                    showLibelle={false}
                    action={
                      retirable(a) && (
                        <button type="button" className={btn(space, "soft", true)} disabled={fige(a)} onClick={() => setRetrait(a)}>
                          {t("des.retirer")}
                        </button>
                      )
                    }
                  />
                ))
              )}
            </div>
          )}

          {etape === "moyens" && (
            <div className="des-slots">
              {prochaine ? (
                <>
                  <p>{t("des.eq.moyensProchaine", { date })}</p>
                  {can(user, "fiche:rediger") && lien("fiche") && (
                    <div className="s3-actions">
                      <Link className={btn(space, "soft")} to={lien("fiche")!}>{t("des.eq.fiche")}</Link>
                    </div>
                  )}
                </>
              ) : (
                <>
                  <p>{t("des.eq.moyensEnCours")}</p>
                  {can(user, "moyen:gerer") && lien("moyens") && (
                    <div className="s3-actions">
                      <Link className={btn(space, "primary")} to={lien("moyens")!}>{t("des.eq.moyensLink")}</Link>
                    </div>
                  )}
                </>
              )}
            </div>
          )}
        </Panel>
      )}

      {choix && data && (
        <ChoixPersonne
          titre={t(choix === "agent_module" ? "des.cand.title.agent" : "des.cand.title.suppleant")}
          role={choix}
          periode={data.periode_code}
          periodeInfo={data.periode}
          moduleId={data.unite.module_id}
          lieu={lieu}
          wilaya={wilaya ? tc(data.unite.territoire_nom) : undefined}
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
    </div>
  );
}
