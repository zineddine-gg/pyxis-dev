"""Tâche 62 : entraîner Whisper sur la darija algérienne, pour la dictée de CADM (langue « DZ » à l'écran).

À lancer par le chef de projet sur le serveur de la faculté (carte NVIDIA de 24 Go). Trois commandes :

    verifier   contrôle les données (format, fichiers, durées, locuteurs) et montre le découpage
               entraînement / évaluation ; ne demande ni torch ni carte graphique ;
    entrainer  affine Whisper sur la partie « entraînement », mesure le taux d'erreur par mot sur la partie
               « évaluation » avant et après, puis écrit le modèle au format de la dictée (faster-whisper) ;
    evaluer    mesure un modèle déjà installé (dossier faster-whisper), tel que CADM l'utilise, sur la partie
               « évaluation » ; ne demande pas torch.

Environnement à part (torch et transformers ne sont pas dans l'API) :

    cd /opt/cadm/backend
    python3 -m venv /opt/cadm/venv-darija
    /opt/cadm/venv-darija/bin/pip install -r requirements.txt -r requirements-dictee.txt \\
        -r requirements-entrainement-darija.txt
    /opt/cadm/venv-darija/bin/python scripts/entrainer_darija.py verifier --donnees /srv/cadm-darija
    /opt/cadm/venv-darija/bin/python scripts/entrainer_darija.py entrainer --donnees /srv/cadm-darija
    .venv/bin/python scripts/entrainer_darija.py evaluer --donnees /srv/cadm-darija --modele modeles/whisper-darija

Format des données (dossier donné par --donnees, HORS du dépôt : des voix sont des données personnelles, loi 18-07) :

    /srv/cadm-darija/
      transcriptions.csv      UTF-8, séparateur « , », première ligne : fichier,texte[,locuteur][,partie]
      audio/0001.wav ...      un enregistrement par ligne, 30 secondes au plus (fenêtre de Whisper)

- fichier : chemin relatif au dossier (WAV conseillé ; WebM, Ogg ou MP4 si PyAV est installé). Tout est ramené en
  mono 16 kHz, comme dans la dictée.
- texte : ce qui est dit, en darija écrite en lettres arabes (choix de l'application : c'est l'écriture de l'écran
  arabe de CADM), mots français en lettres latines s'ils sont dits en français.
- locuteur : un code par personne (jamais son nom). Conseillé : le découpage garde chaque personne d'un seul côté,
  pour mesurer le modèle sur des voix qu'il n'a jamais entendues.
- partie : « entrainement » ou « evaluation » pour imposer le côté d'une ligne (facultatif).

Découpage (choix de l'application) : sans colonne « partie », environ --evaluation pour cent (10 par défaut) des
locuteurs vont en évaluation, choisis par une empreinte SHA-1 de leur code (le même découpage à chaque lancement) ;
sans colonne « locuteur », la même règle s'applique à chaque fichier.

Taux d'erreur par mot (WER) : mots remplacés + mots ajoutés + mots oubliés, divisés par le nombre de mots attendus,
sur toute la partie « évaluation ». Avant de comparer, les deux textes sont normalisés (choix de l'application) :
voyelles brèves et tatweel retirés, alef (أ إ آ ٱ) ramené à ا, ى à ي, chiffres arabes orientaux en chiffres
occidentaux, ponctuation retirée, lettres latines en minuscules.

Modèle de départ (--modele-depart, voir le rapport de la tâche 62) : openai/whisper-large-v3-turbo par défaut (MIT,
le modèle qui transcrit déjà l'arabe dans CADM). Réglages pour 24 Go : bf16 si la carte le permet (sinon fp16),
recalcul des activations (gradient checkpointing), lots de 8 et accumulation de 2 (16 exemples par pas). En cas de
manque de mémoire : --lot 4 --accumulation 4, ou --geler-encodeur (seul le décodeur apprend).

Avant le vrai calcul, une répétition générale de quelques minutes vérifie l'environnement (bibliothèques, carte,
conversion) : « entrainer --essai 32 --sortie /tmp/darija-essai » (le modèle obtenu ne vaut rien, ne pas l'installer).

Le modèle produit (--sortie, défaut modeles/whisper-darija) est converti avec CTranslate2 en float16 : c'est le
dossier que lit la dictée (DICTEE_MODELE_DARIJA_DIR). Les points d'étape de l'entraînement vont dans --travail
(défaut ~/darija-travail), hors du dépôt. Un rapport (entrainement_darija.json) est écrit dans les deux dossiers :
modèle de départ, heures d'audio, nombre de locuteurs, WER avant et après. Aucun texte ni aucun son n'y est recopié.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DEPOT = BACKEND.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

FREQUENCE = 16000
DUREE_MAX = 30.0  # fenêtre de Whisper
DUREE_MIN = 0.5
TEXTE_MAX = 400  # caractères ; au-delà, la transcription dépasserait la limite de jetons de Whisper (448)
ENTRAINEMENT, EVALUATION = "entrainement", "evaluation"
PARTIES = {ENTRAINEMENT, EVALUATION}
MODELE_DEPART = "openai/whisper-large-v3-turbo"
SORTIE = "modeles/whisper-darija"
RAPPORT = "entrainement_darija.json"
# Whisper n'a pas de jeton pour la darija : le modèle affiné garde celui de l'arabe (comme la dictée, service.py).
LANGUE_WHISPER = "ar"

# ---------------------------------------------------------------------- normalisation et taux d'erreur

VOYELLES_BREVES = re.compile("[\u064b-\u0652\u0670\u0640]")  # tanwin, fatha… soukoun, alef suscrit, tatweel
ALEFS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي"})
CHIFFRES = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def normaliser(texte: str) -> str:
    """Texte comparable pour le taux d'erreur (choix de l'application, voir l'en-tête)."""
    texte = unicodedata.normalize("NFC", texte)
    texte = VOYELLES_BREVES.sub("", texte).translate(ALEFS).translate(CHIFFRES).casefold()
    texte = "".join(" " if unicodedata.category(c)[0] in "PS" else c for c in texte)
    return " ".join(texte.split())


