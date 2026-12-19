// Administrateur : comptes, rôle, rattachement à un module et à un territoire, deux numéros d'urgence, désactivation.
// Sprint 6 (D9) : « Compte sans rôle » (en attente de désignation) avec son profil et ses numéros : un fixe et deux
// mobiles pour un responsable (futur directeur ou suppléant), deux mobiles pour un agent ; mêmes contrôles que le serveur.
// OC-10 : l'administrateur ne donne plus les rôles de module (ils se donnent par désignation) ; sur un compte désigné,
// rôle, module, territoire et profil sont en lecture seule (le serveur refuse de les changer, 403).

import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { compteActions, useComptes } from "../../../application/comptes";
import { designationActions } from "../../../application/designations";
import { useI18n } from "../../../application/i18n";
import { useReferentiel, useTerritoires } from "../../../application/orsec";
import { errorMessage } from "../../../application/useAsync";
import {
  REQUIRES_MODULE,
  REQUIRES_TERRITOIRE,
  ROLE_GROUPS,
  ROLE_LABELS,
  ROLES_ATTRIBUABLES,
  ROLES_MODULE,
  type ProfilCompte,
  type RoleCode,
  type User,
} from "../../../domain/auth";
import { ETATS_OCCUPANTS, type Designation } from "../../../domain/designations";
import { INDICATIFS_FIXE_DEFAUT, PROFILS_COMPTE, verifierNumeros } from "../../../domain/numeros";
import { libelleDesignation, libellePeriode } from "../designationsLibelles";
import { formatDateTime } from "../../format";
import { AdminIcon } from "../../admin/AdminIcon";
import { useToast } from "../useToast";
import { Badge, Drawer, Field, type Tone } from "../ui";
import { useConfirmer } from "../useConfirmer";

type Etat = "all" | "actifs" | "inactifs";

const GROUP_TONE: Record<string, Tone> = {
  "En attente de désignation": "neutral",
  Population: "neutral",
  "Module d'intervention": "info",
  Autorité: "warning",
  Administration: "dark",
};

type Traduire = (key: string, vars?: Record<string, string | number>) => string;

// Suite 2, tâche 15 : groupes et rôles affichés en français ou en arabe (le code et le groupe français restent la clé).
const GROUPE_CLE: Record<string, string> = {
  "En attente de désignation": "attente",
  Population: "population",
  "Module d'intervention": "module",
  Autorité: "autorite",
  Administration: "administration",
};

/** Libellé du rôle dans la langue de l'écran ; un rôle retiré (OC-04) garde le libellé donné par le serveur. */
function roleLibelle(t: Traduire, code: string, libelle?: string): string {
  return code in ROLE_LABELS ? t(`s2a.role.${code}`) : (libelle ?? code);
}

/** Niveau de territoire (commune, wilaya, national) dans la langue de l'écran. */
function niveauLibelle(t: Traduire, niveau: string): string {
  return ["commune", "wilaya", "national"].includes(niveau) ? t(`s2a.ad.niveau.${niveau}`) : niveau;
}

function RoleOptions({ only }: { only?: RoleCode[] }) {
  const { t } = useI18n();
  return (
    <>
      {ROLE_GROUPS.map((g) => {
        const roles = g.roles.filter(([code]) => !only || only.includes(code));
        const cle = GROUPE_CLE[g.groupe];
        return roles.length === 0 ? null : (
          <optgroup key={g.groupe} label={cle ? t(`s2a.groupe.${cle}`) : g.groupe}>
            {roles.map(([code, label]) => (
              <option key={code} value={code}>{roleLibelle(t, code, label)}</option>
            ))}
          </optgroup>
        );
      })}
    </>
  );
}

const PAGE_SIZE = 10;

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter((w) => /\p{L}/u.test(w[0] ?? ""))
    .slice(0, 2)
    .map((w) => w[0])
    .join("")
    .toUpperCase();
}

