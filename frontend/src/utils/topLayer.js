let cachedDisplayTransitionSupport;

/**
 * Probes whether discrete `display` transitions + `overlay` actually keep a top-layer element
 * visible while closing (Chrome/Edge yes; Firefox bug 1882408 / Safari need data-closing).
 */
export function canTransitionDisplay() {
  if (typeof window === "undefined" || !document.body) return false;
  if (cachedDisplayTransitionSupport !== undefined) {
    return cachedDisplayTransitionSupport;
  }
  if (!window.CSS?.supports?.("transition-behavior", "allow-discrete")) {
    cachedDisplayTransitionSupport = false;
    return false;
  }
  const probe = document.createElement("div");
  probe.style.cssText =
    "position:fixed;inset:0;pointer-events:none;opacity:0;transition:display 1s allow-discrete !important;display:block;";
  document.body.appendChild(probe);
  getComputedStyle(probe).display;
  probe.style.display = "none";
  cachedDisplayTransitionSupport = getComputedStyle(probe).display === "block";
  probe.remove();
  return cachedDisplayTransitionSupport;
}

export function supportsTopLayerExit() {
  if (typeof window === "undefined") return false;
  return Boolean(window.CSS?.supports?.("overlay", "auto") && canTransitionDisplay());
}

/**
 * Animates a native <dialog> closed without snapping away in browsers lacking discrete display exit.
 */
export async function closeDialogAnimated(dialogEl) {
  if (!dialogEl || !dialogEl.open) return;
  if (!supportsTopLayerExit()) {
    dialogEl.setAttribute("data-closing", "");
    const animations = dialogEl.getAnimations ? dialogEl.getAnimations({ subtree: true }) : [];
    if (animations.length > 0) {
      await Promise.race([
        Promise.allSettled(animations.map((a) => a.finished)),
        new Promise((resolve) => setTimeout(resolve, 250)),
      ]);
    }
    if (!dialogEl.hasAttribute("data-closing")) return;
    dialogEl.removeAttribute("data-closing");
  }
  if (dialogEl.open) {
    dialogEl.close();
  }
  dialogEl.returnValue = "";
}

export function supportsNativePopover() {
  if (typeof HTMLElement === "undefined") return false;
  return Object.hasOwn(HTMLElement.prototype, "popover");
}
