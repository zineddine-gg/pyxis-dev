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

type Etat = "all" | "actifs" | "inactifs";

const GROUP_TONE: Record<string, Tone> = {
  "En attente de désignation": "neutral",
  Population: "neutral",
  "Module d'intervention": "info",
  Autorité: "warning",
  Administration: "dark",
};

function RoleOptions({ only }: { only?: RoleCode[] }) {
  return (
    <>
      {ROLE_GROUPS.map((g) => {
        const roles = g.roles.filter(([code]) => !only || only.includes(code));
        return roles.length === 0 ? null : (
          <optgroup key={g.groupe} label={g.groupe}>
            {roles.map(([code, label]) => (
              <option key={code} value={code}>{label}</option>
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
  const { lang, tc } = useI18n();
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
          <p className="ad-eyebrow">Comptes &amp; rôles</p>
          <h1>{me?.territoire_nom ? `Comptes de la wilaya de ${me.territoire_nom}` : "Utilisateurs, rôles et rattachements"}</h1>
          <p className="ad-hero__lead">
            Vous gérez les comptes de votre wilaya et de ses communes. Les agents, responsables et directeurs sont rattachés
            à un module et à un territoire ; le président de l’APC à sa commune, le wali à la wilaya. Un administrateur ne
            peut pas créer d’autre administrateur.
          </p>
          <div className="ad-hero__meta">
            <span className="ad-chip">
              <AdminIcon name="users" />
              {all.length} comptes
            </span>
            <span className="ad-chip">
              <AdminIcon name="userCheck" />
              {actifs} comptes actifs
            </span>
          </div>
        </div>
        <div className="ad-hero__aside">
          <Link className="ad-btn ad-btn--primary" to="/pro/comptes/nouveau">
            <AdminIcon name="userPlus" />
            Créer un compte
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
              placeholder="Rechercher un nom ou un e-mail…"
              aria-label="Rechercher un compte"
              onChange={(e) => {
                setQuery(e.target.value);
                resetPage();
              }}
            />
          </label>

          <label className="ad-filter">
            <span>Rôle</span>
            <select
              value={role}
              onChange={(e) => {
                setRole(e.target.value as RoleCode | "");
                resetPage();
              }}
            >
              <option value="">Tous les rôles</option>
              <RoleOptions />
            </select>
          </label>

          <label className="ad-filter">
            <span>Statut</span>
            <select
              value={etat}
              onChange={(e) => {
                setEtat(e.target.value as Etat);
                resetPage();
              }}
            >
              <option value="all">Tous les statuts</option>
              <option value="actifs">Actifs</option>
              <option value="inactifs">Désactivés</option>
            </select>
          </label>

          <span className="ad-toolbar__spacer" />
          <span className="ad-toolbar__count">{all.length === 1 ? "1 compte" : `${all.length} comptes`}</span>
        </div>

        {comptes.error && <p className="ad-inline-note ad-inline-note--danger">{comptes.error}</p>}

        {comptes.data && all.length === 0 ? (
          <div className="ad-empty">
            <span className="ad-empty__icon">
              <AdminIcon name="search" />
            </span>
            <strong>Aucun compte ne correspond.</strong>
            <p>Modifiez la recherche ou les filtres.</p>
          </div>
        ) : (
          <>
            <div className="ad-table-wrap">
              <table className="ad-table ad-table--accounts">
                <thead>
                  <tr>
                    <th>Utilisateur</th>
                    <th>Rôle</th>
                    <th>Module</th>
                    <th>Territoire</th>
                    <th>Statut</th>
                    <th>Création</th>
                    <th>Actions</th>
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
                              {u.id === me?.id && " (vous)"}
                            </span>
                            <span className="ad-user-cell__mail">{u.email}</span>
                          </span>
                        </span>
                      </td>
                      <td>
                        <Badge tone={GROUP_TONE[u.role_groupe] ?? "neutral"}>{u.role_libelle}</Badge>
                        {/* PCF : le vrai titre de l'autorité du module, sur une ligne discrète. */}
                        {u.role_code === "directeur_module" && u.module_autorite && (
                          <span className="ad-muted" style={{ display: "block", marginTop: 4 }}>{tc(u.module_autorite)}</span>
                        )}
                      </td>
                      <td>
                        {u.module_nom ? (
                          <span className="ad-territory">
                            <strong>Module {u.module_numero}</strong>
                            <span>{u.module_nom}</span>
                          </span>
                        ) : (
                          <span className="ad-muted">—</span>
                        )}
                      </td>
                      <td>
                        {u.territoire_nom ? (
                          <span className="ad-territory">
                            <strong>{u.territoire_nom}</strong>
                            <span>{u.territoire_niveau}</span>
                          </span>
                        ) : (
                          <span className="ad-muted">—</span>
                        )}
                      </td>
                      <td>
                        <Badge tone={u.actif ? "success" : "danger"}>{u.actif ? "Actif" : "Désactivé"}</Badge>
                      </td>
                      <td className="ad-table__num">{formatDateTime(u.cree_le, lang)}</td>
                      <td>
                        <span className="ad-actions">
                          <button
                            type="button"
                            className="ad-icon-btn"
                            title="Modifier"
                            aria-label={`Modifier ${u.nom_complet}`}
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
                <span>
                  Page {safePage} sur {pageCount}
                </span>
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
  return (
    <main className="ad-page">
      <section className="ad-hero">
        <div className="ad-hero__text">
          <p className="ad-eyebrow">Comptes &amp; rôles</p>
          <h1>Créer un compte</h1>
          <p className="ad-hero__lead">
            {me?.territoire_nom ? `Le compte sera rattaché à la wilaya de ${me.territoire_nom} ou à l’une de ses communes. ` : ""}
            Choisissez le rôle : le formulaire demande le module et le territoire exigés par ce rôle.
          </p>
        </div>
        <div className="ad-hero__aside">
          <Link className="ad-btn ad-btn--soft" to="/pro/comptes">Retour à la liste</Link>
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
  const { notify } = useToast();
  const i18n = useI18n();
  const { t, tc } = i18n;
  const { user: me } = useAuth();
  const referentiel = useReferentiel();
  const territoires = useTerritoires();
  // Territoires que l'administrateur peut attribuer : sa wilaya et ses communes.
  const wilayaId = me?.territoire_niveau === "wilaya" ? me.territoire_id : null;
  const dansSaWilaya = (t: { id: number; parent_id: number | null }) => t.id === wilayaId || t.parent_id === wilayaId;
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
      (t) => dansSaWilaya(t) && (needsTerritoire ? needsTerritoire.includes(t.type) : t.type === "commune"),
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
    let numeros: { telephone?: string; telephone2?: string; telephone_fixe?: string | null; profil?: ProfilCompte } = {
      telephone: form.telephone.replace(/\D/g, "") || undefined,
      telephone2: form.telephone2.replace(/\D/g, "") || undefined,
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
      void run(() => compteActions.creer({ ...payload, mot_de_passe: form.mot_de_passe }), `Compte créé : ${form.nom_complet} (${ROLE_LABELS[form.role_code]})`);
      return;
    }
    void run(
      () => compteActions.modifier(account.id, { ...payload, ...(form.mot_de_passe ? { mot_de_passe: form.mot_de_passe } : {}) }),
      `Compte mis à jour : ${form.nom_complet}`,
    );
  }

  function toggleActive() {
    if (!account) return;
    if (account.actif && !window.confirm(`Désactiver le compte de ${account.nom_complet} ? Il ne pourra plus se connecter.`)) return;
    void run(
      () => (account.actif ? compteActions.desactiver(account.id) : compteActions.reactiver(account.id)),
      account.actif ? `Compte désactivé : ${account.nom_complet}` : `Compte réactivé : ${account.nom_complet}`,
    );
  }

  const footer = (
        <div className="ad-actions">
          {account && !isSelf && (
            <button type="button" className={account.actif ? "ad-btn ad-btn--danger" : "ad-btn ad-btn--soft"} onClick={toggleActive} disabled={pending}>
              {account.actif ? "Désactiver le compte" : "Réactiver le compte"}
            </button>
          )}
          {inline && <button type="button" className="ad-btn ad-btn--soft" onClick={onClose}>Annuler</button>}
          <button type="submit" form="account-form" className="ad-btn ad-btn--primary" disabled={pending || verifEnCours}>
            {pending ? "Enregistrement…" : account ? "Enregistrer" : "Créer le compte"}
          </button>
        </div>
  );
  const body = (
      <form id="account-form" className="pro-form" onSubmit={submit}>
        <Field label="Nom complet" wide>
          <input className="pro-input" required minLength={2} value={form.nom_complet} onChange={(e) => set("nom_complet", e.target.value)} />
        </Field>
        <Field label="Adresse e-mail" wide>
          <input className="pro-input" type="email" required value={form.email} onChange={(e) => set("email", e.target.value)} />
        </Field>
        {designeModule ? (
          <p className="pro-sub is-wide">
            <Badge tone="info">{t("des.acc.roleModule", { role: account?.role_libelle ?? "" })}</Badge>
          </p>
        ) : (
          <Field label="Rôle" wide>
            <select className="pro-input" required disabled={verrouille} value={form.role_code} onChange={(e) => set("role_code", e.target.value as RoleCode)}>
              {!form.role_code && <option value="">Rôle retiré par l'OC-04 : choisir un rôle actuel</option>}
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
          <Field label="Module (obligatoire)" wide hint={titrePcf ? `PCF : ${tc(titrePcf)}` : undefined}>
            <select className="pro-input" required disabled={verrouille} value={form.module_id} onChange={(e) => set("module_id", e.target.value)}>
              <option value="">Choisir le module</option>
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
                : needsTerritoire ? `Territoire (${needsTerritoire.join(" ou ")})` : "Commune de résidence (facultatif)"
            }
            wide
          >
            <select className="pro-input" required={!!needsTerritoire} disabled={verrouille} value={form.territoire_id} onChange={(e) => set("territoire_id", e.target.value)}>
              <option value="">{needsTerritoire ? "Choisir" : "Aucune"}</option>
              {territoireChoices.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.type === "wilaya" ? `Wilaya de ${t.nom}` : t.parent_nom ? `${t.nom} (${t.parent_nom})` : t.nom}
                </option>
              ))}
            </select>
          </Field>
        )}
        {form.role_code === "ministre" && <p className="pro-sub is-wide">Le ministre est rattaché au niveau national.</p>}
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
            <Field label="Téléphone 1" hint="Ex. 0555 12 34 56">
              <input className="pro-input" type="tel" value={form.telephone} onChange={(e) => set("telephone", e.target.value)} />
            </Field>
            <Field label="Téléphone 2 (urgence)" hint="Second numéro joignable en cas d'urgence, différent du premier">
              <input className="pro-input" type="tel" value={form.telephone2} onChange={(e) => set("telephone2", e.target.value)} />
            </Field>
          </>
        )}
        <Field label={account ? "Nouveau mot de passe" : "Mot de passe initial"} hint={account ? "Laisser vide pour le conserver." : "8 caractères minimum, à transmettre à la personne."} wide>
          <input className="pro-input" type="password" autoComplete="new-password" minLength={8} maxLength={72} required={!account} value={form.mot_de_passe} onChange={(e) => set("mot_de_passe", e.target.value)} />
        </Field>
        {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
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
    <Drawer title={account ? `Modifier — ${account.nom_complet}` : "Nouveau compte"} onClose={onClose} footer={footer}>
      {body}
    </Drawer>
  );
}
