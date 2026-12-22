// Éléments communs du guide : texte dans la langue choisie, capture d'écran, liste des étapes.
import { useState } from "react";
import type { Capture, Etape } from "./guideContenu";
import { useTexte } from "./useTexte";

const L = {
  ou: { fr: "Où", ar: "أين" },
  aSavoir: { fr: "À savoir", ar: "للعلم" },
  etape: { fr: "Étape", ar: "الخطوة" },
  captureAVenir: { fr: "Capture à venir", ar: "صورة الشاشة قريبا" },
};

/** Capture de l'écran ; tant que le fichier n'existe pas, un cadre dit ce qu'elle montrera. */
export function Figure({ capture, toutDeSuite = false }: { capture: Capture; toutDeSuite?: boolean }) {
  const x = useTexte();
  const [absente, setAbsente] = useState(false);
  return (
    <figure className="guide-figure">
      {absente ? (
        <div className="guide-figure__vide" role="img" aria-label={x(capture.legende)}>
          <strong>{x(L.captureAVenir)}</strong>
          <span>{x(capture.legende)}</span>
        </div>
      ) : (
        <a href={capture.fichier} target="_blank" rel="noreferrer" className="guide-figure__lien">
          <img src={capture.fichier} alt={x(capture.legende)} loading={toutDeSuite ? "eager" : "lazy"} onError={() => setAbsente(true)} />
        </a>
      )}
      <figcaption>{x(capture.legende)}</figcaption>
    </figure>
  );
}

/** Étapes numérotées ; `debut` continue la numérotation d'un moment de la crise au suivant. */
export function ListeEtapes({ etapes, debut = 0, toutDeSuite }: { etapes: Etape[]; debut?: number; toutDeSuite?: boolean }) {
  const x = useTexte();
  return (
    <ol className="guide-etapes" start={debut + 1}>
      {etapes.map((e, i) => (
        <li key={e.titre.fr} className="guide-etape">
          <div className="guide-etape__num" aria-hidden="true">
            {debut + i + 1}
          </div>
          <div className="guide-etape__corps">
            <h4>
              <span className="guide-sr">
                {x(L.etape)} {debut + i + 1} :{" "}
              </span>
              {x(e.titre)}
            </h4>
            {e.ou && (
              <p className="guide-etape__ou">
                <span>{x(L.ou)}</span> {x(e.ou)}
              </p>
            )}
            <p>{x(e.texte)}</p>
            {e.aSavoir && (
              <p className="guide-astuce">
                <strong>{x(L.aSavoir)} :</strong> {x(e.aSavoir)}
              </p>
            )}
            {e.capture && <Figure capture={e.capture} toutDeSuite={toutDeSuite} />}
          </div>
        </li>
      ))}
    </ol>
  );
}
