// Écrans de l'agent sans réseau (BF22) : bandeau « hors ligne » avec l'heure des données, envois en attente et
// refusés (avec le motif du serveur), numéros utiles pour appeler quand rien ne part.

import { useAuth } from "../../application/auth/useAuth";
import { useJoignable, useFileEnvois } from "../../application/horsLigne";
import { useI18n } from "../../application/i18n";
import type { Tache } from "../../domain/orsec";
import { formatDateTime } from "../format";

function heure(iso: string, lang: string): string {
  return new Intl.DateTimeFormat(lang === "ar" ? "ar-DZ" : "fr-FR", { hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
}

/** Bandeau affiché tant que le serveur ne répond pas : l'agent voit de quand datent les données. */
export function BandeauHorsLigne({ majLe, horsLigne }: { majLe: string | null; horsLigne: boolean }) {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  const joignable = useJoignable();
  const { envois } = useFileEnvois();
  const attente = envois.filter((e) => e.statut === "en_attente").length;
  if (joignable && !horsLigne) return null;
  // Seuls les écrans de l'agent gardent ses données et ses actions (BF22) ; les autres rôles restent en ligne.
  const agent = user?.role_code === "agent_module";
  return (
    <p className="pro-banner tone-warning is-compact hl-bandeau" role="status">
      <strong>{t("hl.horsLigne")}</strong>
      <span>
        {agent ? (
          <>
            {majLe ? t("hl.donneesDu", { date: formatDateTime(majLe, lang) }) : t("hl.aucuneDonnee")} {t("hl.actionsGardees")}
            {attente > 0 && ` ${t("hl.enAttenteN", { n: attente })}`}
          </>
        ) : (
          t("hl.serveurInjoignable")
        )}
      </span>
    </p>
  );
}

/** Actions faites sans réseau : en attente d'envoi, ou refusées par le serveur avec leur motif. */
export function EnvoisEnAttente() {
  const { t, lang } = useI18n();
  const joignable = useJoignable();
  const { envois, retirer, reessayer } = useFileEnvois();
  if (envois.length === 0) return null;
  const attente = envois.filter((e) => e.statut === "en_attente");
  const refuses = envois.filter((e) => e.statut === "refuse");
  return (
    <section className="hl-envois" aria-label={t("hl.envois")}>
      {attente.length > 0 && (
        <div className="hl-bloc">
          <div className="hl-bloc__tete">
            <h2 className="op-h2">
              {t("hl.attenteTitre", { n: attente.length })}
            </h2>
            {joignable && (
              <button type="button" className="rc-btn rc-btn--soft" onClick={reessayer}>
                {t("hl.envoyerMaintenant")}
              </button>
            )}
          </div>
          <ol className="hl-liste">
            {attente.map((e) => (
              <li key={e.action_id}>
                <span className="hl-heure">{heure(e.fait_le, lang)}</span> {e.libelle}
              </li>
            ))}
          </ol>
        </div>
      )}
      {refuses.length > 0 && (
        <div className="hl-bloc is-refus">
          <h2 className="op-h2">{t("hl.refuses")}</h2>
          <ul className="hl-liste">
            {refuses.map((e) => (
              <li key={e.action_id}>
                <span>
                  <span className="hl-heure">{heure(e.fait_le, lang)}</span> {e.libelle}
                  <br />
                  <strong>{e.motif}</strong>
                </span>
                <button type="button" className="rc-btn rc-btn--soft" onClick={() => retirer(e.action_id)}>
                  {t("hl.compris")}
                </button>
              </li>
            ))}
          </ul>
          <p className="pro-sub">{t("hl.prevenezPco")}</p>
        </div>
      )}
    </section>
  );
}

// Le nom de chaque service est une clé i18n ; les numéros n'ont pas changé.
const URGENCES = [
  { nom: "hl.protectionCivile", tel: "14" },
  { nom: "hl.police", tel: "17" },
  { nom: "hl.gendarmerie", tel: "1055" },
];

/** Numéros utiles, consultables sans réseau : les PCO de ses tâches, puis les numéros d'urgence. */
export function NumerosUtiles({ taches }: { taches: Tache[] }) {
  const { t: tr } = useI18n();
  const pco = new Map(taches.filter((t) => t.responsable.telephone).map((t) => [t.responsable.id, t.responsable]));
  return (
    <section className="op-section hl-numeros" aria-labelledby="hl-numeros">
      <h2 className="op-h2" id="hl-numeros">{tr("hl.numeros")}</h2>
      <ul className="hl-liste">
        {[...pco.values()].map((r) => (
          <li key={r.id}>
            <span>{tr("hl.votrePco", { nom: r.nom_complet })}</span>
            <a className="rc-btn rc-btn--soft hl-appel" dir="ltr" href={`tel:${r.telephone}`}>{r.telephone}</a>
          </li>
        ))}
        {URGENCES.map((u) => (
          <li key={u.tel}>
            <span>{tr(u.nom)}</span>
            <a className="rc-btn rc-btn--soft hl-appel" dir="ltr" href={`tel:${u.tel}`}>{u.tel}</a>
          </li>
        ))}
      </ul>
    </section>
  );
}
