import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { useReferentiel, useTerritoires } from "../../../application/orsec";
import { envoyerSignalement } from "../../../application/fileSignalements";
import { errorMessage } from "../../../application/useAsync";
import { PHOTO_MAX_MB, PHOTO_TYPES, type SourcePosition } from "../../../domain/signalement";
import CameraCapture from "../../components/CameraCapture";
import { canUseLiveCamera } from "../../device";
import TexteDictable from "../../components/TexteDictable";
import { lireBrouillon, effacerBrouillon, garderBrouillon, reduirePhoto } from "./brouillonSignalement";
import "./SubmitAlertPage.css";
import "./ReportFormPage.css";

type Gps = { state: "idle" | "locating" | "ok" | "manual"; accuracy?: number };

/** Décision 6 du 19/12 : sans photo, 10 caractères au moins (comme le serveur). */
const DESCRIPTION_MIN = 10;

export default function ReportFormPage() {
  const navigate = useNavigate();
  const { t } = useI18n();
  const { user } = useAuth();
  const referentiel = useReferentiel();
  const communes = useTerritoires("commune");
  const wilayas = useTerritoires("wilaya");

  // Pas de choix d'organisme : la plateforme envoie le signalement aux modules prévus pour ce type (OC-04).
  // Suite 10, tâche 74 (revue IHM) : un brouillon est gardé sur le téléphone pendant la saisie (réseau faible, page
  // fermée par erreur) et repris à l'ouverture ; il est effacé une fois le signalement envoyé.
  const [form, setForm] = useState(() => ({
    categorie: "",
    description: "",
    commune_id: user?.territoire_niveau === "commune" && user.territoire_id ? String(user.territoire_id) : "",
    wilaya_id: "",
    adresse: "",
    latitude: "",
    longitude: "",
    nombre_personnes: "0",
    ...lireBrouillon(),
  }));
  const [brouillonRepris] = useState(() => lireBrouillon() !== null);
  const [source, setSource] = useState<SourcePosition>("manuelle");
  const [gps, setGps] = useState<Gps>({ state: "idle" });
  const [photo, setPhoto] = useState<File | null>(null);
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const [photoError, setPhotoError] = useState<string | null>(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const captureInputRef = useRef<HTMLInputElement>(null);
  const latitudeRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    return () => {
      if (photoPreview) URL.revokeObjectURL(photoPreview);
    };
  }, [photoPreview]);

  function update<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((prev) => {
      const suivant = { ...prev, [key]: value };
      garderBrouillon(suivant);
      return suivant;
    });
  }

  // Suite 10, tâche 74 : la position est demandée dès l'ouverture (le citoyen ne connaît pas ses coordonnées), sauf si
  // un brouillon en a déjà une.
  useEffect(() => {
    if (!form.latitude) locate();
    // Une seule fois, à l'ouverture.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /** Photo choisie ou prise avec la caméra : vérifiée ici pour un retour immédiat, le serveur refait le contrôle. */
  function acceptPhoto(file: File): boolean {
    if (!PHOTO_TYPES.includes(file.type)) {
      setPhotoError(t("report.photoType"));
      return false;
    }
    if (file.size > PHOTO_MAX_MB * 1024 * 1024) {
      setPhotoError(t("report.photoSize"));
      return false;
    }
    setPhotoError(null);
    setPhoto(file);
    setPhotoPreview(URL.createObjectURL(file));
    return true;
  }

  // Suite 10, tâche 74 : une photo de la galerie (ou de l'appareil photo du système) est réduite avant l'envoi, comme
  // celle de la caméra intégrée : plus légère sur un réseau faible.
  async function handlePhoto(e: ChangeEvent<HTMLInputElement>) {
    const input = e.target;
    const file = input.files?.[0];
    if (!file) return;
    if (!acceptPhoto(await reduirePhoto(file))) input.value = "";
  }

  // Caméra dans la page si possible ; sinon (téléphone en http), l'appareil photo du système.
  function takePhoto() {
    if (canUseLiveCamera()) setCameraOpen(true);
    else captureInputRef.current?.click();
  }

  function clearPhoto() {
    setPhoto(null);
    setPhotoPreview(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  // GPS du téléphone ; en cas d'échec, la commune et le lieu décrit suffisent (les coordonnées restent possibles à la
  // main, repliées) : on ne demande plus au citoyen de taper latitude et longitude.
  function locate() {
    const fallBackToManual = () => {
      setGps({ state: "manual" });
      setSource("manuelle");
    };
    if (!("geolocation" in navigator)) {
      fallBackToManual();
      return;
    }
    setGps({ state: "locating" });
    navigator.geolocation.getCurrentPosition(
      (position) => {
        update("latitude", position.coords.latitude.toFixed(6));
        update("longitude", position.coords.longitude.toFixed(6));
        setSource("gps");
        setGps({ state: "ok", accuracy: Math.round(position.coords.accuracy) });
      },
      fallBackToManual,
      { enableHighAccuracy: true, timeout: 10000 },
    );
  }

  function editCoordinate(key: "latitude" | "longitude", value: string) {
    update(key, value);
    // Une correction à la main transforme la position en saisie manuelle.
    setSource("manuelle");
    if (gps.state === "ok") setGps({ state: "idle" });
  }

  function clearPosition() {
    update("latitude", "");
    update("longitude", "");
    setSource("manuelle");
    setGps({ state: "idle" });
  }

  const communeChoisie = communes.data?.find((c) => String(c.id) === form.commune_id);
  const wilayaId = form.wilaya_id || (communeChoisie?.parent_id ? String(communeChoisie.parent_id) : "");
  const wilayasAvecCommunes = wilayas.data?.filter((w) => communes.data?.some((c) => c.parent_id === w.id)) ?? [];
  const communesDeLaWilaya = communes.data?.filter((c) => !wilayaId || String(c.parent_id) === wilayaId) ?? [];

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!form.categorie) return;
    const hasPosition = form.latitude.trim() !== "" && form.longitude.trim() !== "";
    // Décision 6 du 19/12 : la commune reste obligatoire ; la description aussi, sauf avec une photo.
    if (!form.commune_id) {
      setError(t("report.needCommune"));
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    if (!photo && form.description.trim().length < DESCRIPTION_MIN) {
      setError(t("report.needDescription"));
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    setError(null);
    setPending(true);
    try {
      // Suite 11, tâche 86 : sans réseau, le signalement entre dans la file et partira seul au retour du réseau.
      const resultat = await envoyerSignalement({
        categorie: form.categorie,
        description: form.description.trim(),
        commune_id: form.commune_id ? Number(form.commune_id) : undefined,
        adresse: form.adresse.trim() || undefined,
        latitude: hasPosition ? Number(form.latitude) : undefined,
        longitude: hasPosition ? Number(form.longitude) : undefined,
        source_position: hasPosition ? source : undefined,
        nombre_personnes: Number(form.nombre_personnes) || 0,
        photo,
      }, user?.id ?? 0);
      effacerBrouillon();
      if ("differe" in resultat) navigate("/mes-signalements", { replace: true, state: { enFile: true } });
      else navigate(`/mes-signalements/${resultat.cree.id}`, { replace: true, state: { created: resultat.cree.reference } });
    } catch (err) {
      setError(errorMessage(err));
      window.scrollTo({ top: 0, behavior: "smooth" });
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="submit-alert-page">
      <header className="submit-alert-hero">
        <div className="submit-alert-hero-text">
          <span className="submit-alert-badge">
            <i className="submit-alert-badge-dot" /> {t("submit.badge")}
          </span>
          <p className="submit-alert-eyebrow">{t("submit.eyebrow")}</p>
          <h1>{t("submit.title")}</h1>
          <p className="submit-alert-lead">{t("report.lead")}</p>
        </div>
        <span className="submit-alert-hero-icon" aria-hidden="true">!</span>
      </header>

      <form className="submit-alert-form" onSubmit={handleSubmit}>
        {/* Suite 10, tâche 74 : un signalement ne remplace pas l'appel aux secours. */}
        <p className="report-urgence">
          <strong>{t("report.urgence")}</strong>{" "}
          <a href="tel:14" className="report-urgence__appel">
            {t("report.urgenceAppel")}
          </a>
        </p>
        {brouillonRepris && <p className="report-hint" role="status">{t("report.brouillonRepris")}</p>}
        {error && (
          <p className="report-alert" role="alert">
            {error} <span className="report-hint">{t("report.brouillonGarde")}</span>
          </p>
        )}

        <section className="submit-alert-section">
          <div className="submit-alert-section-head">
            <span className="submit-alert-step">01</span>
            <div className="submit-alert-section-title">
              <h2>{t("submit.section1")}</h2>
              <p>{t("report.section1Lead")}</p>
            </div>
          </div>

          <div className="submit-alert-grid">
            <div className="submit-alert-field">
              <label htmlFor="report-category">
                {t("report.category")} <span className="submit-alert-req">*</span>
              </label>
              <select
                id="report-category"
                required
                value={form.categorie}
                onChange={(e) => update("categorie", e.target.value)}
              >
                <option value="">{t("report.categoryPlaceholder")}</option>
                {referentiel.data?.types.map((type) => (
                  <optgroup key={type.code} label={type.libelle}>
                    {type.evenements.map((ev) => (
                      <option key={ev.code} value={ev.code}>
                        {ev.libelle}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </div>

            <div className="submit-alert-field">
              <label htmlFor="report-people">{t("report.people")}</label>
              <input
                id="report-people"
                type="number"
                min={0}
                max={100000}
                inputMode="numeric"
                value={form.nombre_personnes}
                onChange={(e) => update("nombre_personnes", e.target.value)}
                aria-describedby="report-people-hint"
              />
              <span className="report-hint" id="report-people-hint">
                {t("report.peopleHint")}
              </span>
            </div>
          </div>


        </section>

        <section className="submit-alert-section">
          <div className="submit-alert-section-head">
            <span className="submit-alert-step">02</span>
            <div className="submit-alert-section-title">
              <h2>{t("submit.section2")}</h2>
              <p>{t("submit.section2Lead")}</p>
            </div>
          </div>

          <div className="submit-alert-grid">
            <div className="submit-alert-field">
              <label htmlFor="report-wilaya">{t("submit.wilaya")}</label>
              <select
                id="report-wilaya"
                value={wilayaId}
                onChange={(e) => {
                  update("wilaya_id", e.target.value);
                  update("commune_id", "");
                }}
              >
                <option value="">{t("submit.wilayaPlaceholder")}</option>
                {wilayasAvecCommunes.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.nom}
                  </option>
                ))}
              </select>
            </div>

            <div className="submit-alert-field">
              <label htmlFor="report-commune">
                {t("submit.commune")} <span className="submit-alert-req">*</span>
              </label>
              <select
                id="report-commune"
                required
                value={form.commune_id}
                onChange={(e) => update("commune_id", e.target.value)}
                aria-describedby="report-commune-hint"
              >
                <option value="">{t("report.communePlaceholder")}</option>
                {communesDeLaWilaya.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nom}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <span className="report-hint" id="report-commune-hint">
            {t("report.communeHint")}
          </span>

          <div className="submit-alert-field">
            <label htmlFor="report-address">{t("submit.location")}</label>
            <input
              id="report-address"
              maxLength={200}
              placeholder={t("submit.locationPlaceholder")}
              value={form.adresse}
              onChange={(e) => update("adresse", e.target.value)}
            />
          </div>

          <div className="submit-alert-position">
            <div className="submit-alert-position-head">
              <div>
                <p className="submit-alert-sublabel">{t("submit.gps")}</p>
                <p className="submit-alert-sublabel-hint">{t("submit.gpsHint")}</p>
              </div>
              <button type="button" className="submit-alert-locate" onClick={locate} disabled={gps.state === "locating"}>
                <span aria-hidden="true">◎</span>
                {gps.state === "locating" ? t("submit.locating") : t("submit.useLocation")}
              </button>
            </div>

            {gps.state === "ok" && (
              <p className="report-gps is-ok" role="status">
                {t("report.gpsOk", { m: gps.accuracy ?? 0 })}
              </p>
            )}
            {gps.state === "manual" && (
              <p className="report-gps is-manual" role="status">
                {t("report.gpsManual")}
              </p>
            )}

            <details className="report-coordonnees" open={gps.state === "ok" || source === "manuelle" && form.latitude !== ""}>
            <summary>{t("report.coordonnees")}</summary>
            <div className="submit-alert-grid">
              <div className="submit-alert-field">
                <label htmlFor="report-latitude">{t("submit.latitude")}</label>
                <input
                  ref={latitudeRef}
                  id="report-latitude"
                  type="number"
                  step="any"
                  min={-90}
                  max={90}
                  inputMode="decimal"
                  required={form.longitude !== ""}
                  placeholder={t("submit.latitudePlaceholder")}
                  value={form.latitude}
                  onChange={(e) => editCoordinate("latitude", e.target.value)}
                />
              </div>
              <div className="submit-alert-field">
                <label htmlFor="report-longitude">{t("submit.longitude")}</label>
                <input
                  id="report-longitude"
                  type="number"
                  step="any"
                  min={-180}
                  max={180}
                  inputMode="decimal"
                  required={form.latitude !== ""}
                  placeholder={t("submit.longitudePlaceholder")}
                  value={form.longitude}
                  onChange={(e) => editCoordinate("longitude", e.target.value)}
                />
              </div>
            </div>
            </details>
            {(form.latitude || form.longitude) && (
              <button type="button" className="report-link" onClick={clearPosition}>
                {t("report.gpsClear")}
              </button>
            )}
          </div>
        </section>

        <section className="submit-alert-section">
          <div className="submit-alert-section-head">
            <span className="submit-alert-step">03</span>
            <div className="submit-alert-section-title">
              <h2>{t("submit.section3")}</h2>
              <p>{t("submit.section3Lead")}</p>
            </div>
          </div>

          <div className="submit-alert-field">
            <label htmlFor="report-description">
              {t("submit.description")} {!photo && <span className="submit-alert-req">*</span>}
            </label>
            <span className="report-hint">{t(photo ? "report.descriptionAvecPhoto" : "report.descriptionSansPhoto")}</span>
            <TexteDictable
              id="report-description"
              className=""
              required={!photo}
              minLength={photo ? undefined : DESCRIPTION_MIN}
              maxLength={2000}
              rows={5}
              placeholder={t("submit.descriptionPlaceholder")}
              value={form.description}
              onChange={(v) => update("description", v)}
            />
          </div>

          <div className="submit-alert-field">
            <label htmlFor="report-photo">{t("submit.photo")}</label>
          </div>

          <div className="submit-alert-field">
            {photoPreview ? (
              <div className="submit-alert-photo">
                <img src={photoPreview} alt={t("submit.photoAlt")} />
                <div className="submit-alert-photo-bar">
                  <span className="submit-alert-photo-name">{photo?.name}</span>
                  <button type="button" className="submit-alert-photo-remove" onClick={clearPhoto}>
                    {t("submit.remove")}
                  </button>
                </div>
              </div>
            ) : (
              <div className="report-photo-pick">
                <button type="button" className="report-camera-btn" onClick={takePhoto}>
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z" />
                    <circle cx="12" cy="13.5" r="3.5" />
                  </svg>
                  <span>{t("camera.title")}</span>
                </button>
                <label className="submit-alert-upload" htmlFor="report-photo">
                  <span className="submit-alert-upload-icon" aria-hidden="true">⬆</span>
                  <span className="submit-alert-upload-title">{t("submit.upload")}</span>
                  <span className="submit-alert-upload-hint">{t("submit.uploadHint")}</span>
                  <input
                    ref={fileInputRef}
                    id="report-photo"
                    className="submit-alert-file-input"
                    type="file"
                    accept={PHOTO_TYPES.join(",")}
                    onChange={handlePhoto}
                  />
                </label>
                <input
                  ref={captureInputRef}
                  className="submit-alert-file-input"
                  type="file"
                  accept="image/*"
                  capture="environment"
                  tabIndex={-1}
                  aria-hidden="true"
                  onChange={handlePhoto}
                />
              </div>
            )}
            {cameraOpen && (
              <CameraCapture
                onClose={() => setCameraOpen(false)}
                onCapture={async (file) => {
                  // Suite 11, tâche 86 : photo réduite avant l'envoi ou la mise en file.
                  if (acceptPhoto(await reduirePhoto(file))) setCameraOpen(false);
                }}
              />
            )}
            {photoError && (
              <p className="report-gps is-manual" role="alert">
                {photoError}
              </p>
            )}
          </div>
        </section>

        <div className="submit-alert-actions">
          <p className="submit-alert-note">
            <span className="submit-alert-req">*</span> {t("submit.required")}
          </p>
          <div className="submit-alert-buttons">
            <button type="button" className="submit-alert-cancel" onClick={() => navigate(-1)}>
              {t("submit.cancel")}
            </button>
            <button type="submit" className="submit-alert-primary" disabled={pending}>
              {pending ? t("report.sending") : t("submit.send")}
            </button>
          </div>
        </div>
      </form>
    </main>
  );
}
