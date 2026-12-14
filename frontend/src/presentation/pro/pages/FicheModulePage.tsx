// Fiche du module dans le plan ORSEC : le PCF désigné la remplit (responsable, deux suppléants, agents choisis
// parmi les comptes du module, missions, moyens ; import CSV par e-mail avec aperçu) et la remet au secrétaire
// général ; le secrétaire général, l'autorité et le PCO la consultent sans la modifier.

import { useEffect, useState, type ChangeEvent } from "react";
import { Link } from "react-router";
import { useI18n } from "../../../application/i18n";
import { redactionActions, useFichesMonModule } from "../../../application/sprint3";
import { errorMessage } from "../../../application/useAsync";
import { redactionApi } from "../../../data/sprint3Api";
import { TYPES_MOYEN, TYPES_MOYEN_FICHE, type TypeMoyen } from "../../../domain/orsec";
import {
  CATEGORIES,
  estVide,
  PERSONNE_VIDE,
  telephoneValide,
  type Categorie,
  type CompteModule,
  type EtatMoyen,
  type Fiche,
  type ImportCsv,
  type PersonneACreer,
  type MoyenFiche,
  type Personne,
} from "../../../domain/redaction";
import TexteDictable from "../../components/TexteDictable";
import { telechargerCsv } from "../../csv";
import { csvComptes, DemandeComptesDrawer, MesDemandesComptes } from "./DemandeComptes";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Chips, Drawer, Empty, PageHead, Panel, type Tone } from "../ui";
import { BandeauHorsLigne } from "../HorsLigne";

export const ETAT_FICHE_TONE: Record<Fiche["etat"], Tone> = { a_remplir: "warning", remise: "info", a_corriger: "danger", validee: "success" };
const ETATS_MOYEN: EtatMoyen[] = ["disponible", "indisponible"];
const QTE_MAX = 10000;

export default function FicheModulePage() {
  const { t } = useI18n();
  const fiches = useFichesMonModule();
  const rows = fiches.data ?? [];
  const [choix, setChoix] = useState<string>("");
  useEffect(() => {
    if (rows.length && !rows.some((f) => String(f.id) === choix)) setChoix(String(rows[0].id));
  }, [rows, choix]);
  const fiche = rows.find((f) => String(f.id) === choix) ?? null;
  const redige = rows.some((f) => f.peut_modifier || f.plan_etat !== "en_vigueur");

  return (
    <div className="rc-page">
      <PageHead
        title={fiche ? t("s3.fiche.title", { n: fiche.module_numero }) : t("s3.fiche.title", { n: "" })}
        lead={redige ? t("s3.fiche.leadPcf") : t("s3.fiche.leadPco")}
      />
      <BandeauHorsLigne majLe={fiches.majLe} horsLigne={fiches.horsLigne} />
      {fiches.error && <p className="pro-banner tone-danger is-compact">{fiches.error}</p>}
      {fiches.data && rows.length === 0 && <Empty>{t("s3.fiche.empty")}</Empty>}
      {rows.length > 1 && (
        <Chips<string>
          label={t("s3.red.state")}
          value={choix}
          onChange={setChoix}
          options={rows.map((f) => ({
            value: String(f.id),
            label: `${f.plan_etat === "en_vigueur" ? t("s3.fiche.inForce") : f.plan_etat === "approuve" ? t("s3.red.state.approuve") : t("s3.fiche.draft")} · ${f.plan.split("(").pop()?.replace(")", "") ?? ""}`,
          }))}
        />
      )}
      {fiche && <FicheVue key={fiche.id} fiche={fiche} compact />}
    </div>
  );
}

type Cible = { quoi: "responsable" } | { quoi: "suppleant"; rang: 0 | 1 } | { quoi: "membres" };

const complete = (p: Personne): Personne => ({ ...PERSONNE_VIDE, ...p });
const depuisCompte = (c: CompteModule, garde?: Personne): Personne => ({
  compte_id: c.compte_id,
  nom: c.nom,
  prenom: c.prenom,
  fonction: garde?.fonction || c.fonction,
  categorie: garde?.categorie || c.categorie,
  organisme: c.organisme,
  commune: c.commune,
  telephone: c.telephone,
  telephone2: c.telephone2,
  email: c.email,
});

/**
 * Contenu d'une fiche : formulaire pour le PCF désigné, sinon lecture seule (PCO, secrétaire général, autorité).
 * `compact` (écran « Fiche du module » du PCF et du PCO) allège l'affichage : aides regroupées, actions secondaires
 * repliées, et en lecture seule (PCO) seuls la direction et les agents restent ouverts.
 */
