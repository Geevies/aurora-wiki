const mount = document.querySelector("#autowiki-content");
const message = document.querySelector("#autowiki-load-status");
const retry = document.querySelector("#autowiki-retry");
const source = new URL(mount.dataset.source);
const images = new URL("assets/autowiki-sprites/", source);
const tags = new Set([
  "abbr", "a", "article", "br", "dd", "details", "div", "dl", "dt", "h2", "h3",
  "header", "img", "input", "label", "li", "nav", "p", "section", "small", "span",
  "strong", "summary", "ul",
]);
const attributes = new Set([
  "alt", "aria-label", "autocomplete", "class", "data-autowiki-entry", "data-projectile-stats",
  "decoding", "for", "hidden", "id", "loading", "role", "title", "type",
]);
const anchors = new Set(["#guns", "#recipes"]);

function importContent(node) {
  if (node.nodeType === Node.TEXT_NODE) return document.createTextNode(node.textContent);
  if (!tags.has(node.localName)) return null;
  const copy = document.createElement(node.localName);
  for (const { name, value } of node.attributes) {
    if (attributes.has(name)) copy.setAttribute(name, value);
  }
  if (node.localName === "a" && anchors.has(node.getAttribute("href"))) {
    copy.setAttribute("href", node.getAttribute("href"));
  }
  if (node.localName === "img") {
    const url = new URL(node.getAttribute("src"), source);
    if (url.origin !== images.origin || !url.pathname.startsWith(images.pathname)) return null;
    copy.src = url.href;
  }
  for (const child of node.childNodes) {
    const imported = importContent(child);
    if (imported) copy.append(imported);
  }
  return copy;
}

function enableFilter() {
  const filter = mount.querySelector("#autowiki-filter");
  const query = filter.querySelector("input");
  const count = filter.querySelector("#autowiki-status");
  const entries = Array.from(mount.querySelectorAll("[data-autowiki-entry]"), (card) => [
    card, card.textContent.toLocaleLowerCase(),
  ]);
  filter.hidden = false;
  query.addEventListener("input", () => {
    const terms = query.value.toLocaleLowerCase().trim().split(/\s+/);
    let shown = 0;
    for (const [card, text] of entries) {
      card.hidden = !terms.every((term) => text.includes(term));
      if (!card.hidden) shown++;
    }
    count.textContent = `${shown} of ${entries.length} entries`;
  });
}

async function load() {
  mount.setAttribute("aria-busy", "true");
  message.hidden = false;
  message.textContent = "Loading Auto-Wiki…";
  retry.hidden = true;
  try {
    const response = await fetch(source, { signal: AbortSignal.timeout(15000) });
    if (!response.ok) throw new Error("Auto-Wiki source unavailable");
    const template = document.createElement("template");
    template.innerHTML = await response.text();
    const original = template.content.querySelector("main");
    const navigation = original?.querySelector('nav[aria-label="Auto-Wiki sections"]');
    const filter = original?.querySelector("#autowiki-filter");
    const cards = original?.querySelector(".wiki-content");
    if (!navigation || !filter?.querySelector("input") || !filter.querySelector("#autowiki-status") ||
        !cards?.querySelector(".autowiki-guns") || !cards.querySelector(".autowiki-recipes")) {
      throw new Error("Auto-Wiki page is missing its card sections");
    }
    mount.replaceChildren(importContent(navigation), importContent(filter), importContent(cards));
    enableFilter();
    message.hidden = true;
    if (anchors.has(location.hash)) mount.querySelector(location.hash)?.scrollIntoView();
  } catch {
    message.textContent = "Auto-Wiki couldn’t load from Aurora.3.";
    retry.hidden = false;
  } finally {
    mount.removeAttribute("aria-busy");
  }
}

retry.addEventListener("click", load);
void load();
