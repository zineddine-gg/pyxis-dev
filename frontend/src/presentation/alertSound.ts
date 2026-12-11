// Sons d'alerte synthétisés avec Web Audio (aucun fichier à charger) : sirène pour un plan qui vous
// concerne, bip court pour le reste. Les navigateurs n'autorisent le son qu'après un clic ou une touche
// sur la page : le contexte audio est débloqué au premier geste de la personne.

let context: AudioContext | null = null;

function audio(): AudioContext | null {
  if (typeof window === "undefined" || !("AudioContext" in window)) return null;
  try {
    context ??= new AudioContext();
  } catch {
    return null;
  }
  return context;
}

/** À appeler sur un geste (clic, touche) : le son pourra ensuite être joué sans interaction. */
export function unlockAudio(): void {
  const ctx = audio();
  if (ctx?.state === "suspended") void ctx.resume().catch(() => undefined);
}

/** Débloque le son dès le premier clic ou la première touche sur la page. */
export function unlockAudioOnFirstGesture(): () => void {
  const unlock = () => {
    unlockAudio();
    cleanup();
  };
  const cleanup = () => {
    document.removeEventListener("pointerdown", unlock);
    document.removeEventListener("keydown", unlock);
  };
  document.addEventListener("pointerdown", unlock);
  document.addEventListener("keydown", unlock);
  return cleanup;
}

function envelope(ctx: AudioContext, start: number, duration: number, volume: number): GainNode {
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0.0001, start);
  gain.gain.exponentialRampToValueAtTime(volume, start + 0.04);
  gain.gain.setValueAtTime(volume, start + duration - 0.08);
  gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
  gain.connect(ctx.destination);
  return gain;
}

/** Sirène à deux tons (environ 3 secondes). */
export function playSiren(seconds = 3): void {
  const ctx = audio();
  if (!ctx) return;
  void ctx.resume().catch(() => undefined);
  const start = ctx.currentTime + 0.05;
  const osc = ctx.createOscillator();
  osc.type = "square";
  const cycle = 0.5;
  for (let t = 0; t < seconds; t += cycle) {
    osc.frequency.setValueAtTime(650, start + t);
    osc.frequency.linearRampToValueAtTime(1250, start + t + cycle / 2);
    osc.frequency.linearRampToValueAtTime(650, start + t + cycle);
  }
  osc.connect(envelope(ctx, start, seconds, 0.12));
  osc.start(start);
  osc.stop(start + seconds);
}

/** Deux notes brèves, pour une nouvelle tâche ou un nouveau signalement. */
export function playChime(): void {
  const ctx = audio();
  if (!ctx) return;
  void ctx.resume().catch(() => undefined);
  [880, 1320].forEach((frequency, i) => {
    const start = ctx.currentTime + 0.05 + i * 0.18;
    const osc = ctx.createOscillator();
    osc.type = "sine";
    osc.frequency.setValueAtTime(frequency, start);
    osc.connect(envelope(ctx, start, 0.16, 0.2));
    osc.start(start);
    osc.stop(start + 0.16);
  });
}
