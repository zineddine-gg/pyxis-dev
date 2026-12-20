// Champ de texte libre avec dictée vocale (EQ02-145, 146) : le micro enregistre 60 secondes au plus, le son
// est transcrit sur le serveur (modèle local, sans Internet) et le texte s'ajoute au champ. Sans moteur de
// dictée installé, le champ reste un simple champ de texte.
// Sprint 4 (D4) : par défaut (« Auto »), le serveur reconnaît seul si l'on dicte en arabe ou en français. Le bouton
// à côté de « Dicter » permet d'imposer une langue (Auto → FR → ع) ; le choix est retenu sur l'appareil.
// Kabyle (taqbaylit) : choix « Kab » en plus, visible seulement si le modèle kabyle est installé sur le serveur (la
// reconnaissance automatique reste arabe/français). Tâche 62 : darija algérienne, choix « DZ » (code « arq »), visible
// seulement si son modèle est installé ; sans lui, le serveur la transcrit comme de l'arabe et répond « ar ». Après une dictée, le texte peut être traduit vers le français ou
// l'arabe (traduction locale, sans Internet) ; « Annuler la traduction » remet le texte dicté.
// Sprint 6 (EQ02-325) : dictée en direct. Pendant qu'on parle, l'enregistrement est coupé sur les silences
// (data/decoupe.ts) et chaque morceau part au serveur dès qu'il est prêt, un envoi à la fois (les morceaux qui ont
// attendu partent ensemble) : le texte s'écrit au fur et à mesure (« En écoute… »), dans l'ordre de la parole ; après
// l'arrêt, il ne reste que le dernier morceau à transcrire (« Je termine… »). En « Auto », la langue reconnue sur le
// premier morceau est imposée aux suivants ; la fin du texte déjà dicté accompagne chaque envoi (continuité). Une
// erreur (serveur indisponible, 503) arrête la dictée avec un message, sans perdre le texte déjà écrit ; la saisie au
// clavier reste possible à tout moment.

import { useEffect, useLayoutEffect, useRef, useState, type TextareaHTMLAttributes } from "react";
import { useI18n } from "../../application/i18n";
import { useEtatDictee } from "../../application/sprint3";
import { traduire, useEtatTraduction, type LangueTraduction } from "../../application/traduction";
import { errorMessage } from "../../application/useAsync";
import { finDuTexte, regrouper } from "../../data/decoupe";
import { assembler, microDisponible, ouvrirMicro, type Enregistreur, type MorceauDicte } from "../../data/micro";
import { dicteeApi } from "../../data/sprint3Api";
import "./TexteDictable.css";

type Props = Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "value" | "onChange"> & {
  value: string;
  onChange: (value: string) => void;
};

const DUREE_MAX = 60;
const CLE_LANGUE = "cadm-dictee-langue";
type LangueDictee = "auto" | "fr" | "ar" | "arq" | "en" | "kab";
const ORDRE: LangueDictee[] = ["auto", "fr", "ar", "arq", "en", "kab"];
const ETIQUETTE: Record<LangueDictee, string> = { auto: "Auto", fr: "FR", ar: "ع", arq: "DZ", en: "EN", kab: "Kab" };
// Langues qu'une réponse du serveur peut donner : seules celles-ci sont imposées aux morceaux suivants.
const RECONNUES: string[] = ["fr", "ar", "arq", "en", "kab"];

/** Langue d'origine pour le traducteur : la darija s'écrit en lettres arabes, le traducteur la lit comme de l'arabe. */
function sourceTraduction(langue: string): LangueTraduction {
  return (langue === "arq" ? "ar" : langue) as LangueTraduction;
}

function langueRetenue(): LangueDictee {
  try {
    const v = localStorage.getItem(CLE_LANGUE);
    return ORDRE.includes(v as LangueDictee) ? (v as LangueDictee) : "auto";
  } catch {
    return "auto";
  }
}

// Après une dictée : langue reconnue, et langue d'origine à donner au traducteur (« auto » si le champ avait déjà
// du texte, qui peut être dans une autre langue).
type Proposition = { langue: string; source: LangueTraduction | "auto" };

