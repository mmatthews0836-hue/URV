"use strict";

const records = new Map(DEMO_RECORDS.map(record => [record.id, record]));
const orderedRecords = [...DEMO_RECORDS].sort((a, b) => a.date.localeCompare(b.date));
const sequenceNames = {
  "0000": "Original BLA", "0001": "Major amendment", "0002": "Type C meeting package",
  "0003": "Labeling update", "0004": "CMC supplement", "0005": "Safety update"
};
const tourSteps = [
  {title:"Chronology in Chronology View", text:"The Navigator orders eCTD sequences, agency correspondence, meetings and planned records together by date. Expand a sequence to explore its modules.", chronology:true},
  {title:"FDA information request", text:"This fictional agency request asks for safety follow-up. Record Details describes the record and links it to the response.", record:"ir"},
  {title:"Company response", text:"The response is submitted as an amendment. Follow its links to the agency question and the supporting study.", record:"response"},
  {title:"Clinical study report", text:"The EXP-301 study report provides context for the response and links to the adverse events dataset.", record:"study"},
  {title:"Dataset summary", text:"Review the fictional AE dataset's description, counts and selected variables without opening SAS software.", record:"dataset"},
  {title:"Updated SPL labeling", text:"Review structured labeling by section, then follow the relationship to the fictional approval letter.", record:"label-updated"},
  {title:"Planned future activity", text:"Planned records appear in the same chronology as completed history. Target dates are illustrative, not confirmed agency deadlines.", record:"planned-response"}
];

const tree = document.getElementById("tree");
const body = document.getElementById("viewer-body");
const details = document.getElementById("details-body");
const status = document.getElementById("status-text");
const tour = document.getElementById("tour");
const searchInput = document.getElementById("search-input");
const searchScope = document.getElementById("search-scope");
let selectedId = null;
let openTabs = [];
let currentDock = "details";
let bookmarksVisible = true;
let tourIndex = -1;
let searchMatches = [];
let searchIndex = -1;

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, character => ({
    "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
  })[character]);
}

function displayDate(date) {
  const [year, month, day] = date.split("-");
  const months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
  return `${year} ${months[Number(month) - 1]} ${day}`;
}

function area(record) {
  if (record.sequence) return "ectd";
  return record.status === "Planned" ? "planning" : "other";
}

function enabled(record) {
  return document.querySelector(`[data-display="${area(record)}"]`).checked;
}

function iconMarkup(record) {
  let kind = "pdf";
  let label = "PDF";
  if (record.category === "Datasets") { kind = "dataset"; label = "XPT"; }
  else if (record.category === "Labeling") { kind = "xml"; label = "XML"; }
  else if (record.status === "Planned") { kind = "plan"; label = "P"; }
  return `<span class="file-icon ${kind}" aria-hidden="true">${label}</span>`;
}

function folderIcon(planned = false) {
  return `<span class="folder-icon${planned ? " planned-folder" : ""}" aria-hidden="true"></span>`;
}

function treeRecord(record, dated = false) {
  const label = `${dated ? displayDate(record.date) + "  " : ""}${record.short}${record.status === "Planned" ? " (Planned)" : ""}`;
  return `<button class="tree-record${selectedId === record.id ? " selected" : ""}" data-record="${record.id}" ${selectedId === record.id ? 'aria-current="true"' : ""}>${iconMarkup(record)}<span>${escapeHtml(label)}</span></button>`;
}

function moduleFor(record) {
  if (record.category === "Datasets" || record.category === "Study reports" || record.id === "safety-update") return "Module 5: Clinical";
  if (record.id === "cmc") return "Module 3: Quality";
  return "Module 1: Administrative Information";
}

