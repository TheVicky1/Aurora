export const LOADER_DURATION_MS = 2500;
export const REDUCED_MOTION_DURATION_MS = 1200;
export const LOADER_SESSION_KEY = "aurora-loader-shown";

export function initAuroraLogoLoader()       {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return;
  }

  const loaderEl = document.getElementById("aurora-loader");
  const replayBtn = document.getElementById("replay-loader-btn")                            ;
  if (!loaderEl || !replayBtn) {
    return;
  }

  if (loaderEl.getAttribute("data-initialized") === "true") return;
  loaderEl.setAttribute("data-initialized", "true");

  const loader = loaderEl;
  const replay = replayBtn;
  let timerId                = null;

  function getActiveDurationMs()         {
    const reduced =
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    return reduced ? REDUCED_MOTION_DURATION_MS : LOADER_DURATION_MS;
  }

  function finishLoader()       {
    if (timerId !== null) {
      window.clearTimeout(timerId);
      timerId = null;
    }
    loader.setAttribute("data-state", "complete");
    loader.setAttribute("aria-hidden", "true");
    document.body.setAttribute("data-hero-ready", "true");
    replay.hidden = true;
  }

  function startLoader()       {
    if (timerId !== null) {
      window.clearTimeout(timerId);
      timerId = null;
    }
    replay.hidden = true;
    document.body.setAttribute("data-hero-ready", "false");
    loader.setAttribute("data-state", "reset");
    loader.removeAttribute("aria-hidden");

    // Establish the initial SVG and CSS keyframe state before the reveal.
    void loader.offsetWidth;

    loader.setAttribute("data-state", "playing");
    timerId = window.setTimeout(finishLoader, getActiveDurationMs());
  }

  const skipOpeningReveal = document.documentElement.dataset.auroraLoaderSeen === "true";
  try {
    window.sessionStorage.setItem(LOADER_SESSION_KEY, "true");
  } catch {
    // Storage restrictions must not prevent the page from opening.
  }
  if (skipOpeningReveal) finishLoader();
  else startLoader();
}

if (typeof window !== "undefined") {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => initAuroraLogoLoader());
  } else {
    initAuroraLogoLoader();
  }
}
