// Bandeau du citoyen : affiché seulement quand sa commune est couverte par un plan ORSEC ou en état d'alerte,
// avec les consignes à suivre (OC-04, écran citoyen).

import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { useSituation } from "../../application/orsec";
import TexteTraduisible from "./TexteTraduisible";
import "./SituationBanner.css";

export default function SituationBanner() {
  const { t } = useI18n();
  const { user } = useAuth();
  const { data } = useSituation(user?.role_code === "citoyen");
  if (!data || (!data.plan && !data.en_alerte)) return null;

  const plan = data.plan;
  const exercice = plan?.exercice || data.alerte_source?.exercice;
  // L1 : plusieurs plans (types de catastrophe différents) peuvent couvrir la commune : chacun avec ses consignes.
  // Relecture L1 : la marque « Exercice » est portée par chaque plan concerné (jamais une marque commune, qui ferait
  // prendre un plan réel pour un exercice) ; les plans réels sont affichés en premier.
  const plans = [...(data.plans ?? [])].sort((a, b) => Number(!!a.plan.exercice) - Number(!!b.plan.exercice));
  if (plans.length > 1) {
    return (
      <section className="situation-banner is-plan" role="alert">
        <span className="situation-banner__dot" aria-hidden="true" />
        <div className="situation-banner__text">
          <strong>{t("grav.banner.plusieurs", { n: plans.length })}</strong>
          {plans.map((p) => (
            <div key={p.plan.id}>
              <b>
                {p.plan.exercice && <em>{t("situation.exercice")} · </em>}
                {t("situation.plan", { plan: p.plan.libelle })} — {p.type}
              </b>
              {p.consignes && <TexteTraduisible avant={<b> · {t("situation.consignes")} : </b>} texte={p.consignes} />}
            </div>
          ))}
        </div>
      </section>
    );
  }
  return (
    <section className={`situation-banner${plan ? " is-plan" : " is-alerte"}`} role="alert">
      <span className="situation-banner__dot" aria-hidden="true" />
      <div className="situation-banner__text">
        <strong>
          {exercice && <em>{t("situation.exercice")} · </em>}
          {plan
            ? t("situation.plan", { plan: plan.libelle })
            : t("situation.alerte", { commune: data.commune?.nom ?? "" })}
          {data.type && ` — ${data.type}`}
        </strong>
        {!plan && data.alerte_source && <span>{t("situation.alerteSource", { plan: data.alerte_source.libelle })}</span>}
        {/* Consignes écrites par l'autorité : traduisibles sur place (modèle local), en arabe ou en kabyle par exemple. */}
        {data.consignes && <TexteTraduisible avant={<b>{t("situation.consignes")} : </b>} texte={data.consignes} />}
      </div>
    </section>
  );
}
