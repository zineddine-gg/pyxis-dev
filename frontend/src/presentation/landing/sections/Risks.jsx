import { Link } from "react-router";
import { useLandingCopy } from "../landingCopy";

// Suite 11, tâche 85 : chaque risque de la page d'accueil ouvre les consignes de son type de catastrophe (C1 à C10,
// app/seed.py) ; choix de l'application pour les risques regroupés (glissement de terrain : C1 ; canicule, vents,
// froid : C3 risques climatiques). Même ordre que `risks.items` (français et arabe).
const CODES_RISQUES = ["C1", "C2", "C4", "C1", "C3", "C3", "C3", "C5"];

export default function Risks() {
  const copy = useLandingCopy();
  const risks = copy.risks;

  return (
    <section className="risks" id="risques">
      <div className="wrap">
        <p className="eyebrow rv">{risks.eyebrow}</p>
        <h2 className="rv">{risks.title}</h2>
        <p className="allp rv">{risks.lead}</p>
        <div className="ridx" id="rl">
          {risks.items.map((name, i) => (
            <Link key={name} to={CODES_RISQUES[i] ? `/consignes?risque=${CODES_RISQUES[i]}` : "/consignes"}>
              <i>{String(i + 1).padStart(2, "0")}</i>
              <span>{name}</span>
            </Link>
          ))}
          <Link to="/consignes" className="all">
            <i>{risks.allLabel}</i>
            <span>{risks.allText}</span>
          </Link>
        </div>
      </div>
    </section>
  );
}
