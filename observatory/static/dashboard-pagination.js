// Turn the existing links into panel updates when JavaScript is available.
const pagingFields = {
  topics: ["topics", "topic_page"],
  events: ["event_page"],
};
const pending = new Map();
const displayed = new Map();

function pagingState(name, url) {
  return pagingFields[name].map((field) => url.searchParams.get(field)).join("/");
}

function copyPaging(name, source, destination) {
  for (const field of pagingFields[name]) {
    const value = source.searchParams.get(field);
    if (value === null) destination.searchParams.delete(field);
    else destination.searchParams.set(field, value);
  }
}

function syncPagingControls() {
  const current = new URL(window.location.href);
  const input = document.querySelector('form[aria-label="Filter coverage"] input[name="topics"]');
  input.disabled = current.searchParams.get("topics") !== "all";
  for (const [name, other] of [["topics", "events"], ["events", "topics"]]) {
    const panel = document.querySelector(`[data-dashboard-panel="${name}"]`);
    for (const link of panel.querySelectorAll(".pagination a, .topic-options a")) {
      const url = new URL(link.href);
      copyPaging(other, current, url);
      link.href = url.href;
    }
  }
}

// An unavailable publisher image should leave the same layout as a missing image.
document.addEventListener("error", (event) => {
  if (event.target instanceof HTMLImageElement && event.target.classList.contains("topic-photo")) {
    event.target.remove();
  }
}, true);
for (const image of document.querySelectorAll(".topic-photo")) {
  if (image.complete && image.naturalWidth === 0) image.remove();
}

for (const name of Object.keys(pagingFields)) {
  displayed.set(name, pagingState(name, new URL(window.location.href)));
}

async function refreshPanel(name, url) {
  const panel = document.querySelector(`[data-dashboard-panel="${name}"]`);
  const request = new URL(url);
  request.searchParams.set("fragment", name);
  request.hash = "";
  pending.get(name)?.abort();
  const controller = new AbortController();
  pending.set(name, controller);
  panel.setAttribute("aria-busy", "true");

  try {
    const response = await fetch(request, { signal: controller.signal });
    if (!response.ok) throw new Error("Could not load panel");
    const markup = new DOMParser().parseFromString(await response.text(), "text/html");
    const replacement = markup.querySelector(`[data-dashboard-panel="${name}"]`);
    if (controller.signal.aborted) return null;
    if (!replacement) throw new Error("Missing panel");
    panel.replaceWith(replacement);
    displayed.set(name, pagingState(name, url));
    return replacement;
  } catch (error) {
    if (controller.signal.aborted) return null;
    throw error;
  } finally {
    if (pending.get(name) === controller) {
      pending.delete(name);
      panel.removeAttribute("aria-busy");
    }
  }
}

document.addEventListener("click", async (event) => {
  if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
    return;
  }
  const link = event.target.closest(".pagination a, .topic-options a");
  const name = link?.closest("[data-dashboard-panel]")?.dataset.dashboardPanel;
  if (!name || link.target) return;

  const clicked = new URL(link.href);
  const target = new URL(window.location.href);
  if (clicked.origin !== target.origin || clicked.pathname !== target.pathname) return;
  event.preventDefault();
  copyPaging(name, clicked, target);
  target.hash = clicked.hash;
  if (!pending.has(name) && pagingState(name, target) === displayed.get(name)) return;

  const request = new URL(target);
  for (const field of ["day", "start", "end", "outlet"]) {
    if (!request.searchParams.has(field) && clicked.searchParams.has(field)) {
      request.searchParams.set(field, clicked.searchParams.get(field));
    }
  }

  try {
    const panel = await refreshPanel(name, request);
    if (!panel) return;
    const updated = new URL(window.location.href);
    copyPaging(name, target, updated);
    updated.hash = target.hash;
    if (updated.href !== window.location.href) history.pushState(null, "", updated);
    syncPagingControls();

    const heading = panel.querySelector("h2");
    heading.focus({ preventScroll: true });
    const position = heading.getBoundingClientRect();
    if (position.top < 0 || position.bottom > window.innerHeight) {
      panel.scrollIntoView({ block: "start" });
    }
    document.querySelector("#dashboard-page-status").textContent = heading.textContent + " updated.";
  } catch {
    const fallback = new URL(window.location.href);
    copyPaging(name, target, fallback);
    fallback.hash = target.hash;
    window.location.assign(fallback);
  }
});

window.addEventListener("popstate", async () => {
  for (const controller of pending.values()) controller.abort();
  const url = new URL(window.location.href);
  try {
    await Promise.all(Object.keys(pagingFields).filter(
      (name) => displayed.get(name) !== pagingState(name, url),
    ).map((name) => refreshPanel(name, url)));
    syncPagingControls();
  } catch {
    window.location.reload();
  }
});
