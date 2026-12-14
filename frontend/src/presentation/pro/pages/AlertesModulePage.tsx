// Responsable de module (PCO). La Protection civile reçoit seule chaque signalement : elle dit si c'est une vraie ou
// une fausse alerte (type, gravité), puis lance l'intervention. Les autres modules sont prévenus après sa confirmation
// et répondent à ses demandes de renfort (RG-O04 à RG-O06, OC-11).

import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { interventionActions, renfortActions, useAgentsModule, useReferentiel, useRenfortsRecus } from "../../../application/orsec";
import { signalementActions, useAlertesModule, usePhotoUrl, useSignalement, useSuggestion } from "../../../application/signalements";
import { errorMessage } from "../../../application/useAsync";
import type { User } from "../../../domain/auth";
import type { RenfortRecu } from "../../../domain/orsec";
import {
  CONFIANCE_MIN_SUGGESTION,
  GRAVITES,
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
import { Chips, Dl, Drawer, Empty, Field, GraviteBadge, PageHead, ProMap, type MapPoint } from "../ui";
import { MAP_COLORS } from "../../couleurs";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import TexteTraduisible from "../../components/TexteTraduisible";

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

function ago(iso: string): string {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (minutes < 60) return `il y a ${minutes} min`;
  const hours = Math.round(minutes / 60);
  return hours < 24 ? `il y a ${hours} h` : `il y a ${Math.round(hours / 24)} j`;
}

// État de la carte (couleur du liseré du front de l'équipe).
const ETAT_CARTE: Partial<Record<Statut, string>> = { non_verifie: "pending", rejete: "rejected" };

/** Photo du signalement (chargée avec le jeton), ou case vide comme dans le front de l'équipe. */
function ReportPhoto({ id, hasPhoto }: { id: number; hasPhoto: boolean }) {
  const url = usePhotoUrl(id, hasPhoto);
  return url ? <img className="rc-report__photo" src={url} alt="" loading="lazy" /> : <span className="rc-report__photo" aria-hidden="true" />;
}

export default function AlertesModulePage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const pc = user?.module_numero === 1;
  const [filtre, setFiltre] = useState<Filtre>(pc ? "non_verifie" : "all");
  const recus = useRenfortsRecus(!!user && !pc);
  const [showMap, setShowMap] = useState(false);
  const all = useAlertesModule();
  const selectedId = Number(params.get("id")) || null;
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
        eyebrow={`Module ${user.module_numero ?? ""} · ${user.territoire_nom ?? ""}`}
        title={label}
        lead={pc ? "Dites si c'est une vraie ou une fausse alerte." : "La Protection civile part en premier ; vous partez si elle vous demande."}
        leadPlus={
          pc
            ? "Vous recevez seuls les signalements des citoyens. Dès que vous confirmez, les autres modules de l'intervention sont alertés."
            : "Les alertes arrivent ici une fois confirmées par la Protection civile, si votre module intervient pour ce type de catastrophe."
        }
        actions={
          <button type="button" className="rc-btn rc-btn--soft" onClick={() => setShowMap((v) => !v)} aria-pressed={showMap}>
            {showMap ? "Masquer la carte" : "Voir sur la carte"}
          </button>
        }
      />

      <div className="rc-toolbar">
        <Chips<Filtre>
          label="Filtrer par état"
          value={filtre}
          onChange={setFiltre}
          options={
            pc
              ? [
                  { value: "non_verifie", label: "À vérifier", count: count("non_verifie") },
                  { value: "pris", label: "Pris en charge", count: count("pris") },
                  { value: "hors_controle", label: "Hors de contrôle", count: count("hors_controle") },
                  { value: "all", label: "Tous", count: all.data?.length },
                ]
              : [
                  { value: "all", label: "Tous", count: all.data?.length },
                  { value: "renfort", label: "Renforts demandés", count: count("renfort") },
                  { value: "attente", label: "En alerte", count: count("attente") },
                ]
          }
        />
      </div>

      {showMap && <ProMap points={points} height={340} />}

      {all.error && <p className="pro-banner tone-danger is-compact">{all.error}</p>}
      {all.loading && !all.data && <p className="pro-sub">Chargement…</p>}
      {all.data && rows.length === 0 && (
        <Empty>{filtre === "non_verifie" ? "Rien à vérifier pour le moment." : "Aucun signalement pour ce filtre."}</Empty>
      )}

      <div className="rc-grid rc-grid--split">
        {rows.map((s) => (
          <article key={s.id} className={`rc-report rc-report--${ETAT_CARTE[s.statut] ?? "accepted"}`}>
            <div className="rc-report__top">
              <ReportPhoto id={s.id} hasPhoto={s.a_photo} />
              <div className="rc-report__intro">
                <div className="rc-report__head">
                  <h3>{s.categorie_libelle}</h3>
                  {s.gravite ? <GraviteBadge g={s.gravite} /> : <StatutPill statut={s.statut} label={t(`statut.${s.statut}`)} />}
                </div>
                <p className="pro-clamp-2" title={s.description}>
                  {s.description}
                </p>
                <div className="rc-report__meta">
                  <span>{s.commune}</span>
                  <span>{ago(s.cree_le)}</span>
                  {s.nombre_personnes > 0 && <span>{s.nombre_personnes} personne(s)</span>}
                </div>
              </div>
            </div>
            {/* À vérifier : Confirmer et Rejeter (ils ouvrent le tiroir de décision). Sinon : un seul bouton pour le détail ;
                l'état n'est rappelé ici que si l'en-tête affiche déjà la gravité. */}
            <div className="rc-report__actions">
              {renfortDe(s.id) ? (
                <>
                  <UrgenceBadge urgence={renfortDe(s.id)!.urgence} />
                  <button type="button" className="rc-btn rc-btn--primary rc-btn--small" onClick={() => setParams({ id: String(s.id) })}>
                    Répondre à la demande de renfort
                  </button>
                </>
              ) : pc && s.statut === "non_verifie" ? (
                <>
                  <button type="button" className="rc-btn rc-btn--green rc-btn--small" onClick={() => setParams({ id: String(s.id) })}>
                    Confirmer
                  </button>
                  <button
                    type="button"
                    className="rc-btn rc-btn--outline-danger rc-btn--small"
                    onClick={() => setParams({ id: String(s.id) })}
                  >
                    Rejeter
                  </button>
                </>
              ) : (
                <>
                  {s.gravite && <StatutPill statut={s.statut} label={t(`statut.${s.statut}`)} />}
                  <button type="button" className="rc-btn rc-btn--soft rc-btn--small" onClick={() => setParams({ id: String(s.id) })}>
                    Voir le détail
                  </button>
                </>
              )}
            </div>
          </article>
        ))}
      </div>

      {selectedId && (
        <AlerteDrawer key={selectedId} id={selectedId} user={user} renfort={renfortDe(selectedId)} onClose={() => setParams({})} />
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
  gravite: Gravite;
  categorie: string;
  onReprendre: (g: Gravite, categorie: string) => void;
}) {
  const { data, error, loading } = useSuggestion(s);
  const referentiel = useReferentiel();
  if (loading || referentiel.loading) return <p className="pro-sub">Recherche d'une suggestion…</p>;
  if (error || !data || data.confiance < CONFIANCE_MIN_SUGGESTION)
    return <p className="pro-sub">Pas de suggestion pour ce texte : choisissez vous-même.</p>;

  const libelle = referentiel.data?.types.flatMap((x) => x.evenements).find((e) => e.code === data.categorie)?.libelle;
  const memeType = data.categorie === s.categorie;
  const dejaChoisi = gravite === data.gravite && categorie === data.categorie;
  return (
    <section className="pro-suggestion is-wide" aria-label="Suggestion">
      <p className="pro-suggestion__prop">
        Suggestion : {libelle ?? data.categorie} · gravité {GRAVITES[data.gravite].toLowerCase()}
      </p>
      <p className="pro-sub">
        {memeType
          ? "Même type que celui choisi par le citoyen."
          : `Le citoyen a choisi « ${s.categorie_libelle} » : vérifiez avant de confirmer.`}
      </p>
      <button
        type="button"
        className="rc-btn rc-btn--soft rc-btn--small"
        disabled={dejaChoisi}
        onClick={() => onReprendre(data.gravite, data.categorie)}
      >
        {dejaChoisi ? "Identique à votre choix" : `Reprendre « ${libelle ?? data.categorie}, ${GRAVITES[data.gravite].toLowerCase()} »`}
      </button>
      <p className="pro-sources">Aide à la décision, calculée à partir du texte : la décision reste la vôtre.</p>
    </section>
  );
}

function ActionsProposeesIA({ signalement, categorie, gravite }: { signalement: Signalement; categorie: string; gravite: Gravite }) {
  const [reponse, setReponse] = useState<ActionsIA | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function proposer() {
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
    <section className="pro-suggestion is-wide" aria-label="Actions proposées par l’IA">
      <h3 className="op-h3">Actions proposées par l’IA</h3>
      <p className="pro-sub">
        Aide à la décision fondée sur les documents ORSEC disponibles. Aucune mesure n’est appliquée automatiquement :
        le PCO vérifie chaque proposition.
      </p>
      <button type="button" className="rc-btn rc-btn--soft rc-btn--small" disabled={chargement} onClick={() => void proposer()}>
        {chargement ? "Analyse en cours…" : reponse ? "Actualiser les propositions" : "Proposer des actions"}
      </button>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
      {reponse?.abstention && (
        <p className="pro-banner tone-warning is-compact" aria-live="polite">
          Aucune référence ORSEC ne permet de proposer une mesure étayée pour ce signalement.
        </p>
      )}
      {reponse && !reponse.abstention && (
        <div aria-live="polite">
          <ol className="pro-suggestion__mesures">
            {reponse.mesures.map((m, index) => (
              <li key={`${index}-${m.mesure}`}>
                <p className="pro-suggestion__prop">{m.mesure}</p>
                <p className="pro-sub">{m.pertinence}</p>
                {m.source && <p className="pro-sources">Source : {m.source}</p>}
              </li>
            ))}
          </ol>
          {reponse.sources.length > 0 && <p className="pro-sources">Sources consultées : {reponse.sources.join(" · ")}</p>}
          <p className="pro-sources">Proposition consultative : aucune donnée du signalement n’a été modifiée.</p>
        </div>
      )}
    </section>
  );
}

function AlerteDrawer({ id, user, renfort, onClose }: { id: number; user: User; renfort?: RenfortRecu; onClose: () => void }) {
  const { t, lang } = useI18n();
  const { notify } = useToast();
  const { data: s, error } = useSignalement(id);
  const photo = usePhotoUrl(id, !!s?.a_photo);
  const agents = useAgentsModule();
  const referentiel = useReferentiel();
  const [gravite, setGravite] = useState<Gravite>(2);
  // Type corrigé par la Protection civile (null : celui du citoyen) ; il décide des modules alertés.
  const [type, setType] = useState<string | null>(null);
  const [refus, setRefus] = useState(false);
  const [motif, setMotif] = useState("");
  const [choisis, setChoisis] = useState<number[]>([]);
  const [launching, setLaunching] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  if (error) return <Drawer title="Signalement" onClose={onClose}><p className="pro-banner tone-danger is-compact">{error}</p></Drawer>;
  if (!s) return <Drawer title="Signalement" onClose={onClose}><p className="pro-sub">Chargement…</p></Drawer>;

  const responsable = user.role_code === "responsable_module";
  const pc = responsable && user.module_numero === 1;
  // Type et gravité affichés : ceux que le PCO est en train de choisir, sinon la qualification enregistrée.
  // On garde le code du type d'événement (ex. « inondation »), pas la catégorie C1-C10.
  const categorie = type ?? s.categorie;
  const graviteAffichee = s.statut === "non_verifie" ? gravite : (s.gravite ?? gravite);
  const evenements = referentiel.data?.types.flatMap((x) => x.evenements) ?? [];
  const monIntervention = s.interventions.find((i) => i.module_id === user.module_id && ["en_cours", "hors_controle"].includes(i.etat));
  // La Protection civile part en premier ; un autre module part par une demande de renfort (ou s'il avait pris en
  // charge l'alerte avant l'OC-11).
  const peutLancer = STATUTS_INTERVENABLES.includes(s.statut) && !monIntervention && !renfort && (pc || (responsable && s.decide_par?.id === user.id));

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
      footer={
        renfort ? (
          <div className="rc-actions">
            <button type="button" className="rc-btn rc-btn--soft" disabled={pending} onClick={() => setRefus(true)}>
              Impossible
            </button>
            <button
              type="button"
              className="rc-btn rc-btn--primary"
              disabled={pending || (!choisis.length && !monIntervention)}
              onClick={() =>
                void run(async () => {
                  await renfortActions.accepter(renfort.id, choisis);
                  setChoisis([]);
                }, "Renfort accepté : la Protection civile est prévenue")
              }
            >
              {choisis.length ? `Accepter et envoyer ${choisis.length} agent(s)` : monIntervention ? "Accepter avec l'équipe déjà sur place" : "Choisissez vos agents"}
            </button>
          </div>
        ) : pc && s.statut === "non_verifie" ? (
          <div className="rc-actions">
            <button
              type="button"
              className="rc-btn rc-btn--soft"
              disabled={pending}
              onClick={() => {
                if (motif.trim().length < 5) {
                  setErr("Indiquez le motif du rejet (5 caractères au moins) : il sera visible par l'auteur.");
                  return;
                }
                void run(() => signalementActions.rejeter(s.id, motif.trim()), `${s.reference} rejeté`);
              }}
            >
              Fausse alerte
            </button>
            <button
              type="button"
              className="rc-btn rc-btn--primary"
              disabled={pending}
              onClick={() =>
                void run(
                  () => signalementActions.confirmer(s.id, gravite, motif.trim(), type ?? undefined),
                  (r) => `${s.reference} confirmé : ${Math.max(0, r.modules_alertes.length - 1)} autre(s) module(s) alerté(s)`,
                )
              }
            >
              Vraie alerte — {GRAVITES[gravite].toLowerCase()}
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
                  }, `Intervention lancée avec ${choisis.length} agent(s)`)
                }
              >
                Lancer avec {choisis.length} agent(s)
              </button>
            ) : (
              <button type="button" className="rc-btn rc-btn--primary" onClick={() => setLaunching(true)}>
                Lancer l'intervention
              </button>
            )}
          </div>
        ) : undefined
      }
    >
      <div className="op-drawer">
        <div className="op-drawer__badges">
          <StatutPill statut={s.statut} label={t(`statut.${s.statut}`)} />
          {s.gravite && <GraviteBadge g={s.gravite} />}
        </div>
        {!pc && !renfort && STATUTS_INTERVENABLES.includes(s.statut) && !monIntervention && !peutLancer && (
          <p className="pro-banner tone-warning is-compact">
            <strong>Alerte confirmée par la Protection civile.</strong> Préparez votre équipe : vous partez si elle vous demande un renfort.
          </p>
        )}
        {renfort && <RenfortDemande renfort={renfort} signalement={renfort.signalement} />}
        {renfort && (
          <section>
            <h3 className="op-h3">Vos agents à envoyer</h3>
            <AgentPicker agents={agents.data ?? []} selected={choisis} onChange={setChoisis} />
          </section>
        )}
        <TexteTraduisible className="op-drawer__desc" texte={s.description} />
        <Dl
          items={[
            ["Lieu", [s.adresse, s.commune, s.wilaya].filter(Boolean).join(", ")],
            ["Personnes concernées", String(s.nombre_personnes)],
            ["Signalé", `${formatDateTime(s.cree_le, lang)} par ${s.auteur.nom_complet}`],
            ...(s.motif_decision ? ([["Motif", s.motif_decision]] as [string, string][]) : []),
          ]}
        />
        <details className="pro-plus">
          <summary>Plus de détails</summary>
          <Dl
            items={[
              ...(s.type_libelle ? ([["Type", `${s.type_code} · ${s.type_libelle}`]] as [string, string][]) : []),
              ["Modules alertés", s.modules_alertes.map((n) => `n° ${n}`).join(", ") || "—"],
              ...(s.module_nom ? ([["Pris en charge par", s.module_nom]] as [string, string][]) : []),
            ]}
          />
        </details>
        {s.latitude !== null && s.longitude !== null && <MiniMap lat={s.latitude} lng={s.longitude} height={180} />}
        {photo && <img className="mvp-drawer__photo" src={photo} alt="Photo jointe au signalement" />}

        {s.interventions.length > 0 && (
          <section>
            <h3 className="op-h3">Interventions</h3>
            <ul className="pro-list">
              {s.interventions.map((i) => (
                <li key={i.id}>
                  <Link className="pro-link" to={`/pro/interventions?id=${i.id}`}>
                    {i.reference} — module {i.module_numero} ({i.responsable}) · {i.etat.replace("_", " ")}
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}

        {pc && (
          <ActionsProposeesIA signalement={s} categorie={categorie} gravite={graviteAffichee} />
        )}

        {pc && s.statut === "non_verifie" && (
          <div className="pro-form">
            <SuggestionPco
              s={s}
              gravite={gravite}
              categorie={categorie}
              onReprendre={(g, c) => {
                setGravite(g);
                setType(c === s.categorie ? null : c);
              }}
            />
            <Field label="Type de catastrophe" hint="Il décide des modules alertés : corrigez-le si le citoyen s'est trompé." wide>
              <select className="pro-input" value={categorie} onChange={(e) => setType(e.target.value === s.categorie ? null : e.target.value)}>
                {!evenements.some((e) => e.code === s.categorie) && <option value={s.categorie}>{s.categorie_libelle}</option>}
                {evenements.map((e) => (
                  <option key={e.code} value={e.code}>
                    {e.libelle}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Gravité" wide>
              <div className="pro-segmented" role="group" aria-label="Gravité">
                {([1, 2, 3, 4] as Gravite[]).map((g) => (
                  <button key={g} type="button" className={gravite === g ? "is-active" : ""} aria-pressed={gravite === g} onClick={() => setGravite(g)}>
                    {GRAVITES[g]}
                  </button>
                ))}
              </div>
            </Field>
            <Field label="Motif" hint="Obligatoire pour une fausse alerte ; visible par l'auteur." wide>
              <PhrasesRapides groupe="motifAlerte" value={motif} onChange={setMotif} maxLength={1000} />
              <TexteDictable rows={3} maxLength={1000} value={motif} onChange={setMotif} />
            </Field>
          </div>
        )}

        {refus && renfort && (
          <ReasonDialog
            title="Renfort impossible"
            label="Pourquoi votre module ne peut-il pas venir ?"
            phrases="renfortImpossible"
            hint="Obligatoire. La Protection civile le sait aussitôt et peut s'organiser autrement."
            confirmLabel="Prévenir la Protection civile"
            danger
            onConfirm={async (texte) => {
              await renfortActions.refuser(renfort.id, texte);
              notify("Réponse envoyée à la Protection civile.");
            }}
            onClose={() => setRefus(false)}
          />
        )}
        {launching && (
          <section>
            <h3 className="op-h3">Agents à affecter</h3>
            <AgentPicker agents={agents.data ?? []} selected={choisis} onChange={setChoisis} />
          </section>
        )}
        {err && <p className="pro-banner tone-danger is-compact">{err}</p>}
      </div>
    </Drawer>
  );
}
