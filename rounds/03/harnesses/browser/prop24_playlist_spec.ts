/**
 * Bombadil 0.9.0 Browser Specification — B1 / PROP-24
 * Shared Playlist Visibility-Filtered Reordering & Reload Durability
 *
 * Contract under test (Jellyfin 12.4.0, commit 83d0d0e7f76e23e2e085c8ff67d28b772d35967d):
 *   1. When a shared editor reorders visible items in a playlist (`#!/details?id=<playlistId>`
 *      or `#/details?id=<playlistId>`) via drag-and-drop (`POST /Playlists/{id}/Items/{entryId}/Move/{newIndex}`),
 *      the visible item order MUST match the independent remove-and-insert model
 *      `expectedMove(preOrder, fromIdx, toIdx)` both after the drop settles and after a full
 *      browser reload (`location.reload()`).
 *   2. Paired arms (configured by `run_local_browser_session.py`):
 *      - Witness A (`[V1, H1, V2, V3]`, editor sees `[V1, V2, V3]`, move 0 -> 1):
 *        `PlaylistManager.MoveItemAsync` computes `newPriorItemIndex` before removing `V1`,
 *        selecting `V1` itself -> stored `[H1, V1, V2, V3]`, HTTP 204, optimistic UI shows
 *        `[V2, V1, V3]`, then full reload snaps back to `[V1, V2, V3]`.
 *      - Witness B (`[V1, V2, H1, V3]`, editor sees `[V1, V2, V3]`, move 0 -> 2):
 *        Also exercises `newIndex >= newList.Count` comparing visible index 2 against full length 3.
 *      - Clean Control (`[V1, V2, V3]`, all visible, move 0 -> 1 or 0 -> 2):
 *        Server persists `[V2, V1, V3]` / `[V2, V3, V1]` and reload preserves the moved order.
 *
 * Notes on Bombadil specification hygiene:
 *   - Default browser properties are exported by name rather than `export *`, so unrestricted
 *     `defaultActions` do not click out of the playlist fixture or log the editor out.
 *   - Intent is persisted in `window.sessionStorage` (surviving `location.reload()`) and is
 *     strictly separated from the rendered DOM under test.
 *   - Drag gestures use Bombadil's native CDP `MouseDrag` action (trusted Chrome pointer input)
 *     against the real `.listViewDragHandle` / `.listItem` coordinates extracted from the DOM.
 */

import { always, eventually, now, type Formula } from "@antithesishq/bombadil";
import {
  actions,
  extract,
  registerCustomAction,
  type ActionTemplate,
  type State,
} from "@antithesishq/bombadil/browser";

export {
  noConsoleErrors,
  noHttpErrorCodes,
  noUncaughtExceptions,
  noUnhandledPromiseRejections,
} from "@antithesishq/bombadil/browser/defaults";

const INTENT_KEY = "__sq_prop24_intent";
const CONFIG_KEY = "__sq_prop24_config";
const NETLOG_KEY = "__sq_net_log";

type PlaylistRowSnapshot = {
  idx: number;
  itemId: string;
  playlistItemId: string;
  title: string;
  handleX: number;
  handleY: number;
  centerX: number;
  centerY: number;
  top: number;
  bottom: number;
  height: number;
  hasDragHandle: boolean;
};

type MoveIntent = {
  seq: number;
  phase: "idle" | "staged" | "reloading" | "reloaded" | "verified";
  fromIdx: number;
  toIdx: number;
  movedItemId: string;
  movedPlaylistItemId: string;
  preOrder: string[];
  preTitles: string[];
  expectedOrder: string[];
  optimisticOrder: string[];
  optimisticTitles: string[];
  stagedAtMs: number;
  reloadedAtMs: number;
};

type FixtureConfig = {
  arm: string;
  playlistId: string;
  preferredFromIdx: number;
  preferredToIdx: number;
};

function expectedMove(order: string[], fromIdx: number, toIdx: number): string[] {
  const next = order.slice();
  if (
    fromIdx < 0 ||
    toIdx < 0 ||
    fromIdx >= next.length ||
    toIdx >= next.length ||
    fromIdx === toIdx
  ) {
    return next;
  }
  const [moved] = next.splice(fromIdx, 1);
  next.splice(toIdx, 0, moved!);
  return next;
}

function arraysEqual(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((v, i) => v === b[i]);
}

