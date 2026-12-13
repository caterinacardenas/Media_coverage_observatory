// Info buttons: on touch screens there is no hover, so a tap toggles the extra note.
// Escape or a tap elsewhere closes it.
// Each note is placed inside the window: below the button when it fits, otherwise above,
// and shifted sideways so it never runs off the left or right edge.
(function () {
  "use strict";
  const GAP = 6;
  const EDGE = 8;
  function place(info) {
    const tip = info.querySelector(".info-tip");
    if (!tip) return;
    tip.classList.add("placed");
    if (!tip.getClientRects().length) return;
    const anchor = info.querySelector("button").getBoundingClientRect();
    const viewWidth = document.documentElement.clientWidth;
    const viewHeight = window.innerHeight;
    const width = tip.offsetWidth;
    const height = tip.offsetHeight;
    let left = anchor.right - width;
    if (left < EDGE) left = anchor.left;
    left = Math.max(EDGE, Math.min(left, viewWidth - width - EDGE));
    let top = anchor.bottom + GAP;
    const roomBelow = viewHeight - anchor.bottom - GAP - EDGE;
    const roomAbove = anchor.top - GAP - EDGE;
    if (height > roomBelow && roomAbove > roomBelow) top = Math.max(EDGE, anchor.top - GAP - height);
    tip.style.left = `${Math.round(left)}px`;
    tip.style.top = `${Math.round(top)}px`;
  }
  function placeShown() {
    document.querySelectorAll(".info").forEach((info) => {
      const tip = info.querySelector(".info-tip");
      if (tip && tip.getClientRects().length) place(info);
    });
  }
  document.addEventListener("mouseover", (event) => {
    const info = event.target.closest(".info");
    if (info) place(info);
  });
  document.addEventListener("focusin", (event) => {
    const info = event.target.closest(".info");
    if (info) place(info);
  });
  window.addEventListener("scroll", placeShown, { passive: true, capture: true });
  window.addEventListener("resize", placeShown);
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
    if (open) place(info);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeAll(null);
  });
})();

// Day of events: choosing a date in the calendar loads that day, without a Go button.
// A date being typed is sent only once it is a full date inside the allowed range.
(function () {
  "use strict";
  document.documentElement.classList.add("js");
  document.addEventListener("change", (event) => {
    const input = event.target;
    if (!(input instanceof HTMLInputElement) || !input.hasAttribute("data-autosubmit")) return;
    if (!input.value || !input.checkValidity()) return;
    input.form.requestSubmit();
  });
})();