def distance_mots(attendu: list[str], obtenu: list[str]) -> int:
    """Nombre minimal de mots remplacés, ajoutés ou oubliés (distance de Levenshtein sur les mots)."""
    precedente = list(range(len(obtenu) + 1))
    for i, mot in enumerate(attendu, 1):
        courante = [i] + [0] * len(obtenu)
        for j, autre in enumerate(obtenu, 1):
            courante[j] = min(precedente[j] + 1, courante[j - 1] + 1, precedente[j - 1] + (mot != autre))
        precedente = courante
    return precedente[-1]


def taux_erreur_mots(attendus: list[str], obtenus: list[str]) -> float:
    """WER sur un ensemble de phrases : somme des erreurs / somme des mots attendus (textes normalisés)."""
    erreurs = mots = 0
    for attendu, obtenu in zip(attendus, obtenus, strict=True):
        a, o = normaliser(attendu).split(), normaliser(obtenu).split()
        erreurs += distance_mots(a, o)
        mots += len(a)
    return erreurs / mots if mots else 0.0


# ---------------------------------------------------------------------- données


@dataclass
class Exemple:
    fichier: str
    texte: str
    locuteur: str
    partie: str
    duree: float = 0.0


@dataclass
class Bilan:
    exemples: list[Exemple] = field(default_factory=list)
    refus: list[str] = field(default_factory=list)

    def partie(self, nom: str) -> list[Exemple]:
        return [e for e in self.exemples if e.partie == nom]

    def resume(self) -> dict:
        def stats(liste: list[Exemple]) -> dict:
            return {"enregistrements": len(liste), "heures": round(sum(e.duree for e in liste) / 3600, 2),
                    "locuteurs": len({e.locuteur for e in liste})}

        return {ENTRAINEMENT: stats(self.partie(ENTRAINEMENT)), EVALUATION: stats(self.partie(EVALUATION)),
                "refuses": len(self.refus)}


