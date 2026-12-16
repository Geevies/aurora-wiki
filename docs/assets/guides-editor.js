const editor = document.querySelector(".guides-editor");
const get = (id) => document.getElementById(`guides-${id}`);
const article = document.querySelector(".article-layout > .wiki-content");
const original = article.innerHTML;
const templateSelector = "[data-wiki-navbox]";
const templateKeys = () => [...article.querySelectorAll(templateSelector)].map((box) => box.dataset.wikiNavbox);
const originalTemplates = JSON.stringify(templateKeys());
const message = get("message");
const request = get("request");
let selectionRange;
let selectedImage;

new ResizeObserver(() => {
  document.documentElement.style.setProperty("--guide-toolbar-height", `${editor.offsetHeight}px`);
}).observe(editor);

function setMode(mode) {
  const editable = mode === "edit";
  const open = mode !== "closed";
  if (editable) {
    article.contentEditable = "true";
    article.setAttribute("role", "textbox");
    article.setAttribute("aria-multiline", "true");
    article.setAttribute("aria-label", "Guide content");
  } else {
    for (const attribute of ["contenteditable", "role", "aria-multiline", "aria-label"]) {
      article.removeAttribute(attribute);
    }
    selectImage(null);
    get("image-panel").hidden = true;
    get("template-panel").hidden = true;
    selectionRange = null;
  }
  editor.hidden = !open;
  get("edit").setAttribute("aria-expanded", String(open));
  get("edit").textContent = open ? "Close editor" : "Edit";
  get("format").hidden = !editable;
  get("preview").hidden = !editable;
  get("resume").hidden = mode !== "preview";
}

function draftHTML(referencesOnly = false) {
  if (!referencesOnly && !selectedImage) return article.innerHTML;
  const clone = article.cloneNode(true);
  clone.querySelector("[data-guide-image-selected]")?.removeAttribute("data-guide-image-selected");
  if (referencesOnly) {
    for (const box of clone.querySelectorAll(templateSelector)) box.replaceChildren();
  }
  return clone.innerHTML;
}

function touchesTemplate(range) {
  return [...article.querySelectorAll(templateSelector)].some((box) => range.intersectsNode(box));
}

function showTemplate(box) {
  const file = encodeURIComponent(box.dataset.wikiNavbox);
  get("template-link").href = `https://github.com/Geevies/aurora-wiki/edit/main/navboxes/${file}.html`;
  get("template-panel").hidden = false;
  get("image-panel").hidden = true;
  selectImage(null);
}

function refreshContents(addAnchors = false) {
  let sidebar = article.previousElementSibling;
  const items = document.createElement("ul");
  const ids = new Set([...article.querySelectorAll("[id]")].map((node) => node.id));
  for (const heading of article.querySelectorAll("h2, h3, h4, h5, h6")) {
    if (heading.closest(templateSelector)) continue;
    const label = heading.textContent.trim();
    if (!label) continue;
    let anchor = heading.id || heading.querySelector("[id]")?.id;
    if (!anchor && addAnchors) {
      const stem = label.toLowerCase().replace(/[^\p{L}\p{N}_-]+/gu, "-").replace(/^-+|-+$/g, "") || "heading";
      anchor = stem;
      for (let suffix = 2; ids.has(anchor); suffix++) anchor = `${stem}-${suffix}`;
      heading.id = anchor;
      ids.add(anchor);
    }
    if (!anchor) continue;
    const item = document.createElement("li");
    const link = document.createElement("a");
    link.href = "#" + encodeURIComponent(anchor);
    link.textContent = label;
    item.append(link);
    items.append(item);
  }
  if (!items.childElementCount) {
    sidebar?.remove();
    return;
  }
  if (!sidebar) {
    sidebar = document.createElement("aside");
    article.before(sidebar);
  }
  const nav = document.createElement("nav");
  nav.setAttribute("aria-label", "On this page");
  const title = document.createElement("strong");
  title.textContent = "On this page";
  nav.append(title, items);
  sidebar.replaceChildren(nav);
}

function clearRequest() {
  get("publish").hidden = true;
  get("request-label").hidden = true;
  request.value = "";
}

function resetDraft() {
  selectImage(null);
  get("image-panel").hidden = true;
  get("template-panel").hidden = true;
  if (article.innerHTML !== original) article.innerHTML = original;
  refreshContents();
  selectionRange = null;
  clearRequest();
}

