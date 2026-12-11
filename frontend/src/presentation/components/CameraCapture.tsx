// Prise de photo avec la caméra de l'appareil (webcam du PC ou caméra du téléphone).

import { useEffect, useRef, useState } from "react";
import { useI18n } from "../../application/i18n";
import "./CameraCapture.css";

type Facing = "environment" | "user";
type Shot = { url: string; blob: Blob };

const MAX_SIDE = 1920; // suffisant pour un signalement, et la photo reste légère
const JPEG_QUALITY = 0.85;

export default function CameraCapture({ onCapture, onClose }: { onCapture: (file: File) => void; onClose: () => void }) {
  const { t } = useI18n();
  const videoRef = useRef<HTMLVideoElement>(null);
  const [facing, setFacing] = useState<Facing>("environment");
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [cameras, setCameras] = useState(0);
  const [shot, setShot] = useState<Shot | null>(null);

  // Ouvre (ou rouvre, après un changement de caméra) le flux vidéo ; il est coupé à la fermeture.
  useEffect(() => {
    let stream: MediaStream | null = null;
    let alive = true;
    navigator.mediaDevices
      .getUserMedia({ video: { facingMode: facing, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false })
      .then(async (s) => {
        if (!alive) {
          s.getTracks().forEach((track) => track.stop());
          return;
        }
        stream = s;
        if (videoRef.current) {
          videoRef.current.srcObject = s;
          await videoRef.current.play().catch(() => undefined);
        }
        setReady(true);
        const devices = await navigator.mediaDevices.enumerateDevices();
        if (alive) setCameras(devices.filter((d) => d.kind === "videoinput").length);
      })
      .catch((err: unknown) => {
        if (!alive) return;
        const name = err instanceof DOMException ? err.name : "";
        if (name === "NotAllowedError" || name === "SecurityError") setError(t("camera.denied"));
        else if (name === "NotFoundError" || name === "OverconstrainedError") setError(t("camera.unavailable"));
        else setError(t("camera.error"));
      });
    return () => {
      alive = false;
      stream?.getTracks().forEach((track) => track.stop());
    };
  }, [facing, t]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  useEffect(() => {
    return () => {
      if (shot) URL.revokeObjectURL(shot.url);
    };
  }, [shot]);

  function capture() {
    const video = videoRef.current;
    if (!video || !video.videoWidth) return;
    const scale = Math.min(1, MAX_SIDE / Math.max(video.videoWidth, video.videoHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    canvas.getContext("2d")?.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (blob) setShot({ url: URL.createObjectURL(blob), blob });
      },
      "image/jpeg",
      JPEG_QUALITY,
    );
  }

  function use() {
    if (!shot) return;
    const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-");
    onCapture(new File([shot.blob], `photo-${stamp}.jpg`, { type: "image/jpeg" }));
  }

  return (
    <div className="camera-overlay" onClick={onClose}>
      <div className="camera" role="dialog" aria-modal="true" aria-label={t("camera.title")} onClick={(e) => e.stopPropagation()}>
        <div className="camera__stage">
          {/* La vidéo reste montée pendant l'aperçu, pour reprendre une photo sans rouvrir la caméra. */}
          <video
            ref={videoRef}
            className={facing === "user" ? "is-mirrored" : ""}
            playsInline
            muted
            hidden={!!shot || !!error}
          />
          {shot && <img src={shot.url} alt={t("submit.photoAlt")} />}
          {!ready && !error && !shot && <p className="camera__status">{t("camera.starting")}</p>}
          {error && <p className="camera__status is-error">{error}</p>}
        </div>

        <div className="camera__bar">
          <button type="button" className="camera__btn" onClick={onClose}>
            {t("camera.cancel")}
          </button>

          {shot ? (
            <>
              <button type="button" className="camera__btn" onClick={() => setShot(null)}>
                {t("camera.retake")}
              </button>
              <button type="button" className="camera__btn is-primary" onClick={use}>
                {t("camera.use")}
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                className="camera__shutter"
                onClick={capture}
                disabled={!ready}
                aria-label={t("camera.capture")}
                title={t("camera.capture")}
              />
              {cameras > 1 ? (
                <button
                  type="button"
                  className="camera__btn"
                  onClick={() => {
                    setReady(false);
                    setError(null);
                    setFacing((f) => (f === "environment" ? "user" : "environment"));
                  }}
                >
                  {t("camera.switch")}
                </button>
              ) : (
                <span className="camera__spacer" aria-hidden="true" />
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