class DonneesInvalides(Exception):
    pass


def dans_le_depot(dossier: Path) -> bool:
    """Le dossier est-il dans le dépôt git de CADM ? Des voix n'y ont pas leur place (elles finiraient sur GitHub)."""
    try:
        dossier.resolve().relative_to(DEPOT.resolve())
        return True
    except ValueError:
        return False


def cote(cle: str, pourcentage: float) -> str:
    """Côté d'une clé (locuteur ou fichier) : même résultat à chaque lancement, sur toute machine."""
    valeur = int(hashlib.sha1(cle.encode("utf-8")).hexdigest()[:8], 16) % 10000
    return EVALUATION if valeur < pourcentage * 100 else ENTRAINEMENT


def decoder_audio(chemin: Path):
    """Échantillons mono 16 kHz en float32, avec le décodeur de la dictée (le même traitement qu'à l'usage)."""
    from app.modules.dictee.service import decoder

    return decoder(chemin.read_bytes())


def lire_donnees(dossier: Path, pourcentage: float = 10.0, mesurer: bool = True) -> Bilan:
    """Lit transcriptions.csv, contrôle chaque ligne et découpe. Une ligne fautive est refusée avec sa raison (numéro
    de ligne seulement, jamais son texte) ; le reste est gardé."""
    if dans_le_depot(dossier):
        raise DonneesInvalides(
            f"{dossier} est dans le dépôt de CADM : placez les enregistrements ailleurs (ex. /srv/cadm-darija), "
            "des voix ne doivent jamais partir sur GitHub."
        )
    table = dossier / "transcriptions.csv"
    if not table.is_file():
        raise DonneesInvalides(f"{table} absent (colonnes : fichier,texte[,locuteur][,partie]).")
    bilan, vus = Bilan(), set()
    with table.open(encoding="utf-8-sig", newline="") as f:
        lecteur = csv.DictReader(f)
        colonnes = {c.strip() for c in (lecteur.fieldnames or [])}
        if not {"fichier", "texte"} <= colonnes:
            raise DonneesInvalides(
                "transcriptions.csv : la première ligne doit nommer au moins les colonnes fichier et texte."
            )
        for numero, ligne in enumerate(lecteur, 2):
            ligne = {(k or "").strip(): (v or "").strip() for k, v in ligne.items()}
            fichier, texte = ligne.get("fichier", ""), " ".join(ligne.get("texte", "").split())
            locuteur, partie = ligne.get("locuteur", ""), ligne.get("partie", "")
            raison = None
            chemin = (dossier / fichier).resolve()
            if not fichier or not texte:
                raison = "fichier ou texte vide"
            elif dossier.resolve() not in chemin.parents:
                raison = "fichier hors du dossier des données"
            elif not chemin.is_file():
                raison = "fichier introuvable"
            elif str(chemin) in vus:
                raison = "fichier en double"
            elif len(texte) > TEXTE_MAX:
                raison = f"texte de plus de {TEXTE_MAX} caractères (découpez l'enregistrement)"
            elif partie and partie not in PARTIES:
                raison = "partie inconnue (entrainement ou evaluation)"
            duree = 0.0
            if raison is None and mesurer:
                try:
                    duree = len(decoder_audio(chemin)) / FREQUENCE
                except Exception:
                    raison = "audio illisible"
                else:
                    if duree < DUREE_MIN:
                        raison = f"audio de moins de {DUREE_MIN} s"
                    elif duree > DUREE_MAX:
                        raison = f"audio de plus de {DUREE_MAX:.0f} s (fenêtre de Whisper)"
            if raison:
                bilan.refus.append(f"ligne {numero} : {raison}")
                continue
            vus.add(str(chemin))
            partie = partie or cote(locuteur or fichier, pourcentage)
            bilan.exemples.append(Exemple(fichier, texte, locuteur, partie, round(duree, 2)))
    if not bilan.partie(ENTRAINEMENT) or not bilan.partie(EVALUATION):
        raise DonneesInvalides(
            "Il faut des enregistrements des deux côtés (entraînement et évaluation) : ajoutez des locuteurs, "
            "ou une colonne « partie »."
        )
    croises = {e.locuteur for e in bilan.partie(ENTRAINEMENT) if e.locuteur} & {
        e.locuteur for e in bilan.partie(EVALUATION) if e.locuteur
    }
    if croises:
        bilan.refus.append(
            f"{len(croises)} locuteur(s) des deux côtés (colonne « partie ») : le WER sera trop optimiste."
        )
    return bilan