get("edit").addEventListener("click", () => {
  if (editor.hidden) {
    setMode("edit");
    message.textContent = "Edit the article directly. Click an image to change it.";
    article.focus({ preventScroll: true });
  } else {
    if (draftHTML() !== original && !confirm("Close the editor and discard this draft?")) return;
    resetDraft();
    get("history-panel").hidden = true;
    get("history").setAttribute("aria-expanded", "false");
    setMode("closed");
    get("edit").focus();
  }
});
get("discard").addEventListener("click", () => {
  if (draftHTML() !== original && !confirm("Discard all edits in this draft?")) return;
  resetDraft();
  setMode("edit");
  message.textContent = "Draft discarded.";
});

document.addEventListener("selectionchange", () => {
  const selection = getSelection();
  if (article.isContentEditable && selection?.rangeCount &&
      article.contains(selection.anchorNode) && article.contains(selection.focusNode)) {
    const range = selection.getRangeAt(0);
    selectionRange = touchesTemplate(range) ? null : range.cloneRange();
  }
});

function restoreSelection() {
  if (!selectionRange || !article.contains(selectionRange.commonAncestorContainer) ||
      touchesTemplate(selectionRange)) return false;
  const range = selectionRange;
  article.focus({ preventScroll: true });
  const selection = getSelection();
  selection.removeAllRanges();
  selection.addRange(range);
  return true;
}

function webURL(value) {
  const text = value.trim();
  if (!text || !["https:", "http:"].includes(new URL(text, location.href).protocol)) {
    throw new Error("Invalid URL");
  }
  return text;
}

get("format").addEventListener("pointerdown", (event) => {
  if (event.target.closest("button")) event.preventDefault();
});
get("format").addEventListener("click", (event) => {
  const command = event.target.closest("button")?.dataset.command;
  if (!command || !restoreSelection()) return;
  if (command === "createLink") {
    const link = prompt("Link URL");
    if (!link) return;
    try {
      document.execCommand(command, false, webURL(link));
    } catch {
      message.textContent = "Enter a valid web link.";
    }
  } else {
    document.execCommand(command);
  }
});
get("heading").addEventListener("change", (event) => {
  const { value } = event.target;
  if (value && restoreSelection()) document.execCommand("formatBlock", false, value);
  event.target.value = "";
});

function selectImage(image) {
  selectedImage?.removeAttribute("data-guide-image-selected");
  selectedImage = image;
  selectedImage?.setAttribute("data-guide-image-selected", "");
}

function openImagePanel() {
  get("image-url").value = selectedImage?.getAttribute("src") || "";
  get("image-alt").value = selectedImage?.alt || "";
  get("image-remove").hidden = !selectedImage;
  get("image-panel").hidden = false;
}

get("image").addEventListener("click", () => {
  openImagePanel();
  get("image-url").focus();
});
get("image-apply").addEventListener("click", () => {
  let url;
  try {
    url = webURL(get("image-url").value);
  } catch {
    message.textContent = "Enter a valid image URL.";
    return;
  }
  const alt = get("image-alt").value;
  if (selectedImage) {
    const link = selectedImage.closest("a.mw-file-description");
    if (link && url !== selectedImage.getAttribute("src")) link.setAttribute("href", url);
    selectedImage.setAttribute("src", url);
    selectedImage.alt = alt;
  } else if (restoreSelection()) {
    const image = document.createElement("img");
    image.setAttribute("src", url);
    image.alt = alt;
    document.execCommand("insertHTML", false, image.outerHTML);
  } else {
    message.textContent = "Place the cursor where the image should go.";
    return;
  }
  get("image-panel").hidden = true;
  selectImage(null);
  message.textContent = "Image updated.";
});
get("image-remove").addEventListener("click", () => {
  const link = selectedImage?.closest("a.mw-file-description");
  selectedImage?.remove();
  if (link && !link.textContent.trim() && !link.querySelector("img")) link.remove();
  selectImage(null);
  get("image-panel").hidden = true;
  message.textContent = "Image removed.";
});

