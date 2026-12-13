export function enableCatalog(catalog) {
  const filter = catalog.querySelector("#autowiki-filter");
  const query = filter.querySelector("input");
  const status = filter.querySelector("#autowiki-status");
  const sections = Array.from(catalog.querySelectorAll("[data-autowiki-category]"), (section) => ({
    section,
    entries: Array.from(section.querySelectorAll("[data-autowiki-entry]"), (card) => [
      card, card.textContent.toLocaleLowerCase(),
    ]),
  }));
  const categories = catalog.querySelector(".autowiki-categories");
  const links = [...categories.querySelectorAll("a")];
  const total = sections.reduce((count, group) => count + group.entries.length, 0);
  const selected = () => sections.find(({ section }) => `#${section.id}` === location.hash) ?? sections[0];

  function update() {
    const value = query.value.toLocaleLowerCase().trim();
    const terms = value ? value.split(/\s+/) : [];
    const current = selected();
    let hits = 0;
    for (const group of sections) {
      let matched = 0;
      for (const [card, text] of group.entries) {
        card.hidden = !terms.every((term) => text.includes(term));
        if (!card.hidden) matched++;
      }
      group.section.hidden = value ? matched === 0 : group !== current;
      if (!group.section.hidden) hits += matched;
    }
    for (const link of links) {
      if (!value && link.hash === `#${current.section.id}`) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
    status.textContent = value
      ? `${hits} matching ${hits === 1 ? "entry" : "entries"} across all categories`
      : `${hits} in this category · ${total} total`;
  }

  categories.addEventListener("click", (event) => {
    const link = event.target.closest("a");
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (location.hash !== link.hash) history.pushState(null, "", link.hash);
    query.value = "";
    update();
  });
  query.addEventListener("input", update);
  window.addEventListener("hashchange", update);
  filter.hidden = false;
  update();
}

const catalog = document.querySelector("[data-autowiki-catalog]");
if (catalog) enableCatalog(catalog);
