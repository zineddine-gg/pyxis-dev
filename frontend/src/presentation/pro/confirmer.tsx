// Suite 11, tâche 89b : fenêtre de confirmation partagée de l'espace pro (voir useConfirmer.ts). Une question à la
// fois ; Échap ou un clic à côté = « Annuler ».

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { btn } from "./space";
import { ConfirmerContext, type OptionsConfirmer } from "./useConfirmer";

type Question = { message: string; options: OptionsConfirmer; repondre: (oui: boolean) => void };

export function ConfirmerProvider({ children }: { children: ReactNode }) {
  const [question, setQuestion] = useState<Question | null>(null);
  const confirmer = useCallback(
    (message: string, options: OptionsConfirmer = {}) =>
      new Promise<boolean>((resolve) => {
        setQuestion((avant) => {
          // Une question encore ouverte vaut « Annuler » : on ne garde que la dernière.
          avant?.repondre(false);
          return { message, options, repondre: resolve };
        });
      }),
    [],
  );
  const valeur = useMemo(() => confirmer, [confirmer]);
  const repondre = (oui: boolean) => {
    question?.repondre(oui);
    setQuestion(null);
  };
  return (
    <ConfirmerContext.Provider value={valeur}>
      {children}
      {question && <FenetreConfirmer question={question} onRepondre={repondre} />}
    </ConfirmerContext.Provider>
  );
}

function FenetreConfirmer({ question, onRepondre }: { question: Question; onRepondre: (oui: boolean) => void }) {
  const { t } = useI18n();
  const { user } = useAuth();
  const space = user?.role_code === "admin" ? "ad" : "rc";
  const annuler = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    // Le focus va sur « Annuler » : Entrée par erreur ne confirme rien.
    annuler.current?.focus();
    const touche = (e: KeyboardEvent) => {
      if (e.key === "Escape") onRepondre(false);
    };
    document.addEventListener("keydown", touche);
    return () => document.removeEventListener("keydown", touche);
  }, [onRepondre]);
  return (
    <div className="confirmer-couche" onClick={() => onRepondre(false)}>
      <div
        className="confirmer"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="confirmer-message"
        onClick={(e) => e.stopPropagation()}
      >
        <p id="confirmer-message" className="confirmer__message">
          {question.message}
        </p>
        <div className={`${space}-actions confirmer__actions`}>
          <button ref={annuler} type="button" className={btn(space)} onClick={() => onRepondre(false)}>
            {t("s3.cancel")}
          </button>
          <button type="button" className={btn(space, question.options.danger ? "danger" : "primary")} onClick={() => onRepondre(true)}>
            {question.options.confirmer ?? t("s11.confirmer.oui")}
          </button>
        </div>
      </div>
    </div>
  );
}
