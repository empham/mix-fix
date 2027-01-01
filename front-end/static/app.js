// Library page: filtering, the tracklist and saving a mix.
// Coding: Claude
// Coding Review:

const table = document.getElementById("track-table");
const list = document.getElementById("track-list");
const count = document.getElementById("track-count");
const picked = new Map();   // track id -> title, in the order you picked them

// Redraw the tracklist from "picked"
function showTracklist() {
  list.replaceChildren(...[...picked.values()].map((title) => {
    const item = document.createElement("li");
    item.textContent = title;
    return item;
  }));
  count.textContent = picked.size;
}

// Add or remove one track, depending on its checkbox
function pick(box) {
  if (box.checked) picked.set(box.dataset.id, box.closest("tr").cells[1].textContent);
  else picked.delete(box.dataset.id);
}

table.addEventListener("change", (event) => { pick(event.target); showTracklist(); });

// Add all tracks shown
document.getElementById("add-shown").addEventListener("click", () => {
  for (const row of table.rows) {
    if (row.hidden) continue;
    const box = row.querySelector("input");
    box.checked = true;
    pick(box);
  }
  showTracklist();
});

// Remove all tracks shown
document.getElementById("remove-shown").addEventListener("click", () => {
  for (const row of table.rows) {
    if (row.hidden) continue;
    const box = row.querySelector("input");
    box.checked = false;
    pick(box);
  }
  showTracklist();
});

// Filtering hides rows instead of reloading, so your ticks are kept
let latest = 0;   // ignores replies that arrive out of order
async function applyFilters() {
  const request = ++latest;
  const value = (id) => document.getElementById(id).value;
  const query = new URLSearchParams({
    language: value("language"), genre: value("genre"),
    tempo_max: value("tempo-max"), energy_max: value("energy-max"),
  });
  const response = await fetch("/api/filter?" + query);
  const ids = new Set((await response.json()).ids);
  if (request !== latest) return;
  const search = value("search").toLowerCase();
  for (const row of table.rows) {
    const text = (row.cells[1].textContent + " " + row.cells[2].textContent).toLowerCase();
    row.hidden = !ids.has(row.querySelector("input").dataset.id) || !text.includes(search);
  }
}
for (const id of ["search", "language", "genre", "tempo-max", "energy-max"]) {
  document.getElementById(id).addEventListener("change", applyFilters);
}

// Save the tracklist as a draft mix, then open it
document.getElementById("create-mix").addEventListener("click", async () => {
  const response = await fetch("/api/mixes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: document.getElementById("mix-name").value, track_ids: [...picked.keys()] }),
  });
  const data = await response.json();
  if (response.ok) window.location = data.url;
  else alert(data.error);
});

document.querySelectorAll('[data-bs-toggle="popover"]')
  .forEach((element) => new bootstrap.Popover(element));

// Remove all tracks from the tracklist
document.getElementById("clear-mix").addEventListener("click", () => {
  for (const box of table.querySelectorAll("input:checked")) {
    box.checked = false;
  }
  picked.clear();     // empty the saved list of picked tracks
  showTracklist();    // redraw the now-empty tracklist
});