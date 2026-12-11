// Pièces communes des écrans de l'OC-10 : libellés des semestres (« ORSEC S1 2027 », « ORSEC س1 2027 »), d'une
// désignation et de son état, ligne d'une personne désignée, fenêtre de choix d'une personne parmi les comptes
// proposés par le serveur (pas de saisie libre), résultat de « Reprendre l'équipe ».

import { formatNumero } from "../../domain/numeros";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { designationActions } from "../../application/designations";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import {
  jjmmaaaa,
  type Candidat,
  type Designation,
  type Periode,
  type PeriodeCode,
  type Reprise,
  type RoleDesigne,
} from "../../domain/designations";
import { ETAT_DESIGNATION_TONE, libelleDesignation, libellePeriode } from "./designationsLibelles";
import { btn, useSpace } from "./space";
import { useToast } from "./useToast";
import { Badge, Drawer, Empty, Field } from "./ui";

export function EtatBadge({ d }: { d: Designation }) {
  const { t } = useI18n();
  return <Badge tone={ETAT_DESIGNATION_TONE[d.etat]}>{t(`des.etat.${d.etat}`)}</Badge>;
}

/** Une personne désignée : nom, rôle de l'époque, état, qui l'a désignée, dates ; bouton facultatif. */
export function PersonneDesignee({
  d,
  action,
  showLibelle = true,
}: {
  d: Designation;
  action?: ReactNode;
  showLibelle?: boolean;
}) {
  const i18n = useI18n();
  const { t } = i18n;
  const dates = [
    d.etat === "prevue" && d.periode.debut ? t("des.debut", { date: jjmmaaaa(d.periode.debut) }) : null,
    d.fin_le ? t("des.fin", { date: jjmmaaaa(d.fin_le) }) : null,
  ].filter(Boolean);
  return (
    <div className="des-personne">
      <div className="des-personne__text">
        <strong>{d.nom_complet}</strong>
        {showLibelle && <span>{libelleDesignation(i18n, d)}</span>}
        <small>
          {d.designe_par ? t("des.par", { nom: d.designe_par }) : t("des.parPlateforme")}
          {dates.length > 0 && ` · ${dates.join(" · ")}`}
          {d.motif_fin && ` · ${d.motif_fin}`}
        </small>
      </div>
      <span className="des-personne__badges">
        <EtatBadge d={d} />
        {!d.compte_actif && <Badge tone="danger">{t("des.compteInactif")}</Badge>}
      </span>
      {action && <span className="des-personne__action">{action}</span>}
    </div>
  );
}

/** Fenêtre de choix : les comptes proposés par le serveur (exactement ceux qu'il accepterait), une recherche, un
 *  bouton « Désigner ». Les refus du serveur s'affichent tels quels. */
