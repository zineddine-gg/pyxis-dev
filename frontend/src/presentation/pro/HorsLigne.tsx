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
  const { lang } = useI18n();
  const { user } = useAuth();
  const joignable = useJoignable();
  const { envois } = useFileEnvois();
  const attente = envois.filter((e) => e.statut === "en_attente").length;
  if (joignable && !horsLigne) return null;
  // Seuls les écrans de l'agent gardent ses données et ses actions (BF22) ; les autres rôles restent en ligne.
  const agent = user?.role_code === "agent_module";
  return (
    <p className="pro-banner tone-warning is-compact hl-bandeau" role="status">
      <strong>Hors ligne</strong>
      <span>
        {agent ? (
          <>
            {majLe ? `Données du ${formatDateTime(majLe, lang)}.` : "Aucune donnée gardée sur ce téléphone."}{" "}
            Vos actions sont gardées sur le téléphone et partiront seules au retour du réseau.
            {attente > 0 && ` ${attente} envoi${attente > 1 ? "s" : ""} en attente.`}
          </>
        ) : (
          "Serveur injoignable : vos modifications ne pourront être enregistrées qu'au retour du réseau."
        )}
      </span>
    </p>
  );
}

/** Actions faites sans réseau : en attente d'envoi, ou refusées par le serveur avec leur motif. */
export function EnvoisEnAttente() {
  const { lang } = useI18n();
  const joignable = useJoignable();
  const { envois, retirer, reessayer } = useFileEnvois();
  if (envois.length === 0) return null;
  const attente = envois.filter((e) => e.statut === "en_attente");
  const refuses = envois.filter((e) => e.statut === "refuse");
  return (
    <section className="hl-envois" aria-label="Envois">
      {attente.length > 0 && (
        <div className="hl-bloc">
          <div className="hl-bloc__tete">
            <h2 className="op-h2">
              {attente.length} envoi{attente.length > 1 ? "s" : ""} en attente
            </h2>
            {joignable && (
              <button type="button" className="rc-btn rc-btn--soft" onClick={reessayer}>
                Envoyer maintenant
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
          <h2 className="op-h2">Refusé{refuses.length > 1 ? "s" : ""} par le serveur</h2>
          <ul className="hl-liste">
            {refuses.map((e) => (
              <li key={e.action_id}>
                <span>
                  <span className="hl-heure">{heure(e.fait_le, lang)}</span> {e.libelle}
                  <br />
                  <strong>{e.motif}</strong>
                </span>
                <button type="button" className="rc-btn rc-btn--soft" onClick={() => retirer(e.action_id)}>
                  J'ai compris
                </button>
              </li>
            ))}
          </ul>
          <p className="pro-sub">Prévenez votre PCO par téléphone ou par radio.</p>
        </div>
      )}
    </section>
  );
}

const URGENCES = [
  { nom: "Protection civile", tel: "14" },
  { nom: "Police secours", tel: "17" },
  { nom: "Gendarmerie nationale", tel: "1055" },
];

/** Numéros utiles, consultables sans réseau : les PCO de ses tâches, puis les numéros d'urgence. */
export function NumerosUtiles({ taches }: { taches: Tache[] }) {
  const pco = new Map(taches.filter((t) => t.responsable.telephone).map((t) => [t.responsable.id, t.responsable]));
  return (
    <section className="op-section hl-numeros" aria-labelledby="hl-numeros">
      <h2 className="op-h2" id="hl-numeros">Numéros utiles</h2>
      <ul className="hl-liste">
        {[...pco.values()].map((r) => (
          <li key={r.id}>
            <span>Votre PCO : {r.nom_complet}</span>
            <a className="pro-link" href={`tel:${r.telephone}`}>{r.telephone}</a>
          </li>
        ))}
        {URGENCES.map((u) => (
          <li key={u.tel}>
            <span>{u.nom}</span>
            <a className="pro-link" href={`tel:${u.tel}`}>{u.tel}</a>
          </li>
        ))}
      </ul>
    </section>
  );
}
