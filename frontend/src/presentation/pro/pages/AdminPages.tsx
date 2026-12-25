// Administrateur (il gère sa wilaya) : communes et voisinage, modules et organismes, table « type → modules »
// et consignes, délai de relance, historique des signalements de la wilaya (bannir un auteur abusif).

import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import {
  adminActions,
  useFauxSignalements,
  useHistorique,
  useModulesAdmin,
  useOrganismes,
  useParametres,
  useTerritoires,
  useTypesAdmin,
  useVoisinages,
} from "../../../application/orsec";
import { errorMessage } from "../../../application/useAsync";
import type { NiveauTerritoire } from "../../../domain/auth";
import {
  MOTIFS_BANNISSEMENT,
  PILOTES_EXERCICE,
  PRECISION_BANNISSEMENT_MAX,
  type AuteurSignalement,
  type DossierFauxSignalements,
  type MotifBannissement,
  type PiloteExercice,
  type Parametres,
  type TypeCatastrophe,
} from "../../../domain/orsec";
import { formatDateTime } from "../../format";
import { useToast } from "../useToast";
import { Badge, Chips, Drawer, Empty, Field, PageHead, Panel } from "../ui";
import TexteDictable from "../../components/TexteDictable";
import { useConfirmer } from "../useConfirmer";
import "../groupeSignalements.css";

function useRunner() {
  const { notify } = useToast();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  async function run(action: () => Promise<unknown>, message: string): Promise<boolean> {
    setError(null);
    setPending(true);
    try {
      await action();
      notify(message);
      return true;
    } catch (err) {
      setError(errorMessage(err));
      return false;
    } finally {
      setPending(false);
    }
  }
  return { run, error, pending };
}

/* ---------------------------------------------------------------- territoires et voisinage */

/** Wilaya de l'administrateur et ses communes (il ne gère que celle-là). */
function useSaWilaya() {
  const { user } = useAuth();
  const territoires = useTerritoires();
  const wilayaId = user?.territoire_niveau === "wilaya" ? user.territoire_id : null;
  const wilaya = territoires.data?.find((t) => t.id === wilayaId);
  const communes = (territoires.data?.filter((t) => t.type === "commune" && t.parent_id === wilayaId) ?? []).sort((a, b) =>
    a.nom.localeCompare(b.nom, "fr"),
  );
  const autresWilayas = territoires.data?.filter((t) => t.type === "wilaya" && t.id !== wilayaId) ?? [];
  return { wilayaId, wilaya, communes, autresWilayas, loading: territoires.loading, error: territoires.error };
}

