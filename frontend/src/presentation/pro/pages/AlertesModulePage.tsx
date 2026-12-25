// Responsable de module (PCO). La Protection civile reçoit seule chaque signalement : elle dit si c'est une vraie ou
// une fausse alerte (type, gravité), puis lance l'intervention. Les autres modules sont prévenus après sa confirmation
// et répondent à ses demandes de renfort (RG-O04 à RG-O06, OC-11).

import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { interventionActions, renfortActions, useAgentsModule, useReferentiel, useRenfortsRecus } from "../../../application/orsec";
import { useRafraichissement } from "../../../application/live";
import { signalementActions, useAlertesModule, usePhotoUrl, useSignalement, useSuggestion } from "../../../application/signalements";
import { errorMessage } from "../../../application/useAsync";
import type { User } from "../../../domain/auth";
import type { RenfortRecu } from "../../../domain/orsec";
import {
  CONFIANCE_MIN_SUGGESTION,
  STATUTS_INTERVENABLES,
  type ActionsIA,
  type AlerteModule,
  type Gravite,
  type Signalement,
  type Statut,
} from "../../../domain/signalement";
import { MiniMap, StatutPill } from "../../components/SignalementBits";
import { formatDateTime } from "../../format";
import { labelOf, PRO_MENU } from "../menu";
import { ReasonDialog } from "../dialogs";
import { AgentPicker } from "../orsecBits";
import { RenfortDemande, UrgenceBadge } from "../renforts";
import { useToast } from "../useToast";
import { avecErreurPied } from "../piedErreur";
import { Chips, Dl, Drawer, Empty, Field, GraviteBadge, PageHead, ProMap, type MapPoint } from "../ui";
import { MAP_COLORS } from "../../couleurs";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import TexteTraduisible from "../../components/TexteTraduisible";
import Modal from "../../components/Modal";
import AnalysePhotoBloc from "../AnalysePhotoBloc";
import { BadgeExercice, BandeauExercice } from "../marqueExercice";
import { useLienPro, type SignalementDuPlan } from "../espacePlanEtat";
import PropositionMoyensBloc from "../PropositionMoyens";
import { PropositionsGroupe, RejetDialog, ResumeGroupe, SignalementsReunis } from "../GroupeSignalements";

// « Pris en charge » regroupe les alertes confirmées et celles déjà en intervention.
// « renfort » et « attente » : vues des modules autres que la Protection civile.
type Filtre = Statut | "pris" | "all" | "renfort" | "attente";
const PRIS_EN_CHARGE: Statut[] = ["confirme", "en_intervention"];

function correspond(statut: Statut, filtre: Filtre): boolean {
  if (filtre === "all") return true;
  if (filtre === "pris") return PRIS_EN_CHARGE.includes(statut);
  return statut === filtre;
}

const STATUT_COLOR: Partial<Record<Statut, string>> = {
  non_verifie: MAP_COLORS.warning,
  confirme: MAP_COLORS.success,
  en_intervention: MAP_COLORS.info,
  hors_controle: MAP_COLORS.danger,
};

function ago(iso: string, t: (cle: string, vars?: Record<string, string | number>) => string): string {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (minutes < 60) return t("s2a.al.agoMin", { n: minutes });
  const hours = Math.round(minutes / 60);
  return hours < 24 ? t("s2a.al.agoH", { n: hours }) : t("s2a.al.agoJ", { n: Math.round(hours / 24) });
}

type Traduire = (cle: string, vars?: Record<string, string | number>) => string;

/** Gravité en minuscules dans la phrase (« vraie alerte — modérée »), dans la langue de l'écran. */
function graviteMinuscule(t: Traduire, g: Gravite): string {
  return t(`dom.gravite.${g}`).toLowerCase();
}

/** État d'une intervention dans la langue de l'écran ; le code tel quel s'il est inconnu. */
function etatIntervention(t: Traduire, etat: string): string {
  const texte = t(`s2a.al.ietat.${etat}`);
  return texte === `s2a.al.ietat.${etat}` ? etat.replace("_", " ") : texte;
}

// État de la carte (couleur du liseré du front de l'équipe).
const ETAT_CARTE: Partial<Record<Statut, string>> = { non_verifie: "pending", rejete: "rejected" };

