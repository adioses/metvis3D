export const videoUnavailable = "Este video ya no está disponible. Actualiza la página o navega por el catálogo para ver los videos disponibles.";

const details = document.querySelector("#video-details");
let playbackRequest;

export function formatDate(date) {
  return new Intl.DateTimeFormat("es-PE", {day: "2-digit", month: "short", year: "numeric", timeZone: "UTC"}).format(new Date(`${date}T00:00:00Z`));
}

function addDetail(label, value) {
  const term = document.createElement("dt");
  const description = document.createElement("dd");
  term.textContent = label;
  description.textContent = value;
  details.append(term, description);
}

export function clearVideoDetails() {
  playbackRequest?.abort();
  details.replaceChildren();
}

export async function showVideoDetails(entry, sourceLabel) {
  clearVideoDetails();
  addDetail(entry.reference_label, `${formatDate(entry.date)} · ${entry.cycle}:00 UTC`);
  addDetail("Escena", entry.scene_info.title);
  addDetail(sourceLabel, entry.source_info.title);
  addDetail("Herramienta", entry.software_info.title);

  playbackRequest = new AbortController();
  const {signal} = playbackRequest;
  try {
    const response = await fetch(entry.playback_url, {signal});
    if (!response.ok) return;
    const playback = await response.json();
    if (signal.aborted) return;
    if (playback.duration_seconds !== null) {
      addDetail("Duración del video", `${playback.duration_seconds.toLocaleString("es-PE", {maximumFractionDigits: 2})} s`);
    }
    if (playback.width && playback.height) addDetail("Resolución", `${playback.width} × ${playback.height}`);
  } catch (error) {
    if (!signal.aborted) console.warn(`No se pudieron consultar los datos de reproducción de ${entry.id}.`, error);
  }
}

export async function downloadVideo(url, filename) {
  const response = await fetch(url, {method: "HEAD", cache: "no-store"});
  if (!response.ok) {
    throw new Error(response.status === 404 ? videoUnavailable : `La descarga devolvió HTTP ${response.status}.`);
  }
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
}