def afficher(bilan: Bilan, sortie=sys.stdout) -> None:
    r = bilan.resume()
    for nom in (ENTRAINEMENT, EVALUATION):
        s = r[nom]
        print(f"{nom:13} {s['enregistrements']:6} enregistrements  {s['heures']:7.2f} h  {s['locuteurs']:4} locuteurs",
              file=sortie)
    for refus in bilan.refus:
        print(f"refusé ou à revoir : {refus}", file=sortie)


# ---------------------------------------------------------------------- évaluation d'un modèle installé


def evaluer_installe(dossier_modele: Path, donnees: Path, bilan: Bilan, materiel: str = "auto") -> float:
    """WER du modèle faster-whisper tel que la dictée l'utilise (langue arabe, recherche simple, filtre des silences)."""
    from faster_whisper import WhisperModel

    if not (dossier_modele / "model.bin").is_file():
        raise DonneesInvalides(f"{dossier_modele} : pas de model.bin (modèle non installé).")
    appareil = "cuda" if materiel == "cuda" else "cpu"
    if materiel == "auto":
        try:
            import ctranslate2

            appareil = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        except Exception:
            appareil = "cpu"
    moteur = WhisperModel(str(dossier_modele), device=appareil,
                          compute_type="float16" if appareil == "cuda" else "int8", local_files_only=True)
    attendus, obtenus = [], []
    for exemple in bilan.partie(EVALUATION):
        audio = decoder_audio(donnees / exemple.fichier)
        segments, _ = moteur.transcribe(audio, language=LANGUE_WHISPER, beam_size=1, vad_filter=True,
                                        without_timestamps=True)
        attendus.append(exemple.texte)
        obtenus.append(" ".join(s.text.strip() for s in segments))
    return taux_erreur_mots(attendus, obtenus)


# ---------------------------------------------------------------------- entraînement (torch, transformers)


