// Mes numéros d'urgence : chaque compte de l'espace professionnel renseigne deux numéros (sprint 3).
// OC-10 (D15) : « Mes désignations », semestre par semestre, avec le rôle de l'époque (replié : rien à l'arrivée).
// Un directeur désigné d'avance encore sans rôle voit ses numéros ; il les fait corriger par l'administrateur.

import { useState, type FormEvent } from "react";
import { useAuth } from "../../../application/auth/useAuth";
import { useMesDesignations } from "../../../application/designations";
import { useI18n } from "../../../application/i18n";
import { errorMessage } from "../../../application/useAsync";
import { profilApi } from "../../../data/sprint3Api";
import { isSansRole } from "../../../domain/auth";
import { designeUnRepresentant } from "../../../domain/delegations";
import { formatNumero } from "../../../domain/numeros";
import { telephoneValide } from "../../../domain/redaction";
import { fonctionDe } from "../autorite";
import { MesDelegationsRecues, MonRepresentant } from "../delegation";
import { MonCachetSignature } from "../MonCachetSignature";
import { PersonneDesignee } from "../designationsBits";
import { libellePeriode } from "../designationsLibelles";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Dl, Empty, Field, PageHead, Panel } from "../ui";
import { useDeconnexion } from "../useDeconnexion";
import "./designations.css";