export default function AccountsPage() {
  const { lang, t, tc } = useI18n();
  const { user: me } = useAuth();
  const [query, setQuery] = useState("");
  const [role, setRole] = useState<RoleCode | "">("");
  const [etat, setEtat] = useState<Etat>("all");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<User | "new" | null>(null);

  const comptes = useComptes({ q: query.trim() || undefined, role, actif: etat === "all" ? undefined : etat === "actifs" });
  const all = comptes.data ?? [];
  const actifs = all.filter((u) => u.actif).length;
  const pageCount = Math.max(1, Math.ceil(all.length / PAGE_SIZE));
  const safePage = Math.min(page, pageCount);
  const visible = all.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);
  const resetPage = () => setPage(1);

  return (
    <main className="ad-page">
      <section className="ad-hero">
        <div className="ad-hero__text">
          <p className="ad-eyebrow">{t("s2a.cp.eyebrow")}</p>
          <h1>{me?.territoire_nom ? t("s2a.cp.titreWilaya", { nom: me.territoire_nom }) : t("s2a.cp.titre")}</h1>
          <p className="ad-hero__lead">{t("s2a.cp.lead")}</p>
          <div className="ad-hero__meta">
            <span className="ad-chip">
              <AdminIcon name="users" />
              {t("s2a.cp.nbComptes", { n: all.length })}
            </span>
            <span className="ad-chip">
              <AdminIcon name="userCheck" />
              {t("s2a.cp.nbActifs", { n: actifs })}
            </span>
          </div>
        </div>
        <div className="ad-hero__aside">
          <Link className="ad-btn ad-btn--primary" to="/pro/comptes/nouveau">
            <AdminIcon name="userPlus" />
            {t("s2a.cp.creer")}
          </Link>
        </div>
      </section>

      <section className="ad-card">
        <div className="ad-toolbar">
          <label className="ad-search">
            <AdminIcon name="search" />
            <input
              type="search"
              value={query}
              placeholder={t("s2a.cp.recherche")}
              aria-label={t("s2a.cp.rechercheAria")}
              onChange={(e) => {
                setQuery(e.target.value);
                resetPage();
              }}
            />
          </label>

          <label className="ad-filter">
            <span>{t("s2a.cp.role")}</span>
            <select
              value={role}
              onChange={(e) => {
                setRole(e.target.value as RoleCode | "");
                resetPage();
              }}
            >
              <option value="">{t("s2a.cp.tousRoles")}</option>
              <RoleOptions />
            </select>
          </label>

          <label className="ad-filter">
            <span>{t("s2a.cp.statut")}</span>
            <select
              value={etat}
              onChange={(e) => {
                setEtat(e.target.value as Etat);
                resetPage();
              }}
            >
              <option value="all">{t("s2a.cp.tousStatuts")}</option>
              <option value="actifs">{t("s2a.cp.actifs")}</option>
              <option value="inactifs">{t("s2a.cp.desactives")}</option>
            </select>
          </label>

          <span className="ad-toolbar__spacer" />
          <span className="ad-toolbar__count">{all.length === 1 ? t("s2a.cp.unCompte") : t("s2a.cp.nbComptes", { n: all.length })}</span>
        </div>

        {comptes.error && <p className="ad-inline-note ad-inline-note--danger" role="alert">{comptes.error}</p>}
        {!comptes.data && !comptes.error && <p className="pro-sub" role="status">{t("s3.loading")}</p>}

        {comptes.data && all.length === 0 ? (
          <div className="ad-empty">
            <span className="ad-empty__icon">
              <AdminIcon name="search" />
            </span>
            <strong>{t("s2a.cp.aucun")}</strong>
            <p>{t("s2a.cp.aucunAide")}</p>
          </div>
        ) : (
          <>
            <div className="ad-table-wrap">
              <table className="ad-table ad-table--accounts">
                <thead>
                  <tr>
                    <th>{t("s2a.cp.col.utilisateur")}</th>
                    <th>{t("s2a.cp.role")}</th>
                    <th>{t("s2a.cp.col.module")}</th>
                    <th>{t("s2a.cp.col.territoire")}</th>
                    <th>{t("s2a.cp.statut")}</th>
                    <th>{t("s2a.cp.col.creation")}</th>
                    <th>{t("s2a.cp.col.actions")}</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((u) => (
                    <tr key={u.id}>
                      <td>
                        <span className="ad-user-cell">
                          <span className="ad-avatar">{initials(u.nom_complet)}</span>
                          <span className="ad-user-cell__text">
                            <span className="ad-user-cell__name">
                              {u.nom_complet}
                              {u.id === me?.id && t("s2a.cp.vous")}
                            </span>
                            <span className="ad-user-cell__mail">{u.email}</span>
                          </span>
                        </span>
                      </td>
                      <td>
                        <Badge tone={GROUP_TONE[u.role_groupe] ?? "neutral"}>{roleLibelle(t, u.role_code, u.role_libelle)}</Badge>
                        {/* PCF : le vrai titre de l'autorité du module, sur une ligne discrète. */}
                        {u.role_code === "directeur_module" && u.module_autorite && (
                          <span className="ad-muted" style={{ display: "block", marginTop: 4 }}>{tc(u.module_autorite)}</span>
                        )}
                      </td>
                      <td>
                        {u.module_nom ? (
                          <span className="ad-territory">
                            <strong>{t("s2a.cp.moduleN", { n: u.module_numero ?? "" })}</strong>
                            <span>{tc(u.module_nom)}</span>
                          </span>
                        ) : (
                          <span className="ad-muted">—</span>
                        )}
                      </td>
                      <td>
                        {u.territoire_nom ? (
                          <span className="ad-territory">
                            <strong>{u.territoire_nom}</strong>
                            <span>{u.territoire_niveau ? niveauLibelle(t, u.territoire_niveau) : ""}</span>
                          </span>
                        ) : (
                          <span className="ad-muted">—</span>
                        )}
                      </td>
                      <td>
                        <Badge tone={u.actif ? "success" : "danger"}>{u.actif ? t("s2a.cp.actif") : t("s2a.cp.desactive")}</Badge>
                      </td>
                      <td className="ad-table__num">{formatDateTime(u.cree_le, lang)}</td>
                      <td>
                        <span className="ad-actions">
                          <button
                            type="button"
                            className="ad-icon-btn"
                            title={t("s2a.cp.modifier")}
                            aria-label={t("s2a.cp.modifierNom", { nom: u.nom_complet })}
                            onClick={() => setEditing(u)}
                          >
                            <AdminIcon name="edit" />
                          </button>
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {pageCount > 1 && (
              <div className="ad-pagination">
                <span>{t("s2a.cp.page", { page: safePage, total: pageCount })}</span>
                <span className="ad-pagination__pages">
                  <button type="button" className="ad-page-btn" disabled={safePage === 1} onClick={() => setPage(safePage - 1)}>
                    <AdminIcon name="arrow" />
                  </button>
                  {Array.from({ length: pageCount }, (_, index) => index + 1).map((value) => (
                    <button
                      key={value}
                      type="button"
                      className={`ad-page-btn${value === safePage ? " is-active" : ""}`}
                      aria-current={value === safePage ? "page" : undefined}
                      onClick={() => setPage(value)}
                    >
                      {value}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="ad-page-btn"
                    disabled={safePage === pageCount}
                    onClick={() => setPage(safePage + 1)}
                  >
                    <AdminIcon name="arrow" />
                  </button>
                </span>
              </div>
            )}
          </>
        )}
      </section>

      {editing && (
        <AccountDrawer
          account={editing === "new" ? null : editing}
          isSelf={editing !== "new" && editing.id === me?.id}
          onClose={() => setEditing(null)}
        />
      )}
    </main>
  );
}

/** Page « Créer un compte » : le formulaire en pleine page ; retour à la liste après la création. */
export function NouveauComptePage() {
  const navigate = useNavigate();
  const { user: me } = useAuth();
  const { t } = useI18n();
  return (
    <main className="ad-page">
      <section className="ad-hero">
        <div className="ad-hero__text">
          <p className="ad-eyebrow">{t("s2a.cp.eyebrow")}</p>
          <h1>{t("s2a.cp.creer")}</h1>
          <p className="ad-hero__lead">
            {me?.territoire_nom ? t("s2a.cp.nouveau.lead1", { nom: me.territoire_nom }) : ""}
            {t("s2a.cp.nouveau.lead2")}
          </p>
        </div>
        <div className="ad-hero__aside">
          <Link className="ad-btn ad-btn--soft" to="/pro/comptes">{t("s2a.ad.retourListe")}</Link>
        </div>
      </section>
      <AccountDrawer account={null} isSelf={false} inline onClose={() => navigate("/pro/comptes")} />
    </main>
  );
}

function AccountDrawer({
  account,
  isSelf,
  inline = false,
  onClose,
}: {
  account: User | null;
  isSelf: boolean;
  /** En pleine page (création) plutôt que dans un panneau latéral (modification). */
  inline?: boolean;
  onClose: () => void;
}) {
  const confirmer = useConfirmer();
  const { notify } = useToast();
  const i18n = useI18n();
  const { t, tc } = i18n;
  const { user: me } = useAuth();
  const referentiel = useReferentiel();
  const territoires = useTerritoires();
  // Territoires que l'administrateur peut attribuer : sa wilaya et ses communes.
  const wilayaId = me?.territoire_niveau === "wilaya" ? me.territoire_id : null;
  const dansSaWilaya = (te: { id: number; parent_id: number | null }) => te.id === wilayaId || te.parent_id === wilayaId;
  const [form, setForm] = useState({
    nom_complet: account?.nom_complet ?? "",
    email: account?.email ?? "",
    telephone: account?.telephone ?? "",
    telephone2: account?.telephone2 ?? "",
    // Compte sans rôle (D9) : profil et numéro fixe (telephone et telephone2 sont alors les deux mobiles).
    profil: (account?.profil ?? "") as ProfilCompte | "",
    telephone_fixe: account?.telephone_fixe ?? "",
    // Un compte gelé par l'OC-04 (rôle retiré) doit recevoir un rôle actuel : aucun n'est présélectionné.
    // Nouveau compte : sans rôle par défaut (D9), la personne reçoit ses droits à sa désignation.
    role_code: (account ? (account.role_code in ROLE_LABELS ? account.role_code : "") : "sans_role") as RoleCode,
    module_id: account?.module_id ? String(account.module_id) : "",
    territoire_id: account?.territoire_id ? String(account.territoire_id) : "",
    mot_de_passe: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) => setForm((f) => ({ ...f, [key]: value }));

  const needsModule = REQUIRES_MODULE.includes(form.role_code);
  const needsTerritoire = REQUIRES_TERRITOIRE[form.role_code];
  const sansRole = form.role_code === "sans_role";
  // OC-10 : compte de module (désigné) ou compte sans rôle déjà désigné pour le prochain semestre.
  const designeModule = !!account && ROLES_MODULE.includes(account.role_code);
  // Désignation en cours du compte, recherchée par son identifiant (et non par son nom : un compte renommé ou un nom
  // accentué restait déverrouillé). Le résultat est rangé avec l'identifiant : un autre compte repart « en cours ».
  const compteId = account?.id;
  const [verif, setVerif] = useState<{ id: number; occupe: Designation | null; erreur: string | null } | null>(null);
  useEffect(() => {
    if (compteId === undefined) return;
    let vivant = true;
    designationActions
      .duCompte(compteId)
      .then((rows) => {
        if (!vivant) return;
        const occupe = rows.find((d) => d.compte_id === compteId && ETATS_OCCUPANTS.includes(d.etat)) ?? null;
        setVerif({ id: compteId, occupe, erreur: null });
      })
      .catch((err) => {
        if (vivant) setVerif({ id: compteId, occupe: null, erreur: errorMessage(err) });
      });
    return () => {
      vivant = false;
    };
  }, [compteId]);
  const verifCompte = compteId !== undefined && verif?.id === compteId ? verif : null;
  const occupe = verifCompte?.occupe ?? null;
  const verifEnCours = compteId !== undefined && !verifCompte;
  const verifErreur = verifCompte?.erreur ?? null;
  // Rôle, module, territoire et profil restent verrouillés tant que la vérification n'a pas répondu.
  const verrouille = designeModule || !!occupe || verifEnCours;
  // Numéros contrôlés comme en D9 : compte sans rôle, ou compte désigné qui a un profil (agent, ou responsable avec fixe).
  const controleD9 = sansRole || (designeModule && !!account?.profil && (account.profil === "agent" || !!account.telephone_fixe));
  // Indicatifs du fixe donnés par le serveur (réglage TELEPHONE_FIXE_INDICATIFS) : 034 pour Béjaïa.
  const indicatifs = referentiel.data?.indicatifs_fixe?.length ? referentiel.data.indicatifs_fixe : INDICATIFS_FIXE_DEFAUT;
  const territoireChoices =
    territoires.data?.filter(
      (te) => dansSaWilaya(te) && (needsTerritoire ? needsTerritoire.includes(te.type) : te.type === "commune"),
    ) ?? [];
  // Rôles proposés : jamais administrateur ni ministre, sauf le rôle actuel de son propre compte.
  const rolesProposes: RoleCode[] = account?.role_code === "admin" ? [...ROLES_ATTRIBUABLES, "admin"] : ROLES_ATTRIBUABLES;
  // Directeur de module : le vrai titre du PCF selon le module et le niveau du territoire choisis.
  const moduleChoisi = referentiel.data?.modules.find((m) => String(m.id) === form.module_id);
  const niveauChoisi = territoires.data?.find((t) => String(t.id) === form.territoire_id)?.type;
  const titrePcf =
    form.role_code === "directeur_module" && moduleChoisi
      ? niveauChoisi === "commune" ? moduleChoisi.autorite_commune : moduleChoisi.autorite_wilaya
      : undefined;

  async function run(action: () => Promise<unknown>, message: string) {
    setError(null);
    setPending(true);
    try {
      await action();
      notify(message);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    let numeros: { telephone?: string | null; telephone2?: string | null; telephone_fixe?: string | null; profil?: ProfilCompte } = {
      // En modification, un champ vidé retire le numéro (null) ; une clé absente le garderait.
      telephone: form.telephone.replace(/\D/g, "") || (account ? null : undefined),
      telephone2: form.telephone2.replace(/\D/g, "") || (account ? null : undefined),
    };
    if (controleD9) {
      // Même contrôle que le serveur, avant l'envoi : le message dit quel numéro est faux et pourquoi.
      const verifie = verifierNumeros(
        form.profil,
        { fixe: form.profil === "agent" ? "" : form.telephone_fixe, mobile1: form.telephone, mobile2: form.telephone2 },
        indicatifs,
      );
      if ("erreur" in verifie) {
        const { cle, vars } = verifie.erreur;
        setError(t(cle, { ...vars, champ: vars?.champ ? t(`admin.sansRole.${vars.champ}`) : "" }));
        return;
      }
      // Compte désigné : le profil ne change pas (il n'est pas renvoyé).
      numeros = verrouille ? { ...verifie.numeros, profil: undefined } : verifie.numeros;
    }
    const payload = {
      nom_complet: form.nom_complet,
      email: form.email,
      ...numeros,
      role_code: form.role_code,
      module_id: needsModule && form.module_id ? Number(form.module_id) : null,
      territoire_id: form.territoire_id ? Number(form.territoire_id) : null,
    };
    if (!account) {
      void run(() => compteActions.creer({ ...payload, mot_de_passe: form.mot_de_passe }), t("s2a.cp.toast.cree", { nom: form.nom_complet, role: roleLibelle(t, form.role_code) }));
      return;
    }
    void run(
      () => compteActions.modifier(account.id, { ...payload, ...(form.mot_de_passe ? { mot_de_passe: form.mot_de_passe } : {}) }),
      t("s2a.cp.toast.modifie", { nom: form.nom_complet }),
    );
  }

  async function toggleActive() {
    if (!account) return;
    if (account.actif && !(await confirmer(t("s2a.cp.confirmDesactiver", { nom: account.nom_complet }), { danger: true }))) return;
    void run(
      () => (account.actif ? compteActions.desactiver(account.id) : compteActions.reactiver(account.id)),
      account.actif ? t("s2a.cp.toast.desactive", { nom: account.nom_complet }) : t("s2a.cp.toast.reactive", { nom: account.nom_complet }),
    );
  }

  const footer = (
        <div className="ad-actions">
          {account && !isSelf && (
            <button type="button" className={account.actif ? "ad-btn ad-btn--danger" : "ad-btn ad-btn--soft"} onClick={toggleActive} disabled={pending}>
              {account.actif ? t("s2a.cp.desactiver") : t("s2a.cp.reactiver")}
            </button>
          )}
          {inline && <button type="button" className="ad-btn ad-btn--soft" onClick={onClose}>{t("s2a.ad.annuler")}</button>}
          <button type="submit" form="account-form" className="ad-btn ad-btn--primary" disabled={pending || verifEnCours}>
            {pending ? t("s2a.cp.enregistrement") : account ? t("s2a.cp.enregistrer") : t("s2a.cp.creerLeCompte")}
          </button>
        </div>
  );
  const body = (
      <form id="account-form" className="pro-form" onSubmit={submit}>
        <Field label={t("s2a.cp.nomComplet")} wide>
          <input className="pro-input" required minLength={2} value={form.nom_complet} onChange={(e) => set("nom_complet", e.target.value)} />
        </Field>
        <Field label={t("s2a.cp.email")} wide>
          <input className="pro-input" type="email" required value={form.email} onChange={(e) => set("email", e.target.value)} />
        </Field>
        {designeModule ? (
          <p className="pro-sub is-wide">
            <Badge tone="info">{t("des.acc.roleModule", { role: account ? roleLibelle(t, account.role_code, account.role_libelle) : "" })}</Badge>
          </p>
        ) : (
          <Field label={t("s2a.cp.role")} wide>
            <select className="pro-input" required disabled={verrouille} value={form.role_code} onChange={(e) => set("role_code", e.target.value as RoleCode)}>
              {!form.role_code && <option value="">{t("s2a.cp.roleRetire")}</option>}
              <RoleOptions only={rolesProposes} />
            </select>
          </Field>
        )}
        {occupe && (
          <p className="pro-banner tone-info is-compact is-wide">
            {t("des.acc.designe", {
              libelle: libelleDesignation(i18n, occupe),
              periode: libellePeriode(i18n, occupe.periode),
              etat: t(`des.etat.${occupe.etat}`),
            })}{" "}
            {t("des.acc.designeNote")}
          </p>
        )}
        {verifEnCours && !designeModule && <p className="pro-sub is-wide">{t("des.acc.verif")}</p>}
        {verifErreur && <p className="pro-banner tone-danger is-compact is-wide">{t("des.acc.verifErreur", { erreur: verifErreur })}</p>}
        {!account &&<p className="pro-sub is-wide">{t("des.acc.creerNote")}</p>}
        {needsModule && (
          <Field label={t("s2a.cp.moduleObligatoire")} wide hint={titrePcf ? t("s2a.cp.titrePcf", { titre: tc(titrePcf) }) : undefined}>
            <select className="pro-input" required disabled={verrouille} value={form.module_id} onChange={(e) => set("module_id", e.target.value)}>
              <option value="">{t("s2a.cp.choisirModule")}</option>
              {referentiel.data?.modules.map((m) => (
                <option key={m.id} value={m.id}>{m.numero}. {m.nom}</option>
              ))}
            </select>
          </Field>
        )}
        {sansRole && <p className="pro-sub is-wide">{t("admin.sansRole.note")}</p>}
        {form.role_code !== "ministre" && (
          <Field
            label={
              sansRole
                ? t("admin.sansRole.territoire")
                : needsTerritoire
                  ? t("s2a.cp.territoireNiveaux", { niveaux: needsTerritoire.map((n) => niveauLibelle(t, n)).join(t("s2a.cp.ou")) })
                  : t("s2a.cp.communeResidence")
            }
            wide
          >
            <select className="pro-input" required={!!needsTerritoire} disabled={verrouille} value={form.territoire_id} onChange={(e) => set("territoire_id", e.target.value)}>
              <option value="">{needsTerritoire ? t("s2a.cp.choisir") : t("s2a.cp.aucune")}</option>
              {territoireChoices.map((te) => (
                <option key={te.id} value={te.id}>
                  {te.type === "wilaya" ? t("s2a.ad.wilayaDe", { nom: te.nom }) : te.parent_nom ? `${te.nom} (${te.parent_nom})` : te.nom}
                </option>
              ))}
            </select>
          </Field>
        )}
        {form.role_code === "ministre" && <p className="pro-sub is-wide">{t("s2a.cp.ministre")}</p>}
        {controleD9 ? (
          <>
            <Field label={t("admin.sansRole.profil")} wide hint={t("admin.sansRole.profil.hint")}>
              <select className="pro-input" required disabled={verrouille} value={form.profil} onChange={(e) => set("profil", e.target.value as ProfilCompte | "")}>
                <option value="">{t("admin.sansRole.profil.choisir")}</option>
                {PROFILS_COMPTE.map((p) => (
                  <option key={p} value={p}>{t(`admin.sansRole.profil.${p}`)}</option>
                ))}
              </select>
            </Field>
            {form.profil === "responsable" && (
              <Field label={t("admin.sansRole.fixe")} wide hint={t("admin.sansRole.fixe.hint", { liste: indicatifs.join(" / ") })}>
                <input className="pro-input" type="tel" inputMode="tel" required maxLength={40} dir="ltr" value={form.telephone_fixe}
                  onChange={(e) => set("telephone_fixe", e.target.value)} />
              </Field>
            )}
            <Field label={t("admin.sansRole.mobile1")} hint={t("admin.sansRole.mobile.hint")}>
              <input className="pro-input" type="tel" inputMode="tel" required maxLength={40} dir="ltr" value={form.telephone}
                onChange={(e) => set("telephone", e.target.value)} />
            </Field>
            <Field label={t("admin.sansRole.mobile2")} hint={t("admin.sansRole.mobile2.hint")}>
              <input className="pro-input" type="tel" inputMode="tel" required maxLength={40} dir="ltr" value={form.telephone2}
                onChange={(e) => set("telephone2", e.target.value)} />
            </Field>
          </>
        ) : (
          <>
            <Field label={t("s2a.cp.tel1")} hint={t("s2a.cp.tel1Hint")}>
              <input className="pro-input" type="tel" value={form.telephone} onChange={(e) => set("telephone", e.target.value)} />
            </Field>
            <Field label={t("s2a.cp.tel2")} hint={t("s2a.cp.tel2Hint")}>
              <input className="pro-input" type="tel" value={form.telephone2} onChange={(e) => set("telephone2", e.target.value)} />
            </Field>
          </>
        )}
        <Field label={account ? t("s2a.cp.nouveauMdp") : t("s2a.cp.mdpInitial")} hint={account ? t("s2a.cp.nouveauMdpHint") : t("s2a.cp.mdpInitialHint")} wide>
          <input className="pro-input" type="password" autoComplete="new-password" minLength={8} maxLength={72} required={!account} value={form.mot_de_passe} onChange={(e) => set("mot_de_passe", e.target.value)} />
        </Field>
        {error && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{error}</p>}
      </form>
  );
  if (inline) {
    return (
      <section className="ad-card account-create">
        {body}
        <div className="account-create__foot">{footer}</div>
      </section>
    );
  }
  return (
    <Drawer title={account ? t("s2a.cp.modifierTitre", { nom: account.nom_complet }) : t("s2a.cp.nouveauCompte")} onClose={onClose} footer={footer}>
      {body}
    </Drawer>
  );
}