export function ChoixPersonne({
  titre,
  role,
  periode,
  periodeInfo,
  moduleId,
  lieu,
  wilaya,
  remplace,
  onClose,
}: {
  titre: string;
  role: RoleDesigne;
  periode: PeriodeCode;
  periodeInfo: Periode;
  moduleId: number;
  /** Lieu de rattachement attendu (aide sous la liste). */
  lieu: string;
  /** Unité de wilaya : les agents viennent des communes de la wilaya (nom de la wilaya). */
  wilaya?: string;
  /** Directeur remplacé (le serveur termine sa désignation dans la même opération). */
  remplace?: Designation | null;
  onClose: () => void;
}) {
  const i18n = useI18n();
  const { t } = i18n;
  const space = useSpace();
  const { notify } = useToast();
  const [q, setQ] = useState("");
  const [liste, setListe] = useState<Candidat[] | null>(null);
  const [choix, setChoix] = useState<number | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  // Échec du chargement des candidats (refus de droits, préparation fermée…) : distinct d'une liste vide.
  const [erreurListe, setErreurListe] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  // Recherche côté serveur, un court instant après la frappe.
  useEffect(() => {
    let vivant = true;
    const minuteur = window.setTimeout(() => {
      designationActions
        .candidats({ role, periode, module_id: moduleId, q: q.trim() || undefined })
        .then((rows) => {
          if (!vivant) return;
          setListe(rows);
          setErreurListe(null);
        })
        .catch((err: unknown) => {
          if (!vivant) return;
          setListe(null);
          setErreurListe(errorMessage(err));
        });
    }, q ? 250 : 0);
    return () => {
      vivant = false;
      window.clearTimeout(minuteur);
    };
  }, [role, periode, moduleId, q]);

  const profil = role === "agent_module" ? "agent" : "responsable";
  const aide =
    role === "agent_module"
      ? wilaya ? t("des.cand.hint.agentWilaya", { nom: wilaya }) : t("des.cand.hint.agent", { lieu })
      : t(role === "directeur_module" ? "des.cand.hint.directeur" : "des.cand.hint.suppleant", { lieu });
  const effet =
    periode === "en_cours"
      ? t("des.cand.immediat")
      : t(role === "directeur_module" ? "des.cand.prochaineDir" : "des.cand.prochaine", { date: jjmmaaaa(periodeInfo.debut) });
  // Un choix qui n'est plus dans la liste (nouvelle recherche) ne compte plus.
  const choisi = liste?.some((c) => c.id === choix) ? choix : null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!choisi) return setErreur(t("des.cand.pick"));
    setPending(true);
    setErreur(null);
    try {
      const d = await designationActions.designer({ periode, role_code: role, compte_id: choisi, module_id: moduleId });
      notify(t("des.toast.designe", { nom: d.nom_complet, libelle: libelleDesignation(i18n, d), periode: libellePeriode(i18n, d.periode) }));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={titre}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>
            {t("common.cancel")}
          </button>
          <button type="submit" form="des-choix" className={btn(space, "primary")} disabled={pending || !choisi}>
            {pending ? t("des.cand.loading") : t("des.designer")}
          </button>
        </div>
      }
    >
      <form id="des-choix" className="pro-form" onSubmit={submit}>
        <p className="pro-sub is-wide">
          <Badge tone="info">{libellePeriode(i18n, periodeInfo)}</Badge> {effet}
        </p>
        {remplace && <p className="pro-banner tone-warning is-compact is-wide">{t("des.cand.replaceNote", { nom: remplace.nom_complet })}</p>}
        <Field label={t("des.cand.search")} wide>
          <input className="pro-input" type="search" value={q} onChange={(e) => setQ(e.target.value)} autoFocus />
        </Field>
        <div className="is-wide">
          {erreurListe ? (
            <p className="pro-banner tone-danger is-compact">{erreurListe}</p>
          ) : liste === null ? (
            <p className="pro-sub">{t("des.cand.loading")}</p>
          ) : liste.length === 0 ? (
            <Empty>{q.trim() ? t("des.cand.noMatch") : t(`des.cand.none.${profil}`, { lieu })}</Empty>
          ) : (
            <ul className="des-cands" role="radiogroup" aria-label={titre}>
              {liste.map((c) => (
                <li key={c.id}>
                  <label className={`des-cand${choisi === c.id ? " is-active" : ""}`}>
                    <input type="radio" name="des-candidat" checked={choisi === c.id} onChange={() => setChoix(c.id)} />
                    <span className="des-cand__text">
                      <strong>{c.nom_complet}</strong>
                      <span dir="ltr">{c.email}</span>
                      <small>
                        {[c.territoire_nom ? i18n.tc(c.territoire_nom) : null, c.role_actuel_libelle].filter(Boolean).join(" · ")}
                      </small>
                      {c.numeros.length > 0 && (
                        <small dir="ltr">
                          <bdi>{c.numeros.map(formatNumero).join(" · ")}</bdi>
                        </small>
                      )}
                      {!c.numeros_complets && <small className="des-cand__warn">{t("des.numerosIncomplets")}</small>}
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          )}
          <p className="pro-sub">{aide}</p>
        </div>
        {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
      </form>
    </Drawer>
  );
}

/** Résultat de « Reprendre » : qui est désigné pour le prochain semestre, qui ne l'est pas et pourquoi. */
export function ResultatReprise({ reprise, onClose }: { reprise: Reprise; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const rien = reprise.creees.length === 0 && reprise.non_reprises.length === 0;
  return (
    <div className={`pro-callout${reprise.creees.length === 0 ? " tone-warning" : ""}`} role="status">
      {rien && <p>{t("des.reprise.rien")}</p>}
      {reprise.creees.length > 0 && (
        <>
          <strong>{t("des.reprise.creees")}</strong>
          <p>{reprise.creees.map((d) => d.nom_complet).join(", ")}</p>
        </>
      )}
      {reprise.non_reprises.length > 0 && (
        <>
          <strong>{t("des.reprise.non")}</strong>
          <ul className="des-raisons">
            {reprise.non_reprises.map((n) => (
              <li key={n.compte_id}>
                {n.nom} — {n.raison}
              </li>
            ))}
          </ul>
        </>
      )}
      <button type="button" className={btn(space, "soft", true)} onClick={onClose}>
        {t("common.close")}
      </button>
    </div>
  );
}