export function FicheVue({ fiche, compact = false }: { fiche: Fiche; compact?: boolean }) {
  const { t, tc } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const edit = fiche.peut_modifier;
  const [responsable, setResponsable] = useState<Personne>(complete(fiche.responsable));
  const [suppleants, setSuppleants] = useState<Personne[]>([0, 1].map((i) => complete(fiche.suppleants[i] ?? PERSONNE_VIDE)));
  const [membres, setMembres] = useState<Personne[]>(fiche.membres.map(complete));
  const [missions, setMissions] = useState<string[]>(fiche.missions);
  // L5 : missions de la phase de relèvement (les textes ne changent pas ; une mission est dans une seule phase).
  const [missionsReleve, setMissionsReleve] = useState<string[]>(fiche.missions_releve ?? []);
  const [moyens, setMoyens] = useState<MoyenFiche[]>(fiche.moyens.map((m) => ({ ...m, etat: m.etat || "disponible", localisation: m.localisation || "" })));
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [apercu, setApercu] = useState<ImportCsv | null>(null);
  const [cible, setCible] = useState<Cible | null>(null);
  const [choixMoyens, setChoixMoyens] = useState(false);
  // Agents sans compte : liste à faire créer par l'administrateur (null : fenêtre fermée).
  const [demande, setDemande] = useState<PersonneACreer[] | null>(null);
  const [comptes, setComptes] = useState<CompteModule[] | null>(null);
  const [erreurComptes, setErreurComptes] = useState<string | null>(null);

  useEffect(() => {
    if (!edit) return;
    redactionApi.comptes(fiche.id).then(setComptes, (err) => setErreurComptes(errorMessage(err)));
  }, [fiche.id, edit]);

  const gens = [responsable, ...suppleants, ...membres].filter((p) => !estVide(p));
  const pris = new Set(gens.map((p) => p.compte_id).filter((x): x is number => typeof x === "number"));
  const humains = { c: 0, m: 0, e: 0 };
  for (const p of gens) {
    if (p.categorie === "cadre") humains.c += 1;
    else if (p.categorie === "maitrise") humains.m += 1;
    else if (p.categorie === "execution") humains.e += 1;
  }

  // Liste de contrôle avant la remise (le serveur refait les mêmes contrôles, CC-02 à CC-10).
  const deuxNumeros = (p: Personne) => telephoneValide(p.telephone) && telephoneValide(p.telephone2) && p.telephone !== p.telephone2;
  const missionsPropres = missions.map((m) => m.trim()).filter(Boolean);
  const missionsRelevePropres = missionsReleve.map((m) => m.trim()).filter(Boolean);
  const checklist = [
    { label: t("s3.fiche.ck.head"), ok: !estVide(responsable), requis: true },
    { label: t("s3.fiche.ck.deputies"), ok: suppleants.every((p) => !estVide(p)), requis: true },
    { label: t("s3.fiche.ck.agents"), ok: membres.some((p) => !estVide(p)), requis: true },
    { label: t("s3.fiche.ck.phones"), ok: gens.length > 0 && gens.every(deuxNumeros), requis: true },
    { label: t("s3.fiche.ck.missions"), ok: missionsPropres.length + missionsRelevePropres.length > 0, requis: true },
    { label: t("s3.fiche.ck.means"), ok: moyens.some((m) => m.designation.trim()), requis: false },
  ];
  const pret = checklist.every((c) => c.ok || !c.requis);

  function erreursLocales(): string | null {
    if (gens.some((p) => p.fonction.trim().length < 2)) return t("s3.fiche.err.fonction");
    const lignes = moyens.filter((m) => m.designation.trim() || m.moyen_id);
    if (lignes.some((m) => m.designation.trim().length < 3)) return t("s3.fiche.err.designation");
    if (lignes.some((m) => !Number.isInteger(m.quantite) || m.quantite < 1 || m.quantite > QTE_MAX)) return t("s3.fiche.err.qty");
    const toutes = [...missionsPropres, ...missionsRelevePropres];
    const minuscules = toutes.map((m) => m.toLowerCase());
    if (toutes.some((m) => m.length < 5) || new Set(minuscules).size !== minuscules.length) return t("s3.fiche.err.mission");
    return null;
  }

  async function enregistrer(): Promise<boolean> {
    setErreur(null);
    const locale = erreursLocales();
    if (locale) {
      setErreur(locale);
      return false;
    }
    setPending(true);
    try {
      await redactionActions.modifier(fiche.id, {
        responsable,
        suppleants: suppleants.filter((p) => !estVide(p)),
        membres: membres.filter((p) => !estVide(p)),
        missions: missionsPropres,
        missions_releve: missionsRelevePropres,
        moyens: moyens.filter((m) => m.designation.trim() || m.moyen_id),
      });
      return true;
    } catch (err) {
      setErreur(errorMessage(err));
      return false;
    } finally {
      setPending(false);
    }
  }

  async function remettre() {
    if (!(await enregistrer())) return;
    setPending(true);
    try {
      await redactionActions.remettre(fiche.id);
      notify(t("s3.fiche.handedIn"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  async function importer(e: ChangeEvent<HTMLInputElement>) {
    const fichier = e.target.files?.[0];
    e.target.value = "";
    if (!fichier) return;
    setErreur(null);
    try {
      setApercu(await redactionActions.importer(fiche.id, fichier));
    } catch (err) {
      setErreur(errorMessage(err));
    }
  }

  function choisir(choisis: CompteModule[]) {
    if (!cible) return;
    if (cible.quoi === "responsable") setResponsable(depuisCompte(choisis[0]));
    else if (cible.quoi === "suppleant") setSuppleants(suppleants.map((p, i) => (i === cible.rang ? depuisCompte(choisis[0]) : p)));
    else setMembres([...membres.filter((m) => !estVide(m)), ...choisis.map((c) => depuisCompte(c))]);
    setCible(null);
  }

  const direction = [responsable, suppleants[0], suppleants[1]];
  const titres = [t("s3.fiche.head"), t("s3.fiche.deputy", { n: 1 }), t("s3.fiche.deputy", { n: 2 })];
  // Écran allégé (PCF) : les quatre textes d'aide en un seul bloc replié, les actions secondaires dans « Plus d'actions ».
  const allege = edit && compact;
  // Lecture seule allégée (PCO) : moyens et missions repliés, de même que le commentaire du secrétaire général.
  const lectureCompacte = !edit && compact;
  const prets = checklist.filter((c) => c.ok).length;

  const boutonAgentSansCompte = (
    <button type="button" className={btn(space, "soft", true)} onClick={() => setDemande([])}>
      {t("dc.open")}
    </button>
  );
  const boutonsCsv = (
    <>
      <button type="button" className={btn(space, "soft", true)} onClick={() => redactionApi.modeleCsv().catch((err) => fail(errorMessage(err)))}>
        {t("s3.red.csvModel")}
      </button>
      <label className={btn(space, "soft", true)}>
        {t("s3.fiche.import")}
        <input type="file" accept=".csv,text/csv" hidden onChange={(e) => void importer(e)} />
      </label>
    </>
  );
  const boutonMain = (
    <button type="button" className={btn(space, "soft", true)}
      onClick={() => setMoyens([...moyens, { designation: "", nature: "materiel", quantite: 1, etat: "disponible", localisation: "" }])}>
      + {t("s3.fiche.byHand")}
    </button>
  );

  const panneauMoyens = (
    <Panel
      title={t("s3.fiche.sec3")}
      action={edit && (
        <div className="s3-inline">
          <button type="button" className={btn(space, "primary", true)} onClick={() => setChoixMoyens(true)}>
            {t("s3.fiche.meansFromDb")}
          </button>
          {!allege && boutonMain}
        </div>
      )}
    >
      {edit && !allege && <p className="pro-sub">{t("s3.fiche.sec3Hint")}</p>}
      {allege && (
        <details className="pro-plus pro-plus--actions">
          <summary>{t("ux3.moreActions")}</summary>
          <div className="s3-inline">{boutonMain}</div>
        </details>
      )}
      {moyens.length === 0 && !edit && <p className="pro-sub">{t("s3.none")}</p>}
      {moyens.length > 0 && <TableMoyens edit={edit} moyens={moyens} onChange={setMoyens} />}
    </Panel>
  );

  // L5 : missions groupées par phase, urgence puis relèvement ; une mission passe d'une phase à l'autre sans changer.
  const listeMissions = (phase: "urgence" | "releve") => {
    const liste = phase === "urgence" ? missions : missionsReleve;
    const changer = phase === "urgence" ? setMissions : setMissionsReleve;
    const autre = phase === "urgence" ? setMissionsReleve : setMissions;
    const autreListe = phase === "urgence" ? missionsReleve : missions;
    return (
      <div className="s3-missions-phase">
        <h4 className="pro-sub">
          {t(phase === "urgence" ? "l5.missions.urgence" : "l5.missions.releve")} ({liste.length})
          {edit && (
            <button type="button" className={btn(space, "soft", true)} onClick={() => changer([...liste, ""])}>
              + {t("s3.fiche.addMission")}
            </button>
          )}
        </h4>
        {liste.length === 0 && <p className="pro-sub">{t("s3.none")}</p>}
        <ul className="s3-missions">
          {liste.map((m, i) => (
            <li key={i}>
              {edit ? (
                <div className="s3-mission-edit">
                  <TexteDictable rows={1} maxLength={300} value={m} onChange={(v) => changer(liste.map((x, j) => (j === i ? v : x)))} />
                  <button type="button" className={btn(space, "soft", true)}
                    title={t(phase === "urgence" ? "l5.missions.versReleve" : "l5.missions.versUrgence")}
                    aria-label={t(phase === "urgence" ? "l5.missions.versReleve" : "l5.missions.versUrgence")}
                    onClick={() => { autre([...autreListe, m]); changer(liste.filter((_, j) => j !== i)); }}>
                    {phase === "urgence" ? "↓" : "↑"}
                  </button>
                  <button type="button" className={btn(space, "soft", true)} aria-label={t("s3.remove")} onClick={() => changer(liste.filter((_, j) => j !== i))}>×</button>
                </div>
              ) : (
                m
              )}
            </li>
          ))}
        </ul>
      </div>
    );
  };

  const panneauMissions = (
    <Panel title={t("s3.fiche.sec4")}>
      {listeMissions("urgence")}
      {listeMissions("releve")}
    </Panel>
  );

  return (
    <div className="s3-fiche">
      <div className="s3-fiche__state">
        <Badge tone={ETAT_FICHE_TONE[fiche.etat]}>{t(`s3.fiche.state.${fiche.etat}`)}</Badge>
        <span className="pro-sub">{fiche.plan}</span>
        {!edit && !compact && <Badge tone="neutral">{t("s3.fiche.readOnly")}</Badge>}
      </div>
      {fiche.commentaire && (lectureCompacte ? (
        <details className="pro-plus">
          <summary>{t("s3.fiche.commentTitle")}</summary>
          <p className="pro-sub">{fiche.commentaire}</p>
        </details>
      ) : (
        <p className="pro-banner tone-warning is-compact">{t("s3.fiche.comment", { c: fiche.commentaire })}</p>
      ))}
      {edit && !allege && <p className="pro-banner tone-info is-compact">{t("s3.fiche.accountsOnly")}</p>}
      {allege && (
        <details className="pro-plus">
          <summary>{t("s3.fiche.help")}</summary>
          <p className="pro-sub">{t("s3.fiche.accountsOnly")}</p>
          <p className="pro-sub">{t("s3.fiche.headRule")}</p>
          <p className="pro-sub">{t("s3.fiche.sec2Hint")}</p>
          <p className="pro-sub">{t("s3.fiche.sec3Hint")}</p>
        </details>
      )}
      {erreurComptes && <p className="pro-banner tone-danger is-compact">{erreurComptes}</p>}
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}

      <Panel title={t("s3.fiche.sec1")}>
        {/* Fiche 03 : le vrai titre du responsable du module (texte complet du document en infobulle). */}
        {fiche.autorite && (
          <p className="pro-sub" title={fiche.autorite_detail ? tc(fiche.autorite_detail) : undefined}>
            {t("s3.pcf.head", { titre: tc(fiche.autorite) })}
          </p>
        )}
        {edit && !allege && <p className="pro-sub">{t("s3.fiche.headRule")}</p>}
        <TablePersonnes
          compact={compact}
          edit={edit}
          roles={titres}
          lignes={direction}
          onChange={(rows) => {
            setResponsable(rows[0]);
            setSuppleants([rows[1], rows[2]]);
          }}
          onChoisir={(i) => setCible(i === 0 ? { quoi: "responsable" } : { quoi: "suppleant", rang: i === 1 ? 0 : 1 })}
        />
      </Panel>

      <Panel
        title={t("s3.fiche.sec2", { n: membres.filter((m) => !estVide(m)).length })}
        action={edit && (
          <div className="s3-inline">
            <button type="button" className={btn(space, "primary", true)} onClick={() => setCible({ quoi: "membres" })}>
              {t("s3.fiche.fromDb")}
            </button>
            {!allege && boutonAgentSansCompte}
          </div>
        )}
      >
        {edit && !allege && <p className="pro-sub">{t("s3.fiche.sec2Hint")}</p>}
        {allege && (
          <details className="pro-plus pro-plus--actions">
            <summary>{t("ux3.moreActions")}</summary>
            <div className="s3-inline">
              {boutonAgentSansCompte}
              {boutonsCsv}
            </div>
            <p className="pro-sub">{t("s3.fiche.csvMore")} : {t("s3.fiche.importHint")}</p>
          </details>
        )}
        {edit && <MesDemandesComptes />}
        {/* Décompte par catégorie : utile à la rédaction, pas au PCO qui cherche qui joindre. */}
        {!lectureCompacte && <p className="s3-humains">{t("s3.fiche.humains", humains)}</p>}
        {membres.length === 0 ? (
          <p className="pro-sub">{t("s3.fiche.noAgent")}</p>
        ) : (
          <TablePersonnes compact={compact} edit={edit} lignes={membres} onChange={setMembres} supprimable />
        )}
        {edit && !allege && (
          <details className="s3-csv">
            <summary>{t("s3.fiche.csvMore")}</summary>
            <p className="pro-sub">{t("s3.fiche.importHint")}</p>
            <div className="s3-inline">{boutonsCsv}</div>
          </details>
        )}
      </Panel>

      {lectureCompacte ? (
        <>
          <details className="pro-plus">
            <summary>{t("s3.fiche.sec3")} ({moyens.length})</summary>
            {panneauMoyens}
          </details>
          <details className="pro-plus">
            <summary>{t("s3.fiche.sec4")} ({missions.length + missionsReleve.length})</summary>
            {panneauMissions}
          </details>
        </>
      ) : (
        <>
          {panneauMoyens}
          {panneauMissions}
        </>
      )}

      {edit && (
        <Panel title={t("s3.fiche.checklist")}>
          {/* Le détail de la liste de contrôle se replie ; Enregistrer et Remettre restent en vue. */}
          <details className="pro-plus" open={!allege}>
            <summary>{t("s3.fiche.ckSummary", { ok: prets, total: checklist.length })}</summary>
            <ul className="s3-checks">
              {checklist.map((c) => (
                <li key={c.label} className={c.ok ? "is-ok" : c.requis ? "is-ko" : "is-warn"}>
                  <span className="s3-checks__mark" aria-hidden="true">{c.ok ? "✓" : c.requis ? "✗" : "!"}</span>
                  <span>{c.label}</span>
                </li>
              ))}
            </ul>
          </details>
          <div className="s3-actions">
            <button type="button" className={btn(space)} disabled={pending} onClick={() => void enregistrer().then((ok) => ok && notify(t("s3.fiche.saved")))}>
              {pending ? t("s3.saving") : t("s3.save")}
            </button>
            {fiche.peut_remettre && (
              <button type="button" className={btn(space, "primary")} disabled={pending || !pret} onClick={() => void remettre()}>
                {t("s3.fiche.handIn")}
              </button>
            )}
          </div>
        </Panel>
      )}

      {cible && (
        <ChoixComptes
          titre={t("s3.fiche.chooseTitle", {
            r: cible.quoi === "responsable" ? titres[0] : cible.quoi === "suppleant" ? titres[cible.rang + 1] : t("s3.fiche.members"),
          })}
          comptes={comptes}
          erreur={erreurComptes}
          multiple={cible.quoi === "membres"}
          responsable={cible.quoi === "responsable"}
          // La personne remplacée peut être choisie à nouveau ; les autres ne figurent qu'une fois.
          dejaPris={(() => {
            const actuelle = cible.quoi === "responsable" ? responsable : cible.quoi === "suppleant" ? suppleants[cible.rang] : null;
            const s = new Set(pris);
            if (actuelle?.compte_id) s.delete(actuelle.compte_id);
            return s;
          })()}
          onClose={() => setCible(null)}
          onAdd={choisir}
          onDemander={() => {
            setCible(null);
            setDemande([]);
          }}
        />
      )}

      {demande && (
        <DemandeComptesDrawer ficheId={fiche.id} module={fiche.module_numero} initial={demande} onClose={() => setDemande(null)} />
      )}

      {choixMoyens && (
        <ChoixMoyens
          ficheId={fiche.id}
          dejaPris={new Set(moyens.map((m) => m.moyen_id).filter((x): x is number => typeof x === "number"))}
          onClose={() => setChoixMoyens(false)}
          onAdd={(lignes) => {
            setMoyens([...moyens.filter((m) => m.designation.trim()), ...lignes]);
            setChoixMoyens(false);
          }}
        />
      )}

      {apercu && (
        <ApercuImport
          apercu={apercu}
          onClose={() => setApercu(null)}
          onDemander={(gens) => {
            setApercu(null);
            setDemande(gens);
          }}
          onApplied={(f) => {
            setMembres(f.membres.map(complete));
            notify(t("s3.fiche.imported", { n: apercu.lignes.length }));
            setApercu(null);
          }}
        />
      )}
    </div>
  );
}

function ApercuImport({
  apercu, onClose, onApplied, onDemander,
}: { apercu: ImportCsv; onClose: () => void; onApplied: (f: Fiche) => void; onDemander: (gens: PersonneACreer[]) => void }) {
  const { t } = useI18n();
  const sansCompte = apercu.a_creer ?? [];
  const space = useSpace();
  const [erreur, setErreur] = useState<string | null>(null);

  async function appliquer(remplacer: boolean) {
    try {
      onApplied(await redactionActions.appliquer(apercu.id, remplacer));
    } catch (err) {
      setErreur(errorMessage(err));
    }
  }

  return (
    <Drawer
      title={t("s3.fiche.preview", { ok: apercu.lignes.length, ko: apercu.erreurs.length })}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="button" className={btn(space)} disabled={!apercu.lignes.length} onClick={() => void appliquer(false)}>{t("s3.fiche.append")}</button>
          <button type="button" className={btn(space, "primary")} disabled={!apercu.lignes.length} onClick={() => void appliquer(true)}>{t("s3.fiche.replace")}</button>
        </div>
      }
    >
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
      {apercu.erreurs.length > 0 && (
        <ul className="pro-list s3-errors">
          {apercu.erreurs.map((e) => (
            <li key={`${e.ligne}-${e.message}`}><strong>{t("s3.fiche.line", { n: e.ligne })}</strong> — {e.message}</li>
          ))}
        </ul>
      )}
      <div className="rc-table-wrap">
        <table className="rc-table">
          <thead>
            <tr><th>{t("s3.p.nomPrenom")}</th><th>{t("s3.p.fonctionModule")}</th><th>{t("s3.p.categorie")}</th><th>{t("s3.p.email")}</th></tr>
          </thead>
          <tbody>
            {apercu.lignes.map((p, i) => (
              <tr key={i}>
                <td>{`${p.prenom} ${p.nom}`.trim()}</td>
                <td>{p.fonction}</td>
                <td>{p.categorie ? t(`s3.cat.${p.categorie}`) : "—"}</td>
                <td>{p.email}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {sansCompte.length > 0 && (
        <section className="dc-sans-compte">
          <h3>{t("dc.fromImport", { n: sansCompte.length })}</h3>
          <p className="pro-sub">{t("dc.fromImportHint")}</p>
          <div className="rc-table-wrap">
            <table className="rc-table">
              <thead>
                <tr><th>{t("s3.fiche.line", { n: "" }).trim()}</th><th>{t("s3.p.nomPrenom")}</th><th>{t("dc.email")}</th><th>{t("s3.p.tels")}</th></tr>
              </thead>
              <tbody>
                {sansCompte.map((p) => (
                  <tr key={`${p.ligne}-${p.email}`}>
                    <td>{p.ligne ?? "—"}</td>
                    <td>{`${p.prenom} ${p.nom}`}</td>
                    <td><code>{p.email}</code></td>
                    <td>{p.telephone} / {p.telephone2}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="s3-inline">
            <button type="button" className={btn(space)} onClick={() => telechargerCsv("comptes_a_creer.csv", csvComptes(sansCompte))}>{t("dc.download")}</button>
            <button type="button" className={btn(space, "primary")} onClick={() => onDemander(sansCompte)}>{t("dc.ask")}</button>
          </div>
        </section>
      )}
    </Drawer>
  );
}

/** Comptes du module (PCF, PCO, agents) : la seule source des personnes de la fiche. */
function ChoixComptes({
  titre, comptes, erreur, multiple, responsable, dejaPris, onClose, onAdd, onDemander,
}: {
  titre: string;
  comptes: CompteModule[] | null;
  erreur: string | null;
  multiple: boolean;
  responsable: boolean;
  dejaPris: Set<number>;
  onClose: () => void;
  onAdd: (gens: CompteModule[]) => void;
  /** Un agent n'a pas de compte : ouvrir la demande de création à l'administrateur. */
  onDemander: () => void;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const [choisis, setChoisis] = useState<Set<number>>(new Set());
  const liste = comptes ?? [];
  const libres = liste.filter((c) => c.compte_id && !dejaPris.has(c.compte_id) && (!responsable || c.peut_etre_responsable));
  const basculer = (id: number) => setChoisis((s) => {
    const n = new Set(s);
    if (n.has(id)) n.delete(id);
    else n.add(id);
    return n;
  });

  return (
    <Drawer
      title={titre}
      onClose={onClose}
      footer={multiple && (
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={() => setChoisis(new Set(libres.map((c) => c.compte_id as number)))}>{t("s3.fiche.selectAll")}</button>
          <button type="button" className={btn(space, "primary")} disabled={!choisis.size}
            onClick={() => onAdd(libres.filter((c) => choisis.has(c.compte_id as number)))}>
            {t("s3.fiche.addSelected", { n: choisis.size })}
          </button>
        </div>
      )}
    >
      <p className="pro-sub">
        {t("s3.fiche.fromDbHint")}{" "}
        {!responsable && <button type="button" className="pro-link" onClick={onDemander}>{t("dc.open")}</button>}
      </p>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
      {/* OC-10 : les comptes du module sont ceux que le directeur a désignés (suppléants, agents) dans Mon équipe. */}
      {comptes && liste.length === 0 && (
        <Empty>
          {t("s3.fiche.noAccounts")}{" "}
          <Link className="pro-link" to="/pro/equipe">{t("s3.fiche.noAccountsLink")}</Link>
        </Empty>
      )}
      {comptes && liste.length > 0 && libres.length === 0 && <Empty>{t("s3.fiche.fromDbEmpty")}</Empty>}
      <ul className="s3-comptes">
        {liste.map((c) => {
          const id = c.compte_id as number;
          const occupe = dejaPris.has(id);
          const exclu = responsable && !c.peut_etre_responsable;
          const infos = (
            <span>
              <strong>{`${c.prenom} ${c.nom}`.trim()}</strong> · {c.role_libelle}
              <small> {c.email} · {c.telephone || "—"} / {c.telephone2 || "—"}</small>
              {(occupe || exclu) && <small className="pro-sub"> — {occupe ? t("s3.fiche.alreadyIn") : t("s3.fiche.notHead")}</small>}
            </span>
          );
          return (
            <li key={id} className={occupe || exclu ? "is-disabled" : undefined}>
              {multiple ? (
                <label>
                  <input type="checkbox" disabled={occupe || exclu} checked={choisis.has(id)} onChange={() => basculer(id)} />
                  {infos}
                </label>
              ) : (
                <button type="button" className="s3-compte-choix" disabled={occupe || exclu} onClick={() => onAdd([c])}>
                  {infos}
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </Drawer>
  );
}

function TablePersonnes({
  lignes, onChange, edit, roles, supprimable = false, onChoisir, compact = false,
}: {
  lignes: Personne[];
  onChange: (rows: Personne[]) => void;
  edit: boolean;
  roles?: string[];
  supprimable?: boolean;
  onChoisir?: (i: number) => void;
  /** Écran allégé : l'e-mail passe en infobulle sur le nom ; en lecture seule, la catégorie suit la fonction. */
  compact?: boolean;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const colonneCategorie = !(compact && !edit);
  const maj = (i: number, champ: "fonction" | "categorie", v: string) => onChange(lignes.map((x, j) => (j === i ? { ...x, [champ]: v } : x)));
  const tel = (v: string) =>
    v ? <a href={`tel:${v}`} className={`s3-tel${telephoneValide(v) ? "" : " is-invalid"}`}>{v}</a>
      : <span className="s3-missing" title={t("s3.fiche.phoneMissing")}>—</span>;
  return (
    <div className="rc-table-wrap">
      <table className="rc-table s3-people">
        <thead>
          <tr>
            {roles && <th />}
            <th>{t("s3.p.nomPrenom")}</th><th>{t("s3.p.fonctionModule")}</th>{colonneCategorie && <th>{t("s3.p.categorie")}</th>}
            <th>{t("s3.p.tels")}</th>
          </tr>
        </thead>
        <tbody>
          {lignes.map((m, i) => {
            const vide = estVide(m);
            return (
              <tr key={m.compte_id ?? `vide-${i}`}>
                {roles && <th scope="row" className="s3-role">{roles[i]}</th>}
                <td>
                  {vide ? <span className="pro-sub">{t("s3.fiche.nobody")}</span> : (
                    compact ? (
                      m.email ? (
                        <a href={`mailto:${m.email}`} title={m.email}><strong>{`${m.prenom} ${m.nom}`.trim()}</strong></a>
                      ) : (
                        <strong>{`${m.prenom} ${m.nom}`.trim()}</strong>
                      )
                    ) : (
                      <>
                        <strong>{`${m.prenom} ${m.nom}`.trim()}</strong>
                        {m.email && <small className="s3-email"><a href={`mailto:${m.email}`}>{m.email}</a></small>}
                      </>
                    )
                  )}
                  {edit && (supprimable || onChoisir) && (
                    <div className="s3-row-actions">
                      {onChoisir && (
                        <button type="button" className={btn(space, vide ? "primary" : "soft", true)} onClick={() => onChoisir(i)}>
                          {vide ? t("s3.fiche.choose") : t("s3.fiche.change")}
                        </button>
                      )}
                      {(supprimable || (onChoisir && !vide)) && (
                        <button type="button" className={btn(space, "soft", true)} aria-label={t("s3.remove")}
                          onClick={() => onChange(supprimable ? lignes.filter((_, j) => j !== i) : lignes.map((x, j) => (j === i ? { ...PERSONNE_VIDE } : x)))}>
                          ×
                        </button>
                      )}
                    </div>
                  )}
                </td>
                <td>
                  {edit && !vide ? (
                    <input className={`pro-input${m.fonction.trim().length < 2 ? " is-invalid" : ""}`} maxLength={120} value={m.fonction}
                      aria-label={t("s3.p.fonctionModule")} onChange={(e) => maj(i, "fonction", e.target.value)} />
                  ) : (m.fonction || "—")}
                  {!colonneCategorie && m.categorie && <small className="pro-sub"> · {t(`s3.cat.${m.categorie}`)}</small>}
                </td>
                {colonneCategorie && (
                  <td>
                    {edit && !vide ? (
                      <select className="pro-input" value={m.categorie || "execution"} aria-label={t("s3.p.categorie")}
                        onChange={(e) => maj(i, "categorie", e.target.value as Categorie)}>
                        {CATEGORIES.map((c) => <option key={c} value={c}>{t(`s3.cat.${c}`)}</option>)}
                      </select>
                    ) : (m.categorie ? t(`s3.cat.${m.categorie}`) : "—")}
                  </td>
                )}
                <td>{vide ? "—" : <span className="s3-tels">{tel(m.telephone)}{tel(m.telephone2)}</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function TableMoyens({ moyens, onChange, edit }: { moyens: MoyenFiche[]; onChange: (m: MoyenFiche[]) => void; edit: boolean }) {
  const { t } = useI18n();
  const space = useSpace();
  const maj = (i: number, champ: keyof MoyenFiche, v: string | number) => onChange(moyens.map((x, j) => (j === i ? { ...x, [champ]: v } : x)));
  return (
    <div className="rc-table-wrap">
      <table className="rc-table s3-people">
        <thead>
          <tr>
            <th>{t("s3.fiche.meanName")}</th><th>{t("s3.fiche.meanNature")}</th><th>{t("s3.fiche.meanQty")}</th>
            <th>{t("s3.fiche.meanState")}</th><th>{t("s3.fiche.meanPlace")}</th>{edit && <th />}
          </tr>
        </thead>
        <tbody>
          {moyens.map((m, i) => {
            const inventaire = typeof m.moyen_id === "number";
            return (
              <tr key={m.moyen_id ?? `l-${i}`}>
                {edit ? (
                  <>
                    <td>
                      <input className={`pro-input${m.designation.trim().length < 3 ? " is-invalid" : ""}`} maxLength={120} value={m.designation}
                        placeholder={t("s3.fiche.meanExample")} readOnly={inventaire} aria-label={t("s3.fiche.meanName")}
                        onChange={(e) => maj(i, "designation", e.target.value)} />
                    </td>
                    <td>
                      <select className="pro-input" value={m.nature in TYPES_MOYEN ? m.nature : "materiel"} disabled={inventaire}
                        aria-label={t("s3.fiche.meanNature")} onChange={(e) => maj(i, "nature", e.target.value)}>
                        {TYPES_MOYEN_FICHE.map((type) => <option key={type} value={type}>{t(`dom.typeMoyen.${type}`)}</option>)}
                      </select>
                    </td>
                    <td>
                      <input className={`pro-input s3-qty${m.quantite < 1 || m.quantite > QTE_MAX ? " is-invalid" : ""}`} type="number" min={1} max={QTE_MAX}
                        step={1} value={m.quantite} aria-label={t("s3.fiche.meanQty")} onChange={(e) => maj(i, "quantite", Math.trunc(Number(e.target.value)) || 0)} />
                    </td>
                    <td>
                      <select className="pro-input" value={m.etat} aria-label={t("s3.fiche.meanState")} onChange={(e) => maj(i, "etat", e.target.value)}>
                        {ETATS_MOYEN.map((etat) => <option key={etat} value={etat}>{t(`s3.etat.${etat}`)}</option>)}
                      </select>
                    </td>
                    <td>
                      <input className="pro-input" maxLength={80} value={m.localisation} aria-label={t("s3.fiche.meanPlace")}
                        onChange={(e) => maj(i, "localisation", e.target.value)} />
                    </td>
                    <td>
                      <button type="button" className={btn(space, "soft", true)} aria-label={t("s3.remove")} onClick={() => onChange(moyens.filter((_, j) => j !== i))}>×</button>
                    </td>
                  </>
                ) : (
                  <>
                    <td>{m.designation}</td>
                    <td>{m.nature in TYPES_MOYEN ? t(`dom.typeMoyen.${m.nature as TypeMoyen}`) : (m.nature || "—")}</td>
                    <td>{m.quantite}</td>
                    <td>{t(`s3.etat.${m.etat || "disponible"}`)}</td>
                    <td>{m.localisation || "—"}</td>
                  </>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Moyens du module choisis dans son inventaire (écran « Moyens ») : désignation, type, quantité, état repris. */
function ChoixMoyens({ ficheId, dejaPris, onClose, onAdd }: { ficheId: number; dejaPris: Set<number>; onClose: () => void; onAdd: (lignes: MoyenFiche[]) => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const [inventaire, setInventaire] = useState<MoyenFiche[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [choisis, setChoisis] = useState<Set<number>>(new Set());

  useEffect(() => {
    redactionApi.moyensModule(ficheId).then(setInventaire, (err) => setErreur(errorMessage(err)));
  }, [ficheId]);

  const libres = (inventaire ?? []).filter((m) => m.moyen_id && !dejaPris.has(m.moyen_id));
  const basculer = (id: number) => setChoisis((s) => {
    const n = new Set(s);
    if (n.has(id)) n.delete(id);
    else n.add(id);
    return n;
  });

  return (
    <Drawer
      title={t("s3.fiche.meansFromDbTitle")}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={() => setChoisis(new Set(libres.map((m) => m.moyen_id as number)))}>{t("s3.fiche.selectAll")}</button>
          <button type="button" className={btn(space, "primary")} disabled={!choisis.size}
            onClick={() => onAdd(libres.filter((m) => choisis.has(m.moyen_id as number)))}>
            {t("s3.fiche.addSelected", { n: choisis.size })}
          </button>
        </div>
      }
    >
      <p className="pro-sub">{t("s3.fiche.meansFromDbHint")}</p>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
      {inventaire && libres.length === 0 && <Empty>{inventaire.length === 0 ? t("s3.fiche.meansEmpty") : t("s3.fiche.meansAllTaken")}</Empty>}
      <ul className="s3-comptes">
        {libres.map((m) => (
          <li key={m.moyen_id}>
            <label>
              <input type="checkbox" checked={choisis.has(m.moyen_id as number)} onChange={() => basculer(m.moyen_id as number)} />
              <span>
                <strong>{m.designation}</strong>
                <small>{m.nature in TYPES_MOYEN ? t(`dom.typeMoyen.${m.nature as TypeMoyen}`) : m.nature} · × {m.quantite} · {t(`s3.etat.${m.etat}`)}</small>
              </span>
            </label>
          </li>
        ))}
      </ul>
    </Drawer>
  );
}
