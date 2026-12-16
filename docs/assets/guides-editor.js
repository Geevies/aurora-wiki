const editor = document.querySelector(".guides-editor");
const get = (id) => document.getElementById(`guides-${id}`);
const sections = [...document.querySelectorAll("[data-guides-section]")];
const originals = new Map(sections.map((block) => [block, block.innerHTML]));
const revision = editor.dataset.guidesRevision;
const guide = editor.dataset.guidesPage;
const message = get("message");
const request = get("request");
let active;
let lastSelection;

new ResizeObserver(() => {
  document.documentElement.style.setProperty("--guide-toolbar-height", `${editor.offsetHeight}px`);
}).observe(editor);

function setMode(mode) {
  const editable = mode === "edit";
  const open = mode !== "closed";
  for (const block of sections) {
    if (editable) {
      block.contentEditable = "true";
      block.setAttribute("role", "textbox");
      block.setAttribute("aria-multiline", "true");
      block.setAttribute("aria-label", block.dataset.sectionLabel);
    } else {
      for (const attribute of ["contenteditable", "role", "aria-multiline", "aria-label"]) {
        block.removeAttribute(attribute);
      }
    }
  }
  editor.hidden = !open;
  get("edit").setAttribute("aria-expanded", String(open));
  get("edit").textContent = open ? "Close editor" : "Edit";
  get("format").hidden = !editable;
  get("preview").hidden = !editable;
  get("resume").hidden = mode !== "preview";
  if (!editable) lastSelection = null;
}

function changes() {
  return Object.fromEntries(sections
    .filter((block) => block.innerHTML !== originals.get(block))
    .map((block) => [block.dataset.guidesSection, block.innerHTML]));
}

function clearRequest() {
  get("publish").hidden = true;
  get("request-label").hidden = true;
  request.value = "";
}

function resetDraft() {
  for (const block of sections) {
    if (block.innerHTML !== originals.get(block)) block.innerHTML = originals.get(block);
  }
  lastSelection = null;
  clearRequest();
}

get("edit").addEventListener("click", () => {
  if (editor.hidden) {
    setMode("edit");
    message.textContent = "Click any outlined text to edit it.";
    sections[0].focus({ preventScroll: true });
  } else {
    if (Object.keys(changes()).length && !confirm("Close the editor and discard this draft?")) return;
    resetDraft();
    get("history-panel").hidden = true;
    get("history").setAttribute("aria-expanded", "false");
    setMode("closed");
    get("edit").focus();
  }
});
get("discard").addEventListener("click", () => {
  if (Object.keys(changes()).length && !confirm("Discard all edits in this draft?")) return;
  resetDraft();
  setMode("edit");
  message.textContent = "Draft discarded.";
});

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
  active.focus({ preventScroll: true });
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

for (const block of sections) {
  block.addEventListener("focusin", () => {
    if (active !== block) lastSelection = null;
    active = block;
  });
  block.addEventListener("paste", (event) => {
    if (!block.isContentEditable) return;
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
  const draft = changes();
  const edits = Object.values(draft);
  if (!edits.length) {
    message.textContent = "Make an edit before previewing.";
    return;
  }
  const size = new TextEncoder().encode(JSON.stringify({ base: revision, sections: draft })).length;
  if (edits.some((html) => html.length > 24000) || size > 48000) {
    message.textContent = "This draft is too large. Publish a smaller set of changes.";
    return;
  }
  setMode("preview");
  prepare({ sections: draft }, "Previewing the guide with your edits.");
  get("resume").focus();
});
get("resume").addEventListener("click", () => {
  setMode("edit");
  clearRequest();
  active?.focus({ preventScroll: true });
  message.textContent = "Click any outlined text to edit it.";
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
  if (Object.keys(changes()).length && !confirm("Discard this draft and prepare the rollback?")) return;
  const label = get("revisions").selectedOptions[0].textContent;
  resetDraft();
  setMode("preview");
  prepare({ restore }, `Ready to restore ${label}`);
});
get("edit").setAttribute("aria-controls", "guides-editor-controls");
get("edit").setAttribute("aria-expanded", "false");
get("edit").hidden = false;
