// Info buttons: on touch screens there is no hover, so a tap toggles the extra note.
// Escape or a tap elsewhere closes it.
(function () {
  "use strict";
  function closeAll(except) {
    document.querySelectorAll(".info.open").forEach((info) => {
      if (info !== except) {
        info.classList.remove("open");
        info.querySelector("button").setAttribute("aria-expanded", "false");
      }
    });
  }
  document.addEventListener("click", (event) => {
    const button = event.target.closest(".info button");
    if (!button) { closeAll(null); return; }
    const info = button.parentElement;
    const open = !info.classList.contains("open");
    closeAll(info);
    info.classList.toggle("open", open);
    button.setAttribute("aria-expanded", String(open));
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeAll(null);
  });
})();
