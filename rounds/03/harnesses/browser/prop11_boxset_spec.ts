/**
 * Bombadil 0.9.0 Browser Specification — B3 / PROP-11
 * BoxSet Collection Ordered-Set Idempotency, Exact Card Count & Reload Durability
 *
 * Contract under test (Jellyfin 12.4.0, commit 83d0d0e7f76e23e2e085c8ff67d28b772d35967d):
 *   1. On a BoxSet detail page (`#!/details?id=<collectionId>` or `#/details?id=<collectionId>`),
 *      rendered collection item cards MUST have:
 *      - Zero duplicate `data-id` values and zero duplicate distinct fixture titles;
 *      - Exact membership and count matching the independent ordered-set model (`expectedIds`)
 *        both immediately and across full browser reloads (`location.reload()`).
 *   2. Paired arms (configured by `run_local_browser_session.py`):
 *      - `sequential_ui` (Clean Split-Call Control — plausible PASS): Real Web UI sequential
 *        `Add to collection` modal submissions (including re-adding an already-present item)
 *        issue separate `POST /Collections/{id}/Items?ids=<id>` calls, hitting
 *        `currentLinkedChildrenIds.Contains(id)` and preserving an exact duplicate-free set.
 *      - `single_call_dup` (Positive Control / API-seeded witness): BoxSet seeded via
 *        `POST /Collections/{id}/Items?ids=A,B,B,C` (intra-call snapshot bug); tests whether
 *        rendered `#!/details` cards expose the duplicate `B` visually or mask it relative to
 *        the raw backend `LinkedChildren` rows checked by the orchestrator.
 *      - `double_click` (Concurrent UI Race Probe): Rapid double-click on the `Add to collection`
 *        modal submit button for a new item `M4` to probe whether two overlapping
 *        `AddToCollectionAsync` snapshots persist a duplicate link visible after reload.
 */

import { always, eventually, now, type Formula } from "@antithesishq/bombadil";
import {
  actions,
  extract,
  registerCustomAction,
  type State,
} from "@antithesishq/bombadil/browser";

export {
  noConsoleErrors,
  noHttpErrorCodes,
  noUncaughtExceptions,
  noUnhandledPromiseRejections,
} from "@antithesishq/bombadil/browser/defaults";

const MODEL_KEY = "__sq_prop11_model";
const NETLOG_KEY = "__sq_net_log";

type BoxSetCardSnapshot = {
  itemId: string;
  title: string;
};

type BoxSetModel = {
  seq: number;
  arm: "sequential_ui" | "single_call_dup" | "double_click";
  collectionId: string;
  collectionName: string;
  moviesLibraryUrl: string;
  collectionUrl: string;
  expectedIds: string[];
  expectedTitles: string[];
  pendingAddIds: string[];
  phase:
    | "init"
    | "on_library"
    | "modal_open"
    | "navigating_collection"
    | "reloading"
    | "reloaded"
    | "done";
  reloadCount: number;
  targetReloads: number;
};

function defaultModel(): BoxSetModel {
  return {
    seq: 0,
    arm: "sequential_ui",
    collectionId: "",
    collectionName: "SciFiBox",
    moviesLibraryUrl: "",
    collectionUrl: "",
    expectedIds: [],
    expectedTitles: [],
    pendingAddIds: [],
    phase: "init",
    reloadCount: 0,
    targetReloads: 2,
  };
}

