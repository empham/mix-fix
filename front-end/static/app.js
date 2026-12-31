// Keeps the tracklist in step with the checkboxes.
//        Coding: Claude   
// Coding Review:

const table = document.getElementById("track-table");
const list = document.getElementById("track-list");
const count = document.getElementById("track-count");

// Runs whenever any checkbox in the table changes
table.addEventListener("change", () => {
  list.innerHTML = "";                                  // start the list again
  for (const box of table.querySelectorAll("input:checked")) {
    const item = document.createElement("li");
    item.textContent = box.closest("tr").cells[1].textContent;   // the Title column
    list.appendChild(item);
  }
  count.textContent = list.children.length;
});

// Find every element marked as a popover and activate it
document.querySelectorAll('[data-bs-toggle="popover"]')
  .forEach((element) => new bootstrap.Popover(element));