function defaultIntent(): MoveIntent {
  return {
    seq: 0,
    phase: "idle",
    fromIdx: -1,
    toIdx: -1,
    movedItemId: "",
    movedPlaylistItemId: "",
    preOrder: [],
    preTitles: [],
    expectedOrder: [],
    optimisticOrder: [],
    optimisticTitles: [],
    stagedAtMs: 0,
    reloadedAtMs: 0,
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

function queryPlaylistRows(document: Document): Element[] {
  const selectors = [
    ".childrenItemsContainer .listItem",
    "#childrenContent .listItem",
    ".itemsContainer .listItem",
    ".listView .listItem",
  ];
  for (const sel of selectors) {
    const found = Array.from(document.querySelectorAll(sel)).filter((el) => {
      const style = document.defaultView?.getComputedStyle(el);
      if (style && (style.display === "none" || style.visibility === "hidden")) {
        return false;
      }
      const rect = el.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0;
    });
    if (found.length > 0) {
      return found;
    }
  }
  return [];
}

const view = extract((state: State) => {
  const { document, window } = state;
  const hash = window.location.hash || "";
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
    hash.toLowerCase().includes("login") ||
    isElemVisible("#loginPage:not(.hide)");

  const rowEls = queryPlaylistRows(document);
  const rows: PlaylistRowSnapshot[] = rowEls.map((el, idx) => {
    const rect = el.getBoundingClientRect();
    const handleEl = el.querySelector(
      ".listViewDragHandle, .btnSortable, [data-action='move'], .dragHandle",
    );
    const handleRect = handleEl ? handleEl.getBoundingClientRect() : rect;
    const titleEl =
      el.querySelector(".listItemBodyText") ??
      el.querySelector(".listItem-title") ??
      el.querySelector(".cardText-first") ??
      el;
    return {
      idx,
      itemId: el.getAttribute("data-id") ?? "",
      playlistItemId: el.getAttribute("data-playlistitemid") ?? "",
      title: (titleEl.textContent ?? "").trim().split("\n")[0]?.trim() ?? "",
      handleX: Math.round(handleRect.left + handleRect.width / 2),
      handleY: Math.round(handleRect.top + handleRect.height / 2),
      centerX: Math.round(rect.left + rect.width / 2),
      centerY: Math.round(rect.top + rect.height / 2),
      top: Math.round(rect.top),
      bottom: Math.round(rect.bottom),
      height: Math.round(rect.height),
      hasDragHandle: Boolean(handleEl && handleRect.width > 0 && handleRect.height > 0),
    };
  });

  const intent = readJsonStorage<MoveIntent>(window, INTENT_KEY, defaultIntent());
  const config = readJsonStorage<FixtureConfig>(window, CONFIG_KEY, {
    arm: "witness",
    playlistId: "",
    preferredFromIdx: 0,
    preferredToIdx: 1,
  });
  const netLog = readJsonStorage<
    { method: string; path: string; status: number; ts: number }[]
  >(window, NETLOG_KEY, []);
  const moveRequests = netLog
    .filter((entry) => entry.method === "POST" && /\/Playlists\/[^/]+\/Items\/[^/]+\/Move\//i.test(entry.path))
    .slice(-10);

  const onPlaylistPage =
    hash.toLowerCase().includes("details") &&
    (config.playlistId === "" ||
      hash.toLowerCase().includes(config.playlistId.toLowerCase()));

  const visibleIds = rows.map((r) => r.itemId);
  const visibleTitles = rows.map((r) => r.title);
  const eligibleReloadCheck =
    onPlaylistPage &&
    !loading &&
    !onLoginScreen &&
    rows.length >= 2 &&
    intent.seq > 0 &&
    intent.phase === "reloaded" &&
    intent.expectedOrder.length === rows.length;

  return {
    hash,
    onPlaylistPage,
    onLoginScreen,
    loading,
    rows,
    visibleIds,
    visibleTitles,
    intent,
    config,
    moveRequestCount: moveRequests.length,
    lastMoveRequest: moveRequests.length > 0 ? moveRequests[moveRequests.length - 1]! : null,
    eligibleReloadCheck,
    lastActionWasDrag: Boolean(
      state.lastAction &&
        typeof state.lastAction === "object" &&
        "MouseDrag" in state.lastAction,
    ),
  };
});

/**
 * Custom action: Stage an editor reorder intent into `sessionStorage` immediately before
 * executing Bombadil's native CDP `MouseDrag` action. Keeps intent independent of DOM mutation.
 */
const stageMoveIntent = registerCustomAction<[number, number]>(
  "stageMoveIntent",
  async (document: Document, window: Window, fromIdx: number, toIdx: number) => {
    const rowEls = queryPlaylistRows(document);
    const preOrder = rowEls.map((el) => el.getAttribute("data-id") ?? "");
    const prePlaylistItemIds = rowEls.map(
      (el) => el.getAttribute("data-playlistitemid") ?? "",
    );
    const preTitles = rowEls.map((el) => {
      const t =
        el.querySelector(".listItemBodyText") ??
        el.querySelector(".listItem-title") ??
        el;
      return (t.textContent ?? "").trim().split("\n")[0]?.trim() ?? "";
    });
    if (
      fromIdx < 0 ||
      toIdx < 0 ||
      fromIdx >= preOrder.length ||
      toIdx >= preOrder.length ||
      fromIdx === toIdx
    ) {
      return;
    }
    const prev = readJsonStorage<MoveIntent>(window, INTENT_KEY, defaultIntent());
    const nextIntent: MoveIntent = {
      seq: prev.seq + 1,
      phase: "staged",
      fromIdx,
      toIdx,
      movedItemId: preOrder[fromIdx] ?? "",
      movedPlaylistItemId: prePlaylistItemIds[fromIdx] ?? "",
      preOrder,
      preTitles,
      expectedOrder: expectedMove(preOrder, fromIdx, toIdx),
      optimisticOrder: [],
      optimisticTitles: [],
      stagedAtMs: Date.now(),
      reloadedAtMs: 0,
    };
    window.sessionStorage.setItem(INTENT_KEY, JSON.stringify(nextIntent));
  },
);

/**
 * Custom action: After the native CDP `MouseDrag` finishes and the UI settles, snapshot the
 * pre-reload optimistic DOM order into `sessionStorage`, transition phase to `"reloaded"`,
 * and issue a real full browser reload (`window.location.reload()`).
 */
const captureOptimisticAndReload = registerCustomAction<[]>(
  "captureOptimisticAndReload",
  async (document: Document, window: Window) => {
    const intent = readJsonStorage<MoveIntent>(window, INTENT_KEY, defaultIntent());
    if (intent.phase !== "staged") {
      return;
    }
    // Brief settle for Jellyfin Web's async POST /Playlists/{id}/Items/{entryId}/Move/{newIndex}
    await new Promise<void>((resolve) => window.setTimeout(resolve, 1200));
    const rowEls = queryPlaylistRows(document);
    const optimisticOrder = rowEls.map((el) => el.getAttribute("data-id") ?? "");
    const optimisticTitles = rowEls.map((el) => {
      const t =
        el.querySelector(".listItemBodyText") ??
        el.querySelector(".listItem-title") ??
        el;
      return (t.textContent ?? "").trim().split("\n")[0]?.trim() ?? "";
    });
    const nextIntent: MoveIntent = {
      ...intent,
      phase: "reloaded",
      optimisticOrder,
      optimisticTitles,
      reloadedAtMs: Date.now(),
    };
    window.sessionStorage.setItem(INTENT_KEY, JSON.stringify(nextIntent));
    window.location.reload();
  },
);

/**
 * Custom action: Once a post-reload check has passed on a clean control, mark the sequence
 * verified so Bombadil can generate additional moves (forward and backward) during the run.
 */
const markVerifiedReady = registerCustomAction<[]>(
  "markVerifiedReady",
  async (_document: Document, window: Window) => {
    const intent = readJsonStorage<MoveIntent>(window, INTENT_KEY, defaultIntent());
    if (intent.phase === "reloaded") {
      window.sessionStorage.setItem(
        INTENT_KEY,
        JSON.stringify({ ...intent, phase: "verified" }),
      );
    }
  },
);

/**
 * Property 1 (Primary PROP-24 contract):
 * After a shared editor drags a visible playlist entry from `fromIdx` to `toIdx` and reloads
 * the page, the rendered visible item order MUST match `expectedMove(preOrder, fromIdx, toIdx)`.
 * In the `[V1, H1, V2, V3]` witness moving 0 -> 1, the optimistic DOM shows `[V2, V1, V3]`
 * while reload snaps back to `[V1, V2, V3]`, violating this rule.
 */
export const playlistMovePersistsAcrossReload: Formula = always(() =>
  now(() => view.current.eligibleReloadCheck).implies(
    now(() =>
      arraysEqual(view.current.visibleIds, view.current.intent.expectedOrder),
    ),
  ),
);

/**
 * Property 2 (No unexpected session drop during playlist editing):
 * Editing a shared playlist must never eject the authenticated editor to the login screen.
 */
export const editorSessionRemainsActive: Formula = always(
  () => !view.current.onLoginScreen,
);

/**
 * Property 3 (Bounded progress):
 * Once a drag move is staged, the workflow must reach a settled post-reload state within 15s.
 */
export const stagedMoveReachesReloadCheck: Formula = always(() =>
  now(() => view.current.intent.phase === "staged").implies(
    eventually(() => view.current.eligibleReloadCheck).within(15, "seconds"),
  ),
);

function buildMovePairs(
  rowCount: number,
  preferredFrom: number,
  preferredTo: number,
): [number, ActionTemplate][] {
  const weightedPairs: [number, ActionTemplate][] = [];
  for (let fromIdx = 0; fromIdx < rowCount; fromIdx++) {
    for (let toIdx = 0; toIdx < rowCount; toIdx++) {
      if (fromIdx === toIdx) continue;
      let weight = 1;
      if (fromIdx === preferredFrom && toIdx === preferredTo) {
        // Prefer the fixture's primary witness move first, while still exploring other pairs
        weight = 12;
      } else if (fromIdx < toIdx) {
        // Forward moves exercise the hidden-predecessor bug
        weight = 3;
      }
      weightedPairs.push([weight, stageMoveIntent(fromIdx, toIdx)]);
    }
  }
  return weightedPairs;
}

export const playlistUser = actions(() => {
  const v = view.current;
  if (v.loading || !v.onPlaylistPage || v.onLoginScreen || v.rows.length < 2) {
    return ["Wait"];
  }

  // Phase 1: Ready to stage a move
  if (v.intent.phase === "idle" || v.intent.phase === "verified") {
    // On the very first move (seq === 0), deterministically exercise the fixture's primary witness move
    // before exploring additional reorder pairs so the initial [V1, H1, V2, V3] layout is not disturbed.
    if (
      v.intent.seq === 0 &&
      v.config.preferredFromIdx >= 0 &&
      v.config.preferredToIdx >= 0 &&
      v.config.preferredFromIdx < v.rows.length &&
      v.config.preferredToIdx < v.rows.length &&
      v.config.preferredFromIdx !== v.config.preferredToIdx
    ) {
      return [stageMoveIntent(v.config.preferredFromIdx, v.config.preferredToIdx)];
    }
    const pairs = buildMovePairs(
      v.rows.length,
      v.config.preferredFromIdx,
      v.config.preferredToIdx,
    );
    return {
      branches: [
        ...pairs.map(
          ([w, tpl]): [number, { value: ActionTemplate }] => [w, { value: tpl }],
        ),
        [1, { value: "Wait" }],
      ],
    };
  }

  // Phase 2: Staged — either execute the native CDP MouseDrag or capture & reload after drag
  if (v.intent.phase === "staged") {
    const fromRow = v.rows[v.intent.fromIdx];
    const toRow = v.rows[v.intent.toIdx];
    if (!fromRow || !toRow) {
      return ["Wait"];
    }
    const alreadyOptimisticallyMoved = arraysEqual(
      v.visibleIds,
      v.intent.expectedOrder,
    );
    if (v.lastActionWasDrag || alreadyOptimisticallyMoved) {
      return [captureOptimisticAndReload()];
    }
    // Drag from the row's SortableJS handle across the target row's swap threshold
    const movingDown = v.intent.toIdx > v.intent.fromIdx;
    const offset = Math.max(8, Math.round(toRow.height * 0.35));
    const targetY = movingDown
      ? Math.min(toRow.bottom - 2, toRow.centerY + offset)
      : Math.max(toRow.top + 2, toRow.centerY - offset);
    const dragAction: ActionTemplate = {
      MouseDrag: {
        from: { x: fromRow.handleX, y: fromRow.handleY },
        to: { x: toRow.handleX, y: targetY },
        steps: [14, 22],
        delayMillis: [15, 25],
      },
    };
    return [dragAction];
  }

  // Phase 3: Reloaded — hold one settled state for the invariant, then allow further moves
  if (v.intent.phase === "reloaded") {
    return {
      branches: [
        [4, { value: markVerifiedReady() }],
        [1, { value: "Wait" }],
      ],
    };
  }

  return ["Wait"];
});