function renderTree() {
  const previous = new Map([...tree.querySelectorAll("details[data-key]")].map(group => [group.dataset.key, group.open]));
  const isOpen = (key, fallback = false) => previous.has(key) ? previous.get(key) : fallback;
  const entries = [];
  if (document.querySelector('[data-display="ectd"]').checked) {
    for (const [sequence, name] of Object.entries(sequenceNames)) {
      const items = DEMO_RECORDS.filter(record => record.sequence === sequence);
      if (!items.length) continue;
      const modules = [...new Set(items.map(moduleFor))].map(module => {
        const key = `${sequence}-${module}`;
        return `<details data-key="${escapeHtml(key)}" ${isOpen(key, sequence === "0000") ? "open" : ""}><summary>${folderIcon()}<span>${escapeHtml(module)}</span></summary><div class="tree-children">${items.filter(record => moduleFor(record) === module).map(record => treeRecord(record)).join("")}</div></details>`;
      }).join("");
      entries.push({date:items[0].date, order:0, html:`<details data-key="seq-${sequence}" ${isOpen(`seq-${sequence}`, sequence === "0000") ? "open" : ""}><summary>${folderIcon()}<span>${displayDate(items[0].date)}  ${sequence} ${escapeHtml(name)}</span></summary><div class="tree-children">${modules}</div></details>`});
    }
  }
  for (const record of DEMO_RECORDS.filter(record => !record.sequence && enabled(record))) {
    entries.push({date:record.date, order:1, html:treeRecord(record, true)});
  }
  entries.sort((a, b) => a.date.localeCompare(b.date) || a.order - b.order);
  tree.innerHTML = `<details data-key="product" ${isOpen("product", true) ? "open" : ""}><summary>${folderIcon()}<strong>Exampavax</strong></summary><div class="tree-children"><details data-key="application" ${isOpen("application", true) ? "open" : ""}><summary>${folderIcon()}<span>BLA 125999</span></summary><div class="tree-children">${entries.map(entry => entry.html).join("")}</div></details></div></details>`;
}

function revealInTree(id) {
  const target = tree.querySelector(`[data-record="${id}"]`);
  if (!target) return;
  for (let parent = target.parentElement; parent && parent !== tree; parent = parent.parentElement) {
    if (parent.tagName === "DETAILS") parent.open = true;
  }
  const top = target.offsetTop - tree.offsetTop;
  if (top < tree.scrollTop || top + target.offsetHeight > tree.scrollTop + tree.clientHeight) {
    tree.scrollTop = Math.max(0, top - tree.clientHeight / 3);
  }
}

function updateTreeSelection() {
  tree.querySelectorAll("[data-record]").forEach(button => {
    const selected = button.dataset.record === selectedId;
    button.classList.toggle("selected", selected);
    if (selected) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  });
}

function showDock(name) {
  currentDock = name;
  for (const panel of ["search", "details", "metadata"]) {
    document.getElementById(`${panel}-panel`).hidden = panel !== name;
    document.getElementById(`tab-${panel}`).setAttribute("aria-selected", String(panel === name));
  }
  if (name === "search") searchInput.focus();
}

function mockPath(record) {
  const filename = record.id.replace(/-/g, "_") + (record.category === "Datasets" ? ".xpt" : record.category === "Labeling" ? ".xml" : ".pdf");
  return `C:\\URV Demo\\Exampavax\\${record.sequence || (record.status === "Planned" ? "Planning" : "Correspondence")}\\${filename}`;
}

function renderDetails() {
  const record = records.get(selectedId);
  if (!record) {
    details.innerHTML = '<fieldset><legend>Record Details</legend><p>Select a record in the Navigator.</p></fieldset>';
    document.getElementById("metadata-body").textContent = "Select a record to view metadata.";
    return;
  }
  const fileFormat = record.status === "Planned" ? "Planning record" :
    record.category === "Datasets" ? "SAS XPORT" : record.category === "Labeling" ? "SPL XML" : "PDF";
  const fields = [
    ["Title", record.title], ["File Format", fileFormat], ["Status", record.status],
    [record.status === "Planned" ? "Target Date" : "Record Date", displayDate(record.date)],
    ["Submission Type", record.type], ["Documents", "1"], ["Author", "Not Available"],
    ["Description", record.description], ["Source", record.source], ["File Path", `${mockPath(record)} (illustrative)`]
  ];
  details.innerHTML = `<fieldset class="record-form"><legend>Record Details</legend><dl>${fields.map(([name, value]) => `<div><dt>${escapeHtml(name)}:</dt><dd>${escapeHtml(value)}</dd></div>`).join("")}
    <div><dt>User Notes:</dt><dd>No notes added. <button disabled title="Editing is unavailable in this demo">Edit Notes</button></dd></div>
    <div><dt>Actions:</dt><dd><button disabled title="No real file exists in this demo">Copy File Path</button><button disabled title="No real file exists in this demo">Open File Location</button></dd></div></dl></fieldset>
    <fieldset class="linked-records"><legend>Related Records</legend><p>Select a link to open the related record.</p>${record.relationships.map(link => {
      const target = records.get(link.id);
      return `<button class="relationship" data-record="${target.id}"><span>${escapeHtml(link.label)}:</span> ${escapeHtml(target.short)}</button>`;
    }).join("")}</fieldset>`;
  document.getElementById("metadata-body").innerHTML = `<fieldset><legend>Advanced Technical Metadata</legend><dl class="technical-metadata"><div><dt>Record source:</dt><dd>${escapeHtml(record.source)}</dd></div><div><dt>Sequence:</dt><dd>${escapeHtml(record.sequence || "Not Available")}</dd></div><div><dt>Demo record ID:</dt><dd>${escapeHtml(record.id)}</dd></div></dl><p>All values are fictional.</p></fieldset>`;
}

