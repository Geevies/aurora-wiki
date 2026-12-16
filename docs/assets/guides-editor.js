const editor = document.querySelector(".guides-editor");
const get = (id) => document.getElementById(`guides-${id}`);
const controls = get("editor-controls");
const sections = new Map(
  [...document.querySelectorAll("[data-guides-section]")].map((block) => [block.dataset.guidesSection, block]),
);
const selector = get("section");
const revision = editor.dataset.guidesRevision;
const guide = editor.dataset.guidesPage;
const message = get("message");
const request = get("request");
let active;
let original;
let previewing = false;
let lastSelection;

for (const [id, block] of sections) {
  selector.add(new Option(block.dataset.sectionLabel, id));
}

function setEditable(editable) {
  if (editable) {
    active.contentEditable = "true";
    active.setAttribute("role", "textbox");
    active.setAttribute("aria-multiline", "true");
    active.setAttribute("aria-label", selector.selectedOptions[0].textContent);
  } else {
    for (const attribute of ["contenteditable", "role", "aria-multiline", "aria-label"]) {
      active.removeAttribute(attribute);
    }
  }
  get("format").hidden = !editable;
}

function clearRequest() {
  get("publish").hidden = true;
  get("request-label").hidden = true;
  request.value = "";
}

function openSection() {
  if (active) {
    active.replaceChildren(...original.map((node) => node.cloneNode(true)));
    setEditable(false);
    active.classList.remove("guides-draft");
  }
  active = sections.get(selector.value);
  original = [...active.childNodes].map((node) => node.cloneNode(true));
  previewing = false;
  lastSelection = null;
  get("resume").hidden = true;
  get("preview").hidden = false;
  clearRequest();
  active.classList.add("guides-draft");
  setEditable(true);
  message.textContent = "Edit the highlighted section below.";
}

get("edit").addEventListener("click", () => {
  const opening = controls.hidden;
  editor.hidden = !opening;
  controls.hidden = !opening;
  get("edit").setAttribute("aria-expanded", String(opening));
  if (opening) {
    openSection();
    selector.focus();
  } else {
    get("discard").click();
    setEditable(false);
    active.classList.remove("guides-draft");
  }
});
selector.addEventListener("change", () => {
  const copy = document.createElement("div");
  copy.append(...original.map((node) => node.cloneNode(true)));
  if (active.innerHTML !== copy.innerHTML && !confirm("Discard this draft and switch sections?")) {
    selector.value = active.dataset.guidesSection;
    return;
  }
  openSection();
  active.scrollIntoView({ block: "nearest" });
});
get("discard").addEventListener("click", openSection);

document.addEventListener("selectionchange", () => {
  const selection = getSelection();
  if (active?.isContentEditable && selection?.rangeCount &&
      active.contains(selection.anchorNode) && active.contains(selection.focusNode)) {
    lastSelection = selection.getRangeAt(0).cloneRange();
  }
});
get("format").addEventListener("pointerdown", (event) => event.preventDefault());
get("format").addEventListener("click", (event) => {
  const command = event.target.closest("button")?.dataset.command;
  if (!command || !lastSelection) return;
  const selection = getSelection();
  active.focus();
  selection.removeAllRanges();
  selection.addRange(lastSelection);
  if (command === "createLink") {
    const link = prompt("Link URL");
    if (!link) return;
    try {
      const target = new URL(link, location.href);
      if (target.protocol !== "https:" && target.protocol !== "http:") throw new Error("Invalid URL");
      document.execCommand(command, false, link);
    } catch {
      message.textContent = "Enter a valid web link.";
    }
  } else {
    document.execCommand(command);
  }
});

for (const block of sections.values()) {
  block.addEventListener("paste", (event) => {
    if (block !== active || previewing || !block.isContentEditable) return;
    event.preventDefault();
    document.execCommand("insertText", false, event.clipboardData.getData("text/plain"));
  });
  block.addEventListener("drop", (event) => {
    if (block.isContentEditable) event.preventDefault();
  });
  block.addEventListener("click", (event) => {
    if (block.isContentEditable && event.target.closest("a")) event.preventDefault();
  });
}

function prepare(payload, status) {
  request.value = JSON.stringify({ page: guide, base: revision, ...payload });
  get("publish").hidden = false;
  get("request-label").hidden = true;
  message.textContent = status;
}

get("preview").addEventListener("click", () => {
  if (active.innerHTML.length > 24000) {
    message.textContent = "This section is too long to publish.";
    return;
  }
  previewing = true;
  setEditable(false);
  active.classList.remove("guides-draft");
  get("preview").hidden = true;
  get("resume").hidden = false;
  prepare({ section: selector.value, html: active.innerHTML }, "Previewing your draft in the wiki theme.");
});
get("resume").addEventListener("click", () => {
  previewing = false;
  setEditable(true);
  active.classList.add("guides-draft");
  get("preview").hidden = false;
  get("resume").hidden = true;
  clearRequest();
  active.focus();
  message.textContent = "Editing draft.";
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
  const label = get("revisions").selectedOptions[0].textContent;
  prepare({ restore }, `Ready to restore ${label}`);
});
get("edit").setAttribute("aria-controls", controls.id);
get("edit").setAttribute("aria-expanded", "false");
get("edit").hidden = false;
