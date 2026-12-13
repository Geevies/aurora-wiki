"use strict";

const trigger = document.querySelector(".search-open");
const dialog = document.querySelector(".search-dialog");
const input = document.querySelector("#query");
const status = document.querySelector(".search-status");
const results = document.querySelector(".search-results");
const root = new URL(document.currentScript.dataset.root, location.href);
let index;
let queryVersion = 0;

function loadIndex() {
  index ??= fetch(new URL("search.json", root))
    .then((response) => {
      if (!response.ok) throw new Error("Search index unavailable");
      return response.json();
    })
    .then((entries) => entries.map((entry) => ({
      ...entry,
      titleKey: entry.title.toLocaleLowerCase(),
      textKey: entry.text.toLocaleLowerCase(),
    })))
    .catch((error) => {
      index = undefined;
      throw error;
    });
  return index;
}

async function search() {
  const version = ++queryVersion;
  const query = input.value.trim().toLocaleLowerCase();
  results.replaceChildren();
  if (!query) {
    status.textContent = "Search by article title or topic.";
    return;
  }
  status.textContent = "Searching…";
  try {
    const words = query.split(/\s+/);
    const entries = await loadIndex();
    if (version !== queryVersion) return;
    const matches = entries
      .filter(({ titleKey, textKey }) => words.every((word) => titleKey.includes(word) || textKey.includes(word)))
      .map((entry) => {
        let score = 0;
        if (entry.titleKey === query) score += 100;
        if (entry.titleKey.startsWith(query)) score += 30;
        score += words.filter((word) => entry.titleKey.includes(word)).length * 5;
        return { entry, score };
      })
      .sort((first, second) => second.score - first.score);
    status.textContent = matches.length
      ? `${matches.length} ${matches.length === 1 ? "result" : "results"}${matches.length > 12 ? " · showing the first 12" : ""}`
      : "No articles found in this snapshot.";
    for (const { entry } of matches.slice(0, 12)) {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = new URL(entry.url, root);
      link.textContent = entry.title;
      item.append(link);
      results.append(item);
    }
  } catch {
    if (version === queryVersion) status.textContent = "Search is unavailable. Use the All articles link.";
  }
}

function openSearch() {
  if (!dialog.open) dialog.showModal();
  input.focus();
  void search();
}

trigger.hidden = false;
trigger.addEventListener("click", openSearch);
input.addEventListener("input", search);
dialog.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !event.isComposing) {
    event.preventDefault();
    dialog.close();
  }
});
document.addEventListener("keydown", (event) => {
  if (event.key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey &&
      !dialog.open && !event.target.closest("input, textarea, [contenteditable]")) {
    event.preventDefault();
    openSearch();
  }
});
