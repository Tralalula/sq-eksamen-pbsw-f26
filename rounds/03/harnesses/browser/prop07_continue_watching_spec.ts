import { always, now, type Formula } from "@antithesishq/bombadil";
import {
  actions,
  extract,
  registerCustomAction,
  type State,
} from "@antithesishq/bombadil/browser";
export {
  noHttpErrorCodes,
  noUncaughtExceptions,
  noUnhandledPromiseRejections,
} from "@antithesishq/bombadil/browser/defaults";

const INTENT_KEY = "__sq_prop07_intent";

interface Prop07Intent {
  phase: "initial" | "reloaded";
  primaryId: string;
  primaryTitle: string;
  controlId: string;
  controlTitle: string;
}

function readIntent(window: Window): Prop07Intent {
  try {
    const raw = window.sessionStorage.getItem(INTENT_KEY);
    if (raw) return JSON.parse(raw) as Prop07Intent;
  } catch {
    // ignore
  }
  return {
    phase: "initial",
    primaryId: "",
    primaryTitle: "",
    controlId: "",
    controlTitle: "",
  };
}

interface ResumeCardInfo {
  itemId: string;
  title: string;
  hasPlayedCheckmark: boolean;
  hasProgressBar: boolean;
}

const view = extract((state: State) => {
  const { document, window } = state;
  const hash = window.location.hash || "";
  const isElemVisible = (el: Element | null): boolean => {
    if (!el) return false;
    const style = document.defaultView?.getComputedStyle(el);
    if (style && (style.display === "none" || style.visibility === "hidden")) {
      return false;
    }
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  const loading = isElemVisible(
    document.querySelector(".docspinner:not(.hide), .loading-indicator:not(.hide)"),
  );
  const onLoginScreen =
    hash.toLowerCase().includes("login") ||
    isElemVisible(document.querySelector("#loginPage:not(.hide)"));
  const onHomePage =
    hash.toLowerCase().includes("home") || hash === "" || hash === "#/";

  // Locate the "Continue Watching" section on Jellyfin's Home Screen
  let continueWatchingFound = false;
  const resumeCards: ResumeCardInfo[] = [];
  const sections = Array.from(
    document.querySelectorAll(".verticalSection, .homeSection"),
  );
  for (const sec of sections) {
    if (!isElemVisible(sec)) continue;
    const heading = sec.querySelector("h2, .sectionTitle");
    const hText = (heading?.textContent ?? "").trim().toLowerCase();
    if (hText.includes("continue watching")) {
      continueWatchingFound = true;
      const cards = Array.from(sec.querySelectorAll(".card[data-id]"));
      for (const card of cards) {
        if (!isElemVisible(card)) continue;
        const itemId = (card.getAttribute("data-id") ?? "")
          .replace(/-/g, "")
          .toLowerCase();
        const titleEl =
          card.querySelector(".cardText-first") ?? card.querySelector(".cardText");
        const title = (titleEl?.textContent ?? "").trim();
        const hasPlayedCheckmark = Boolean(
          card.querySelector(".playedIndicator, .countIndicator .check, .material-icons.check"),
        );
        const hasProgressBar = Boolean(card.querySelector(".itemProgressBar, progress"));
        resumeCards.push({
          itemId,
          title,
          hasPlayedCheckmark,
          hasProgressBar,
        });
      }
    }
  }

  const intent = readIntent(window);
  const primaryNorm = intent.primaryId.replace(/-/g, "").toLowerCase();
  const controlNorm = intent.controlId.replace(/-/g, "").toLowerCase();
  const primaryCard =
    resumeCards.find((c) => c.itemId === primaryNorm) ?? null;
  const controlCard =
    resumeCards.find((c) => c.itemId === controlNorm) ?? null;

  const readyToCheck =
    onHomePage &&
    !loading &&
    !onLoginScreen &&
    primaryNorm.length > 0 &&
    intent.phase === "reloaded";

  return {
    hash,
    loading,
    onLoginScreen,
    onHomePage,
    continueWatchingFound,
    resumeCards,
    primaryInContinueWatching: Boolean(primaryCard),
    primaryHasPlayedCheckmark: Boolean(primaryCard?.hasPlayedCheckmark),
    controlInContinueWatching: Boolean(controlCard),
    intent,
    readyToCheck,
  };
});

const reloadHome = registerCustomAction<[]>(
  "reloadHome",
  async (_document: Document, window: Window) => {
    const intent = readIntent(window);
    window.sessionStorage.setItem(
      INTENT_KEY,
      JSON.stringify({ ...intent, phase: "reloaded" }),
    );
    window.location.reload();
  },
);

/**
 * PROP-07 Continue Watching contract:
 * Once a movie is marked completely watched (even via a merged alternate version,
 * so the primary DTO reports Played=true and PlaybackPositionTicks=0), it must NOT
 * remain in the Home Screen "Continue Watching" section after reload.
 */
export const completedMovieNotInContinueWatching: Formula = always(() =>
  now(() => view.current.readyToCheck).implies(
    now(() => !view.current.primaryInContinueWatching),
  ),
);

/**
 * Control check: the single-version completed control movie must never appear in Continue Watching.
 */
export const completedControlNotInContinueWatching: Formula = always(() =>
  now(() => view.current.readyToCheck).implies(
    now(() => !view.current.controlInContinueWatching),
  ),
);

export const homeViewer = actions(() => {
  const v = view.current;
  if (v.loading || v.onLoginScreen || !v.onHomePage) {
    return ["Wait"];
  }
  if (v.intent.phase === "initial") {
    return [reloadHome()];
  }
  return ["Wait"];
});