// Une dictée en cours : morceaux en attente (un seul envoi à la fois) et textes reçus, écrits dans le champ dans
// l'ordre de la parole même si une réponse arrivait avant la précédente.
type Session = {
  /** Langue envoyée : en « Auto », la langue reconnue dès le premier texte. */
  langue: LangueDictee;
  file: MorceauDicte[];
  envoi: boolean;
  recus: Map<number, string>;
  /** Numéro du prochain texte à écrire dans le champ. */
  prochain: number;
  /** Texte dicté depuis le début de cette dictée (sa fin accompagne le morceau suivant). */
  dicte: string;
  reconnue: string | null;
  champVide: boolean;
  /** Micro arrêté : plus aucun morceau ne viendra. */
  arretee: boolean;
};

type Phase = "repos" | "ouverture" | "ecoute" | "fin";

/** Heure courante en millisecondes : lue seulement au début d'une dictée et par son minuteur, jamais pendant le rendu
 *  (suite, tâche 11). */
function maintenant(): number {
  return Date.now();
}

export default function TexteDictable({ value, onChange, className = "pro-input", maxLength, ...rest }: Props) {
  const { t } = useI18n();
  const etat = useEtatDictee();
  const [phase, setPhase] = useState<Phase>("repos");
  const [secondes, setSecondes] = useState(0);
  const [attente, setAttente] = useState(0);
  const [erreur, setErreur] = useState<string | null>(null);
  const micro = useRef<Enregistreur | null>(null);
  const session = useRef<Session | null>(null);
  const debut = useRef(0);
  const minuteur = useRef<number | null>(null);
  const valeur = useRef(value);
  // Les textes arrivent après coup : toujours la valeur et le onChange du dernier rendu, mis à jour après chaque rendu
  // (avant tout clic ou réponse du serveur) plutôt que pendant le rendu (suite, tâche 11).
  const rappel = useRef(onChange);
  useLayoutEffect(() => {
    valeur.current = value;
    rappel.current = onChange;
  });
  const [langue, setLangue] = useState<LangueDictee>(langueRetenue);
  const etatTraduction = useEtatTraduction();
  const [proposition, setProposition] = useState<Proposition | null>(null);
  const [annulation, setAnnulation] = useState<{ avant: string; apres: string } | null>(null);
  const [traduction, setTraduction] = useState(false);

  // Langues proposées : celles de Whisper si le modèle est installé, le kabyle si son modèle l'est.
  const possibles = ORDRE.filter((l) =>
    l === "kab" ? etat.data?.kabyle : l === "arq" ? etat.data?.disponible && etat.data?.darija : etat.data?.disponible,
  );
  const langueEffective: LangueDictee = possibles.includes(langue) ? langue : possibles[0] ?? "auto";

  function changerLangue() {
    const suivante = possibles[(possibles.indexOf(langueEffective) + 1) % possibles.length] ?? "auto";
    setLangue(suivante);
    try {
      localStorage.setItem(CLE_LANGUE, suivante);
    } catch {
      // Stockage indisponible : le choix vaut pour cette page.
    }
  }

  useEffect(
    () => () => {
      if (minuteur.current) window.clearInterval(minuteur.current);
      micro.current?.annuler();
      micro.current = null;
      session.current = null; // champ quitté : les réponses encore attendues sont ignorées
    },
    [],
  );

  const disponible = possibles.length > 0 && microDisponible();
  const max = etat.data?.duree_max_secondes ?? DUREE_MAX;

  function arreterMinuteur() {
    if (minuteur.current) window.clearInterval(minuteur.current);
    minuteur.current = null;
  }

  async function demarrer() {
    setErreur(null);
    setProposition(null);
    const s: Session = {
      langue: langueEffective, file: [], envoi: false, recus: new Map(), prochain: 0, dicte: "", reconnue: null,
      champVide: !valeur.current.trim(), arretee: false,
    };
    session.current = s;
    setPhase("ouverture");
    let enregistreur: Enregistreur;
    try {
      enregistreur = await ouvrirMicro((morceau) => recevoir(s, morceau));
    } catch {
      if (session.current === s) {
        session.current = null;
        setPhase("repos");
        setErreur(t("s3.dic.noMic"));
      }
      return;
    }
    if (session.current !== s) {
      enregistreur.annuler(); // champ quitté pendant la demande d'accès au micro
      return;
    }
    micro.current = enregistreur;
    debut.current = maintenant();
    setSecondes(0);
    setPhase("ecoute");
    minuteur.current = window.setInterval(() => {
      const ecoulees = Math.floor((maintenant() - debut.current) / 1000);
      setSecondes(ecoulees);
      if (ecoulees >= max) arreter();
    }, 250);
  }

  function recevoir(s: Session, morceau: MorceauDicte) {
    if (session.current !== s) return;
    s.file.push(morceau);
    envoyer(s);
  }

  /** Envoie les morceaux en attente, sauf si un envoi est déjà en cours (un seul à la fois) ; ceux qui ont attendu
   * ensemble partent en un seul envoi (25 s au plus), pour que l'attente ne s'allonge pas si le serveur est lent. */
  function envoyer(s: Session) {
    if (session.current !== s || s.envoi) return;
    const lot = s.file.splice(0, regrouper(s.file.map((m) => m.duree)));
    if (!lot.length) {
      setAttente(0);
      if (s.arretee) terminer(s);
      return;
    }
    s.envoi = true;
    setAttente(s.file.length + lot.length);
    const { wav, duree } = assembler(lot);
    const contexte = s.langue === "kab" ? undefined : finDuTexte(s.dicte);
    dicteeApi
      .transcrire(wav, Math.min(max, duree), s.langue, contexte)
      .then(({ texte, langue: reconnue }) => {
        if (session.current !== s) return; // dictée annulée entre-temps : réponse ignorée
        s.envoi = false;
        if (texte && RECONNUES.includes(reconnue)) {
          s.reconnue ??= reconnue;
          // Langue reconnue sur le premier texte : imposée aux morceaux suivants (plus de détection).
          if (s.langue === "auto") s.langue = reconnue as LangueDictee;
        }
        lot.forEach((m, k) => s.recus.set(m.numero, k === 0 ? texte : ""));
        if (ecrire(s)) envoyer(s);
      })
      .catch((err) => {
        if (session.current === s) abandonner(errorMessage(err));
      });
  }

  /** Écrit dans le champ les textes reçus, dans l'ordre de la parole. Faux si le champ est plein (dictée arrêtée). */
  function ecrire(s: Session): boolean {
    while (s.recus.has(s.prochain)) {
      const texte = s.recus.get(s.prochain) ?? "";
      s.recus.delete(s.prochain);
      s.prochain += 1;
      if (!texte) continue;
      s.dicte = `${s.dicte} ${texte}`.trim().slice(-1000);
      const avant = valeur.current;
      const apres = avant.trim() ? `${avant.trimEnd()} ${texte}` : texte;
      const plein = maxLength !== undefined && maxLength >= 0 && apres.length > maxLength;
      valeur.current = plein ? apres.slice(0, maxLength) : apres;
      rappel.current(valeur.current);
      if (plein) {
        abandonner(t("s3.dic.full"));
        return false;
      }
    }
    return true;
  }

  /** Tout est transcrit : traduction proposée, ou message si rien n'a été reconnu. */
  function terminer(s: Session) {
    session.current = null;
    setPhase("repos");
    const reconnue = s.reconnue;
    if (reconnue) setProposition({ langue: reconnue, source: s.champVide ? sourceTraduction(reconnue) : "auto" });
    else setErreur(t("s3.dic.nothing"));
  }

  /** Arrêt du micro (bouton ou durée atteinte) : le dernier morceau part aussitôt, puis « Je termine… ». */
  function arreter() {
    arreterMinuteur();
    const s = session.current;
    const enregistreur = micro.current;
    micro.current = null;
    if (!s || !enregistreur) return;
    s.arretee = true;
    enregistreur.terminer();
    if (session.current !== s) return;
    if (s.envoi || s.file.length) setPhase("fin");
    else terminer(s);
  }

  /** Erreur ou annulation : micro coupé, morceaux restants abandonnés ; le texte déjà écrit reste. */
  function abandonner(message: string | null) {
    arreterMinuteur();
    micro.current?.annuler();
    micro.current = null;
    session.current = null; // réponses encore attendues : ignorées
    setPhase("repos");
    setAttente(0);
    setErreur(message);
  }

  async function traduireVers(cible: LangueTraduction) {
    if (!proposition) return;
    const avant = valeur.current;
    setErreur(null);
    setTraduction(true);
    try {
      const r = await traduire(avant, cible, proposition.source);
      onChange(r.texte);
      setAnnulation({ avant, apres: r.texte });
      setProposition(null);
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setTraduction(false);
    }
  }

  function annulerTraduction() {
    if (annulation) onChange(annulation.avant);
    setAnnulation(null);
  }

  const ecoute = phase === "ecoute";
  const occupe = phase !== "repos";
  const traduisible = (etatTraduction.data?.disponible ?? false) && !!proposition && !!value.trim() && !occupe;
  // Darija : seulement vers le français (le traducteur la lit comme de l'arabe : « vers l'arabe » ne changerait rien).
  const cibles = (["fr", "ar"] as LangueTraduction[]).filter(
    (l) => l !== proposition?.langue && !(proposition?.langue === "arq" && l === "ar"),
  );
  const annulable = !!annulation && annulation.apres === value;
  let libelle = t("s3.dic.start");
  if (ecoute) libelle = t("s3.dic.stop", { s: Math.max(0, max - secondes) });
  else if (phase === "fin") libelle = attente > 1 ? t("s3.dic.finishingN", { n: attente }) : t("s3.dic.finishing");

  return (
    <div className="dictable">
      {/* dir="auto" : un texte dicté en arabe s'écrit de droite à gauche, même dans l'interface en français. */}
      <textarea dir="auto" {...rest} maxLength={maxLength} className={className} value={value} onChange={(e) => onChange(e.target.value)} />
      {/* Sans moteur de dictée installé, le champ reste un simple champ de texte (rien n'est affiché). */}
      {(disponible || occupe || erreur || annulable) && (
        <div className="dictable__bar">
          <button
            type="button"
            className={`dictable__btn${ecoute ? " is-recording" : ""}`}
            disabled={!disponible || traduction || phase === "ouverture" || phase === "fin"}
            title={t("s3.dic.limit")}
            onClick={() => (ecoute ? arreter() : void demarrer())}
          >
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
            </svg>
            {libelle}
          </button>
          {ecoute && (
            <span className="dictable__etat" aria-live="polite">
              {t("s3.dic.listening")}
            </span>
          )}
          {phase === "fin" && (
            <button type="button" className="dictable__btn" onClick={() => abandonner(null)}>
              {t("s3.dic.cancel")}
            </button>
          )}
          {disponible && (
            <button
              type="button"
              className="dictable__btn dictable__langue"
              disabled={occupe || possibles.length < 2}
              title={
                etat.data?.darija
                  ? t("s3.dic.languageDz", { kab: etat.data?.kabyle ? t("s3.dic.kabOption") : "" })
                  : etat.data?.kabyle
                    ? t("s3.dic.languageKab")
                    : t("s3.dic.language")
              }
              aria-label={`${t("s3.dic.language")} : ${
                langueEffective === "ar" ? "العربية" : langueEffective === "fr" ? "français" : langueEffective === "en" ? "English" : langueEffective === "kab" ? t("s3.dic.kab") : langueEffective === "arq" ? t("s3.dic.darija") : "auto"
              }`}
              onClick={changerLangue}
            >
              {ETIQUETTE[langueEffective]}
            </button>
          )}
          {traduisible &&
            cibles.map((cible) => (
              <button key={cible} type="button" className="dictable__btn" disabled={traduction} onClick={() => void traduireVers(cible)}>
                {traduction ? t("s3.tr.working") : t("s3.tr.translateTo", { l: t(`s3.tr.lang.${cible}`) })}
              </button>
            ))}
          {annulable && (
            <button type="button" className="dictable__btn" title={t("s3.tr.note")} onClick={annulerTraduction}>
              {t("s3.dic.undoTranslate")}
            </button>
          )}
          {erreur && <span className="dictable__error">{erreur}</span>}
        </div>
      )}
    </div>
  );
}
