// Comptes de démonstration (jeu de données du serveur, mot de passe DEMO_PASSWORD) : un clic remplit le formulaire.
// La connexion principale (/login) montre tous les comptes, chaque rôle étant redirigé vers son espace ;
// les connexions « responsable » et « administrateur » ne montrent que les comptes de leur espace.

import { useI18n } from "../../../application/i18n";
import "./AuthExtras.css";

const DEMO: string = import.meta.env.VITE_DEMO_PASSWORD ?? "";
const ADMIN: string = import.meta.env.VITE_ADMIN_PASSWORD ?? "";

export type DemoSpace = "citizen" | "crisis" | "admin";

type Groupe = { groupe: string; space: DemoSpace; comptes: [string, string, string][] };

const DEMO_ACCOUNTS: Groupe[] = [
  {
    groupe: "Population",
    space: "citizen",
    comptes: [
      ["Citoyen — El Kseur", "citoyen.elkseur@cadm.dz", DEMO],
      ["Citoyen — Béjaïa", "citoyen.bejaia@cadm.dz", DEMO],
    ],
  },
  {
    groupe: "Plan ORSEC — secrétaires généraux et directeurs des modules",
    space: "crisis",
    comptes: [
      ["Secrétaire général — El Kseur", "sg.elkseur@cadm.dz", DEMO],
      ["Secrétaire général — Béjaïa", "sg.bejaia@cadm.dz", DEMO],
      ["Secrétaire général — wilaya de Béjaïa", "sg.wilaya@cadm.dz", DEMO],
      // Interlocuteurs du président de l'APC et du wali pour l'information de la population (module 4, D16).
      ["Cabinet du président de l'APC · PCF module 4 — El Kseur", "pcf.m4.elkseur@cadm.dz", DEMO],
      ["Cabinet de wilaya · PCF module 4 (wilaya)", "directeur.m4@cadm.dz", DEMO],
      ["Directeur du Commerce · PCF module 5 — El Kseur", "pcf.m5.elkseur@cadm.dz", DEMO],
      ["Commission de sécurité de la commune · PCF module 2 — El Kseur", "pcf.m2.elkseur@cadm.dz", DEMO],
      ["Directeur du Logement · PCF module 7 — Béjaïa", "pcf.m7.bejaia@cadm.dz", DEMO],
    ],
  },
  {
    groupe: "El Kseur — un PCO et un agent par module",
    space: "crisis",
    comptes: [
      ["PCO module 1 (Protection civile)", "resp.m1.elkseur@cadm.dz", DEMO],
      ["Agent module 1", "agent.m1.elkseur@cadm.dz", DEMO],
      ["Agent 2 module 1 (6 agents de la Protection civile)", "agent2.m1.elkseur@cadm.dz", DEMO],
      ["Directeur de la Protection civile · PCF module 1 de la commune", "pcf.elkseur@cadm.dz", DEMO],
      ["PCO module 2 (Sécurité)", "resp.m2.elkseur@cadm.dz", DEMO],
      ["PCO module 3 (Santé)", "resp.m3.elkseur@cadm.dz", DEMO],
      ["PCO module 10 (Matériels, forêts)", "resp.m10.elkseur@cadm.dz", DEMO],
    ],
  },
  {
    groupe: "Béjaïa — un PCO et un agent par module",
    space: "crisis",
    comptes: [
      ["PCO module 1 (Protection civile)", "resp.m1.bejaia@cadm.dz", DEMO],
      ["Agent module 1", "agent.m1.bejaia@cadm.dz", DEMO],
      ["Directeur de la Protection civile · PCF module 1 de la commune", "pcf.bejaia@cadm.dz", DEMO],
      ["PCO module 3 (Santé)", "resp.m3.bejaia@cadm.dz", DEMO],
    ],
  },
  {
    groupe: "Commandement et autorités",
    space: "crisis",
    comptes: [
      ["Directeur de la Protection civile · PCF module 1 (wilaya)", "directeur.m1@cadm.dz", DEMO],
      ["Président de l'APC — El Kseur", "apc.elkseur@cadm.dz", DEMO],
      ["Président de l'APC — Béjaïa", "apc.bejaia@cadm.dz", DEMO],
      ["Wali de Béjaïa", "wali@cadm.dz", DEMO],
      ["Ministre de l'Intérieur", "ministre@cadm.dz", DEMO],
    ],
  },
  { groupe: "Administration", space: "admin", comptes: [["Administrateur — wilaya de Béjaïa", "admin@cadm.dz", ADMIN]] },
];

export default function DemoAccounts({ space, onPick }: { space?: DemoSpace; onPick: (email: string, password: string) => void }) {
  const { t } = useI18n();
  const groupes = space ? DEMO_ACCOUNTS.filter((g) => g.space === space) : DEMO_ACCOUNTS;
  return (
    <details className="auth-demo">
      <summary>{t("login.demoTitle")}</summary>
      <p>{t("login.demoHint")}</p>
      {groupes.map((g) => (
        <div key={g.groupe} className="auth-demo__group">
          <h3>{g.groupe}</h3>
          <ul>
            {g.comptes.map(([role, mail, pwd]) => (
              <li key={mail}>
                <button type="button" onClick={() => onPick(mail, pwd)}>
                  <strong>{role}</strong>
                  <span>{mail}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </details>
  );
}
