// Comptes de démonstration (jeu de données du serveur, mot de passe DEMO_PASSWORD) : un clic remplit le formulaire.
// La connexion principale (/login) montre tous les comptes, chaque rôle étant redirigé vers son espace ;
// les connexions « responsable » et « administrateur » ne montrent que les comptes de leur espace.

import { useI18n } from "../../../application/i18n";
import "./AuthExtras.css";

// Suite 10, tâche 74 (décision 3) : la liste n'apparaît qu'en mode démo, réglé à l'installation par VITE_MODE_DEMO=true.
// Absent ou autre valeur : la liste est cachée (serveur de la faculté). Les comptes et leurs mots de passe ne changent pas.
export const MODE_DEMO = import.meta.env.VITE_MODE_DEMO === "true";

// Suite 12, tâche 97 (audit de sécurité) : hors mode démo, les mots de passe ne sont pas lus du tout. Avant, s'ils
// étaient dans frontend/.env.local au moment de « npm run build », ils se retrouvaient en clair dans le JavaScript
// public, même liste cachée (le mot de passe administrateur compris).
const DEMO: string = MODE_DEMO ? (import.meta.env.VITE_DEMO_PASSWORD ?? "") : "";
const ADMIN: string = MODE_DEMO ? (import.meta.env.VITE_ADMIN_PASSWORD ?? "") : "";

export type DemoSpace = "citizen" | "crisis" | "admin";

// Suite 2, tâche 15 : libellés en clés de traduction (fr et ar) ; les noms de communes et de wilaya restent tels quels.
type Compte = { cle: string; lieu?: string; mail: string; pwd: string };
type Groupe = { id: string; cle: string; lieu?: string; space: DemoSpace; comptes: Compte[] };

const EK = "El Kseur";
const BJ = "Béjaïa";
const c = (cle: string, mail: string, pwd: string, lieu?: string): Compte => ({ cle: `s2a.demo.${cle}`, lieu, mail, pwd });

const DEMO_ACCOUNTS: Groupe[] = [
  {
    id: "population",
    cle: "s2a.demo.g.population",
    space: "citizen",
    comptes: [c("citoyen", "citoyen.elkseur@cadm.dz", DEMO, EK), c("citoyen", "citoyen.bejaia@cadm.dz", DEMO, BJ)],
  },
  {
    id: "orsec",
    cle: "s2a.demo.g.orsec",
    space: "crisis",
    comptes: [
      c("sg", "sg.elkseur@cadm.dz", DEMO, EK),
      c("sg", "sg.bejaia@cadm.dz", DEMO, BJ),
      c("sgWilaya", "sg.wilaya@cadm.dz", DEMO, BJ),
      // Interlocuteurs du président de l'APC et du wali pour l'information de la population (module 4, D16).
      c("cabApc", "pcf.m4.elkseur@cadm.dz", DEMO, EK),
      c("cabWilaya", "directeur.m4@cadm.dz", DEMO),
      c("commerce", "pcf.m5.elkseur@cadm.dz", DEMO, EK),
      c("commSecu", "pcf.m2.elkseur@cadm.dz", DEMO, EK),
      c("logement", "pcf.m7.bejaia@cadm.dz", DEMO, BJ),
    ],
  },
  {
    id: "elkseur",
    cle: "s2a.demo.g.parModule",
    lieu: EK,
    space: "crisis",
    comptes: [
      c("pco1", "resp.m1.elkseur@cadm.dz", DEMO),
      c("agent1", "agent.m1.elkseur@cadm.dz", DEMO),
      c("agent2", "agent2.m1.elkseur@cadm.dz", DEMO),
      c("pcfPc", "pcf.elkseur@cadm.dz", DEMO),
      c("pco2", "resp.m2.elkseur@cadm.dz", DEMO),
      c("pco3", "resp.m3.elkseur@cadm.dz", DEMO),
      c("pco10", "resp.m10.elkseur@cadm.dz", DEMO),
    ],
  },
  {
    id: "bejaia",
    cle: "s2a.demo.g.parModule",
    lieu: BJ,
    space: "crisis",
    comptes: [
      c("pco1", "resp.m1.bejaia@cadm.dz", DEMO),
      c("agent1", "agent.m1.bejaia@cadm.dz", DEMO),
      c("pcfPc", "pcf.bejaia@cadm.dz", DEMO),
      c("pco3", "resp.m3.bejaia@cadm.dz", DEMO),
    ],
  },
  {
    id: "commandement",
    cle: "s2a.demo.g.commandement",
    space: "crisis",
    comptes: [
      c("pcfPcWilaya", "directeur.m1@cadm.dz", DEMO),
      c("apc", "apc.elkseur@cadm.dz", DEMO, EK),
      c("apc", "apc.bejaia@cadm.dz", DEMO, BJ),
      c("wali", "wali@cadm.dz", DEMO, BJ),
      c("ministre", "ministre@cadm.dz", DEMO),
    ],
  },
  { id: "admin", cle: "s2a.demo.g.administration", space: "admin", comptes: [c("admin", "admin@cadm.dz", ADMIN, BJ)] },
];

export default function DemoAccounts({ space, onPick }: { space?: DemoSpace; onPick: (email: string, password: string) => void }) {
  const { t } = useI18n();
  if (!MODE_DEMO) return null;
  const groupes = space ? DEMO_ACCOUNTS.filter((g) => g.space === space) : DEMO_ACCOUNTS;
  return (
    <details className="auth-demo">
      <summary>{t("login.demoTitle")}</summary>
      <p>{t("login.demoHint")}</p>
      {groupes.map((g) => (
        <div key={g.id} className="auth-demo__group">
          <h3>{t(g.cle, { lieu: g.lieu ?? "" })}</h3>
          <ul>
            {g.comptes.map((cp) => (
              <li key={cp.mail}>
                <button type="button" onClick={() => onPick(cp.mail, cp.pwd)}>
                  <strong>{t(cp.cle, { lieu: cp.lieu ?? "" })}</strong>
                  <span>{cp.mail}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </details>
  );
}