function renderTabs() {
  const tabs = document.getElementById("viewer-tabs");
  if (!openTabs.length) {
    tabs.innerHTML = '<span class="empty-tab">Document</span>';
    return;
  }
  tabs.innerHTML = openTabs.map(id => {
    const record = records.get(id);
    return `<span class="tab-wrap${id === selectedId ? " active" : ""}"><button role="tab" aria-selected="${id === selectedId}" data-tab="${id}">${escapeHtml(record.short)}</button><button class="tab-close" data-close-tab="${id}" aria-label="Close ${escapeHtml(record.short)}">&times;</button></span>`;
  }).join("");
  const active = tabs.querySelector(".tab-wrap.active");
  if (active) tabs.scrollLeft = active.offsetLeft + active.offsetWidth - tabs.offsetLeft - tabs.clientWidth;
}

function renderViewer() {
  const record = records.get(selectedId);
  const bookmarkButton = document.getElementById("bookmarks-button");
  if (!record) {
    body.innerHTML = '<div class="viewer-empty">Select a document in the Navigator to preview.</div>';
    bookmarkButton.disabled = true;
    bookmarkButton.setAttribute("aria-pressed", "false");
    return;
  }
  bookmarkButton.disabled = false;
  bookmarkButton.setAttribute("aria-pressed", String(bookmarksVisible));
  const sections = record.sections.map(([title, text], index) => `<section class="document-section" id="section-${index}"><h3>${escapeHtml(title)}</h3><p>${escapeHtml(text).replace(/\n/g, "<br>")}</p></section>`).join("");
  const bookmarks = `<aside class="bookmarks" ${bookmarksVisible ? "" : "hidden"}><fieldset><legend>Bookmarks</legend><div class="bookmark-list">${record.sections.map(([title], index) => `<button data-section="${index}">${escapeHtml(title)}</button>`).join("")}</div></fieldset></aside>`;
  const dataset = record.dataset ? `<fieldset class="dataset-summary"><legend>Dataset Summary</legend><dl><div><dt>Dataset name:</dt><dd>${escapeHtml(record.dataset.name)}</dd></div><div><dt>Description:</dt><dd>${escapeHtml(record.dataset.description)}</dd></div><div><dt>Study:</dt><dd>${escapeHtml(record.dataset.study)}</dd></div><div><dt>Dataset type:</dt><dd>${escapeHtml(record.dataset.standard)}</dd></div><div><dt>Format:</dt><dd>${escapeHtml(record.dataset.format)}</dd></div><div><dt>Records:</dt><dd>${escapeHtml(record.dataset.records)}</dd></div><div><dt>Variables:</dt><dd>${escapeHtml(record.dataset.variables)}</dd></div></dl><strong>Selected variables</strong><table><thead><tr><th>Variable</th><th>Label</th><th>Type</th></tr></thead><tbody>${record.dataset.variablesList.map(row => `<tr>${row.map(cell => `<td>${escapeHtml(cell)}</td>`).join("")}</tr>`).join("")}</tbody></table><p>Showing 6 of 24 fictional variables.</p></fieldset>` : "";
  body.innerHTML = `${bookmarks}<div class="document-scroll"><article class="document-page"><div class="document-identification">FICTIONAL DEMO &nbsp; | &nbsp; ${escapeHtml(record.source)}</div><h1>${escapeHtml(record.title)}</h1><p class="document-subtitle">Exampavax &nbsp; | &nbsp; BLA 125999 &nbsp; | &nbsp; ${displayDate(record.date)}</p><hr>${record.status === "Planned" ? '<p class="planned-notice"><strong>Planned:</strong> Internal target only; not a submitted record or a confirmed deadline.</p>' : ""}${sections}${dataset}<div class="document-footer">Fictional content for demonstration only</div></article></div>`;
}

