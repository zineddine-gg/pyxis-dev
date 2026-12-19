// L5 : « Risques de ma commune ». Le citoyen choisit sa commune (par défaut celle de son compte, ou celle choisie la
// dernière fois, gardée dans son navigateur) : zones à risque de la commune sur une carte et en liste, puis les
// consignes réelles de chaque type de risque, saisies par l'administrateur. Plus aucune consigne fictive.

import { useState } from "react";
import { Link } from "react-router";
import Modal from "../../components/Modal";
import CarteRisquesCommune from "../../components/CarteRisquesCommune";
import { COULEUR_NIVEAU } from "../../couleurs";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { useAsync } from "../../../application/useAsync";
import { interdictionsApi } from "../../../data/interdictionsApi";
import { etapesConsigne, type ConsignesType } from "../../../domain/risquesCommune";
import "./ConsignesPage.css";

/** Choix de l'application : seul le numéro de la commune est gardé, dans le navigateur. */
const CLE_COMMUNE = "cadm-ma-commune";

function communeGardee(): number | null {
  try {
    return Number(window.localStorage.getItem(CLE_COMMUNE)) || null;
  } catch {
    return null;
  }
}

function ConsignesPage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const communes = useAsync(() => interdictionsApi.communes(), []);
  const [choix, setChoix] = useState<number | null>(communeGardee);
  const liste = communes.data ?? [];
  const parDefaut = liste.some((c) => c.id === user?.territoire_id) ? (user?.territoire_id ?? null) : null;
  const communeId = liste.some((c) => c.id === choix) ? choix : parDefaut;

  function choisir(id: number | null) {
    setChoix(id);
    try {
      if (id) window.localStorage.setItem(CLE_COMMUNE, String(id));
      else window.localStorage.removeItem(CLE_COMMUNE);
    } catch {
      /* navigateur sans stockage : le choix vaut pour cette visite */
    }
  }

  return (
    <main className="consignes-page">
      <header className="consignes-hero">
        <div className="consignes-hero-text">
          <p className="consignes-hero-eyebrow">{t("consignes.eyebrow")}</p>
          <h1>{t("l5.cit.title")}</h1>
          <p className="consignes-hero-lead">{t("l5.cit.lead")}</p>
        </div>

        <div className="consignes-hero-aside">
          <p className="consignes-hero-alert">
            <span className="consignes-hero-alert-dot" aria-hidden="true" />
            {t("consignes.emergency")}
          </p>

          <Link className="consignes-hero-link" to="/contacts">
            {t("consignes.allNumbers")}
            <span aria-hidden="true">→</span>
          </Link>
        </div>
      </header>

      <label className="risques-commune-choix">
        <span>{t("l5.cit.commune")}</span>
        <select value={communeId ?? ""} onChange={(e) => choisir(Number(e.target.value) || null)}>
          <option value="">{t("l5.cit.choose")}</option>
          {liste.map((c) => (
            <option key={c.id} value={c.id}>{c.nom}</option>
          ))}
        </select>
      </label>
      {communes.error && <p className="risques-commune-vide">{communes.error}</p>}

      {communeId ? <RisquesDeLaCommune key={communeId} communeId={communeId} /> : (
        communes.data && <p className="risques-commune-vide">{t("l5.cit.pick")}</p>
      )}
    </main>
  );
}

function RisquesDeLaCommune({ communeId }: { communeId: number }) {
  const { t } = useI18n();
  const risques = useAsync(() => interdictionsApi.risquesCommune(communeId), [communeId]);
  const [ouvert, setOuvert] = useState<ConsignesType | null>(null);

  if (risques.error) return <p className="risques-commune-vide">{risques.error}</p>;
  if (!risques.data) return <p className="risques-commune-vide">{t("l5.cit.loading")}</p>;
  const { commune, zones, types } = risques.data;

  return (
    <>
      {/* Suite 10, tâche 74 (lot A, P1) : les consignes d'abord, puis les zones. */}
      {types.length > 0 && (
        <section className="risques-commune" aria-label={t("l5.cit.consignes")}>
          <h2>{t("l5.cit.consignes")}</h2>
          <div className="consignes-grid">
            {types.map((ty) => {
              const etapes = etapesConsigne(ty.consignes);
              return (
                <button
                  key={ty.code}
                  type="button"
                  className="consigne-card cardSec"
                  disabled={etapes.length === 0}
                  onClick={() => setOuvert(ty)}
                >
                  <span className="consigne-card__title">{t(`zr.type.${ty.code}`)}</span>
                  <span className="consigne-card__meta">
                    {etapes.length > 0 ? t("consignes.steps", { count: etapes.length }) : t("l5.cit.noConsigne")}
                    {etapes.length > 0 && <span aria-hidden="true">→</span>}
                  </span>
                </button>
              );
            })}
          </div>
        </section>
      )}

      <section className="risques-commune" aria-label={t("l5.cit.zones", { commune: commune.nom })}>
        <h2>{t("l5.cit.zones", { commune: commune.nom })}</h2>
        {zones.length === 0 ? (
          <p className="risques-commune-vide">{t("l5.cit.noZone")}</p>
        ) : (
          <>
            {/* Suite 10, tâche 74 : la carte est repliée ; le « que faire » passe avant. */}
            <details className="risques-commune-carte">
              <summary>{t("cons10.voirCarte")}</summary>
              <CarteRisquesCommune risques={risques.data} />
            </details>
            <ul className="risques-commune-liste">
              {zones.map((z) => (
                <li key={z.id}>
                  <i style={{ background: COULEUR_NIVEAU[z.niveau] ?? "#64748b" }} aria-hidden="true" />
                  <div>
                    <strong>{z.libelle}</strong>
                    <span>
                      {t(`zr.type.${z.type_code}`)} · {t(`l5.cit.niveau.${z.niveau}`)} · {t(`l5.cit.portee.${z.portee}`, { t: z.territoire })}
                    </span>
                    {z.description && <p>{z.description}</p>}
                    {z.sources.length > 0 && (
                      <p>
                        {t("l5.cit.sources")}{" "}
                        {z.sources.map((s, i) => (
                          <span key={s.url}>
                            {i > 0 && ", "}
                            <a href={s.url} target="_blank" rel="noreferrer noopener">{s.titre}</a>
                          </span>
                        ))}
                      </p>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      {ouvert && (
        <Modal title={t(`zr.type.${ouvert.code}`)} onClose={() => setOuvert(null)} className="consigne-modal">
          <ol className="consigne-steps">
            {etapesConsigne(ouvert.consignes).map((step, index) => (
              <li key={index}>{step}</li>
            ))}
          </ol>
        </Modal>
      )}
    </>
  );
}

export default ConsignesPage;