/** Photo du signalement (chargée avec le jeton), ou case vide comme dans le front de l'équipe. */
function ReportPhoto({ id, hasPhoto }: { id: number; hasPhoto: boolean }) {
  const url = usePhotoUrl(id, hasPhoto);
  return url ? <img className="rc-report__photo" src={url} alt="" loading="lazy" /> : <span className="rc-report__photo" aria-hidden="true" />;
}

/** `filtre` (espace du plan, 17/12) : seulement les alertes qui relèvent du plan. */
export default function AlertesModulePage({ duPlan }: { duPlan?: (s: SignalementDuPlan) => boolean } = {}) {
  const { t, tc } = useI18n();
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const pc = user?.module_numero === 1;
  const [filtre, setFiltre] = useState<Filtre>(pc ? "non_verifie" : "all");
  const recus = useRenfortsRecus(!!user && !pc);
  const [showMap, setShowMap] = useState(false);
  // Suite 10, décision 4 : « Confirmer » et « Rejeter » agissent depuis la carte (petite fenêtre) ; le tiroir reste.
  const [aConfirmer, setAConfirmer] = useState<AlerteModule | null>(null);
  const [aRejeter, setARejeter] = useState<AlerteModule | null>(null);
  const toutes = useAlertesModule();
  const all = duPlan ? { ...toutes, data: toutes.data?.filter(duPlan) } : toutes;
  const selectedId = Number(params.get("id")) || null;
  // Une alerte déjà connue peut grossir sans nouvelle notification : la liste se relit seule.
  useRafraichissement(!!user, toutes.reload);
  if (!user) return null;

  const renfortDe = (id: number) => recus.data?.find((r) => r.signalement.id === id && r.etat === "envoyee");
  const garde = (s: AlerteModule, f: Filtre) => {
    if (f === "renfort") return !!renfortDe(s.id);
    if (f === "attente")
      return STATUTS_INTERVENABLES.includes(s.statut) && !renfortDe(s.id) && !s.interventions.some((i) => i.module_id === user.module_id);
    return correspond(s.statut, f);
  };
  // Les renforts demandés d'abord : ce sont eux qui attendent une réponse.
  const rows = (all.data ?? [])
    .filter((s) => garde(s, filtre))
    .sort((a, b) => Number(!!renfortDe(b.id)) - Number(!!renfortDe(a.id)));
  const count = (f: Filtre) => all.data?.filter((x) => garde(x, f)).length;
  const { label } = labelOf(PRO_MENU.find((i) => i.path === "alertes")!, user);

  const points: MapPoint[] = rows
    .filter((s) => s.latitude !== null && s.longitude !== null)
    .map((s) => ({
      id: String(s.id),
      pos: [s.latitude as number, s.longitude as number],
      color: STATUT_COLOR[s.statut] ?? MAP_COLORS.neutral,
      label: `${s.reference} · ${s.categorie_libelle}`,
      sub: s.commune,
      onClick: () => setParams({ id: String(s.id) }),
    }));

  return (
    <div className="rc-page">
      <PageHead
        eyebrow={t("s2a.al.eyebrow", { n: user.module_numero ?? "", territoire: user.territoire_nom ?? "" })}
        title={tc(label)}
        lead={pc ? t("s2a.al.leadPc") : t("s2a.al.leadAutre")}
        leadPlus={pc ? t("s2a.al.plusPc") : t("s2a.al.plusAutre")}
        actions={
          <button type="button" className="rc-btn rc-btn--soft" onClick={() => setShowMap((v) => !v)} aria-pressed={showMap}>
            {showMap ? t("s2a.al.carteMasquer") : t("s2a.al.carteVoir")}
          </button>
        }
      />

      <div className="rc-toolbar">
        <Chips<Filtre>
          label={t("s2a.al.filtrer")}
          value={filtre}
          onChange={setFiltre}
          options={
            pc
              ? [
                  { value: "non_verifie", label: t("s2a.al.f.aVerifier"), count: count("non_verifie") },
                  { value: "pris", label: t("s2a.al.f.pris"), count: count("pris") },
                  { value: "hors_controle", label: t("s2a.al.f.hors"), count: count("hors_controle") },
                  { value: "all", label: t("s2a.al.f.tous"), count: all.data?.length },
                ]
              : [
                  { value: "all", label: t("s2a.al.f.tous"), count: all.data?.length },
                  { value: "renfort", label: t("s2a.al.f.renfort"), count: count("renfort") },
                  { value: "attente", label: t("s2a.al.f.attente"), count: count("attente") },
                ]
          }
        />
      </div>

      {showMap && <ProMap points={points} height={340} />}

      {all.error && <p className="pro-banner tone-danger is-compact">{all.error}</p>}
      {all.loading && !all.data && <p className="pro-sub">{t("s2a.al.chargement")}</p>}
      {all.data && rows.length === 0 && (
        <Empty>{filtre === "non_verifie" ? t("s2a.al.videPc") : t("s2a.al.vide")}</Empty>
      )}

      <div className="rc-grid rc-grid--split">
        {rows.map((s) => (
          <article key={s.id} className={`rc-report rc-report--${ETAT_CARTE[s.statut] ?? "accepted"}`}>
            <div className="rc-report__top">
              <ReportPhoto id={s.id} hasPhoto={s.a_photo} />
              <div className="rc-report__intro">
                <div className="rc-report__head">
                  <h3>{s.categorie_libelle}</h3>
                  <BadgeExercice actif={s.exercice} />
                  {s.gravite ? <GraviteBadge g={s.gravite} /> : <StatutPill statut={s.statut} label={t(`statut.${s.statut}`)} />}
                </div>
                <p className="pro-clamp-2" title={s.description}>
                  {s.description}
                </p>
                <div className="rc-report__meta">
                  <span>{s.commune}</span>
                  <span>{ago(s.cree_le, t)}</span>
                  {s.groupe.total > 1 && s.groupe.dernier_le && <span>{t("rg.dernier", { quand: ago(s.groupe.dernier_le, t) })}</span>}
                  {s.groupe.personnes_max > 0 && <span>{t("s2a.al.personnes", { n: s.groupe.personnes_max })}</span>}
                </div>
                <ResumeGroupe s={s} />
              </div>
            </div>
            {/* À vérifier : Confirmer et Rejeter (ils ouvrent le tiroir de décision). Sinon : un seul bouton pour le détail ;
                l'état n'est rappelé ici que si l'en-tête affiche déjà la gravité. */}
            <div className="rc-report__actions">
              {renfortDe(s.id) ? (
                <>
                  <UrgenceBadge urgence={renfortDe(s.id)!.urgence} />
                  <button type="button" className="rc-btn rc-btn--primary rc-btn--small" onClick={() => setParams({ id: String(s.id) })}>
                    {t("s2a.al.repondreRenfort")}
                  </button>
                </>
              ) : pc && s.statut === "non_verifie" ? (
                <>
                  <button type="button" className="rc-btn rc-btn--green rc-btn--small" onClick={() => setAConfirmer(s)}>
                    {t("s2a.al.confirmer")}
                  </button>
                  <button type="button" className="rc-btn rc-btn--outline-danger rc-btn--small" onClick={() => setARejeter(s)}>
                    {t("s2a.al.rejeter")}
                  </button>
                  <button type="button" className="rc-btn rc-btn--soft rc-btn--small" onClick={() => setParams({ id: String(s.id) })}>
                    {t("s10p.detail")}
                  </button>
                </>
              ) : (
                <>
                  {s.gravite && <StatutPill statut={s.statut} label={t(`statut.${s.statut}`)} />}
                  <button type="button" className="rc-btn rc-btn--soft rc-btn--small" onClick={() => setParams({ id: String(s.id) })}>
                    {t("s2a.al.voirDetail")}
                  </button>
                </>
              )}
            </div>
          </article>
        ))}
      </div>

      {aConfirmer && <ConfirmerDepuisCarte s={aConfirmer} onClose={() => setAConfirmer(null)} />}
      {aRejeter && (
        <RejetDialog s={toutes.data?.find((x) => x.id === aRejeter.id) ?? aRejeter} onClose={() => setARejeter(null)} />
      )}
      {selectedId && (
        <AlerteDrawer
          key={selectedId}
          id={selectedId}
          user={user}
          renfort={renfortDe(selectedId)}
          onOuvrir={(id) => setParams({ id: String(id) })}
          onClose={() => setParams({})}
        />
      )}
    </div>
  );
}

