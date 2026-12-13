import { enableCatalog } from "./autowiki-catalog.js";

const mount = document.querySelector("#autowiki-content");
const message = document.querySelector("#autowiki-load-status");
const retry = document.querySelector("#autowiki-retry");
const source = new URL(mount.dataset.source);
const images = new URL("assets/autowiki-sprites/", source);
const stylesheet = new URL("assets/autowiki.css", source);
const tags = new Set([
  "abbr", "a", "article", "br", "dd", "details", "div", "dl", "dt", "h2", "h3",
  "header", "img", "input", "label", "li", "nav", "p", "section", "small", "span",
  "strong", "summary", "ul",
]);
const attributes = new Set([
  "alt", "aria-label", "autocomplete", "class", "data-autowiki-entry", "data-projectile-stats",
  "data-autowiki-catalog", "data-autowiki-category",
  "decoding", "for", "hidden", "id", "loading", "role", "title", "type",
]);
const categoryAnchor = /^#[a-z][a-z0-9-]*$/;

function importContent(node) {
  if (node.nodeType === Node.TEXT_NODE) return document.createTextNode(node.textContent);
  if (!tags.has(node.localName)) return null;
  const copy = document.createElement(node.localName);
  for (const { name, value } of node.attributes) {
    if (attributes.has(name)) copy.setAttribute(name, value);
  }
  if (node.localName === "a" && categoryAnchor.test(node.getAttribute("href"))) {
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

function loadStyles(template) {
  const path = template.content.querySelector("link[data-autowiki-styles]")?.getAttribute("href");
  if (!path) throw new Error("Auto-Wiki stylesheet is missing");
  const url = new URL(path, source);
  if (url.origin !== stylesheet.origin || url.pathname !== stylesheet.pathname ||
      !/^\?v=[a-f0-9]{12}$/.test(url.search)) {
    throw new Error("Unexpected Auto-Wiki stylesheet");
  }
  return new Promise((resolve, reject) => {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = url.href;
    const fail = () => {
      clearTimeout(timer);
      link.remove();
      reject(new Error("Auto-Wiki stylesheet unavailable"));
    };
    const timer = setTimeout(fail, 10000);
    link.addEventListener("load", () => {
      clearTimeout(timer);
      resolve();
    }, { once: true });
    link.addEventListener("error", fail, { once: true });
    document.head.append(link);
  });
}

async function load() {
  mount.setAttribute("aria-busy", "true");
  message.hidden = false;
  message.textContent = "Loading Auto-Wiki…";
  retry.hidden = true;
  try {
    const response = await fetch(source, { cache: "no-cache", signal: AbortSignal.timeout(15000) });
    if (!response.ok) throw new Error("Auto-Wiki source unavailable");
    const template = document.createElement("template");
    template.innerHTML = await response.text();
    const original = template.content.querySelector("main [data-autowiki-catalog]");
    if (!original?.querySelector(".autowiki-categories a") ||
        !original.querySelector("#autowiki-filter input") || !original.querySelector("#autowiki-status") ||
        !original.querySelector("[data-autowiki-category] [data-autowiki-entry]")) {
      throw new Error("Auto-Wiki page is missing its categories or cards");
    }
    await loadStyles(template);
    const catalog = importContent(original);
    mount.replaceChildren(catalog);
    enableCatalog(catalog);
    message.hidden = true;
    if (categoryAnchor.test(location.hash)) mount.querySelector(location.hash)?.scrollIntoView();
  } catch {
    message.textContent = "Auto-Wiki couldn’t load from Aurora.3.";
    retry.hidden = false;
  } finally {
    mount.removeAttribute("aria-busy");
  }
}

retry.addEventListener("click", load);
void load();