function showRecord(id, options = {}) {
  const record = records.get(id);
  if (!record) return;
  if (!enabled(record)) {
    const label = document.querySelector(`[data-display="${area(record)}"]`).parentElement.textContent.trim();
    status.textContent = `Enable ${label} in Display to open ${record.short}`;
    return;
  }
  selectedId = id;
  if (!openTabs.includes(id)) openTabs.push(id);
  renderTabs();
  renderViewer();
  renderDetails();
  updateTreeSelection();
  revealInTree(id);
  if (options.details) showDock("details");
  document.getElementById("sequence-status").textContent = `Sequence: ${record.sequence || "--"}`;
  document.getElementById("document-status").textContent = `Document: ${record.short}`;
  status.textContent = `Viewing ${record.short}`;
  if (currentDock === "search") renderSearchResults();
  if (window.matchMedia("(max-width: 760px)").matches && options.scroll !== false) {
    document.querySelector(".viewer").scrollIntoView({block:"start"});
  }
}

function closeTab(id) {
  const index = openTabs.indexOf(id);
  if (index < 0) return;
  openTabs.splice(index, 1);
  if (selectedId === id) {
    selectedId = null;
    const next = openTabs[Math.min(index, openTabs.length - 1)];
    if (next) { showRecord(next, {scroll:false}); return; }
    renderViewer();
    renderDetails();
    updateTreeSelection();
    document.getElementById("sequence-status").textContent = "Sequence: --";
    document.getElementById("document-status").textContent = "Document: --";
  }
  renderTabs();
}

function searchText(record) {
  return [record.title, record.short, record.date, record.category, record.sequence || "", record.type, record.status, record.source, record.format, record.description,
    ...record.sections.flat(), ...(record.dataset ? [record.dataset.name, record.dataset.description, record.dataset.standard, ...record.dataset.variablesList.flat()] : [])].join(" ").toLowerCase();
}

function renderSearchResults() {
  const term = searchInput.value.trim().toLowerCase();
  const selected = records.get(selectedId);
  searchMatches = term ? orderedRecords.filter(record => {
    if (!enabled(record) || !searchText(record).includes(term)) return false;
    if (searchScope.value === "Current Document") return record.id === selectedId;
    if (searchScope.value === "Current Sequence") return selected && selected.sequence && record.sequence === selected.sequence;
    return true;
  }) : [];
  searchIndex = -1;
  document.getElementById("search-count").textContent = `${searchMatches.length} ${searchMatches.length === 1 ? "match" : "matches"}`;
  document.getElementById("search-results").innerHTML = searchMatches.map(record => `<button class="search-result" data-record="${record.id}"><span>${iconMarkup(record)} ${escapeHtml(record.short)}</span><span>${escapeHtml(record.type)}</span></button>`).join("");
  document.getElementById("search-prev").disabled = !searchMatches.length;
  document.getElementById("search-next").disabled = !searchMatches.length;
}

function navigateSearch(direction) {
  if (!searchMatches.length) return;
  searchIndex = (searchIndex + direction + searchMatches.length) % searchMatches.length;
  const id = searchMatches[searchIndex].id;
  showRecord(id, {scroll:false});
  searchIndex = searchMatches.findIndex(record => record.id === id);
}

function showChronology() {
  document.getElementById("navigator-view").value = "Sequence View";
  for (const key of ["product", "application"]) {
    const group = tree.querySelector(`[data-key="${key}"]`);
    if (group) group.open = true;
  }
  tree.scrollTop = 0;
  status.textContent = "Chronology View: records are ordered by date";
}

function showTourStep(index) {
  tourIndex = index;
  const step = tourSteps[index];
  if (step.chronology) {
    for (const key of ["ectd", "other", "planning"]) document.querySelector(`[data-display="${key}"]`).checked = true;
    renderTree();
    renderSearchResults();
    showChronology();
    if (window.matchMedia("(max-width: 760px)").matches) tree.scrollIntoView({block:"start"});
  }
  else {
    const record = records.get(step.record);
    const checkbox = document.querySelector(`[data-display="${area(record)}"]`);
    if (!checkbox.checked) { checkbox.checked = true; renderTree(); }
    showRecord(step.record, {details:true});
  }
  tour.hidden = false;
  document.getElementById("tour-count").textContent = `Step ${index + 1} of ${tourSteps.length}`;
  document.getElementById("tour-title").textContent = step.title;
  document.getElementById("tour-text").textContent = step.text;
  document.getElementById("tour-back").disabled = index === 0;
  document.getElementById("tour-next").textContent = index === tourSteps.length - 1 ? "Finish" : "Next >";
}