/** Suggestion du type et de la gravité (EQ02-317) : le PCO la reprend ou choisit lui-même, rien ne s'applique seul (RG05). */
function SuggestionPco({
  s,
  gravite,
  categorie,
  onReprendre,
}: {
  s: Signalement;
  gravite: Gravite | null;
  categorie: string;
  onReprendre: (g: Gravite, categorie: string) => void;
}) {
  const { t } = useI18n();
  const { data, error, loading } = useSuggestion(s);
  const referentiel = useReferentiel();
  if (loading || referentiel.loading) return <p className="pro-sub">{t("s2a.al.sug.recherche")}</p>;
  if (error || !data || data.confiance < CONFIANCE_MIN_SUGGESTION)
    return <p className="pro-sub">{t("s2a.al.sug.aucune")}</p>;

  const libelle = referentiel.data?.types.flatMap((x) => x.evenements).find((e) => e.code === data.categorie)?.libelle;
  const memeType = data.categorie === s.categorie;
  const dejaChoisi = gravite === data.gravite && categorie === data.categorie;
  return (
    <section className="pro-suggestion is-wide" aria-label={t("s2a.al.sug.aria")}>
      <p className="pro-suggestion__prop">
        {t("s2a.al.sug.prop", { type: libelle ?? data.categorie, g: graviteMinuscule(t, data.gravite) })}
      </p>
      <p className="pro-sub">
        {memeType ? t("s2a.al.sug.meme") : t("s2a.al.sug.autre", { type: s.categorie_libelle })}
      </p>
      <button
        type="button"
        className="rc-btn rc-btn--soft rc-btn--small"
        disabled={dejaChoisi}
        onClick={() => onReprendre(data.gravite, data.categorie)}
      >
        {dejaChoisi
          ? t("s2a.al.sug.identique")
          : t("s2a.al.sug.reprendre", { type: libelle ?? data.categorie, g: graviteMinuscule(t, data.gravite) })}
      </button>
      <p className="pro-sources">{t(data.explication === "photo" ? "s2a.al.sug.aidePhoto" : "s2a.al.sug.aide")}</p>
    </section>
  );
}

