import {formatDate} from "./video-details.js";

const dateLabel = document.querySelector('label[for="date-filter"]');
const referenceLabel = dateLabel?.textContent;
const unassignedEvent = "unassigned";
const unassignedLabel = "Sin evento asignado";

export function dateFilterValue(entry) {
  if (!entry) return "";
  return entry.collection === "historical" && !entry.event_name ? unassignedEvent : entry.date;
}

export function filterByDate(entries, selection, setOptions, {allowAllDates = true} = {}) {
  const historical = selection.collection === "historical";
  const allLabel = historical ? "Todos los eventos" : "Todas las fechas";
  if (dateLabel) dateLabel.textContent = historical ? "Evento" : referenceLabel;

  const titles = new Map();
  for (const entry of entries) {
    const value = dateFilterValue(entry);
    if (!titles.has(value)) {
      titles.set(value, historical ? entry.event_name || unassignedLabel : formatDate(entry.date));
    }
  }
  const options = [...titles.keys()]
    .filter(value => value !== unassignedEvent)
    .sort().reverse()
    .map(value => ({value, title: titles.get(value)}));
  if (titles.has(unassignedEvent)) options.push({value: unassignedEvent, title: unassignedLabel});
  setOptions("date", options, historical || allowAllDates ? allLabel : "");

  const value = selection.date;
  return {
    entries: value ? entries.filter(entry => dateFilterValue(entry) === value) : entries,
    label: titles.get(value) ?? allLabel,
  };
}