def entrainer(args, bilan: Bilan) -> dict:
    """Affinage complet de Whisper (Seq2SeqTrainer), WER avant et après, conversion en faster-whisper."""
    import numpy as np
    import torch
    from transformers import (
        EarlyStoppingCallback,
        Seq2SeqTrainer,
        Seq2SeqTrainingArguments,
        WhisperForConditionalGeneration,
        WhisperProcessor,
    )

    if not torch.cuda.is_available() and not args.sans_carte:
        raise DonneesInvalides("Aucune carte NVIDIA vue par torch : l'entraînement est prévu pour la carte du serveur "
                               "(--sans-carte pour un essai minuscule sur le processeur).")
    bf16 = torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    fp16 = torch.cuda.is_available() and not bf16
    processeur = WhisperProcessor.from_pretrained(args.modele_depart, language=LANGUE_WHISPER, task="transcribe")
    modele = WhisperForConditionalGeneration.from_pretrained(args.modele_depart)
    modele.generation_config.language = LANGUE_WHISPER
    modele.generation_config.task = "transcribe"
    modele.generation_config.forced_decoder_ids = None
    modele.config.use_cache = False  # incompatible avec le recalcul des activations
    if args.geler_encodeur:
        modele.freeze_encoder()

    class Jeu(torch.utils.data.Dataset):
        def __init__(self, exemples: list[Exemple]):
            self.exemples = exemples

        def __len__(self):
            return len(self.exemples)

        def __getitem__(self, i):
            e = self.exemples[i]
            audio = decoder_audio(args.donnees / e.fichier)
            caracteristiques = processeur.feature_extractor(audio, sampling_rate=FREQUENCE).input_features[0]
            return {"input_features": caracteristiques, "labels": processeur.tokenizer(e.texte).input_ids}

    def assembler(lot):
        entrees = processeur.feature_extractor.pad([{"input_features": x["input_features"]} for x in lot],
                                                   return_tensors="pt")
        etiquettes = processeur.tokenizer.pad([{"input_ids": x["labels"]} for x in lot], return_tensors="pt")
        labels = etiquettes["input_ids"].masked_fill(etiquettes["attention_mask"].ne(1), -100)
        # Le jeton de départ est ajouté par le modèle lui-même : il est retiré des étiquettes s'il y est.
        if (labels[:, 0] == modele.config.decoder_start_token_id).all():
            labels = labels[:, 1:]
        entrees["labels"] = labels
        return entrees

    def mesures(prediction):
        ids, labels = prediction.predictions, prediction.label_ids
        labels = np.where(labels != -100, labels, processeur.tokenizer.pad_token_id)
        obtenus = processeur.tokenizer.batch_decode(ids, skip_special_tokens=True)
        attendus = processeur.tokenizer.batch_decode(labels, skip_special_tokens=True)
        return {"wer": taux_erreur_mots(attendus, obtenus)}

    entrainement, evaluation = bilan.partie(ENTRAINEMENT), bilan.partie(EVALUATION)
    pas_max, tous = -1, args.evaluer_tous
    if args.essai:  # répétition générale : quelques exemples et 20 pas, pour voir que tout marche avant le vrai calcul
        entrainement, evaluation = entrainement[: args.essai], evaluation[: max(1, args.essai // 2)]
        pas_max, tous = 20, 10
    reglages = Seq2SeqTrainingArguments(
        output_dir=str(args.travail),
        per_device_train_batch_size=args.lot,
        per_device_eval_batch_size=args.lot,
        gradient_accumulation_steps=args.accumulation,
        learning_rate=args.taux,
        warmup_steps=args.echauffement,
        num_train_epochs=args.epoques,
        max_steps=pas_max,
        gradient_checkpointing=True,
        bf16=bf16,
        fp16=fp16,
        eval_strategy="steps",
        eval_steps=tous,
        save_steps=tous,
        save_total_limit=2,
        logging_steps=25,
        predict_with_generate=True,
        generation_max_length=225,
        load_best_model_at_end=True,
        metric_for_best_model="wer",
        greater_is_better=False,
        report_to=[],
        remove_unused_columns=False,
        dataloader_num_workers=args.fils,
        seed=args.graine,
    )
    entraineur = Seq2SeqTrainer(
        model=modele,
        args=reglages,
        train_dataset=Jeu(entrainement),
        eval_dataset=Jeu(evaluation),
        data_collator=assembler,
        compute_metrics=mesures,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=args.patience)],
    )
    debut = time.time()
    avant = entraineur.evaluate()["eval_wer"]
    print(f"WER du modèle de départ sur l'évaluation : {avant:.3f}")
    entraineur.train()
    apres = entraineur.evaluate()["eval_wer"]
    print(f"WER du modèle affiné sur l'évaluation : {apres:.3f}")
    final = args.travail / "final"
    entraineur.save_model(str(final))
    processeur.save_pretrained(str(final))
    convertir(final, args.sortie)
    return {"wer_avant": round(avant, 4), "wer_apres": round(apres, 4),
            "duree_heures": round((time.time() - debut) / 3600, 2), "bf16": bf16}