document.addEventListener("click", event => {
  const dock = event.target.closest("[data-dock]");
  if (dock) { showDock(dock.dataset.dock); return; }
  const record = event.target.closest("[data-record]");
  if (record) { showRecord(record.dataset.record); return; }
  const tab = event.target.closest("[data-tab]");
  if (tab) { showRecord(tab.dataset.tab); return; }
  const close = event.target.closest("[data-close-tab]");
  if (close) { closeTab(close.dataset.closeTab); return; }
  const bookmark = event.target.closest("[data-section]");
  if (bookmark) { document.getElementById(`section-${bookmark.dataset.section}`).scrollIntoView({block:"start"}); return; }
  const command = event.target.closest("[data-command]");
  if (!command) return;
  if (command.dataset.command === "chronology") showChronology();
  if (command.dataset.command === "expand") tree.querySelectorAll("details").forEach(group => { group.open = true; });
  if (command.dataset.command === "collapse") tree.querySelectorAll("details").forEach(group => { group.open = false; });
  if (command.dataset.command === "reveal" && selectedId) revealInTree(selectedId);
  if (command.dataset.command === "links" && selectedId) showDock("details");
});
document.querySelectorAll(".menu-popup button").forEach(button => button.addEventListener("click", () => { button.closest("details").open = false; }));
document.querySelectorAll("[data-display]").forEach(checkbox => checkbox.addEventListener("change", () => {
  openTabs = openTabs.filter(id => enabled(records.get(id)));
  if (selectedId && !enabled(records.get(selectedId))) selectedId = openTabs[openTabs.length - 1] || null;
  renderTree();
  renderTabs();
  renderViewer();
  renderDetails();
  renderSearchResults();
  const selected = records.get(selectedId);
  document.getElementById("sequence-status").textContent = `Sequence: ${selected?.sequence || "--"}`;
  document.getElementById("document-status").textContent = `Document: ${selected?.short || "--"}`;
  status.textContent = "Display selection updated";
}));
document.getElementById("bookmarks-button").addEventListener("click", () => {
  bookmarksVisible = !bookmarksVisible;
  const bookmarks = body.querySelector(".bookmarks");
  if (bookmarks) bookmarks.hidden = !bookmarksVisible;
  document.getElementById("bookmarks-button").setAttribute("aria-pressed", String(bookmarksVisible));
});
searchInput.addEventListener("input", renderSearchResults);
searchScope.addEventListener("change", renderSearchResults);
document.getElementById("search-prev").addEventListener("click", () => navigateSearch(-1));
document.getElementById("search-next").addEventListener("click", () => navigateSearch(1));
const library = document.getElementById("library-dialog");
document.getElementById("library-button").addEventListener("click", () => library.showModal());
document.getElementById("library-close").addEventListener("click", () => library.close());
function openLibraryApplication() {
  library.close();
  document.querySelector('[data-display="ectd"]').checked = true;
  renderTree();
  showRecord("original", {details:true});
  renderSearchResults();
}
document.getElementById("library-open").addEventListener("click", openLibraryApplication);
document.getElementById("library-product").addEventListener("dblclick", openLibraryApplication);
document.getElementById("refresh-button").addEventListener("click", () => {
  renderTree();
  updateTreeSelection();
  if (selectedId) revealInTree(selectedId);
  renderSearchResults();
  status.textContent = "Fictional demo workspace refreshed; no files were scanned";
});
document.addEventListener("keydown", event => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "f") {
    event.preventDefault();
    showDock("search");
  }
});
document.getElementById("start-tour").addEventListener("click", () => showTourStep(0));
document.getElementById("menu-tour").addEventListener("click", () => showTourStep(0));
document.getElementById("tour-back").addEventListener("click", () => { if (tourIndex > 0) showTourStep(tourIndex - 1); });
document.getElementById("tour-next").addEventListener("click", () => {
  if (tourIndex < tourSteps.length - 1) showTourStep(tourIndex + 1);
  else { tour.hidden = true; tourIndex = -1; status.textContent = "Guided review complete"; }
});
document.getElementById("tour-close").addEventListener("click", () => { tour.hidden = true; tourIndex = -1; });

renderTree();
renderSearchResults();
showRecord("original", {details:true, scroll:false});