function ActionsProposeesIA({ signalement, categorie, gravite }: { signalement: Signalement; categorie: string; gravite: Gravite | null }) {
  const { t } = useI18n();
  const [reponse, setReponse] = useState<ActionsIA | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function proposer() {
    if (gravite === null) return;
    setChargement(true);
    setErreur(null);
    setReponse(null);
    try {
      setReponse(await signalementActions.actionsIA(signalement.id, categorie, gravite));
    } catch (e) {
      setErreur(errorMessage(e));
    } finally {
      setChargement(false);
    }
  }

  return (
    <section className="pro-suggestion is-wide" aria-label={t("s2a.al.ia.titre")}>
      <h3 className="op-h3">{t("s2a.al.ia.titre")}</h3>
      <p className="pro-sub">{t("s2a.al.ia.aide")}</p>
      {gravite === null && <p className="pro-sub">{t("s10p.ia.graviteDabord")}</p>}
      <button type="button" className="rc-btn rc-btn--soft rc-btn--small" disabled={chargement || gravite === null} onClick={() => void proposer()}>
        {chargement ? t("s2a.al.ia.analyse") : reponse ? t("s2a.al.ia.actualiser") : t("s2a.al.ia.proposer")}
      </button>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
      {reponse?.abstention && (
        <p className="pro-banner tone-warning is-compact" aria-live="polite">
          {t("s2a.al.ia.abstention")}
        </p>
      )}
      {reponse && !reponse.abstention && (
        <div aria-live="polite">
          <ol className="pro-suggestion__mesures">
            {reponse.mesures.map((m, index) => (
              <li key={`${index}-${m.mesure}`}>
                <p className="pro-suggestion__prop">{m.mesure}</p>
                <p className="pro-sub">{m.pertinence}</p>
                {m.source && <p className="pro-sources">{t("s2a.al.ia.source", { s: m.source })}</p>}
              </li>
            ))}
          </ol>
          {reponse.sources.length > 0 && <p className="pro-sources">{t("s2a.al.ia.sources", { s: reponse.sources.join(" · ") })}</p>}
          <p className="pro-sources">{t("s2a.al.ia.consultatif")}</p>
        </div>
      )}
    </section>
  );
}

