import {clearVideoDetails, downloadVideo, showVideoDetails} from "./video-details.js";

const dialog = document.querySelector("#player-dialog");
const video = document.querySelector("#main-video");
const playbackError = document.querySelector("#playback-error");
const download = document.querySelector("#download-video");
const loop = document.querySelector("#loop-control");
const speed = document.querySelector("#speed-control");
const settings = JSON.parse(document.querySelector("#website-settings").textContent).playback;

function showPlaybackError(message) {
  playbackError.textContent = message;
  playbackError.hidden = false;
}

export function openPlayer(entry) {
  video.pause();
  video.removeAttribute("src");
  video.load();
  playbackError.hidden = true;
  document.querySelector("#player-title").textContent = entry.animation_info.title;
  document.querySelector("#player-eyebrow").textContent = `${entry.source_info.title} · ${entry.scene_info.title} · ${entry.software_info.title}`;
  const description = document.querySelector("#animation-description");
  description.textContent = entry.animation_info.description || "";
  description.hidden = !description.textContent;
  showVideoDetails(entry, "Fuente");
  download.href = entry.download_url;
  download.download = entry.filename;
  video.poster = entry.thumbnail_url || "";
  loop.checked = settings.loop;
  video.loop = settings.loop;
  speed.value = String(settings.initial_speed);
  video.playbackRate = settings.initial_speed;
  video.src = entry.video_url;
  dialog.showModal();
  // La apertura es una acción explícita del usuario; nunca se reproducen tarjetas.
  video.play().catch(error => {
    if (dialog.open && video.getAttribute("src") === entry.video_url) {
      showPlaybackError(`No se pudo iniciar el video: ${error.message}. Actualiza el catálogo si el archivo fue retirado.`);
    }
  });
}

settings.speeds.forEach(value => speed.add(new Option(`${value}×`, value)));
loop.addEventListener("change", () => { video.loop = loop.checked; });
speed.addEventListener("change", () => { video.playbackRate = Number(speed.value); });
video.addEventListener("error", () => showPlaybackError("No se pudo reproducir el video. El archivo puede haber sido retirado o su formato no ser compatible con este navegador. Actualiza el catálogo."));
document.querySelector("#close-player").addEventListener("click", () => dialog.close());
dialog.addEventListener("click", event => { if (event.target === dialog) dialog.close(); });
dialog.addEventListener("close", () => {
  clearVideoDetails();
  video.pause();
  video.removeAttribute("src");
  video.removeAttribute("poster");
  video.load();
  playbackError.hidden = true;
});
document.querySelector("#fullscreen-control").addEventListener("click", async () => {
  if (!video.requestFullscreen) {
    showPlaybackError("Este navegador no ofrece pantalla completa desde este control.");
    return;
  }
  try { await video.requestFullscreen(); }
  catch (error) { showPlaybackError(`No se pudo abrir la pantalla completa: ${error.message}`); }
});
download.addEventListener("click", async event => {
  event.preventDefault();
  try {
    await downloadVideo(download.href, download.download);
  } catch (error) { showPlaybackError(error.message); }
});