export default function ProfilPage() {
  const i18n = useI18n();
  const { t } = i18n;
  const space = useSpace();
  const { user, updateUser } = useAuth();
  const { notify } = useToast();
  const [tel1, setTel1] = useState(user?.telephone ?? "");
  const [tel2, setTel2] = useState(user?.telephone2 ?? "");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    if ((tel1 && !telephoneValide(tel1)) || (tel2 && !telephoneValide(tel2))) {
      setErreur(t("s3.p.telInvalid"));
      return;
    }
    if (tel1 && tel2 && tel1.replace(/\D/g, "") === tel2.replace(/\D/g, "")) {
      setErreur(t("s3.prof.different"));
      return;
    }
    setPending(true);
    try {
      const updated = await profilApi.telephones(tel1 || null, tel2 || null);
      setTel1(updated.telephone ?? "");
      setTel2(updated.telephone2 ?? "");
      updateUser(updated);
      notify(t("s3.prof.saved"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const deconnecter = useDeconnexion();

  return (
    <div className="rc-page">
      {/* Le PCF voit sa fonction sous son vrai titre (« Directeur de la Santé et de la Population · PCF module 3 »). */}
      <PageHead
        eyebrow={user?.role_code === "directeur_module" ? fonctionDe(i18n, user) : undefined}
        title={t("des.prof.title")}
      />
      {user && (
        <Panel>
          <Dl
            items={[
              [t("des.prof.nom"), user.nom_complet],
              [t("des.prof.email"), <bdi key="e">{user.email}</bdi>],
              [t("des.prof.role"), i18n.tc(user.role_libelle)],
              ...(user.module_nom ? [[t("des.prof.module"), `${user.module_numero} — ${i18n.tc(user.module_nom)}`] as [string, string]] : []),
              ...(user.territoire_nom ? [[t("des.prof.territoire"), i18n.tc(user.territoire_nom)] as [string, string]] : []),
            ]}
          />
          <div className="s3-actions">
            <button type="button" className={btn(space)} onClick={deconnecter}>{t("des.prof.sortir")}</button>
          </div>
        </Panel>
      )}
      {isSansRole(user) ? (
        <Panel>
          <p dir="ltr">
            <bdi>{[user?.telephone_fixe, user?.telephone, user?.telephone2].filter(Boolean).map(formatNumero).join(" · ")}</bdi>
          </p>
          <p className="pro-sub">{t("des.moi.sansRole")}</p>
        </Panel>
      ) : (
      <Panel>
        <form className="pro-form" onSubmit={submit}>
          <Field label={t("s3.p.tel1")}>
            <input className="pro-input" type="tel" dir="ltr" inputMode="tel" value={tel1} onChange={(e) => setTel1(e.target.value)} placeholder="0555 12 34 56" />
          </Field>
          <Field label={t("s3.p.tel2")}>
            <input className="pro-input" type="tel" dir="ltr" inputMode="tel" value={tel2} onChange={(e) => setTel2(e.target.value)} placeholder="0661 12 34 56" />
          </Field>
          <div className="pro-form__actions">
            <button type="submit" className={btn(space, "primary")} disabled={pending}>{pending ? t("s3.saving") : t("s3.save")}</button>
          </div>
          {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
        </form>
      </Panel>
      )}
      {!isSansRole(user) && <MonMotDePasse />}
      <MesDesignations />
      {/* L2 : le wali ou le président de l'APC désigne son représentant ; les autres comptes voient celles reçues. */}
      {designeUnRepresentant(user) ? <MonRepresentant /> : !isSansRole(user) && <MesDelegationsRecues />}
      {/* Suite 7, tâche 51 : P/APC, wali et leur représentant désigné (le serveur dit qui peut déposer). */}
      {!isSansRole(user) && user?.role_code !== "citoyen" && <MonCachetSignature />}
    </div>
  );
}

/** Changer son mot de passe : replié, l'ancien est exigé par le serveur. */
function MonMotDePasse() {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [v, setV] = useState({ actuel: "", nouveau: "", confirmation: "" });
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (v.nouveau !== v.confirmation) {
      setErreur(t("des.prof.differents"));
      return;
    }
    setErreur(null);
    setPending(true);
    try {
      await profilApi.motDePasse(v.actuel, v.nouveau);
      setV({ actuel: "", nouveau: "", confirmation: "" });
      notify(t("des.prof.change"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const champ = (nom: keyof typeof v, libelle: string, auto: string) => (
    <Field label={libelle}>
      <input className="pro-input" type="password" required minLength={nom === "actuel" ? 1 : 8} maxLength={72} autoComplete={auto}
        value={v[nom]} onChange={(e) => setV((x) => ({ ...x, [nom]: e.target.value }))} />
    </Field>
  );

  return (
    <details className="pro-plus">
      <summary>{t("des.prof.mdp")}</summary>
      <Panel>
        <form className="pro-form" onSubmit={submit}>
          {champ("actuel", t("des.prof.actuel"), "current-password")}
          {champ("nouveau", t("des.prof.nouveau"), "new-password")}
          {champ("confirmation", t("des.prof.confirmer"), "new-password")}
          <div className="pro-form__actions">
            <button type="submit" className={btn(space, "primary")} disabled={pending}>{pending ? t("s3.saving") : t("s3.save")}</button>
          </div>
          {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
        </form>
      </Panel>
    </details>
  );
}

/** Mes désignations (D15) : chaque semestre, le rôle qu'avait la personne à l'époque, son état et ses dates. */
function MesDesignations() {
  const i18n = useI18n();
  const { t } = i18n;
  const [ouvert, setOuvert] = useState(false);
  return (
    <details className="pro-plus" onToggle={(e) => setOuvert((e.currentTarget as HTMLDetailsElement).open)}>
      <summary>{t("des.moi.summary")}</summary>
      {ouvert && <ListeMesDesignations />}
    </details>
  );
}

function ListeMesDesignations() {
  const i18n = useI18n();
  const { t } = i18n;
  const mes = useMesDesignations();
  if (mes.error) return <p className="pro-banner tone-danger is-compact">{mes.error}</p>;
  if (!mes.data) return null;
  if (mes.data.length === 0) return <Empty>{t("des.moi.empty")}</Empty>;
  return (
    <div className="des-slots">
      {mes.data.map((d) => (
        <div key={d.id}>
          <small className="pro-sub">{libellePeriode(i18n, d.periode)}</small>
          <PersonneDesignee d={d} />
        </div>
      ))}
    </div>
  );
}
