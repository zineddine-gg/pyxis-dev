// Bandeau du citoyen : affiché seulement quand sa commune est couverte par un plan ORSEC ou en état d'alerte,
// avec les consignes à suivre (OC-04, écran citoyen). L3 : aussi quand l'autorité de sa commune ou de sa wilaya l'a
// mise en alerte sans déclencher le plan (consignes du type).

import { Link } from "react-router";
import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { consignesDe, libellePlan, nomType } from "../../application/libelles";
import { useSituation } from "../../application/orsec";
import type { AlerteCitoyen } from "../../domain/alerteAutorite";
import type { Situation } from "../../domain/orsec";
import TexteTraduisible from "./TexteTraduisible";
import "./SituationBanner.css";

export default function SituationBanner() {
  const { user } = useAuth();
  const { data } = useSituation(user?.role_code === "citoyen");
  if (!data) return null;
  return (
    <>
      <AlertesAutorite alertes={data.alertes_autorite ?? []} />
      {(data.plan || data.en_alerte) && <BandeauPlan data={data} />}
    </>
  );
}

/** L3 : alertes mises par l'autorité, sans plan (hors exercices), avec les consignes du type. */
function AlertesAutorite({ alertes }: { alertes: AlerteCitoyen[] }) {
  const { t, lang } = useI18n();
  if (alertes.length === 0) return null;
  return (
    <section className="situation-banner is-alerte" role="alert">
      <span className="situation-banner__dot" aria-hidden="true" />
      <div className="situation-banner__text">
        {alertes.map((a) => (
          <div key={a.reference}>
            <strong>{t("l3.cit.alerte", { t: a.territoire.nom, type: nomType(t, lang, a.type_code, a.type) })}</strong>
            {a.consignes && <TexteTraduisible avant={<b>{t("situation.consignes")} : </b>} texte={consignesDe(lang, a)} />}
          </div>
        ))}
      </div>
    </section>
  );
}

function BandeauPlan({ data }: { data: Situation }) {
  const { t, lang } = useI18n();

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
                {t("situation.plan", { plan: libellePlan(t, lang, p.plan) })} — {nomType(t, lang, p.type_code, p.type)}
              </b>
              {p.consignes && <TexteTraduisible avant={<b> · {t("situation.consignes")} : </b>} texte={consignesDe(lang, p)} />}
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
            ? t("situation.plan", { plan: libellePlan(t, lang, plan) })
            : t("situation.alerte", { commune: data.commune?.nom ?? "" })}
          {data.type && ` — ${nomType(t, lang, data.type_code, data.type)}`}
        </strong>
        {!plan && data.alerte_source && <span>{t("situation.alerteSource", { plan: libellePlan(t, lang, data.alerte_source) })}</span>}
        {/* Consignes écrites par l'autorité : traduisibles sur place (modèle local), en arabe ou en kabyle par exemple. */}
        {data.consignes && <TexteTraduisible avant={<b>{t("situation.consignes")} : </b>} texte={consignesDe(lang, data)} />}
        {/* Suite 10 (lot A, P2) : après les consignes, les deux gestes utiles. */}
        <span className="situation-banner__liens">
          <Link to="/resources">{t("p2.ouAller")}</Link>
          <a href="tel:14">{t("cit.appeler14")}</a>
        </span>
      </div>
    </section>
  );
}
