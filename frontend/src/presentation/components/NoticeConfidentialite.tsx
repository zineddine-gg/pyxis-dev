// Suite 4, tâche 27 : notice « Confidentialité » (loi 18-07, art. 32), en français et en arabe, sur la page
// d'accueil et à l'inscription. Le responsable du traitement, le contact et les durées de conservation viennent des
// réglages de l'administrateur ; vides, la notice affiche « à renseigner par l'administrateur ».

import { useI18n } from "../../application/i18n";
import { useAsync } from "../../application/useAsync";
import { confidentialiteApi } from "../../data/donneesApi";

export default function NoticeConfidentialite() {
  const { t } = useI18n();
  const notice = useAsync(() => confidentialiteApi.notice(), []);
  const n = notice.data;
  const aRenseigner = <em>{t("s4.notice.aRenseigner")}</em>;

  return (
    <div className="notice-confidentialite">
      <p>{t("s4.notice.lead")}</p>
      {notice.error && <p role="alert">{t("s4.notice.charger")}</p>}
      <dl>
        <dt>{t("s4.notice.responsable")}</dt>
        <dd>{n?.responsable_traitement || aRenseigner}</dd>
        <dt>{t("s4.notice.contact")}</dt>
        <dd>{n?.contact_donnees || aRenseigner}</dd>
      </dl>
      <h3>{t("s4.notice.finalites.t")}</h3>
      <p>{t("s4.notice.finalites")}</p>
      {/* Suite 5 : finalité ajoutée seulement quand l'analyse des photos est active sur ce serveur. */}
      {n?.analyse_photo_active && (
        <>
          <h3>{t("ap.notice.t")}</h3>
          <p>{t("ap.notice")}</p>
        </>
      )}
      {/* Suite 6, tâche 38 : historique de l'assistant sans numéro de téléphone, relu avec les droits actuels. */}
      <h3>{t("s6.notice.t")}</h3>
      <p>{t("s6.notice")}</p>
      <h3>{t("s4.notice.collecte.t")}</h3>
      <p>{t("s4.notice.collecte")}</p>
      <h3>{t("s4.notice.base.t")}</h3>
      <p>{t("s4.notice.base")}</p>
      <h3>{t("s4.notice.destinataires.t")}</h3>
      <p>{t("s4.notice.destinataires")}</p>
      {n && (
        <>
          <h3>{t("s4.notice.durees.t")}</h3>
          <p>
            {t("s4.notice.durees", {
              s: n.duree_signalements_mois,
              c: n.duree_comptes_inactifs_mois,
              j: n.duree_journal_mois,
              i: n.duree_ip_journal_acces_jours,
            })}
          </p>
        </>
      )}
      <h3>{t("s4.notice.droits.t")}</h3>
      <p>{t("s4.notice.droits", { d: n?.delai_reponse_jours ?? 10 })}</p>
    </div>
  );
}
