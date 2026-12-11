// Administrateur (il gère sa wilaya) : communes et voisinage, modules et organismes, table « type → modules »
// et consignes, délai de relance, historique des signalements de la wilaya (bannir un auteur abusif).

import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import {
  adminActions,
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
import { type AuteurSignalement, type Parametres, type TypeCatastrophe } from "../../../domain/orsec";
import { formatDateTime } from "../../format";
import { useToast } from "../useToast";
import { Badge, Chips, Drawer, Empty, Field, PageHead, Panel } from "../ui";
import TexteDictable from "../../components/TexteDictable";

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
        title={wilaya ? `Territoires — wilaya de ${wilaya.nom}` : "Territoires"}
        lead="Les communes de votre wilaya et leurs voisines. Le voisinage commande la cascade d'alerte : quand un plan est déclenché, les territoires limitrophes passent en alerte."
        actions={
          <>
            <Link className="ad-btn ad-btn--soft" to="/pro/territoires/voisinage">Voisinage</Link>
            <Link className="ad-btn ad-btn--primary" to="/pro/territoires/ajouter">Ajouter une commune</Link>
          </>
        }
      />
      {!wilayaId && <p className="pro-banner tone-danger is-compact">Votre compte n'est rattaché à aucune wilaya.</p>}
      {error && <p className="pro-banner tone-danger is-compact">{error}</p>}
      <div className="ad-table-wrap">
        <table className="ad-table">
          <thead>
            <tr><th>Territoire</th><th>Niveau</th><th>Limitrophe de</th><th>Coordonnées</th><th /></tr>
          </thead>
          <tbody>
            {[...(wilaya ? [wilaya] : []), ...communes].map((t) => (
              <tr key={t.id}>
                <td><strong>{t.type === "wilaya" ? `Wilaya de ${t.nom}` : t.nom}</strong>{t.code ? <small className="is-muted"> · {t.code}</small> : null}</td>
                <td>{t.type}</td>
                <td><small>{voisinsDe(t.id).join(", ") || "—"}</small></td>
                <td><small>{t.latitude != null && t.longitude != null ? `${t.latitude.toFixed(4)}, ${t.longitude.toFixed(4)}` : "—"}</small></td>
                <td>{t.demo && <Badge tone="neutral">Données de test</Badge>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {wilaya && <p className="pro-sub">{communes.length} communes dans la wilaya de {wilaya.nom}.</p>}
    </div>
  );
}

/** Formulaire d'ajout d'une commune à la wilaya ; retour à la liste après l'ajout. */
export function CommuneAjoutPage() {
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
      `Commune ajoutée : ${commune.nom}`,
    );
    if (ok) navigate("/pro/territoires");
  }

  return (
    <div className="ad-page">
      <PageHead
        title="Ajouter une commune"
        lead={wilaya ? `La commune est rattachée à votre wilaya : ${wilaya.nom}. Ses coordonnées la placent sur les cartes.` : "Votre compte n'est rattaché à aucune wilaya."}
        actions={<Link className="ad-btn ad-btn--soft" to="/pro/territoires">Retour à la liste</Link>}
      />
      <Panel>
        <form className="pro-form" onSubmit={addCommune}>
          <Field label="Nom de la commune" wide>
            <input className="pro-input" required minLength={2} value={commune.nom} onChange={(e) => setCommune({ ...commune, nom: e.target.value })} />
          </Field>
          <Field label="Wilaya" wide>
            <input className="pro-input" value={wilaya ? `${wilaya.code ? `${wilaya.code} — ` : ""}${wilaya.nom}` : ""} disabled />
          </Field>
          <Field label="Latitude" hint="Centre de la commune, pour la carte">
            <input className="pro-input" type="number" step="any" value={commune.latitude} onChange={(e) => setCommune({ ...commune, latitude: e.target.value })} />
          </Field>
          <Field label="Longitude">
            <input className="pro-input" type="number" step="any" value={commune.longitude} onChange={(e) => setCommune({ ...commune, longitude: e.target.value })} />
          </Field>
          {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
          <div className="pro-form__actions">
            <Link className="ad-btn ad-btn--soft" to="/pro/territoires">Annuler</Link>
            <button type="submit" className="ad-btn ad-btn--primary" disabled={pending || !wilayaId}>Ajouter la commune</button>
          </div>
        </form>
      </Panel>
    </div>
  );
}

/** Voisinage : d'abord la liste ; « Ajouter un voisinage » ouvre le formulaire. */
export function VoisinagePage() {
  const { wilaya, communes, autresWilayas } = useSaWilaya();
  const voisinages = useVoisinages();
  const { run, error, pending } = useRunner();
  const [niveau, setNiveau] = useState<NiveauTerritoire>("commune");
  const [ajout, setAjout] = useState(false);
  const [pair, setPair] = useState({ a: "", b: "" });

  // Communes : deux communes de sa wilaya. Wilayas : sa wilaya avec une wilaya limitrophe.
  const choixA = niveau === "commune" ? communes : wilaya ? [wilaya] : [];
  const choixB = niveau === "commune" ? communes.filter((t) => String(t.id) !== pair.a) : autresWilayas;
  const pairA = niveau === "wilaya" && wilaya ? String(wilaya.id) : pair.a;
  const lignes = (voisinages.data ?? []).filter((v) => v.niveau === niveau);

  async function addPair(e: FormEvent) {
    e.preventDefault();
    if (await run(() => adminActions.ajouterVoisinage(Number(pairA), Number(pair.b)), "Voisinage ajouté")) {
      setPair({ a: "", b: "" });
      setAjout(false);
    }
  }

  return (
    <div className="ad-page">
      <PageHead
        title="Voisinage"
        lead="Territoires limitrophes de votre wilaya. Quand un plan est déclenché, ses voisins de même niveau passent automatiquement en alerte. La relation est symétrique."
        actions={
          <>
            <Link className="ad-btn ad-btn--soft" to="/pro/territoires">Liste des territoires</Link>
            <button type="button" className="ad-btn ad-btn--primary" onClick={() => setAjout(true)}>Ajouter un voisinage</button>
          </>
        }
      />
      <Chips<NiveauTerritoire>
        label="Niveau"
        value={niveau}
        onChange={setNiveau}
        options={[
          { value: "commune", label: "Communes", count: (voisinages.data ?? []).filter((v) => v.niveau === "commune").length },
          { value: "wilaya", label: "Wilayas", count: (voisinages.data ?? []).filter((v) => v.niveau === "wilaya").length },
        ]}
      />
      {error && !ajout && <p className="pro-banner tone-danger is-compact">{error}</p>}
      {voisinages.data && lignes.length === 0 && <Empty>Aucun voisinage déclaré.</Empty>}
      {lignes.length > 0 && (
        <div className="ad-table-wrap">
          <table className="ad-table">
            <thead>
              <tr><th>Territoire</th><th>Limitrophe de</th><th /></tr>
            </thead>
            <tbody>
              {lignes.map((v) => (
                <tr key={v.id}>
                  <td>{v.territoire_a.nom}</td>
                  <td>{v.territoire_b.nom}</td>
                  <td>
                    <button type="button" className="ad-btn ad-btn--soft ad-btn--small" disabled={pending} onClick={() => {
                      if (window.confirm(`Retirer le voisinage ${v.territoire_a.nom} — ${v.territoire_b.nom} ?`)) {
                        void run(() => adminActions.retirerVoisinage(v.id), "Voisinage retiré");
                      }
                    }}>Retirer</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {ajout && (
        <Drawer
          title="Ajouter un voisinage"
          onClose={() => setAjout(false)}
          footer={
            <div className="ad-actions">
              <button type="button" className="ad-btn ad-btn--soft" onClick={() => setAjout(false)}>Annuler</button>
              <button type="submit" form="voisinage-form" className="ad-btn ad-btn--primary" disabled={pending}>Ajouter</button>
            </div>
          }
        >
          <form id="voisinage-form" className="pro-form" onSubmit={addPair}>
            <Field label="Niveau" wide>
              <select className="pro-input" value={niveau} onChange={(e) => { setNiveau(e.target.value as NiveauTerritoire); setPair({ a: "", b: "" }); }}>
                <option value="commune">Deux communes de votre wilaya</option>
                <option value="wilaya">Votre wilaya et une wilaya voisine</option>
              </select>
            </Field>
            <Field label={niveau === "commune" ? "Commune" : "Votre wilaya"} wide>
              <select className="pro-input" required value={pairA} disabled={niveau === "wilaya"} onChange={(e) => setPair({ ...pair, a: e.target.value })}>
                <option value="">Choisir</option>
                {choixA.map((t) => <option key={t.id} value={t.id}>{t.nom}</option>)}
              </select>
            </Field>
            <Field label="Limitrophe de" wide>
              <select className="pro-input" required value={pair.b} onChange={(e) => setPair({ ...pair, b: e.target.value })}>
                <option value="">Choisir</option>
                {choixB.map((t) => <option key={t.id} value={t.id}>{t.nom}</option>)}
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
  const modules = useModulesAdmin();
  const organismes = useOrganismes();
  const { run, error } = useRunner();

  return (
    <div className="ad-page">
      <PageHead
        title="Modules et organismes"
        lead="Les 13 modules d'intervention du plan ORSEC (fiche 06) et les organismes qui les composent. Les agents, responsables et directeurs sont rattachés à un module."
        actions={
          <>
            <Link className="ad-btn ad-btn--soft" to="/pro/modules/types">Consignes aux citoyens</Link>
            <Link className="ad-btn ad-btn--primary" to="/pro/modules/organisme">Ajouter un organisme</Link>
          </>
        }
      />
      {error && <p className="pro-banner tone-danger is-compact">{error}</p>}
      <ul className="module-grid">
        {modules.data?.map((m) => (
          <li key={m.id} className="orsec-card">
            <div className="orsec-card__head">
              <Badge tone="role">Module {m.numero}</Badge>
              <span className="pro-sub" dir="rtl" lang="ar">{m.nom_arabe}</span>
            </div>
            <h3 className="orsec-card__title">{m.nom}</h3>
            {/* Autorité qui dirige le module (le PCF) ; dans une commune, le président de l'APC remplace le wali. */}
            {m.autorite_wilaya && (
              <p
                className="pro-sub"
                title={m.autorite_commune && m.autorite_commune !== m.autorite_wilaya ? `Commune : ${m.autorite_commune}` : undefined}
              >
                PCF : {m.autorite_wilaya}
              </p>
            )}
            <ul className="pro-list">
              {organismes.data?.filter((o) => o.module_id === m.id).map((o) => (
                <li key={o.id} className="op-inline">
                  <span className={o.actif ? "" : "is-muted"}>{o.nom} ({o.sigle})</span>
                  <button type="button" className="ad-link" onClick={() => void run(() => adminActions.basculerOrganisme(o.id, !o.actif), o.actif ? "Organisme désactivé" : "Organisme réactivé")}>
                    {o.actif ? "Désactiver" : "Réactiver"}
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
  const navigate = useNavigate();
  const modules = useModulesAdmin();
  const { run, error, pending } = useRunner();
  const [form, setForm] = useState({ nom: "", sigle: "", module_id: "" });

  async function add(e: FormEvent) {
    e.preventDefault();
    const ok = await run(
      () => adminActions.creerOrganisme({ nom: form.nom.trim(), sigle: form.sigle.trim(), module_id: Number(form.module_id) }),
      `Organisme ajouté : ${form.nom}`,
    );
    if (ok) navigate("/pro/modules");
  }

  return (
    <div className="ad-page">
      <PageHead
        title="Ajouter un organisme"
        lead="Un organisme (direction, service…) fait partie d'un module d'intervention : ses moyens et ses agents sont mobilisés avec ce module."
        actions={<Link className="ad-btn ad-btn--soft" to="/pro/modules">Retour aux modules</Link>}
      />
      <Panel>
        <form className="pro-form" onSubmit={add}>
          <Field label="Nom de l'organisme" wide>
            <input className="pro-input" required minLength={2} value={form.nom} onChange={(e) => setForm({ ...form, nom: e.target.value })} />
          </Field>
          <Field label="Sigle">
            <input className="pro-input" required maxLength={20} value={form.sigle} onChange={(e) => setForm({ ...form, sigle: e.target.value })} />
          </Field>
          <Field label="Module">
            <select className="pro-input" required value={form.module_id} onChange={(e) => setForm({ ...form, module_id: e.target.value })}>
              <option value="">Choisir</option>
              {modules.data?.map((m) => <option key={m.id} value={m.id}>{m.numero}. {m.nom}</option>)}
            </select>
          </Field>
          {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
          <div className="pro-form__actions">
            <Link className="ad-btn ad-btn--soft" to="/pro/modules">Annuler</Link>
            <button type="submit" className="ad-btn ad-btn--primary" disabled={pending}>Ajouter l'organisme</button>
          </div>
        </form>
      </Panel>
    </div>
  );
}

/* ---------------------------------------------------------------- consignes aux citoyens */

/** Les modules alertés et mobilisés pour chaque catastrophe sont fixes (OC-11) : seules les consignes se modifient. */
export function TypesPage() {
  const types = useTypesAdmin();
  const [consignes, setConsignes] = useState<TypeCatastrophe | null>(null);

  return (
    <div className="ad-page">
      <PageHead title="Consignes aux citoyens" lead="Envoyées aux citoyens quand un plan de ce type est déclenché." />
      {types.error && <p className="pro-banner tone-danger is-compact">{types.error}</p>}
      <div className="ad-table-wrap">
        <table className="ad-table mpt-table">
          <thead>
            <tr>
              <th>Catégorie</th>
              <th>Consignes</th>
            </tr>
          </thead>
          <tbody>
            {types.data?.map((t) => (
              <tr key={t.code}>
                <td>
                  <strong>{t.code}</strong> {t.libelle}
                </td>
                <td>
                  <button type="button" onClick={() => setConsignes(t)}>{t.consignes ? "Modifier" : "Ajouter"}</button>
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
  const [text, setText] = useState(type.consignes);
  const { run, error, pending } = useRunner();
  return (
    <Drawer
      title={`Consignes — ${type.code} ${type.libelle}`}
      onClose={onClose}
      footer={
        <div className="ad-actions">
          <button type="button" className="ad-btn ad-btn--soft" onClick={onClose}>Annuler</button>
          <button type="button" className="ad-btn ad-btn--primary" disabled={pending}
            onClick={async () => {
              if (await run(() => adminActions.modifierType(type.code, { consignes: text }), "Consignes enregistrées")) onClose();
            }}>
            Enregistrer
          </button>
        </div>
      }
    >
      <Field label="Consignes envoyées aux citoyens quand un plan de ce type est déclenché" wide>
        <TexteDictable rows={6} maxLength={4000} value={text} onChange={setText} />
      </Field>
      <p className="pro-sub">Types d'événements rattachés : {type.evenements.map((e) => e.libelle).join(", ") || "—"}</p>
      {error && <p className="pro-banner tone-danger is-compact">{error}</p>}
    </Drawer>
  );
}

/* ---------------------------------------------------------------- paramètres */

// Délais des relances et rappels pendant un plan déclenché (OC-13 C1, C3, C7 ; OC-12 C4) : choix de l'application,
// bornes du serveur (plans/schemas.py : ParametresIn).
const DELAIS_PLAN: { cle: keyof Parametres; label: string; hint: string; min: number; max: number }[] = [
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
const DELAIS_GRAVITE: { cle: keyof Parametres; label: string; hint: string; min: number; max: number }[] = [
  { cle: "point_situation_critique_minutes", label: "grav.set.pointCritique", hint: "grav.set.pointCritiqueHint", min: 5, max: 240 },
  { cle: "point_situation_releve_minutes", label: "grav.set.pointReleve", hint: "grav.set.pointReleveHint", min: 15, max: 1440 },
  { cle: "point_superieur_critique_minutes", label: "grav.set.supCritique", hint: "grav.set.supCritiqueHint", min: 15, max: 1440 },
  { cle: "point_superieur_releve_minutes", label: "grav.set.supReleve", hint: "grav.set.supReleveHint", min: 60, max: 4320 },
];

// L4 (tâche C) : délai entre deux contrôles d'un moyen (décret 19-59, art. 46 al. 3 ; 6 mois par défaut, choix de
// l'application). Mêmes bornes que le serveur (ParametresIn : 1 à 36 mois).
const DELAIS_MOYENS: { cle: keyof Parametres; label: string; hint: string; min: number; max: number }[] = [
  { cle: "controle_moyens_mois", label: "ctl.set", hint: "ctl.setHint", min: 1, max: 36 },
];

export function ParametresPage() {
  const { t } = useI18n();
  const params = useParametres();
  const { run, error, pending } = useRunner();
  const [form, setForm] = useState<Record<string, string> | null>(null);
  const values = form ?? (params.data ? Object.fromEntries(Object.entries(params.data).map(([k, v]) => [k, String(v)])) : null);

  return (
    <div className="ad-page">
      <PageHead title="Paramètres" lead="Délai avant de relancer une autorité qui n'a pas répondu à une demande de déclenchement. L'escalade est proposée dès que deux plans du même type sont actifs." />
      {params.error && <p className="pro-banner tone-danger is-compact">{params.error}</p>}
      {values && (
        <Panel>
          <form
            className="pro-form"
            onSubmit={async (e) => {
              e.preventDefault();
              const changes: Partial<Parametres> = { delai_relance_minutes: Number(values.delai_relance_minutes) };
              for (const d of [...DELAIS_PLAN, ...DELAIS_GRAVITE, ...DELAIS_MOYENS]) {
                if (values[d.cle] !== undefined && values[d.cle] !== "") changes[d.cle] = Number(values[d.cle]);
              }
              await run(() => adminActions.modifierParametres(changes), "Paramètres enregistrés");
              setForm(null);
            }}
          >
            <Field label="Délai de relance (minutes)" hint="Une demande sans réponse est renotifiée à l'autorité après ce délai.">
              <input className="pro-input" type="number" min={1} max={1440} required value={values.delai_relance_minutes} onChange={(e) => setForm({ ...values, delai_relance_minutes: e.target.value })} />
            </Field>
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
            {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
            <div className="pro-form__actions">
              <button type="submit" className="ad-btn ad-btn--primary" disabled={pending}>Enregistrer</button>
            </div>
          </form>
        </Panel>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- historique des signalements */

const STATUT_LIBELLE: Record<string, string> = {
  non_verifie: "Non vérifié",
  confirme: "Confirmé",
  en_intervention: "En intervention",
  hors_controle: "Hors de contrôle",
  maitrise: "Maîtrisé",
  clos: "Clôturé",
  rejete: "Rejeté",
};

type FiltreHistorique = "all" | "rejete" | "non_verifie" | "abus";

export function HistoriquePage() {
  const { lang } = useI18n();
  const historique = useHistorique();
  const { run, error, pending } = useRunner();
  const [filtre, setFiltre] = useState<FiltreHistorique>("all");
  const [cible, setCible] = useState<AuteurSignalement | null>(null);
  const [motif, setMotif] = useState("");

  const rows = historique.data ?? [];
  // Auteur à surveiller : au moins deux signalements rejetés dans la wilaya.
  const abusif = (a: AuteurSignalement) => a.rejetes >= 2;
  const visibles = rows.filter((s) =>
    filtre === "all" ? true : filtre === "abus" ? abusif(s.auteur) : s.statut === filtre,
  );
  const count = (f: FiltreHistorique) =>
    rows.filter((s) => (f === "all" ? true : f === "abus" ? abusif(s.auteur) : s.statut === f)).length;

  async function bannir() {
    if (!cible) return;
    if (await run(() => adminActions.bannir(cible.id, motif.trim()), `Compte banni : ${cible.nom_complet}`)) {
      setCible(null);
      setMotif("");
    }
  }

  return (
    <div className="ad-page">
      <PageHead
        title="Historique des signalements"
        lead="Tous les signalements de votre wilaya, avec leur auteur. Un citoyen qui envoie de fausses alertes peut être banni : son compte est désactivé et il ne peut plus se connecter. Vous pouvez le réactiver."
      />
      <Chips<FiltreHistorique>
        label="Afficher"
        value={filtre}
        onChange={setFiltre}
        options={[
          { value: "all", label: "Tous", count: count("all") },
          { value: "non_verifie", label: "Non vérifiés", count: count("non_verifie") },
          { value: "rejete", label: "Rejetés", count: count("rejete") },
          { value: "abus", label: "Auteurs à surveiller", count: count("abus") },
        ]}
      />
      {(historique.error || error) && <p className="pro-banner tone-danger is-compact">{historique.error || error}</p>}
      {historique.data && visibles.length === 0 && <Empty>Aucun signalement.</Empty>}
      {visibles.length > 0 && (
        <div className="ad-table-wrap">
          <table className="ad-table">
            <thead>
              <tr><th>Date</th><th>Signalement</th><th>Commune</th><th>État</th><th>Auteur</th><th /></tr>
            </thead>
            <tbody>
              {visibles.map((s) => (
                <tr key={s.id}>
                  <td className="is-nowrap">{formatDateTime(s.cree_le, lang)}</td>
                  <td>
                    <strong>{s.reference} · {s.categorie_libelle}</strong>
                    <br />
                    <small>{s.description.length > 90 ? `${s.description.slice(0, 90)}…` : s.description}</small>
                    {s.motif_decision && <><br /><small className="is-muted">Motif : {s.motif_decision}</small></>}
                  </td>
                  <td>{s.commune}</td>
                  <td><Badge tone={s.statut === "rejete" ? "neutral" : s.statut === "non_verifie" ? "warning" : "info"}>{STATUT_LIBELLE[s.statut] ?? s.statut}</Badge></td>
                  <td>
                    <strong>{s.auteur.nom_complet}</strong>
                    <br />
                    <small>{s.auteur.email}</small>
                    <br />
                    <small className={abusif(s.auteur) ? "historique-abus" : "is-muted"}>
                      {s.auteur.signalements} signalement{s.auteur.signalements > 1 ? "s" : ""}, {s.auteur.rejetes} rejeté{s.auteur.rejetes > 1 ? "s" : ""}
                    </small>
                    {!s.auteur.actif && <><br /><Badge tone="danger">Banni</Badge></>}
                  </td>
                  <td>
                    {s.auteur.role_code === "citoyen" && (s.auteur.actif ? (
                      <button type="button" className="ad-btn ad-btn--soft ad-btn--small" disabled={pending} onClick={() => setCible(s.auteur)}>
                        Bannir
                      </button>
                    ) : (
                      <button type="button" className="ad-btn ad-btn--soft ad-btn--small" disabled={pending}
                        onClick={() => void run(() => adminActions.reactiver(s.auteur.id), `Compte réactivé : ${s.auteur.nom_complet}`)}>
                        Réactiver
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
          title={`Bannir ${cible.nom_complet}`}
          onClose={() => setCible(null)}
          footer={
            <div className="ad-actions">
              <button type="button" className="ad-btn ad-btn--soft" onClick={() => setCible(null)}>Annuler</button>
              <button type="button" className="ad-btn ad-btn--primary" disabled={pending || motif.trim().length < 5} onClick={() => void bannir()}>
                Bannir le compte
              </button>
            </div>
          }
        >
          <p className="pro-sub">
            {cible.email} · {cible.signalements} signalement{cible.signalements > 1 ? "s" : ""} dans votre wilaya, dont {cible.rejetes} rejeté{cible.rejetes > 1 ? "s" : ""}.
            Le compte sera désactivé : la personne ne pourra plus se connecter ni signaler.
          </p>
          <Field label="Motif (obligatoire, inscrit au journal)" wide>
            <TexteDictable rows={3} maxLength={500} value={motif} onChange={setMotif} placeholder="Ex. : fausses alertes répétées" />
          </Field>
          {error && <p className="pro-banner tone-danger is-compact">{error}</p>}
        </Drawer>
      )}
    </div>
  );
}