/** Suite 10, décisions 4 et 7 : confirmer depuis la carte. La gravité est obligatoire et rien n'est pré-choisi ; le
 * type reste celui du citoyen (le corriger se fait dans le tiroir). Le motif est facultatif, comme dans le tiroir. */
function ConfirmerDepuisCarte({ s, onClose }: { s: AlerteModule; onClose: () => void }) {
  const { t } = useI18n();
  const { notify } = useToast();
  const [gravite, setGravite] = useState<Gravite | null>(null);
  const [motif, setMotif] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function confirmer() {
    if (gravite === null) {
      setErr(t("s10p.choisirGravite"));
      return;
    }
    setErr(null);
    setPending(true);
    try {
      const r = await signalementActions.confirmer(s.id, gravite, motif.trim());
      notify(t("s2a.al.confirme", { ref: s.reference, n: Math.max(0, r.modules_alertes.length - 1) }));
      onClose();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Modal title={t("s10p.confirmerTitre", { ref: s.reference })} onClose={onClose} className="pro-petite-fenetre">
      <p className="pro-sub">
        {s.categorie_libelle} · {s.commune}
      </p>
      <Field label={t("s2a.al.gravite")} hint={t("s10p.graviteAide")} wide>
        <div className="pro-segmented" role="group" aria-label={t("s2a.al.gravite")}>
          {([1, 2, 3, 4] as Gravite[]).map((g) => (
            <button key={g} type="button" className={gravite === g ? "is-active" : ""} aria-pressed={gravite === g} onClick={() => setGravite(g)}>
              {t(`dom.gravite.${g}`)}
            </button>
          ))}
        </div>
      </Field>
      <Field label={t("s10p.motifFacultatif")} wide>
        <TexteDictable rows={2} maxLength={1000} value={motif} onChange={setMotif} />
      </Field>
      {err && (
        <p className="pro-banner tone-danger is-compact" role="alert">
          {err}
        </p>
      )}
      <div className="rc-actions">
        <button type="button" className="rc-btn rc-btn--soft" onClick={onClose}>
          {t("s3.cancel")}
        </button>
        <button type="button" className="rc-btn rc-btn--green" disabled={pending || gravite === null} onClick={() => void confirmer()}>
          {gravite === null ? t("s10p.choisirGravite") : t("s2a.al.vraieAlerte", { g: graviteMinuscule(t, gravite) })}
        </button>
      </div>
    </Modal>
  );
}

function AlerteDrawer({
  id,
  user,
  renfort,
  onOuvrir,
  onClose,
}: {
  id: number;
  user: User;
  renfort?: RenfortRecu;
  onOuvrir: (id: number) => void;
  onClose: () => void;
}) {
  const { t, lang, tc } = useI18n();
  // Dans l'espace du plan, l'intervention s'ouvre dans la vue de l'espace (sans en sortir) ; sans vue, pas de lien.
  const lien = useLienPro();
  const { notify } = useToast();
  const { data: s, error, reload } = useSignalement(id);
  useRafraichissement(true, reload);
  const photo = usePhotoUrl(id, !!s?.a_photo);
  const agents = useAgentsModule();
  const referentiel = useReferentiel();
  // Suite 10, décisions 4 et 7 : aucune gravité pré-choisie ; « Vraie alerte » reste grisé tant qu'elle manque.
  const [gravite, setGravite] = useState<Gravite | null>(null);
  // Type corrigé par la Protection civile (null : celui du citoyen) ; il décide des modules alertés.
  const [type, setType] = useState<string | null>(null);
  const [refus, setRefus] = useState(false);
  const [rejet, setRejet] = useState(false);
  const [motif, setMotif] = useState("");
  const [choisis, setChoisis] = useState<number[]>([]);
  const [launching, setLaunching] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  // Une relecture ratée (réseau) garde l'écran et ce qui est déjà saisi.
  if (error && !s) return <Drawer title={t("s2a.al.signalement")} onClose={onClose}><p className="pro-banner tone-danger is-compact">{error}</p></Drawer>;
  if (!s) return <Drawer title={t("s2a.al.signalement")} onClose={onClose}><p className="pro-sub">{t("s2a.al.chargement")}</p></Drawer>;

  const responsable = user.role_code === "responsable_module";
  const pc = responsable && user.module_numero === 1;
  // Type et gravité affichés : ceux que le PCO est en train de choisir, sinon la qualification enregistrée.
  // On garde le code du type d'événement (ex. « inondation »), pas la catégorie C1-C10.
  const categorie = type ?? s.categorie;
  const graviteAffichee = s.statut === "non_verifie" ? gravite : (s.gravite ?? gravite);
  const sansGravite = gravite === null;
  const evenements = referentiel.data?.types.flatMap((x) => x.evenements) ?? [];
  const monIntervention = s.interventions.find((i) => i.module_id === user.module_id && ["en_cours", "hors_controle"].includes(i.etat));
  // La Protection civile part en premier ; un autre module part par une demande de renfort (ou s'il avait pris en
  // charge l'alerte avant l'OC-11).
  // Un signalement réuni avec d'autres se lit seulement : les décisions se prennent sur l'alerte (25/12).
  const membre = s.principal_id !== null;
  const aVerifier = pc && !membre && s.statut === "non_verifie";
  const peutLancer = !membre && STATUTS_INTERVENABLES.includes(s.statut) && !monIntervention && !renfort && (pc || (responsable && s.decide_par?.id === user.id));

  async function run<T>(action: () => Promise<T>, message: string | ((resultat: T) => string)) {
    setErr(null);
    setPending(true);
    try {
      const resultat = await action();
      notify(typeof message === "string" ? message : message(resultat));
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={`${s.reference} — ${s.categorie_libelle}`}
      onClose={onClose}
      footer={avecErreurPied(
        err,
        renfort ? (
          <div className="rc-actions">
            <button type="button" className="rc-btn rc-btn--soft" disabled={pending} onClick={() => setRefus(true)}>
              {t("s2a.al.impossible")}
            </button>
            <button
              type="button"
              className="rc-btn rc-btn--primary"
              disabled={pending || (!choisis.length && !monIntervention)}
              onClick={() =>
                void run(async () => {
                  await renfortActions.accepter(renfort.id, choisis);
                  setChoisis([]);
                }, t("s2a.al.renfortAccepte"))
              }
            >
              {choisis.length
                ? t("s2a.al.accepterEnvoyer", { n: choisis.length })
                : monIntervention
                  ? t("s2a.al.accepterSurPlace")
                  : t("s2a.al.choisissezAgents")}
            </button>
          </div>
        ) : aVerifier ? (
          <div className="rc-actions">
            <button type="button" className="rc-btn rc-btn--soft" disabled={pending} onClick={() => setRejet(true)}>
              {t("s2a.al.fausseAlerte")}
            </button>
            <button
              type="button"
              className="rc-btn rc-btn--primary"
              disabled={pending || sansGravite}
              onClick={() => {
                if (gravite === null) return;
                void run(
                  () => signalementActions.confirmer(s.id, gravite, motif.trim(), type ?? undefined),
                  (r) => t("s2a.al.confirme", { ref: s.reference, n: Math.max(0, r.modules_alertes.length - 1) }),
                );
              }}
            >
              {gravite === null ? t("s10p.choisirGravite") : t("s2a.al.vraieAlerte", { g: graviteMinuscule(t, gravite) })}
            </button>
          </div>
        ) : peutLancer ? (
          <div className="rc-actions">
            {launching ? (
              <button
                type="button"
                className="rc-btn rc-btn--primary"
                disabled={pending}
                onClick={() =>
                  void run(async () => {
                    await interventionActions.lancer(s.id, choisis);
                    setLaunching(false);
                  }, t("s2a.al.interventionLancee", { n: choisis.length }))
                }
              >
                {t("s2a.al.lancerAvec", { n: choisis.length })}
              </button>
            ) : (
              <button type="button" className="rc-btn rc-btn--primary" onClick={() => setLaunching(true)}>
                {t("s2a.al.lancer")}
              </button>
            )}
          </div>
        ) : undefined,
      )}
    >
      <div className="op-drawer">
        {error && <p className="pro-banner tone-danger is-compact">{error}</p>}
        <div className="op-drawer__badges">
          <StatutPill statut={s.statut} label={t(`statut.${s.statut}`)} />
          {s.gravite && <GraviteBadge g={s.gravite} />}
          <BadgeExercice actif={s.exercice} />
        </div>
        {/* Lot 1 : signalement d'exercice : vrai circuit, IA d'aide coupée (analyse de la photo, mesures, proposition). */}
        <BandeauExercice actif={s.exercice} />
        {!pc && !membre && !renfort && STATUTS_INTERVENABLES.includes(s.statut) && !monIntervention && !peutLancer && (
          <p className="pro-banner tone-warning is-compact">
            <strong>{t("s2a.al.confirmeePc")}</strong> {t("s2a.al.preparer")}
          </p>
        )}
        {renfort && <RenfortDemande renfort={renfort} signalement={renfort.signalement} />}
        {renfort && (
          <section>
            <h3 className="op-h3">{t("s2a.al.agentsEnvoyer")}</h3>
            <AgentPicker agents={agents.data ?? []} selected={choisis} onChange={setChoisis} exercice={!!s.exercice} />
          </section>
        )}
        {membre && (
          <p className="pro-banner tone-warning is-compact">
            {t("rg.membre", { ref: s.principal_reference ?? "" })}{" "}
            <button type="button" className="rc-btn rc-btn--soft rc-btn--small" onClick={() => onOuvrir(s.principal_id as number)}>
              {t("rg.ouvrir", { ref: s.principal_reference ?? "" })}
            </button>
          </p>
        )}
        <TexteTraduisible className="op-drawer__desc" texte={s.description} />
        <Dl
          items={[
            [t("s2a.al.lieu"), [s.adresse, s.commune, s.wilaya].filter(Boolean).join(", ")],
            [t("s2a.al.personnesConcernees"), String(membre ? s.nombre_personnes : s.groupe.personnes_max)],
            [t("s2a.al.signale"), t("s2a.al.signalePar", { date: formatDateTime(s.cree_le, lang), nom: s.auteur.nom_complet })],
            ...(s.motif_decision ? ([[t("s2a.al.motif"), s.motif_decision]] as [string, string][]) : []),
          ]}
        />
        {photo && <img className="mvp-drawer__photo" src={photo} alt={t("s2a.al.photo")} />}
        {aVerifier && <PropositionsGroupe s={s} onReuni={onOuvrir} />}
        {!membre && s.groupe.total > 1 && (
          <SignalementsReunis s={s} peutSortir={pc && (s.statut === "non_verifie" || STATUTS_INTERVENABLES.includes(s.statut))} />
        )}
        {/* Suite 10 (lot B, P1) : la qualification juste sous la description et la photo ; le reste en dessous. */}
        {aVerifier && (
          <div className="pro-form">
            {!s.exercice && <SuggestionPco
              s={s}
              gravite={gravite}
              categorie={categorie}
              onReprendre={(g, c) => {
                setGravite(g);
                setType(c === s.categorie ? null : c);
              }}
            />}
            <Field label={t("s2a.al.typeCatastrophe")} hint={t("s2a.al.typeHint")} wide>
              <select className="pro-input" value={categorie} onChange={(e) => setType(e.target.value === s.categorie ? null : e.target.value)}>
                {!evenements.some((e) => e.code === s.categorie) && <option value={s.categorie}>{s.categorie_libelle}</option>}
                {evenements.map((e) => (
                  <option key={e.code} value={e.code}>
                    {e.libelle}
                  </option>
                ))}
              </select>
            </Field>
            <Field label={t("s2a.al.gravite")} wide>
              <div className="pro-segmented" role="group" aria-label={t("s2a.al.gravite")}>
                {([1, 2, 3, 4] as Gravite[]).map((g) => (
                  <button key={g} type="button" className={gravite === g ? "is-active" : ""} aria-pressed={gravite === g} onClick={() => setGravite(g)}>
                    {t(`dom.gravite.${g}`)}
                  </button>
                ))}
              </div>
            </Field>
            <Field label={t("s2a.al.motif")} hint={t("s2a.al.motifHint")} wide>
              <PhrasesRapides groupe="motifAlerte" value={motif} onChange={setMotif} maxLength={1000} />
              <TexteDictable rows={3} maxLength={1000} value={motif} onChange={setMotif} />
            </Field>
          </div>
        )}

        <details className="pro-plus">
          <summary>{t("s2a.al.plusDetails")}</summary>
          <Dl
            items={[
              ...(s.type_libelle ? ([[t("s2a.al.type"), `${s.type_code} · ${s.type_libelle}`]] as [string, string][]) : []),
              [t("s2a.al.modulesAlertes"), s.modules_alertes.map((n) => t("s2a.al.numero", { n })).join(", ") || "—"],
              ...(s.module_nom ? ([[t("s2a.al.prisEnChargePar"), tc(s.module_nom)]] as [string, string][]) : []),
            ]}
          />
          {/* Suite 7, tâche 49 : historique du type (corrections par la Protection civile). */}
          {!!s.corrections_type?.length && (
            <>
              <h4 className="analyse-photo__h4">{t("s7.ct.historique")}</h4>
              <ul className="pro-list">
                {s.corrections_type.map((c) => (
                  <li key={c.le}>
                    {t("s7.ct.ligne", {
                      date: formatDateTime(c.le, lang),
                      ancien: t(`s7.evt.${c.ancienne_categorie}`) === `s7.evt.${c.ancienne_categorie}` ? c.ancien_libelle : t(`s7.evt.${c.ancienne_categorie}`),
                      nouveau: t(`s7.evt.${c.nouvelle_categorie}`) === `s7.evt.${c.nouvelle_categorie}` ? c.nouveau_libelle : t(`s7.evt.${c.nouvelle_categorie}`),
                      motif: lang === "ar" ? c.motif_libelle_ar : c.motif_libelle,
                      auteur: c.auteur?.nom_complet ?? "—",
                    })}
                    {c.precision && <span dir="auto"> · {c.precision}</span>}
                  </li>
                ))}
              </ul>
            </>
          )}
        </details>
        {/* La carte des signalements réunis montre déjà ce point. */}
        {(membre || s.groupe.total < 2) && s.latitude !== null && s.longitude !== null && <MiniMap lat={s.latitude} lng={s.longitude} height={180} />}
        {/* Suite 5, tâche 34 : ce que l'IA voit sur la photo (aide à la vérification ; rien n'est pré-rempli). */}
        {!s.exercice && (
          <AnalysePhotoBloc signalementId={s.id} aPhoto={s.a_photo} categorie={s.categorie} categorieLibelle={s.categorie_libelle} />
        )}

        {s.interventions.length > 0 && (
          <section>
            <h3 className="op-h3">{t("s2a.al.interventions")}</h3>
            <ul className="pro-list">
              {s.interventions.map((i) => (
                <li key={i.id}>
                  {lien("interventions", `?id=${i.id}`) ? (
                    <Link className="pro-link" to={lien("interventions", `?id=${i.id}`)!}>
                      {t("s2a.al.interventionLigne", { ref: i.reference, n: i.module_numero, resp: i.responsable, etat: etatIntervention(t, i.etat) })}
                    </Link>
                  ) : (
                    t("s2a.al.interventionLigne", { ref: i.reference, n: i.module_numero, resp: i.responsable, etat: etatIntervention(t, i.etat) })
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}

        {/* Suite 7, tâche 50 : avant la confirmation, les mesures tirées des documents ; ensuite, la proposition de
            l'IA (agents, tâches, renforts), que le PCO coche puis valide. */}
        {pc && !membre && !s.exercice && !STATUTS_INTERVENABLES.includes(s.statut) && (
          <ActionsProposeesIA signalement={s} categorie={categorie} gravite={graviteAffichee} />
        )}
        {responsable && !membre && !s.exercice && !renfort && STATUTS_INTERVENABLES.includes(s.statut) && (pc || monIntervention || peutLancer) && (
          <PropositionMoyensBloc key={s.id} signalementId={s.id} />
        )}

        {rejet && <RejetDialog s={s} motifInitial={motif} onClose={() => setRejet(false)} />}
        {refus && renfort && (
          <ReasonDialog
            title={t("s2a.al.refus.titre")}
            label={t("s2a.al.refus.label")}
            phrases="renfortImpossible"
            hint={t("s2a.al.refus.hint")}
            confirmLabel={t("s2a.al.refus.confirmer")}
            danger
            onConfirm={async (texte) => {
              await renfortActions.refuser(renfort.id, texte);
              notify(t("s2a.al.refus.envoye"));
            }}
            onClose={() => setRefus(false)}
          />
        )}
        {launching && (
          <section>
            <h3 className="op-h3">{t("s2a.al.agentsAffecter")}</h3>
            <AgentPicker agents={agents.data ?? []} selected={choisis} onChange={setChoisis} exercice={!!s.exercice} />
          </section>
        )}
      </div>
    </Drawer>
  );
}