article.addEventListener("beforeinput", (event) => {
  if (!article.isContentEditable) return;
  for (const target of event.getTargetRanges()) {
    const range = document.createRange();
    range.setStart(target.startContainer, target.startOffset);
    range.setEnd(target.endContainer, target.endOffset);
    if (touchesTemplate(range)) {
      event.preventDefault();
      message.textContent = "Shared navigation is edited in its template.";
      return;
    }
  }
});
article.addEventListener("paste", (event) => {
  if (!article.isContentEditable) return;
  event.preventDefault();
  const selection = getSelection();
  if (selection.rangeCount && touchesTemplate(selection.getRangeAt(0))) return;
  document.execCommand("insertText", false, event.clipboardData.getData("text/plain"));
});
article.addEventListener("drop", (event) => {
  if (article.isContentEditable) event.preventDefault();
});
article.addEventListener("click", (event) => {
  if (!article.isContentEditable) return;
  if (event.target.closest("a")) event.preventDefault();
  const box = event.target.closest(templateSelector);
  if (box) {
    showTemplate(box);
    return;
  }
  get("template-panel").hidden = true;
  const image = event.target.closest("img");
  selectImage(image);
  if (image) openImagePanel();
  else get("image-panel").hidden = true;
});

function prepare(payload, status) {
  request.value = JSON.stringify({
    page: editor.dataset.guidesPage, base: editor.dataset.guidesRevision, ...payload,
  });
  get("publish").hidden = false;
  get("request-label").hidden = true;
  message.textContent = status;
}

async function packArticle(html) {
  const source = new Blob([html]);
  if (source.size > 2_000_000) throw new Error("The article is too large to publish.");
  const compressed = await new Response(source.stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer();
  const bytes = new Uint8Array(compressed);
  if (bytes.length > 47250) throw new Error("The compressed draft is too large to publish.");
  return btoa(String.fromCharCode(...bytes));
}

get("preview").addEventListener("click", async () => {
  if (draftHTML() === original) {
    message.textContent = "Make an edit before previewing.";
    return;
  }
  if (JSON.stringify(templateKeys()) !== originalTemplates) {
    message.textContent = "Undo the change to shared navigation before previewing.";
    return;
  }
  const button = get("preview");
  button.disabled = true;
  refreshContents(true);
  const html = draftHTML();
  try {
    const compressed = await packArticle(draftHTML(true));
    if (!article.isContentEditable || draftHTML() !== html) return;
    setMode("preview");
    prepare({ article_gzip: compressed }, "Previewing the updated guide.");
    get("resume").focus();
  } catch (error) {
    message.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});
get("resume").addEventListener("click", () => {
  setMode("edit");
  clearRequest();
  article.focus({ preventScroll: true });
  message.textContent = "Edit the article directly.";
});
get("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(request.value);
    message.textContent = "Request copied. Open GitHub to publish it.";
  } catch {
    get("request-label").hidden = false;
    request.select();
    message.textContent = "Copy the selected request, then open GitHub to publish it.";
  }
});

get("history").addEventListener("click", async () => {
  const panel = get("history-panel");
  panel.hidden = !panel.hidden;
  get("history").setAttribute("aria-expanded", String(!panel.hidden));
  if (panel.hidden) return;
  const options = get("revisions");
  options.replaceChildren(new Option("Original imported guide", "original"));
  message.textContent = "Loading recent revisions…";
  try {
    const url = new URL("https://api.github.com/repos/Geevies/aurora-wiki/commits");
    url.search = new URLSearchParams({ path: editor.dataset.guidesState, per_page: 20 });
    const response = await fetch(url);
    if (!response.ok) throw new Error("History unavailable");
    for (const entry of await response.json()) {
      const date = new Date(entry.commit.committer.date).toLocaleString();
      options.add(new Option(`${entry.commit.message.split("\n")[0]} · ${date}`, entry.sha));
    }
    message.textContent = "Select a revision to restore.";
  } catch {
    message.textContent = "Recent revisions couldn’t load. You can still restore the original import.";
  }
});
get("restore").addEventListener("click", () => {
  const restore = get("revisions").value;
  if (!restore) return;
  if (draftHTML() !== original && !confirm("Discard this draft and prepare the rollback?")) return;
  const label = get("revisions").selectedOptions[0].textContent;
  resetDraft();
  setMode("preview");
  prepare({ restore }, `Ready to restore ${label}`);
});
get("edit").setAttribute("aria-controls", "guides-editor-controls");
get("edit").setAttribute("aria-expanded", "false");
get("edit").hidden = false;
