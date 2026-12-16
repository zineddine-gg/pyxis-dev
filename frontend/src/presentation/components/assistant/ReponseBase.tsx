// Suite 6, tâche 39 : affichage d'une réponse tirée des données de l'application (blocs de la tâche 38).
// Tout s'affiche d'un coup (pas d'effet de frappe). Seules actions : appeler, ouvrir une page, voir sur la carte ;
// rien ne modifie une donnée. Les choix se touchent, se prennent au clavier (Tab, Entrée) et sont lus par le lecteur
// d'écran ; ils se désactivent une fois la suite choisie.
import { Link } from "react-router";
import { useI18n } from "../../../application/i18n";
import type { ActionBase, BlocBase, ReponseComplete } from "../../../data/assistantBaseApi";
import "./ReponseBase.css";

type Props = {
  reponse: ReponseComplete;
  /** La conversation a continué : les choix ne se touchent plus. */
  choixFermes: boolean;
  /** Identifiant du choix déjà pris (marqué comme choisi). */
  choixPris?: string | null;
  onChoisir: (id: string, libelle: string) => void;
};

function LienApp({ lien, children, className }: { lien: string; children: React.ReactNode; className?: string }) {
  if (lien.startsWith("/")) {
    return (
      <Link to={lien} className={className}>
        {children}
      </Link>
    );
  }
  return (
    <a href={lien} className={className} rel="noreferrer">
      {children}
    </a>
  );
}

function Action({ action }: { action: ActionBase }) {
  if (action.type === "appeler" && action.valeur?.startsWith("tel:")) {
    return (
      <a className="rb-action rb-action-appeler" href={action.valeur}>
        <span aria-hidden="true">☎</span> {action.libelle}
      </a>
    );
  }
  if (action.lien) {
    return (
      <LienApp lien={action.lien} className={`rb-action rb-action-${action.type}`}>
        {action.libelle}
      </LienApp>
    );
  }
  return null;
}

function Bloc({ bloc, props, index }: { bloc: BlocBase; props: Props; index: number }) {
  const { t } = useI18n();
  switch (bloc.type) {
    case "texte":
      return <p className="rb-texte">{bloc.texte}</p>;
    case "lien":
      return (
        <p className="rb-lien">
          <LienApp lien={bloc.lien}>{bloc.libelle}</LienApp>
        </p>
      );
    case "choix": {
      const groupe = `rb-choix-${props.reponse.message_id ?? "x"}-${index}`;
      return (
        <div className="rb-choix" role="group" aria-labelledby={groupe}>
          <p id={groupe} className="rb-choix-question">
            {bloc.question}
          </p>
          <div className="rb-choix-liste">
            {bloc.choix.map((c, i) => {
              const pris = props.choixPris === c.id;
              return (
                <button
                  key={c.id}
                  type="button"
                  className={`rb-choix-btn${pris ? " is-pris" : ""}`}
                  disabled={props.choixFermes}
                  aria-pressed={pris}
                  onClick={() => props.onChoisir(c.id, c.libelle)}
                >
                  <span className="rb-choix-num" aria-hidden="true">
                    {i + 1}
                  </span>
                  {c.libelle}
                </button>
              );
            })}
          </div>
          {props.choixFermes && <p className="rb-choix-ferme">{t("s6.choix.ferme")}</p>}
        </div>
      );
    }
    case "fiche":
      return (
        <article className="rb-fiche" aria-label={bloc.titre}>
          <h3 className="rb-fiche-titre">{bloc.titre}</h3>
          <dl className="rb-fiche-lignes">
            {bloc.lignes.map((l) => (
              <div key={l.libelle} className="rb-fiche-ligne">
                <dt>{l.libelle}</dt>
                <dd dir="auto">{l.valeur}</dd>
              </div>
            ))}
          </dl>
          {bloc.actions.length > 0 && (
            <div className="rb-actions">
              {bloc.actions.map((a) => (
                <Action key={`${a.type}-${a.libelle}`} action={a} />
              ))}
            </div>
          )}
        </article>
      );
    case "tableau":
      return (
        <div className="rb-tableau">
          <div className="rb-tableau-defile" tabIndex={0} role="region" aria-label={bloc.titre}>
            <table>
              <caption>
                {bloc.titre} <span className="rb-tableau-total">({t("s6.tableau.total", { n: bloc.total })})</span>
              </caption>
              <thead>
                <tr>
                  {bloc.colonnes.map((c, i) => (
                    <th key={`${c}-${i}`} scope="col">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {bloc.lignes.map((ligne, i) => (
                  <tr key={i}>
                    {ligne.map((cellule, j) => (
                      <td key={j} data-col={bloc.colonnes[j] ?? ""} dir="auto">
                        {cellule}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {bloc.total > bloc.lignes.length && (
            <p className="rb-tableau-suite">{t("s6.tableau.premiers", { k: bloc.lignes.length, n: bloc.total })}</p>
          )}
          {bloc.voir_tout && (
            <LienApp lien={bloc.voir_tout.lien} className="rb-action rb-voir-tout">
              {bloc.voir_tout.libelle}
            </LienApp>
          )}
        </div>
      );
    default:
      return null;
  }
}

export default function ReponseBase(props: Props) {
  const { reponse } = props;
  const dir = reponse.langue === "ar" ? "rtl" : reponse.langue === "fr" ? "ltr" : undefined;
  return (
    <div className="rb" dir={dir} lang={reponse.langue ?? undefined}>
      {reponse.blocs.map((bloc, i) => (
        <Bloc key={i} bloc={bloc} props={props} index={i} />
      ))}
    </div>
  );
}