/** Territoires : d'abord la liste ; « Ajouter » mène au formulaire. */
export function TerritoiresPage() {
  const { t } = useI18n();
  const { wilaya, wilayaId, communes, error } = useSaWilaya();
  const voisinages = useVoisinages();
  const voisinsDe = (id: number) =>
    (voisinages.data ?? [])
      .filter((v) => v.territoire_a.id === id || v.territoire_b.id === id)
      .map((v) => (v.territoire_a.id === id ? v.territoire_b.nom : v.territoire_a.nom))
      .sort((a, b) => a.localeCompare(b, "fr"));

  return (
    <div className="ad-page">
      <PageHead
        title={wilaya ? t("s2a.ad.terr.titreWilaya", { nom: wilaya.nom }) : t("s2a.ad.terr.titre")}
        lead={t("s2a.ad.terr.lead")}
        actions={
          <>
            <Link className="ad-btn ad-btn--soft" to="/pro/territoires/voisinage">{t("s2a.ad.voisinage")}</Link>
            <Link className="ad-btn ad-btn--primary" to="/pro/territoires/ajouter">{t("s2a.ad.ajouterCommune")}</Link>
          </>
        }
      />
      {!wilayaId && <p className="pro-banner tone-danger is-compact">{t("s2a.ad.sansWilaya")}</p>}
      {error && <p className="pro-banner tone-danger is-compact">{error}</p>}
      <div className="ad-table-wrap">
        <table className="ad-table">
          <thead>
            <tr><th>{t("s2a.ad.col.territoire")}</th><th>{t("s2a.ad.col.niveau")}</th><th>{t("s2a.ad.col.limitrophe")}</th><th>{t("s2a.ad.col.coordonnees")}</th><th /></tr>
          </thead>
          <tbody>
            {[...(wilaya ? [wilaya] : []), ...communes].map((te) => (
              <tr key={te.id}>
                <td><strong>{te.type === "wilaya" ? t("s2a.ad.wilayaDe", { nom: te.nom }) : te.nom}</strong>{te.code ? <small className="is-muted"> · {te.code}</small> : null}</td>
                <td>{t(`s2a.ad.niveau.${te.type}`)}</td>
                <td><small>{voisinsDe(te.id).join(", ") || "—"}</small></td>
                <td><small>{te.latitude != null && te.longitude != null ? `${te.latitude.toFixed(4)}, ${te.longitude.toFixed(4)}` : "—"}</small></td>
                <td>{te.demo && <Badge tone="neutral">{t("s2a.ad.donneesTest")}</Badge>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {wilaya && <p className="pro-sub">{t("s2a.ad.nbCommunes", { n: communes.length, nom: wilaya.nom })}</p>}
    </div>
  );
}

/** Formulaire d'ajout d'une commune à la wilaya ; retour à la liste après l'ajout. */
export function CommuneAjoutPage() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const { wilaya, wilayaId } = useSaWilaya();
  const { run, error, pending } = useRunner();
  const [commune, setCommune] = useState({ nom: "", latitude: "", longitude: "" });

  async function addCommune(e: FormEvent) {
    e.preventDefault();
    const ok = await run(
      () =>
        adminActions.creerTerritoire({
          nom: commune.nom.trim(),
          type: "commune",
          parent_id: wilayaId,
          latitude: commune.latitude ? Number(commune.latitude) : null,
          longitude: commune.longitude ? Number(commune.longitude) : null,
        }),
      t("s2a.ad.communeAjoutee", { nom: commune.nom }),
    );
    if (ok) navigate("/pro/territoires");
  }

  return (
    <div className="ad-page">
      <PageHead
        title={t("s2a.ad.ajouterCommune")}
        lead={wilaya ? t("s2a.ad.commune.lead", { nom: wilaya.nom }) : t("s2a.ad.sansWilaya")}
        actions={<Link className="ad-btn ad-btn--soft" to="/pro/territoires">{t("s2a.ad.retourListe")}</Link>}
      />
      <Panel>
        <form className="pro-form" onSubmit={addCommune}>
          <Field label={t("s2a.ad.nomCommune")} wide>
            <input className="pro-input" required minLength={2} value={commune.nom} onChange={(e) => setCommune({ ...commune, nom: e.target.value })} />
          </Field>
          <Field label={t("s2a.ad.wilaya")} wide>
            <input className="pro-input" value={wilaya ? `${wilaya.code ? `${wilaya.code} — ` : ""}${wilaya.nom}` : ""} disabled />
          </Field>
          <Field label={t("s2a.ad.latitude")} hint={t("s2a.ad.latitudeHint")}>
            <input className="pro-input" type="number" step="any" value={commune.latitude} onChange={(e) => setCommune({ ...commune, latitude: e.target.value })} />
          </Field>
          <Field label={t("s2a.ad.longitude")}>
            <input className="pro-input" type="number" step="any" value={commune.longitude} onChange={(e) => setCommune({ ...commune, longitude: e.target.value })} />
          </Field>
          {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
          <div className="pro-form__actions">
            <Link className="ad-btn ad-btn--soft" to="/pro/territoires">{t("s2a.ad.annuler")}</Link>
            <button type="submit" className="ad-btn ad-btn--primary" disabled={pending || !wilayaId}>{t("s2a.ad.ajouterLaCommune")}</button>
          </div>
        </form>
      </Panel>
    </div>
  );
}

/** Voisinage : d'abord la liste ; « Ajouter un voisinage » ouvre le formulaire. */
export function VoisinagePage() {
  const confirmer = useConfirmer();
  const { t } = useI18n();
  const { wilaya, communes, autresWilayas } = useSaWilaya();
  const voisinages = useVoisinages();
  const { run, error, pending } = useRunner();
  const [niveau, setNiveau] = useState<NiveauTerritoire>("commune");
  const [ajout, setAjout] = useState(false);
  const [pair, setPair] = useState({ a: "", b: "" });

  // Communes : deux communes de sa wilaya. Wilayas : sa wilaya avec une wilaya limitrophe.
  const choixA = niveau === "commune" ? communes : wilaya ? [wilaya] : [];
  const choixB = niveau === "commune" ? communes.filter((te) => String(te.id) !== pair.a) : autresWilayas;
  const pairA = niveau === "wilaya" && wilaya ? String(wilaya.id) : pair.a;
  const lignes = (voisinages.data ?? []).filter((v) => v.niveau === niveau);

  async function addPair(e: FormEvent) {
    e.preventDefault();
    if (await run(() => adminActions.ajouterVoisinage(Number(pairA), Number(pair.b)), t("s2a.ad.vois.ajoute"))) {
      setPair({ a: "", b: "" });
      setAjout(false);
    }
  }

  return (
    <div className="ad-page">
      <PageHead
        title={t("s2a.ad.voisinage")}
        lead={t("s2a.ad.vois.lead")}
        actions={
          <>
            <Link className="ad-btn ad-btn--soft" to="/pro/territoires">{t("s2a.ad.listeTerritoires")}</Link>
            <button type="button" className="ad-btn ad-btn--primary" onClick={() => setAjout(true)}>{t("s2a.ad.vois.ajouter")}</button>
          </>
        }
      />
      <Chips<NiveauTerritoire>
        label={t("s2a.ad.col.niveau")}
        value={niveau}
        onChange={setNiveau}
        options={[
          { value: "commune", label: t("s2a.ad.communes"), count: (voisinages.data ?? []).filter((v) => v.niveau === "commune").length },
          { value: "wilaya", label: t("s2a.ad.wilayas"), count: (voisinages.data ?? []).filter((v) => v.niveau === "wilaya").length },
        ]}
      />
      {error && !ajout && <p className="pro-banner tone-danger is-compact">{error}</p>}
      {voisinages.data && lignes.length === 0 && <Empty>{t("s2a.ad.vois.aucun")}</Empty>}
      {lignes.length > 0 && (
        <div className="ad-table-wrap">
          <table className="ad-table">
            <thead>
              <tr><th>{t("s2a.ad.col.territoire")}</th><th>{t("s2a.ad.col.limitrophe")}</th><th /></tr>
            </thead>
            <tbody>
              {lignes.map((v) => (
                <tr key={v.id}>
                  <td>{v.territoire_a.nom}</td>
                  <td>{v.territoire_b.nom}</td>
                  <td>
                    <button type="button" className="ad-btn ad-btn--soft ad-btn--small" disabled={pending} onClick={async () => {
                      if (await confirmer(t("s2a.ad.vois.retirerConfirm", { a: v.territoire_a.nom, b: v.territoire_b.nom }), { danger: true })) {
                        void run(() => adminActions.retirerVoisinage(v.id), t("s2a.ad.vois.retire"));
                      }
                    }}>{t("s2a.ad.retirer")}</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {ajout && (
        <Drawer
          title={t("s2a.ad.vois.ajouter")}
          onClose={() => setAjout(false)}
          footer={
            <div className="ad-actions">
              <button type="button" className="ad-btn ad-btn--soft" onClick={() => setAjout(false)}>{t("s2a.ad.annuler")}</button>
              <button type="submit" form="voisinage-form" className="ad-btn ad-btn--primary" disabled={pending}>{t("s2a.ad.ajouter")}</button>
            </div>
          }
        >
          <form id="voisinage-form" className="pro-form" onSubmit={addPair}>
            <Field label={t("s2a.ad.col.niveau")} wide>
              <select className="pro-input" value={niveau} onChange={(e) => { setNiveau(e.target.value as NiveauTerritoire); setPair({ a: "", b: "" }); }}>
                <option value="commune">{t("s2a.ad.vois.deuxCommunes")}</option>
                <option value="wilaya">{t("s2a.ad.vois.wilayaVoisine")}</option>
              </select>
            </Field>
            <Field label={niveau === "commune" ? t("s2a.ad.commune") : t("s2a.ad.votreWilaya")} wide>
              <select className="pro-input" required value={pairA} disabled={niveau === "wilaya"} onChange={(e) => setPair({ ...pair, a: e.target.value })}>
                <option value="">{t("s2a.ad.choisir")}</option>
                {choixA.map((te) => <option key={te.id} value={te.id}>{te.nom}</option>)}
              </select>
            </Field>
            <Field label={t("s2a.ad.col.limitrophe")} wide>
              <select className="pro-input" required value={pair.b} onChange={(e) => setPair({ ...pair, b: e.target.value })}>
                <option value="">{t("s2a.ad.choisir")}</option>
                {choixB.map((te) => <option key={te.id} value={te.id}>{te.nom}</option>)}
              </select>
            </Field>
            {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
          </form>
        </Drawer>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- modules et organismes */

/** Modules et organismes : d'abord la liste ; « Ajouter un organisme » mène au formulaire. */
export function ModulesPage() {
  const { t } = useI18n();
  const modules = useModulesAdmin();
  const organismes = useOrganismes();
  const { run, error } = useRunner();

  return (
    <div className="ad-page">
      <PageHead
        title={t("s2a.ad.mod.titre")}
        lead={t("s2a.ad.mod.lead")}
        actions={
          <>
            <Link className="ad-btn ad-btn--soft" to="/pro/modules/types">{t("s2a.ad.consignesCitoyens")}</Link>
            <Link className="ad-btn ad-btn--primary" to="/pro/modules/organisme">{t("s2a.ad.ajouterOrganisme")}</Link>
          </>
        }
      />
      {error && <p className="pro-banner tone-danger is-compact">{error}</p>}
      <ul className="module-grid">
        {modules.data?.map((m) => (
          <li key={m.id} className="orsec-card">
            <div className="orsec-card__head">
              <Badge tone="role">{t("s2a.ad.module", { n: m.numero })}</Badge>
              <span className="pro-sub" dir="rtl" lang="ar">{m.nom_arabe}</span>
            </div>
            <h3 className="orsec-card__title">{m.nom}</h3>
            {/* Autorité qui dirige le module (le PCF) ; dans une commune, le président de l'APC remplace le wali. */}
            {m.autorite_wilaya && (
              <p
                className="pro-sub"
                title={m.autorite_commune && m.autorite_commune !== m.autorite_wilaya ? t("s2a.ad.communeAutorite", { nom: m.autorite_commune }) : undefined}
              >
                {t("s2a.ad.pcf", { nom: m.autorite_wilaya })}
              </p>
            )}
            <ul className="pro-list">
              {organismes.data?.filter((o) => o.module_id === m.id).map((o) => (
                <li key={o.id} className="op-inline">
                  <span className={o.actif ? "" : "is-muted"}>{o.nom} ({o.sigle})</span>
                  <button type="button" className="ad-link" onClick={() => void run(() => adminActions.basculerOrganisme(o.id, !o.actif), o.actif ? t("s2a.ad.org.desactive") : t("s2a.ad.org.reactive"))}>
                    {o.actif ? t("s2a.ad.desactiver") : t("s2a.ad.reactiver")}
                  </button>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Formulaire d'ajout d'un organisme à un module ; retour à la liste après l'ajout. */
export function OrganismeAjoutPage() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const modules = useModulesAdmin();
  const { run, error, pending } = useRunner();
  const [form, setForm] = useState({ nom: "", sigle: "", module_id: "" });

  async function add(e: FormEvent) {
    e.preventDefault();
    const ok = await run(
      () => adminActions.creerOrganisme({ nom: form.nom.trim(), sigle: form.sigle.trim(), module_id: Number(form.module_id) }),
      t("s2a.ad.org.ajoute", { nom: form.nom }),
    );
    if (ok) navigate("/pro/modules");
  }

  return (
    <div className="ad-page">
      <PageHead
        title={t("s2a.ad.ajouterOrganisme")}
        lead={t("s2a.ad.org.lead")}
        actions={<Link className="ad-btn ad-btn--soft" to="/pro/modules">{t("s2a.ad.retourModules")}</Link>}
      />
      <Panel>
        <form className="pro-form" onSubmit={add}>
          <Field label={t("s2a.ad.org.nom")} wide>
            <input className="pro-input" required minLength={2} value={form.nom} onChange={(e) => setForm({ ...form, nom: e.target.value })} />
          </Field>
          <Field label={t("s2a.ad.sigle")}>
            <input className="pro-input" required maxLength={20} value={form.sigle} onChange={(e) => setForm({ ...form, sigle: e.target.value })} />
          </Field>
          <Field label={t("s2a.ad.moduleChamp")}>
            <select className="pro-input" required value={form.module_id} onChange={(e) => setForm({ ...form, module_id: e.target.value })}>
              <option value="">{t("s2a.ad.choisir")}</option>
              {modules.data?.map((m) => <option key={m.id} value={m.id}>{m.numero}. {m.nom}</option>)}
            </select>
          </Field>
          {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
          <div className="pro-form__actions">
            <Link className="ad-btn ad-btn--soft" to="/pro/modules">{t("s2a.ad.annuler")}</Link>
            <button type="submit" className="ad-btn ad-btn--primary" disabled={pending}>{t("s2a.ad.org.ajouter")}</button>
          </div>
        </form>
      </Panel>
    </div>
  );
}

/* ---------------------------------------------------------------- consignes aux citoyens */

/** Les modules alertés et mobilisés pour chaque catastrophe sont fixes (OC-11) : seules les consignes se modifient. */
export function TypesPage() {
  const { t } = useI18n();
  const types = useTypesAdmin();
  const [consignes, setConsignes] = useState<TypeCatastrophe | null>(null);

  return (
    <div className="ad-page">
      <PageHead title={t("s2a.ad.consignesCitoyens")} lead={t("s2a.ad.types.lead")} />
      {types.error && <p className="pro-banner tone-danger is-compact">{types.error}</p>}
      <div className="ad-table-wrap">
        <table className="ad-table mpt-table">
          <thead>
            <tr>
              <th>{t("s2a.ad.categorie")}</th>
              <th>{t("s2a.ad.consignes")}</th>
            </tr>
          </thead>
          <tbody>
            {types.data?.map((ty) => (
              <tr key={ty.code}>
                <td>
                  <strong>{ty.code}</strong> {ty.libelle}
                </td>
                <td>
                  <button type="button" onClick={() => setConsignes(ty)}>{ty.consignes ? t("s2a.ad.modifier") : t("s2a.ad.ajouter")}</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {consignes && <ConsignesDrawer type={consignes} onClose={() => setConsignes(null)} />}
    </div>
  );
}

function ConsignesDrawer({ type, onClose }: { type: TypeCatastrophe; onClose: () => void }) {
  const { t } = useI18n();
  const [text, setText] = useState(type.consignes);
  const { run, error, pending } = useRunner();
  return (
    <Drawer
      title={t("s2a.ad.consignes.titre", { code: type.code, libelle: type.libelle })}
      onClose={onClose}
      footer={
        <div className="ad-actions">
          <button type="button" className="ad-btn ad-btn--soft" onClick={onClose}>{t("s2a.ad.annuler")}</button>
          <button type="button" className="ad-btn ad-btn--primary" disabled={pending}
            onClick={async () => {
              if (await run(() => adminActions.modifierType(type.code, { consignes: text }), t("s2a.ad.consignes.enregistrees"))) onClose();
            }}>
            {t("s2a.ad.enregistrer")}
          </button>
        </div>
      }
    >
      <Field label={t("s2a.ad.consignes.champ")} wide>
        <TexteDictable rows={6} maxLength={4000} value={text} onChange={setText} />
      </Field>
      <p className="pro-sub">{t("s2a.ad.consignes.evenements", { liste: type.evenements.map((e) => e.libelle).join(", ") || "—" })}</p>
      {error && <p className="pro-banner tone-danger is-compact">{error}</p>}
    </Drawer>
  );
}

/* ---------------------------------------------------------------- paramètres */

// Délais des relances et rappels pendant un plan déclenché (OC-13 C1, C3, C7 ; OC-12 C4) : choix de l'application,
// bornes du serveur (plans/schemas.py : ParametresIn).
// Réglages numériques seulement (la tâche 27 ajoute deux textes à Parametres).
type CleNombre = { [K in keyof Parametres]-?: NonNullable<Parametres[K]> extends number ? K : never }[keyof Parametres];
const DELAIS_PLAN: { cle: CleNombre; label: string; hint: string; min: number; max: number }[] = [
  { cle: "point_situation_minutes", label: "rp.set.point", hint: "rp.set.pointHint", min: 5, max: 720 },
  { cle: "relance_renfort_immediat_minutes", label: "rp.set.renfortImmediat", hint: "rp.set.renfortImmediatHint", min: 1, max: 60 },
  { cle: "relance_renfort_minutes", label: "rp.set.renfort", hint: "rp.set.renfortHint", min: 1, max: 240 },
  { cle: "relance_interdiction_minutes", label: "rp.set.interdiction", hint: "rp.set.interdictionHint", min: 2, max: 240 },
  { cle: "rappel_compte_rendu_minutes", label: "rp.set.compteRendu", hint: "rp.set.compteRenduHint", min: 5, max: 2880 },
  { cle: "appel_sans_reponse_minutes", label: "rp.set.appel", hint: "rp.set.appelHint", min: 2, max: 240 },
  // OC-13 C5 (D41) : point de situation au wali (plan communal) ou au ministre (plan de wilaya).
  { cle: "point_superieur_minutes", label: "psup.set", hint: "psup.setHint", min: 5, max: 1440 },
];

// L1 (11/12) : délais selon la gravité du plan et sa phase (choix de l'OC-13) ; les deux réglages ci-dessus valent pour
// l'urgence « normale ». Mêmes bornes que le serveur (ParametresIn).
const DELAIS_GRAVITE: { cle: CleNombre; label: string; hint: string; min: number; max: number }[] = [
  { cle: "point_situation_critique_minutes", label: "grav.set.pointCritique", hint: "grav.set.pointCritiqueHint", min: 5, max: 240 },
  { cle: "point_situation_releve_minutes", label: "grav.set.pointReleve", hint: "grav.set.pointReleveHint", min: 15, max: 1440 },
  { cle: "point_superieur_critique_minutes", label: "grav.set.supCritique", hint: "grav.set.supCritiqueHint", min: 15, max: 1440 },
  { cle: "point_superieur_releve_minutes", label: "grav.set.supReleve", hint: "grav.set.supReleveHint", min: 60, max: 4320 },
];

// L4 (tâche C) : délai entre deux contrôles d'un moyen (décret 19-59, art. 46 al. 3 ; 6 mois par défaut, choix de
// l'application). Mêmes bornes que le serveur (ParametresIn : 1 à 36 mois).
const DELAIS_MOYENS: { cle: CleNombre; label: string; hint: string; min: number; max: number }[] = [
  { cle: "controle_moyens_mois", label: "ctl.set", hint: "ctl.setHint", min: 1, max: 36 },
];

// Suite 9, tâche 64 : délais indicatifs du référentiel des actions attendues (exercices/attendus.py ; choix de
// l'application). Mêmes bornes que le serveur (ParametresIn).
const DELAIS_ATTENDUS: { cle: CleNombre; label: string; hint: string; min: number; max: number }[] = [
  { cle: "delai_confirmation_minutes", label: "s9a.set.confirmation", hint: "s9a.set.confirmationHint", min: 1, max: 240 },
  { cle: "delai_intervention_minutes", label: "s9a.set.intervention", hint: "s9a.set.interventionHint", min: 1, max: 240 },
  { cle: "delai_sur_place_minutes", label: "s9a.set.surPlace", hint: "s9a.set.surPlaceHint", min: 5, max: 480 },
  { cle: "delai_hors_controle_minutes", label: "s9a.set.horsControle", hint: "s9a.set.horsControleHint", min: 1, max: 240 },
  { cle: "delai_engagement_minutes", label: "s9a.set.engagement", hint: "s9a.set.engagementHint", min: 5, max: 480 },
  { cle: "delai_accuse_evacuation_minutes", label: "s9a.set.accuseEvacuation", hint: "s9a.set.accuseEvacuationHint", min: 1, max: 240 },
  { cle: "delai_demande_pc_minutes", label: "s9a.set.demandePc", hint: "s9a.set.demandePcHint", min: 5, max: 480 },
];

// Suite 11, tâche 82 : rayons de base de la zone d'évacuation proposée par les règles (zone_evacuation_ia/regles.py ;
// choix de l'application, décision du 19/12). Mêmes bornes que le serveur (50 m à 20 km).
const RAYONS_ZONE: { cle: CleNombre; type: string; defaut: number }[] = [
  { cle: "zone_rayon_c1_m", type: "C1", defaut: 1000 },
  { cle: "zone_rayon_c2_m", type: "C2", defaut: 800 },
  { cle: "zone_rayon_c3_m", type: "C3", defaut: 1000 },
  { cle: "zone_rayon_c4_m", type: "C4", defaut: 2000 },
  { cle: "zone_rayon_c5_m", type: "C5", defaut: 1600 },
  { cle: "zone_rayon_c6_m", type: "C6", defaut: 10000 },
  { cle: "zone_rayon_c7_m", type: "C7", defaut: 600 },
  { cle: "zone_rayon_c8_m", type: "C8", defaut: 600 },
  { cle: "zone_rayon_c9_m", type: "C9", defaut: 1200 },
  { cle: "zone_rayon_c10_m", type: "C10", defaut: 600 },
  { cle: "zone_rayon_defaut_m", type: "defaut", defaut: 1000 },
];

// Suite 9, tâche 65 : poids de la note d'un exercice (choix de l'application). Le serveur vérifie que les trois parts
// de la note globale font 100 et que les cinq critères d'un module font 20.
const POIDS_NOTE: { cle: CleNombre; label: string; hint: string; min: number; max: number }[] = [
  { cle: "note_poids_chaine", label: "ne.set.chaine", hint: "ne.set.globalHint", min: 0, max: 100 },
  { cle: "note_poids_modules", label: "ne.set.modules", hint: "ne.set.globalHint", min: 0, max: 100 },
  { cle: "note_poids_autorite", label: "ne.set.autorite", hint: "ne.set.globalHint", min: 0, max: 100 },
  { cle: "note_poids_reactivite", label: "ne.set.reactivite", hint: "ne.set.moduleHint", min: 0, max: 20 },
  { cle: "note_poids_etapes", label: "ne.set.etapes", hint: "ne.set.moduleHint", min: 0, max: 20 },
  { cle: "note_poids_comptes_rendus", label: "ne.set.comptesRendus", hint: "ne.set.moduleHint", min: 0, max: 20 },
  { cle: "note_poids_coordination", label: "ne.set.coordination", hint: "ne.set.moduleHint", min: 0, max: 20 },
  { cle: "note_poids_conformite", label: "ne.set.conformite", hint: "ne.set.moduleHint", min: 0, max: 20 },
];

// Suite 4, tâche 27 (loi 25-11) : durées de conservation, choix de l'application. Mêmes bornes que le
// serveur (ParametresIn).
type CleDuree = "duree_signalements_mois" | "duree_comptes_inactifs_mois" | "duree_journal_mois" | "duree_ip_journal_acces_jours";
const DUREES_DONNEES: { cle: CleDuree; label: string; min: number; max: number }[] = [
  { cle: "duree_signalements_mois", label: "s4.param.signalements", min: 6, max: 120 },
  { cle: "duree_comptes_inactifs_mois", label: "s4.param.comptes", min: 6, max: 120 },
  { cle: "duree_journal_mois", label: "s4.param.journal", min: 12, max: 120 },
  { cle: "duree_ip_journal_acces_jours", label: "s4.param.ip", min: 1, max: 365 },
];
const TEXTES_DONNEES: { cle: "responsable_traitement" | "contact_donnees"; label: string }[] = [
  { cle: "responsable_traitement", label: "s4.param.responsable" },
  { cle: "contact_donnees", label: "s4.param.contact" },
];
// Tâche 61 : champs des pages légales (mentions légales et déclaration à l'autorité nationale, loi 25-11 à
// 14). Mêmes longueurs que le serveur (ParametresIn).
type CleLegale = "editeur_application" | "responsable_publication" | "hebergeur" | "numero_declaration_anpdp";
const TEXTES_LEGAUX: { cle: CleLegale; label: string; max: number }[] = [
  { cle: "editeur_application", label: "leg.m.editeur", max: 200 },
  { cle: "responsable_publication", label: "leg.m.publication", max: 200 },
  { cle: "hebergeur", label: "leg.m.hebergeur", max: 200 },
  { cle: "numero_declaration_anpdp", label: "leg.c.declaration.t", max: 100 },
];

// 25/12 : signalements d'une même catastrophe et faux signalements (signalements/groupes.py ; choix de l'application).
// Seuls les événements localisés ont une distance ; les autres (séisme, tempête…) valent pour toute la commune.
const FAUX_SIGNALEMENTS: { cle: CleNombre; label: string; hint: string; min: number; max: number }[] = [
  { cle: "signalements_max_par_heure", label: "rg.set.max", hint: "rg.set.maxHint", min: 0, max: 200 },
  { cle: "seuil_fausses_alertes", label: "rg.set.seuil", hint: "rg.set.seuilHint", min: 1, max: 20 },
];
/** Distances éditées dans le même formulaire : une clé par événement. */
const cleRayon = (evenement: string) => `regroupement_rayon:${evenement}`;

export function ParametresPage() {
  const { t } = useI18n();
  const params = useParametres();
  const { run, error, pending } = useRunner();
  const [form, setForm] = useState<Record<string, string> | null>(null);
  // Un texte vide (null) reste vide dans le champ, pas « null ».
  const rayonsGroupe = Object.entries(params.data?.regroupement_rayons ?? {});
  const values =
    form ??
    (params.data
      ? {
          ...Object.fromEntries(Object.entries(params.data).map(([k, v]) => [k, v === null ? "" : String(v)])),
          ...Object.fromEntries(rayonsGroupe.map(([evenement, m]) => [cleRayon(evenement), String(m)])),
        } as Record<string, string>
      : null);

  return (
    <div className="ad-page">
      <PageHead title={t("s2a.ad.param.titre")} lead={t("s2a.ad.param.lead")} />
      {params.error && <p className="pro-banner tone-danger is-compact">{params.error}</p>}
      {values && (
        <Panel>
          <form
            className="pro-form"
            onSubmit={async (e) => {
              e.preventDefault();
              const changes: Partial<Parametres> = { delai_relance_minutes: Number(values.delai_relance_minutes) };
              for (const d of [...DELAIS_PLAN, ...DELAIS_GRAVITE, ...DELAIS_MOYENS, ...DELAIS_ATTENDUS, ...RAYONS_ZONE, ...POIDS_NOTE, ...FAUX_SIGNALEMENTS]) {
                if (values[d.cle] !== undefined && values[d.cle] !== "") changes[d.cle] = Number(values[d.cle]);
              }
              for (const d of DUREES_DONNEES) {
                if (values[d.cle] !== undefined && values[d.cle] !== "") changes[d.cle] = Number(values[d.cle]);
              }
              // Vide : le serveur remet « à renseigner par l'administrateur » dans la notice.
              for (const d of TEXTES_DONNEES) {
                if (values[d.cle] !== undefined) changes[d.cle] = values[d.cle].trim();
              }
              for (const d of TEXTES_LEGAUX) {
                if (values[d.cle] !== undefined) changes[d.cle] = values[d.cle].trim();
              }
              if (values.regroupement_actif !== undefined) changes.regroupement_actif = values.regroupement_actif === "true";
              if (rayonsGroupe.length) {
                changes.regroupement_rayons = Object.fromEntries(rayonsGroupe.map(([e]) => [e, Number(values[cleRayon(e)])]));
              }
              // Lot 1 (18/12) : pilote des exercices, liste fermée (choix de l'application).
              if ((PILOTES_EXERCICE as readonly string[]).includes(values.pilote_exercice ?? "")) {
                changes.pilote_exercice = values.pilote_exercice as PiloteExercice;
              }
              await run(() => adminActions.modifierParametres(changes), t("s2a.ad.param.enregistres"));
              setForm(null);
            }}
          >
            <Field label={t("s2a.ad.param.delai")} hint={t("s2a.ad.param.delaiHint")}>
              <input className="pro-input" type="number" min={1} max={1440} required value={values.delai_relance_minutes} onChange={(e) => setForm({ ...values, delai_relance_minutes: e.target.value })} />
            </Field>
            {values.pilote_exercice !== undefined && (
              <>
                <h3 className="is-wide">{t("lot1.admin.titre")}</h3>
                <Field label={t("lot1.admin.pilote")} hint={t("lot1.admin.piloteHint")} wide>
                  <Chips<string>
                    label={t("lot1.admin.pilote")}
                    value={values.pilote_exercice}
                    onChange={(v) => setForm({ ...values, pilote_exercice: v })}
                    options={PILOTES_EXERCICE.map((p: PiloteExercice) => ({ value: p, label: t(`lot1.admin.pilote.${p}`) }))}
                  />
                </Field>
              </>
            )}
            <h3 className="is-wide">{t("rp.set.title")}</h3>
            {DELAIS_PLAN.filter((d) => values[d.cle] !== undefined).map((d) => (
              <Field key={d.cle} label={t(d.label)} hint={t(d.hint)}>
                <input
                  className="pro-input"
                  type="number"
                  min={d.min}
                  max={d.max}
                  required
                  value={values[d.cle]}
                  onChange={(e) => setForm({ ...values, [d.cle]: e.target.value })}
                />
              </Field>
            ))}
            {DELAIS_GRAVITE.some((d) => values[d.cle] !== undefined) && (
              <>
                <h3 className="is-wide">{t("grav.set.title")}</h3>
                <p className="pro-sub is-wide">{t("grav.set.lead")}</p>
              </>
            )}
            {DELAIS_GRAVITE.filter((d) => values[d.cle] !== undefined).map((d) => (
              <Field key={d.cle} label={t(d.label)} hint={t(d.hint)}>
                <input
                  className="pro-input"
                  type="number"
                  min={d.min}
                  max={d.max}
                  required
                  value={values[d.cle]}
                  onChange={(e) => setForm({ ...values, [d.cle]: e.target.value })}
                />
              </Field>
            ))}
            {DELAIS_MOYENS.filter((d) => values[d.cle] !== undefined).map((d) => (
              <Field key={d.cle} label={t(d.label)} hint={t(d.hint)}>
                <input
                  className="pro-input"
                  type="number"
                  min={d.min}
                  max={d.max}
                  required
                  value={values[d.cle]}
                  onChange={(e) => setForm({ ...values, [d.cle]: e.target.value })}
                />
              </Field>
            ))}
            {DELAIS_ATTENDUS.some((d) => values[d.cle] !== undefined) && (
              <>
                <h3 className="is-wide">{t("s9a.set.title")}</h3>
                <p className="pro-sub is-wide">{t("s9a.set.lead")}</p>
              </>
            )}
            {DELAIS_ATTENDUS.filter((d) => values[d.cle] !== undefined).map((d) => (
              <Field key={d.cle} label={t(d.label)} hint={t(d.hint)}>
                <input
                  className="pro-input"
                  type="number"
                  min={d.min}
                  max={d.max}
                  required
                  value={values[d.cle]}
                  onChange={(e) => setForm({ ...values, [d.cle]: e.target.value })}
                />
              </Field>
            ))}
            {RAYONS_ZONE.some((d) => values[d.cle] !== undefined) && (
              <>
                <h3 className="is-wide">{t("s11.zone.set.title")}</h3>
                <p className="pro-sub is-wide">{t("s11.zone.set.lead")}</p>
              </>
            )}
            {RAYONS_ZONE.filter((d) => values[d.cle] !== undefined).map((d) => (
              <Field key={d.cle} label={t(`s11.zone.set.${d.type}`)} hint={t("s11.zone.set.hint", { defaut: d.defaut })}>
                <input
                  className="pro-input"
                  type="number"
                  min={50}
                  max={20000}
                  step={50}
                  required
                  value={values[d.cle]}
                  onChange={(e) => setForm({ ...values, [d.cle]: e.target.value })}
                />
              </Field>
            ))}
            {values.regroupement_actif !== undefined && (
              <>
                <h3 className="is-wide">{t("rg.set.titre")}</h3>
                <p className="pro-sub is-wide">{t("rg.set.aide")}</p>
                <Field label={t("rg.set.actif")} wide>
                  <Chips<string>
                    label={t("rg.set.actif")}
                    value={values.regroupement_actif}
                    onChange={(v) => setForm({ ...values, regroupement_actif: v })}
                    options={[
                      { value: "true", label: t("rg.set.oui") },
                      { value: "false", label: t("rg.set.non") },
                    ]}
                  />
                </Field>
                {rayonsGroupe.map(([evenement]) => (
                  <Field key={evenement} label={t("rg.set.rayon", { type: t(`s7.evt.${evenement}`) })} hint={t("rg.set.rayonHint")}>
                    <input
                      className="pro-input"
                      type="number"
                      min={50}
                      max={20000}
                      step={50}
                      required
                      value={values[cleRayon(evenement)]}
                      onChange={(e) => setForm({ ...values, [cleRayon(evenement)]: e.target.value })}
                    />
                  </Field>
                ))}
                <h3 className="is-wide">{t("rg.set.fauxTitre")}</h3>
              </>
            )}
            {FAUX_SIGNALEMENTS.filter((d) => values[d.cle] !== undefined).map((d) => (
              <Field key={d.cle} label={t(d.label)} hint={t(d.hint)}>
                <input
                  className="pro-input"
                  type="number"
                  min={d.min}
                  max={d.max}
                  required
                  value={values[d.cle]}
                  onChange={(e) => setForm({ ...values, [d.cle]: e.target.value })}
                />
              </Field>
            ))}
            {POIDS_NOTE.some((d) => values[d.cle] !== undefined) && (
              <>
                <h3 className="is-wide">{t("ne.set.title")}</h3>
                <p className="pro-sub is-wide">{t("ne.set.lead")}</p>
              </>
            )}
            {POIDS_NOTE.filter((d) => values[d.cle] !== undefined).map((d) => (
              <Field key={d.cle} label={t(d.label)} hint={t(d.hint)}>
                <input
                  className="pro-input"
                  type="number"
                  min={d.min}
                  max={d.max}
                  required
                  value={values[d.cle]}
                  onChange={(e) => setForm({ ...values, [d.cle]: e.target.value })}
                />
              </Field>
            ))}
            {DUREES_DONNEES.some((d) => values[d.cle] !== undefined) && (
              <>
                <h3 className="is-wide">{t("s4.param.title")}</h3>
                <p className="pro-sub is-wide">{t("s4.param.lead")}</p>
              </>
            )}
            {TEXTES_DONNEES.filter((d) => values[d.cle] !== undefined).map((d) => (
              <Field key={d.cle} label={t(d.label)} hint={t("s4.param.vide")}>
                <input
                  className="pro-input"
                  type="text"
                  maxLength={200}
                  value={values[d.cle]}
                  onChange={(e) => setForm({ ...values, [d.cle]: e.target.value })}
                />
              </Field>
            ))}
            {DUREES_DONNEES.filter((d) => values[d.cle] !== undefined).map((d) => (
              <Field key={d.cle} label={t(d.label)} hint={t("s4.param.bornes", { min: d.min, max: d.max })}>
                <input
                  className="pro-input"
                  type="number"
                  min={d.min}
                  max={d.max}
                  required
                  value={values[d.cle]}
                  onChange={(e) => setForm({ ...values, [d.cle]: e.target.value })}
                />
              </Field>
            ))}
            {TEXTES_LEGAUX.some((d) => values[d.cle] !== undefined) && (
              <>
                <h3 className="is-wide">{t("leg.param.title")}</h3>
                <p className="pro-sub is-wide">{t("leg.param.lead")}</p>
              </>
            )}
            {TEXTES_LEGAUX.filter((d) => values[d.cle] !== undefined).map((d) => (
              <Field key={d.cle} label={t(d.label)} hint={t("s4.param.vide")}>
                <input
                  className="pro-input"
                  type="text"
                  maxLength={d.max}
                  value={values[d.cle]}
                  onChange={(e) => setForm({ ...values, [d.cle]: e.target.value })}
                />
              </Field>
            ))}
            {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
            <div className="pro-form__actions">
              <button type="submit" className="ad-btn ad-btn--primary" disabled={pending}>{t("s2a.ad.enregistrer")}</button>
            </div>
          </form>
        </Panel>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- historique des signalements */

/** Libellé de l'état d'un signalement de l'historique ; le code tel quel s'il est inconnu. */
function statutLibelle(t: (cle: string) => string, statut: string): string {
  const texte = t(`s2a.ad.hist.statut.${statut}`);
  return texte === `s2a.ad.hist.statut.${statut}` ? statut : texte;
}

type FiltreHistorique = "all" | "rejete" | "non_verifie" | "abus";

/** 25/12 : comptes à fausses alertes volontaires répétées ; l'administrateur lit les preuves et décide. */
function FauxSignalementsATraiter({
  dossiers,
  pending,
  onBannir,
  onIgnorer,
}: {
  dossiers: DossierFauxSignalements[];
  pending: boolean;
  onBannir: (auteur: AuteurSignalement) => void;
  onIgnorer: (auteur: AuteurSignalement) => void;
}) {
  const { t, lang } = useI18n();
  return (
    <Panel title={t("rg.ad.titre", { n: dossiers.length })}>
      <p className="pro-sub">{t("rg.ad.aide")}</p>
      <ul className="rg-liste">
        {dossiers.map(({ auteur, preuves, comptes_meme_numero }) => (
          <li key={auteur.id}>
            <div className="rg-liste__texte">
              <strong>{auteur.nom_complet}</strong>
              <span className="pro-sub">{auteur.email}</span>
              <span>{t("rg.ad.compte", { v: auteur.volontaires, n: auteur.signalements })}</span>
              {comptes_meme_numero > 0 && <span className="historique-abus">{t("rg.ad.memeNumero", { n: comptes_meme_numero })}</span>}
              <details className="pro-plus">
                <summary>{t("rg.ad.preuves", { n: preuves.length })}</summary>
                <ul className="pro-list">
                  {preuves.map((p) => (
                    <li key={p.id}>
                      <strong>{t("rg.ad.preuve", { ref: p.reference, type: p.categorie_libelle, commune: p.commune, date: formatDateTime(p.cree_le, lang) })}</strong>
                      <p dir="auto">{p.description || t("rg.sansTexte")}</p>
                      {p.motif_decision && <small className="is-muted">{t("s2a.ad.motif", { m: p.motif_decision })}</small>}
                    </li>
                  ))}
                </ul>
              </details>
            </div>
            <div className="ad-actions">
              <button type="button" className="ad-btn ad-btn--soft ad-btn--small" disabled={pending} onClick={() => onIgnorer(auteur)}>
                {t("rg.ad.ignorer")}
              </button>
              <button type="button" className="ad-btn ad-btn--danger ad-btn--small" disabled={pending} onClick={() => onBannir(auteur)}>
                {t("s2a.ad.hist.bannir")}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export function HistoriquePage() {
  const { t, lang } = useI18n();
  const historique = useHistorique();
  const faux = useFauxSignalements();
  const { run, error, pending } = useRunner();
  const [filtre, setFiltre] = useState<FiltreHistorique>("all");
  const [cible, setCible] = useState<AuteurSignalement | null>(null);
  const [motif, setMotif] = useState<MotifBannissement | "">("");
  const [precision, setPrecision] = useState("");
  const motifValide = motif !== "" && (motif !== "autre" || precision.trim().length >= 5);

  const rows = historique.data ?? [];
  // Auteur à surveiller : au moins une fausse alerte volontaire. Une erreur de bonne foi ne compte jamais.
  const abusif = (a: AuteurSignalement) => a.volontaires > 0;
  const visibles = rows.filter((s) =>
    filtre === "all" ? true : filtre === "abus" ? abusif(s.auteur) : s.statut === filtre,
  );
  const count = (f: FiltreHistorique) =>
    rows.filter((s) => (f === "all" ? true : f === "abus" ? abusif(s.auteur) : s.statut === f)).length;

  async function bannir() {
    if (!cible || motif === "") return;
    if (await run(() => adminActions.bannir(cible.id, motif, precision.trim()), t("s2a.ad.hist.banni", { nom: cible.nom_complet }))) {
      setCible(null);
      setMotif("");
      setPrecision("");
    }
  }

  return (
    <div className="ad-page">
      <PageHead
        title={t("s2a.ad.hist.titre")}
        lead={t("s2a.ad.hist.lead")}
      />
      {!!faux.data?.length && (
        <FauxSignalementsATraiter
          dossiers={faux.data}
          pending={pending}
          onBannir={setCible}
          onIgnorer={(a) => void run(() => adminActions.ignorerFaux(a.id), t("rg.ad.ignore", { nom: a.nom_complet }))}
        />
      )}
      <Chips<FiltreHistorique>
        label={t("s2a.ad.hist.afficher")}
        value={filtre}
        onChange={setFiltre}
        options={[
          { value: "all", label: t("s2a.ad.tous"), count: count("all") },
          { value: "non_verifie", label: t("s2a.ad.hist.nonVerifies"), count: count("non_verifie") },
          { value: "rejete", label: t("s2a.ad.hist.rejetes"), count: count("rejete") },
          { value: "abus", label: t("s2a.ad.hist.aSurveiller"), count: count("abus") },
        ]}
      />
      {(historique.error || error) && <p className="pro-banner tone-danger is-compact">{historique.error || error}</p>}
      {historique.data && visibles.length === 0 && <Empty>{t("s2a.ad.hist.aucun")}</Empty>}
      {visibles.length > 0 && (
        <div className="ad-table-wrap">
          <table className="ad-table">
            <thead>
              <tr>
                <th>{t("s2a.ad.col.date")}</th><th>{t("s2a.ad.col.signalement")}</th><th>{t("s2a.ad.col.commune")}</th>
                <th>{t("s2a.ad.col.etat")}</th><th>{t("s2a.ad.col.auteur")}</th><th />
              </tr>
            </thead>
            <tbody>
              {visibles.map((s) => (
                <tr key={s.id}>
                  <td className="is-nowrap">{formatDateTime(s.cree_le, lang)}</td>
                  <td>
                    <strong>{s.reference} · {s.categorie_libelle}</strong>
                    <br />
                    <small>{s.description.length > 90 ? `${s.description.slice(0, 90)}…` : s.description}</small>
                    {s.motif_decision && <><br /><small className="is-muted">{t("s2a.ad.motif", { m: s.motif_decision })}</small></>}
                  </td>
                  <td>{s.commune}</td>
                  <td>
                    <Badge tone={s.statut === "rejete" ? "neutral" : s.statut === "non_verifie" ? "warning" : "info"}>{statutLibelle(t, s.statut)}</Badge>
                    {s.nature_rejet && (
                      <>
                        <br />
                        <small className={s.nature_rejet === "volontaire" ? "historique-abus" : "is-muted"}>
                          {t(s.nature_rejet === "volontaire" ? "rg.ad.volontaire" : "rg.ad.bonneFoi")}
                        </small>
                      </>
                    )}
                  </td>
                  <td>
                    <strong>{s.auteur.nom_complet}</strong>
                    <br />
                    <small>{s.auteur.email}</small>
                    <br />
                    <small className={abusif(s.auteur) ? "historique-abus" : "is-muted"}>
                      {t("s2a.ad.hist.compte", { n: s.auteur.signalements, r: s.auteur.rejetes })}
                      {abusif(s.auteur) && ` · ${t("rg.ad.volontaires", { v: s.auteur.volontaires })}`}
                    </small>
                    {!s.auteur.actif && <><br /><Badge tone="danger">{t("s2a.ad.hist.estBanni")}</Badge></>}
                  </td>
                  <td>
                    {s.auteur.role_code === "citoyen" && (s.auteur.actif ? (
                      <button type="button" className="ad-btn ad-btn--soft ad-btn--small" disabled={pending} onClick={() => setCible(s.auteur)}>
                        {t("s2a.ad.hist.bannir")}
                      </button>
                    ) : (
                      <button type="button" className="ad-btn ad-btn--soft ad-btn--small" disabled={pending}
                        onClick={() => void run(() => adminActions.reactiver(s.auteur.id), t("s2a.ad.hist.reactive", { nom: s.auteur.nom_complet }))}>
                        {t("s2a.ad.reactiver")}
                      </button>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {cible && (
        <Drawer
          title={t("s2a.ad.hist.bannirNom", { nom: cible.nom_complet })}
          onClose={() => setCible(null)}
          footer={
            <div className="ad-actions">
              <button type="button" className="ad-btn ad-btn--soft" onClick={() => setCible(null)}>{t("s2a.ad.annuler")}</button>
              <button type="button" className="ad-btn ad-btn--danger" disabled={pending || !motifValide} onClick={() => void bannir()}>
                {t("s2a.ad.hist.bannirCompte")}
              </button>
            </div>
          }
        >
          <p className="pro-sub">
            {t("s2a.ad.hist.resume", { email: cible.email, n: cible.signalements, r: cible.rejetes })} {t("s2a.ad.hist.effet")} {t("rg.ad.effet")}
          </p>
          {/* Suite 3, tâche 18 : motif prédéfini (puces) + précision dictée ; plus de texte libre seul. */}
          <Field label={t("s3.ban.motif")} wide>
            <Chips<MotifBannissement | "">
              label={t("s3.ban.motif")}
              value={motif}
              onChange={setMotif}
              options={MOTIFS_BANNISSEMENT.map((m) => ({ value: m, label: t(`s3.ban.motif.${m}`) }))}
            />
          </Field>
          <Field label={t("s3.ban.precision")} wide>
            <TexteDictable rows={2} maxLength={PRECISION_BANNISSEMENT_MAX} value={precision} onChange={setPrecision} />
          </Field>
          {error && <p className="pro-banner tone-danger is-compact">{error}</p>}
        </Drawer>
      )}
    </div>
  );
}