function readJsonStorage<T>(window: Window, key: string, fallback: T): T {
  try {
    const raw = window.sessionStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

function queryCollectionCards(document: Document): BoxSetCardSnapshot[] {
  const selectors = [
    ".childrenItemsContainer .card",
    "#childrenContent .card",
    "#childrenCollapsible .card",
    ".detailPageContent .itemsContainer .card",
  ];
  for (const sel of selectors) {
    const els = Array.from(document.querySelectorAll(sel));
    if (els.length > 0) {
      return els
        .map((el) => {
          const itemId =
            el.getAttribute("data-id") ??
            el.querySelector("[data-id]")?.getAttribute("data-id") ??
            "";
          const titleEl =
            el.querySelector(".cardText-first") ??
            el.querySelector(".cardText") ??
            el;
          return {
            itemId,
            title: (titleEl.textContent ?? "").trim().split("\n")[0]?.trim() ?? "",
          };
        })
        .filter((c) => c.itemId !== "" || c.title !== "");
    }
  }
  return [];
}

function setsEqual(a: string[], b: string[]): boolean {
  const sa = new Set(a);
  const sb = new Set(b);
  if (sa.size !== sb.size) return false;
  for (const x of sa) {
    if (!sb.has(x)) return false;
  }
  return true;
}

const view = extract((state: State) => {
  const { document, window } = state;
  const hash = window.location.hash || "";
  const lowerHash = hash.toLowerCase();
  const isElemVisible = (sel: string): boolean => {
    const el = document.querySelector(sel);
    if (!el) return false;
    const style = document.defaultView?.getComputedStyle(el);
    if (style && (style.display === "none" || style.visibility === "hidden")) return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  };
  const loading = isElemVisible(".docspinner:not(.hide), .loading-indicator:not(.hide)");
  const onLoginScreen =
    lowerHash.includes("login") ||
    isElemVisible("#loginPage:not(.hide)");
  const modalOpen = Boolean(
    document.querySelector(
      ".dialogContainer .formDialogContent, .collectionEditor, .dialog.opened form",
    ),
  );
  const submitEnabled = Boolean(
    document.querySelector(
      ".dialogContainer button[type='submit']:not([disabled]), .dialog.opened button[type='submit']:not([disabled])",
    ),
  );

  const model = readJsonStorage<BoxSetModel>(window, MODEL_KEY, defaultModel());
  const onCollectionPage =
    lowerHash.includes("details") &&
    model.collectionId !== "" &&
    lowerHash.includes(model.collectionId.toLowerCase());

  const collectionCards = onCollectionPage ? queryCollectionCards(document) : [];
  const renderedIds = collectionCards.map((c) => c.itemId);
  const renderedTitles = collectionCards.map((c) => c.title);
  const hasDuplicateIds = new Set(renderedIds).size !== renderedIds.length;
  const hasDuplicateTitles = new Set(renderedTitles).size !== renderedTitles.length;

  const netLog = readJsonStorage<
    { method: string; path: string; status: number; ts: number }[]
  >(window, NETLOG_KEY, []);
  const collectionRequests = netLog
    .filter((entry) => /\/Collections/i.test(entry.path))
    .slice(-10);

  const eligibleCheck =
    onCollectionPage &&
    !loading &&
    !modalOpen &&
    !onLoginScreen &&
    model.seq > 0 &&
    model.phase === "reloaded" &&
    model.expectedIds.length > 0;

  return {
    hash,
    loading,
    onLoginScreen,
    modalOpen,
    submitEnabled,
    onCollectionPage,
    collectionCards,
    renderedIds,
    renderedTitles,
    hasDuplicateIds,
    hasDuplicateTitles,
    model,
    collectionRequestCount: collectionRequests.length,
    eligibleCheck,
  };
});

/**
 * Custom action: Navigate to the Movies library view to perform real Web UI
 * "Add to collection" modal interactions for the next pending item.
 */
const openMoviesLibrary = registerCustomAction<[]>(
  "openMoviesLibrary",
  async (_document: Document, window: Window) => {
    const model = readJsonStorage<BoxSetModel>(window, MODEL_KEY, defaultModel());
    if (!model.moviesLibraryUrl) {
      return;
    }
    window.sessionStorage.setItem(
      MODEL_KEY,
      JSON.stringify({ ...model, seq: model.seq + 1, phase: "on_library" }),
    );
    window.location.href = model.moviesLibraryUrl;
  },
);

/**
 * Custom action: Open the next pending movie's `...` menu and choose "Add to collection".
 */
const openAddToCollectionModal = registerCustomAction<[string]>(
  "openAddToCollectionModal",
  async (document: Document, window: Window, movieId: string) => {
    const model = readJsonStorage<BoxSetModel>(window, MODEL_KEY, defaultModel());
    const card = document.querySelector(
      `.card[data-id='${movieId}'], [data-id='${movieId}']`,
    );
    if (!card) {
      return;
    }
    const menuBtn = card.querySelector(
      "button[data-action='menu'], .btnUserMenu, .cardOverlayButton-hover[data-action='menu']",
    ) as HTMLElement | null;
    if (menuBtn) {
      menuBtn.click();
    } else {
      card.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
    }
    await new Promise<void>((resolve) => window.setTimeout(resolve, 400));
    const addBtn = Array.from(
      document.querySelectorAll(".actionSheetMenuItem, [role='menuitem']"),
    ).find((el) =>
      (el.textContent ?? "").trim().toLowerCase().includes("add to collection"),
    ) as HTMLElement | undefined;
    if (addBtn) {
      addBtn.click();
      await new Promise<void>((resolve) => window.setTimeout(resolve, 400));
      window.sessionStorage.setItem(
        MODEL_KEY,
        JSON.stringify({ ...model, seq: model.seq + 1, phase: "modal_open" }),
      );
    }
  },
);

/**
 * Custom action: Select the target BoxSet inside the real "Add to collection" modal
 * and submit (either single click for `sequential_ui` or rapid double-click for `double_click`).
 */
const submitAddToCollectionModal = registerCustomAction<[]>(
  "submitAddToCollectionModal",
  async (document: Document, window: Window) => {
    const model = readJsonStorage<BoxSetModel>(window, MODEL_KEY, defaultModel());
    const select = document.querySelector(
      ".dialogContainer select#selectCollectionToAddTo, .dialogContainer select",
    ) as HTMLSelectElement | null;
    if (select) {
      const opt = Array.from(select.options).find(
        (o) =>
          o.value.toLowerCase() === model.collectionId.toLowerCase() ||
          (o.textContent ?? "").trim() === model.collectionName,
      );
      if (opt) {
        select.value = opt.value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }
    const submitBtn = document.querySelector(
      ".dialogContainer button[type='submit'], .dialog.opened button[type='submit']",
    ) as HTMLElement | null;
    if (!submitBtn) {
      return;
    }
    if (model.arm === "double_click") {
      // Rapid back-to-back click probe for concurrent AddToCollectionAsync snapshot race
      submitBtn.click();
      submitBtn.click();
    } else {
      submitBtn.click();
    }
    await new Promise<void>((resolve) => window.setTimeout(resolve, 1200));
    const [addedId, ...rest] = model.pendingAddIds;
    const expectedIds =
      addedId && !model.expectedIds.includes(addedId)
        ? [...model.expectedIds, addedId]
        : model.expectedIds;
    window.sessionStorage.setItem(
      MODEL_KEY,
      JSON.stringify({
        ...model,
        seq: model.seq + 1,
        expectedIds,
        pendingAddIds: rest,
        phase: "navigating_collection",
      }),
    );
    if (model.collectionUrl) {
      window.location.href = model.collectionUrl;
    }
  },
);

/**
 * Custom action: Reload the BoxSet detail page to verify persistence across full page refresh.
 */
const reloadCollectionPage = registerCustomAction<[]>(
  "reloadCollectionPage",
  async (_document: Document, window: Window) => {
    const model = readJsonStorage<BoxSetModel>(window, MODEL_KEY, defaultModel());
    window.sessionStorage.setItem(
      MODEL_KEY,
      JSON.stringify({
        ...model,
        seq: model.seq + 1,
        phase: "reloaded",
        reloadCount: model.reloadCount + 1,
      }),
    );
    window.location.reload();
  },
);

/**
 * Custom action: Advance after a verified reload checkpoint (either queue another UI add
 * or complete the reload cycle).
 */
const advanceAfterReload = registerCustomAction<[]>(
  "advanceAfterReload",
  async (_document: Document, window: Window) => {
    const model = readJsonStorage<BoxSetModel>(window, MODEL_KEY, defaultModel());
    const nextPhase =
      model.pendingAddIds.length > 0
        ? "init"
        : model.reloadCount < model.targetReloads
          ? "navigating_collection"
          : "done";
    window.sessionStorage.setItem(
      MODEL_KEY,
      JSON.stringify({ ...model, seq: model.seq + 1, phase: nextPhase }),
    );
  },
);

/**
 * Property 1 (Zero duplicate cards on BoxSet detail page across reload):
 * Every rendered card on `#!/details?id=<collectionId>` MUST have a unique `itemId`
 * and unique title (for distinct fixture movies).
 */
export const boxSetNoDuplicateRenderedCards: Formula = always(() =>
  now(() => view.current.eligibleCheck).implies(
    now(() => !view.current.hasDuplicateIds && !view.current.hasDuplicateTitles),
  ),
);

/**
 * Property 2 (Exact membership & count persistence across reload):
 * Rendered card count and item-ID set MUST exactly match the independent ordered-set model.
 */
export const boxSetExactMembershipSurvivesReload: Formula = always(() =>
  now(() => view.current.eligibleCheck).implies(
    now(
      () =>
        view.current.renderedIds.length === view.current.model.expectedIds.length &&
        setsEqual(view.current.renderedIds, view.current.model.expectedIds),
    ),
  ),
);

/**
 * Property 3 (Bounded reload progress):
 * When navigating to the BoxSet detail page for verification, it must settle into an eligible
 * post-reload check within 15 seconds.
 */
export const collectionReloadSettles: Formula = always(() =>
  now(() => view.current.model.phase === "navigating_collection").implies(
    eventually(() => view.current.eligibleCheck).within(15, "seconds"),
  ),
);

export const boxSetUser = actions(() => {
  const v = view.current;
  if (v.loading || v.onLoginScreen) {
    return ["Wait"];
  }

  const m = v.model;

  if (m.phase === "init") {
    if (m.pendingAddIds.length > 0 && m.moviesLibraryUrl) {
      return [openMoviesLibrary()];
    }
    if (v.onCollectionPage) {
      return [reloadCollectionPage()];
    }
    return ["Wait"];
  }

  if (m.phase === "on_library") {
    const nextMovieId = m.pendingAddIds[0];
    if (nextMovieId) {
      return [openAddToCollectionModal(nextMovieId)];
    }
    return ["Wait"];
  }

  if (m.phase === "modal_open") {
    if (v.modalOpen && v.submitEnabled) {
      return [submitAddToCollectionModal()];
    }
    return ["Wait"];
  }

  if (m.phase === "navigating_collection") {
    if (v.onCollectionPage && !v.modalOpen) {
      return [reloadCollectionPage()];
    }
    return ["Wait"];
  }

  if (m.phase === "reloaded") {
    return {
      branches: [
        [4, { value: advanceAfterReload() }],
        [1, { value: "Wait" }],
      ],
    };
  }

  return ["Wait"];
});