def convertir(final: Path, sortie: Path) -> None:
    """Modèle transformers → dossier faster-whisper (CTranslate2, float16) lu par la dictée."""
    from transformers import WhisperTokenizerFast

    if not (final / "tokenizer.json").is_file():  # faster-whisper lit tokenizer.json
        WhisperTokenizerFast.from_pretrained(str(final)).save_pretrained(str(final))
    commande = ["ct2-transformers-converter", "--model", str(final), "--output_dir", str(sortie),
                "--copy_files", "tokenizer.json", "preprocessor_config.json", "--quantization", "float16", "--force"]
    subprocess.run(commande, check=True)


# ---------------------------------------------------------------------- commandes


def lire_arguments(argv: list[str] | None):
    p = argparse.ArgumentParser(description="Entraîner et mesurer Whisper sur la darija algérienne (tâche 62).")
    sous = p.add_subparsers(dest="commande", required=True)
    for nom in ("verifier", "entrainer", "evaluer"):
        c = sous.add_parser(nom)
        c.add_argument("--donnees", type=Path, required=True, help="dossier avec transcriptions.csv (hors du dépôt)")
        c.add_argument("--evaluation", type=float, default=10.0, help="pour cent des locuteurs en évaluation")
        if nom == "entrainer":
            c.add_argument("--modele-depart", default=MODELE_DEPART)
            c.add_argument("--sortie", type=Path, default=BACKEND / SORTIE)
            c.add_argument("--travail", type=Path, default=Path.home() / "darija-travail")
            c.add_argument("--lot", type=int, default=8)
            c.add_argument("--accumulation", type=int, default=2)
            c.add_argument("--taux", type=float, default=1e-5)
            c.add_argument("--echauffement", type=int, default=100)
            c.add_argument("--epoques", type=float, default=5.0)
            c.add_argument("--evaluer-tous", type=int, default=250, help="pas entre deux mesures du WER")
            c.add_argument("--patience", type=int, default=3, help="mesures sans progrès avant l'arrêt")
            c.add_argument("--geler-encodeur", action="store_true")
            c.add_argument("--fils", type=int, default=4, help="processus de lecture de l'audio")
            c.add_argument("--graine", type=int, default=42)
            c.add_argument("--sans-carte", action="store_true")
            c.add_argument("--essai", type=int, default=0,
                           help="répétition générale : N exemples, 20 pas, modèle écrit dans --sortie quand même")
        if nom == "evaluer":
            c.add_argument("--modele", type=Path, default=BACKEND / SORTIE)
            c.add_argument("--materiel", choices=("auto", "cpu", "cuda"), default="auto")
    return p.parse_args(argv)


def ecrire_rapport(dossiers: list[Path], contenu: dict) -> None:
    for dossier in dossiers:
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / RAPPORT).write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = lire_arguments(argv)
    try:
        bilan = lire_donnees(args.donnees, args.evaluation)
        afficher(bilan)
        if args.commande == "verifier":
            return 0
        if args.commande == "evaluer":
            wer = evaluer_installe(args.modele, args.donnees, bilan, args.materiel)
            print(f"WER de {args.modele.name} sur l'évaluation : {wer:.3f}")
            return 0
        if dans_le_depot(args.travail):
            raise DonneesInvalides("--travail est dans le dépôt de CADM : choisissez un dossier hors du dépôt.")
        resultat = entrainer(args, bilan)
        ecrire_rapport([args.sortie, args.travail], {
            "modele_depart": args.modele_depart, "langue_whisper": LANGUE_WHISPER, "donnees": bilan.resume(),
            **resultat, "reglages": {"lot": args.lot, "accumulation": args.accumulation, "taux": args.taux,
                                     "epoques": args.epoques, "geler_encodeur": args.geler_encodeur,
                                     "essai": args.essai},
            "date": time.strftime("%Y-%m-%d"),
        })
        print(f"Modèle écrit dans {args.sortie} : DICTEE_MODELE_DARIJA_DIR={args.sortie} dans backend/.env, "
              "puis sudo systemctl restart cadm-api.")
        return 0
    except DonneesInvalides as exc:
        print(f"Arrêt : {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

