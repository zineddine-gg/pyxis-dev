// Fenêtre qui demande un motif avant une décision (rejet, levée d'un plan, clôture…).

import { useState, type FormEvent } from "react";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import type { GroupePhrases } from "../../domain/saisie";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { btn, useSpace } from "./space";
import { Drawer, Field } from "./ui";
import { AnnulationVolontaire } from "./annulation";

export function ReasonDialog({
  title,
  label,
  hint,
  confirmLabel,
  minLength = 5,
  optional = false,
  danger = false,
  phrases,
  onConfirm,
  onClose,
}: {
  title: string;
  label: string;
  hint?: string;
  confirmLabel: string;
  minLength?: number;
  optional?: boolean;
  danger?: boolean;
  /** Choix prédéfinis proposés au-dessus du champ (dictée et clavier restent possibles). */
  phrases?: GroupePhrases;
  onConfirm: (reason: string) => Promise<unknown>;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!optional && reason.trim().length < minLength) {
      setError(t("s3.motifMin", { min: minLength }));
      return;
    }
    setPending(true);
    setError(null);
    try {
      await onConfirm(reason.trim());
      onClose();
    } catch (err) {
      if (!(err instanceof AnnulationVolontaire)) setError(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={title}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>
            {t("s3.cancel")}
          </button>
          <button type="submit" form="reason-form" className={btn(space, danger ? "danger" : "primary")} disabled={pending}>
            {pending ? t("sp.sending") : confirmLabel}
          </button>
        </div>
      }
    >
      <form id="reason-form" className="pro-form" onSubmit={submit}>
        <Field label={label} hint={hint} wide>
          {phrases && <PhrasesRapides groupe={phrases} value={reason} onChange={setReason} maxLength={1000} />}
          <TexteDictable rows={4} maxLength={1000} value={reason} onChange={setReason} autoFocus />
        </Field>
        {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
      </form>
    </Drawer>
  );
}
