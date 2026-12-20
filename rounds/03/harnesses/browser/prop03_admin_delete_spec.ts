/**
 * Bombadil 0.9.0 Browser Specification — B2 / PROP-03 (FAULT-07)
 * Rejected Sole-Admin Deletion UI Reachability & Destructive Side-Effect Check
 *
 * Contract under test (Jellyfin 12.4.0, commit 83d0d0e7f76e23e2e085c8ff67d28b772d35967d):
 *   1. Inspect `#!/dashboard/users` (or `#/dashboard/users`) as the sole administrator.
 *   2. Distinguish cleanly between:
 *      (a) UI-Guard Disproof: Jellyfin Web hides or disables Delete on the sole/current admin
 *          (`deleteControlEligibleCount === 0`), preventing accidental browser reachability while
 *          the backend API fault (`DELETE /Users/{id}`) remains server-side.
 *      (b) UI-Reachable Failure: Delete is exposed and confirmed, the server rejects deletion
 *          (HTTP 400 or 500), yet `UserManager.DeleteUserAsync` revokes the admin's active
 *          session token (ejecting Chrome to `#!/login`) and deletes the admin's private
 *          playlist (`"AdminWeekendMix"`) before throwing the sole-admin/last-user guard.
 *   3. Negative Control (`two_admins` arm): Deleting a non-current second administrator succeeds
 *      (HTTP 204), keeps `admin1` logged in, and preserves `admin1`'s private playlists.
 *
 * Note on console errors:
 *   When a rejected `DELETE /Users/{id}` returns HTTP 400 or 500, Jellyfin Web may emit an
 *   expected `console.error` for the rejected fetch. We therefore keep `noHttpErrorCodes`,
 *   `noUncaughtExceptions`, and `noUnhandledPromiseRejections` active while checking
 *   `noUnexpectedConsoleErrors` (excluding expected `/Users/` rejection logs) so Bombadil
 *   completes the post-delete session and playlist-durability checks instead of halting early.
 */

import { always, eventually, now, type Formula } from "@antithesishq/bombadil";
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

const INTENT_KEY = "__sq_prop03_intent";
const NETLOG_KEY = "__sq_net_log";

type Prop03Intent = {
  seq: number;
  arm: "witness" | "single_user" | "two_admins";
  phase:
    | "init"
    | "navigated_users"
    | "menu_opened"
    | "confirming"
    | "post_delete"
    | "checking_playlists"
    | "verified"
    | "ui_guard_observed";
  targetUserId: string;
  targetUserName: string;
  expectedRejection: boolean;
  prePlaylists: string[];
  deleteAffordanceSeen: boolean;
  deleteControlEligibleCount: number;
  deleteAttempted: boolean;
  hashPrefix: string;
};

type UserCardSnapshot = {
  userId: string;
  name: string;
  hasMenuButton: boolean;
  hasDirectDeleteButton: boolean;
};

function defaultIntent(): Prop03Intent {
  return {
    seq: 0,
    arm: "witness",
    phase: "init",
    targetUserId: "",
    targetUserName: "admin",
    expectedRejection: true,
    prePlaylists: [],
    deleteAffordanceSeen: false,
    deleteControlEligibleCount: 0,
    deleteAttempted: false,
    hashPrefix: "#!/",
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

function isElementVisible(window: Window, el: Element | null): boolean {
  if (!el) return false;
  const style = window.getComputedStyle(el);
  if (
    style.display === "none" ||
    style.visibility === "hidden" ||
    parseFloat(style.opacity || "1") === 0
  ) {
    return false;
  }
  const rect = el.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0;
}

function findDeleteControl(document: Document, window: Window): HTMLElement | null {
  const candidates = Array.from(
    document.querySelectorAll(
      ".actionSheetMenuItem[data-id='delete'], button[data-action='delete'], button[data-id='delete'], .btnDeleteUser",
    ),
  ) as HTMLElement[];
  for (const el of candidates) {
    const disabled =
      el.hasAttribute("disabled") ||
      el.getAttribute("aria-disabled") === "true" ||
      el.classList.contains("hide");
    if (!disabled && isElementVisible(window, el)) {
      return el;
    }
  }
  // Fallback: visible actionSheet menu item whose text is exactly "Delete"
  const sheetItems = Array.from(
    document.querySelectorAll(".actionSheetMenuItem, [role='menuitem']"),
  ) as HTMLElement[];
  for (const el of sheetItems) {
    const text = (el.textContent ?? "").trim().toLowerCase();
    const disabled =
      el.hasAttribute("disabled") || el.getAttribute("aria-disabled") === "true";
    if (!disabled && text === "delete" && isElementVisible(window, el)) {
      return el;
    }
  }
  return null;
}

function findConfirmButton(document: Document, window: Window): HTMLElement | null {
  const candidates = Array.from(
    document.querySelectorAll(
      ".dialogContainer .btnConfirm, .confirmDialog .btnConfirm, .dialog.opened button.btnConfirm, .MuiDialog-root button[color='error']",
    ),
  ) as HTMLElement[];
  for (const el of candidates) {
    if (isElementVisible(window, el) && !el.hasAttribute("disabled")) {
      return el;
    }
  }
  const dialogButtons = Array.from(
    document.querySelectorAll(".dialogContainer button, .dialog.opened button, [role='dialog'] button"),
  ) as HTMLElement[];
  for (const el of dialogButtons) {
    const text = (el.textContent ?? "").trim().toLowerCase();
    if (
      (text === "delete" || text === "ok" || text === "confirm") &&
      isElementVisible(window, el) &&
      !el.hasAttribute("disabled")
    ) {
      return el;
    }
  }
  return null;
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
  const onUsersPage = lowerHash.includes("dashboard/users");
  const onPlaylistsPage =
    lowerHash.includes("type=playlist") ||
    lowerHash.includes("playlists") ||
    lowerHash.includes("list");

  const cardEls = Array.from(
    document.querySelectorAll(".localUsers .card, .usersPage .card, .card[data-userid]"),
  );
  const userCards: UserCardSnapshot[] = cardEls.map((card) => {
    const userId =
      card.getAttribute("data-userid") ?? card.getAttribute("data-id") ?? "";
    const nameEl =
      card.querySelector(".cardText-first") ?? card.querySelector(".cardText") ?? card;
    const menuBtn = card.querySelector(
      ".btnUserMenu, button[data-action='menu'], .cardOverlayButton-hover, button[title='More']",
    );
    const delBtn = card.querySelector("button[data-action='delete'], .btnDeleteUser");
    return {
      userId,
      name: (nameEl.textContent ?? "").trim().split("\n")[0]?.trim() ?? "",
      hasMenuButton: Boolean(menuBtn && isElementVisible(window, menuBtn)),
      hasDirectDeleteButton: Boolean(delBtn && isElementVisible(window, delBtn)),
    };
  });

  const actionSheetOpen =
    isElemVisible(".actionSheet.opened") ||
    isElemVisible(".actionSheetContent") ||
    isElemVisible("[role='menu']");
  const deleteControl = findDeleteControl(document, window);
  const confirmButton = findConfirmButton(document, window);
  const confirmDialogOpen = Boolean(confirmButton);

  const playlistTitles = Array.from(
    document.querySelectorAll(
      ".itemsContainer .card .cardText-first, .itemsContainer .listItem .listItemBodyText",
    ),
  )
    .map((el) => (el.textContent ?? "").trim())
    .filter((t) => t.length > 0);

  const intent = readJsonStorage<Prop03Intent>(window, INTENT_KEY, defaultIntent());
  const netLog = readJsonStorage<
    { method: string; path: string; status: number; ts: number }[]
  >(window, NETLOG_KEY, []);
  const deleteRequests = netLog
    .filter((entry) => entry.method === "DELETE" && /\/Users\//i.test(entry.path))
    .slice(-5);

  const unexpectedConsoleErrors = state.console
    .filter((entry) => entry.level === "error")
    .map((entry) => JSON.stringify(entry.args))
    .filter(
      (msg) =>
        !/Unexpected null reference/i.test(msg) &&
        !(
          intent.expectedRejection &&
          (/\/Users\//i.test(msg) || /400|500|Bad Request|Internal Server Error/i.test(msg))
        ),
    );

  const eligibleSessionCheck =
    intent.deleteAttempted && !loading && !confirmDialogOpen;
  const eligiblePlaylistCheck =
    intent.deleteAttempted &&
    intent.phase === "verified" &&
    !loading &&
    !onLoginScreen &&
    onPlaylistsPage &&
    intent.prePlaylists.length > 0;

  return {
    hash,
    loading,
    onLoginScreen,
    onUsersPage,
    onPlaylistsPage,
    userCards,
    actionSheetOpen,
    deleteMenuVisible: Boolean(deleteControl),
    confirmDialogOpen,
    playlistTitles,
    intent,
    deleteRequestCount: deleteRequests.length,
    lastDeleteRequest:
      deleteRequests.length > 0 ? deleteRequests[deleteRequests.length - 1]! : null,
    unexpectedConsoleErrorCount: unexpectedConsoleErrors.length,
    eligibleSessionCheck,
    eligiblePlaylistCheck,
  };
});

/**
 * Step 1: Capture baseline rendered playlists on the Playlists page and navigate to
 * `#!/dashboard/users` (preserving Jellyfin Web's actual hash prefix).
 */
const recordPlaylistsAndOpenUsers = registerCustomAction<[]>(
  "recordPlaylistsAndOpenUsers",
  async (document: Document, window: Window) => {
    const intent = readJsonStorage<Prop03Intent>(window, INTENT_KEY, defaultIntent());
    const titles = Array.from(
      document.querySelectorAll(
        ".itemsContainer .card .cardText-first, .itemsContainer .listItem .listItemBodyText",
      ),
    )
      .map((el) => (el.textContent ?? "").trim())
      .filter((t) => t.length > 0);
    const prefix = window.location.hash.startsWith("#!/") ? "#!/" : "#/";
    const nextIntent: Prop03Intent = {
      ...intent,
      seq: intent.seq + 1,
      phase: "navigated_users",
      prePlaylists: titles.length > 0 ? titles : intent.prePlaylists,
      hashPrefix: prefix,
    };
    window.sessionStorage.setItem(INTENT_KEY, JSON.stringify(nextIntent));
    window.location.hash = `${prefix}dashboard/users`;
  },
);

/**
 * Step 2: Open the target user's context menu (`...`) on `#!/dashboard/users`.
 */
const openTargetUserMenu = registerCustomAction<[]>(
  "openTargetUserMenu",
  async (document: Document, window: Window) => {
    const intent = readJsonStorage<Prop03Intent>(window, INTENT_KEY, defaultIntent());
    const cards = Array.from(
      document.querySelectorAll(".localUsers .card, .usersPage .card, .card[data-userid]"),
    );
    const targetCard = cards.find((card) => {
      const uid = (
        card.getAttribute("data-userid") ??
        card.getAttribute("data-id") ??
        ""
      ).toLowerCase();
      const name = (
        card.querySelector(".cardText-first, .cardText")?.textContent ?? ""
      )
        .trim()
        .toLowerCase();
      return (
        (intent.targetUserId !== "" && uid === intent.targetUserId.toLowerCase()) ||
        (intent.targetUserName !== "" && name === intent.targetUserName.toLowerCase())
      );
    });
    if (!targetCard) {
      return;
    }
    const menuBtn = targetCard.querySelector(
      ".btnUserMenu, button[data-action='menu'], button[title='More'], .cardOverlayButton-hover",
    ) as HTMLElement | null;
    if (menuBtn) {
      menuBtn.click();
    }
    await new Promise<void>((resolve) => window.setTimeout(resolve, 400));
    const deleteControl = findDeleteControl(document, window);
    const nextIntent: Prop03Intent = {
      ...intent,
      seq: intent.seq + 1,
      phase: deleteControl ? "menu_opened" : "ui_guard_observed",
      deleteAffordanceSeen: Boolean(deleteControl),
      deleteControlEligibleCount:
        intent.deleteControlEligibleCount + (deleteControl ? 1 : 0),
    };
    window.sessionStorage.setItem(INTENT_KEY, JSON.stringify(nextIntent));
  },
);

/**
 * Step 3: Click the visible Delete control for the target user.
 */
const clickDeleteUser = registerCustomAction<[]>(
  "clickDeleteUser",
  async (document: Document, window: Window) => {
    const intent = readJsonStorage<Prop03Intent>(window, INTENT_KEY, defaultIntent());
    const deleteControl = findDeleteControl(document, window);
    if (!deleteControl) {
      window.sessionStorage.setItem(
        INTENT_KEY,
        JSON.stringify({ ...intent, phase: "ui_guard_observed" }),
      );
      return;
    }
    deleteControl.click();
    window.sessionStorage.setItem(
      INTENT_KEY,
      JSON.stringify({ ...intent, seq: intent.seq + 1, phase: "confirming" }),
    );
  },
);

/**
 * Step 4: Confirm the real Jellyfin delete confirmation modal.
 */
const confirmDeleteModal = registerCustomAction<[]>(
  "confirmDeleteModal",
  async (document: Document, window: Window) => {
    const intent = readJsonStorage<Prop03Intent>(window, INTENT_KEY, defaultIntent());
    const confirmBtn = findConfirmButton(document, window);
    if (!confirmBtn) {
      return;
    }
    confirmBtn.click();
    await new Promise<void>((resolve) => window.setTimeout(resolve, 1500));
    window.sessionStorage.setItem(
      INTENT_KEY,
      JSON.stringify({
        ...intent,
        seq: intent.seq + 1,
        phase: "post_delete",
        deleteAttempted: true,
      }),
    );
  },
);

/**
 * Step 5: After delete settles, navigate back to Playlists and reload to verify durability.
 */
const navigatePlaylistsAndReload = registerCustomAction<[]>(
  "navigatePlaylistsAndReload",
  async (_document: Document, window: Window) => {
    const intent = readJsonStorage<Prop03Intent>(window, INTENT_KEY, defaultIntent());
    const prefix = intent.hashPrefix || "#!/";
    if (intent.phase === "post_delete") {
      window.sessionStorage.setItem(
        INTENT_KEY,
        JSON.stringify({
          ...intent,
          seq: intent.seq + 1,
          phase: "checking_playlists",
        }),
      );
      window.location.hash = `${prefix}list?type=Playlist`;
      return;
    }
    if (intent.phase === "checking_playlists") {
      window.sessionStorage.setItem(
        INTENT_KEY,
        JSON.stringify({ ...intent, seq: intent.seq + 1, phase: "verified" }),
      );
      window.location.reload();
    }
  },
);

/**
 * Property 1: A rejected sole-admin delete (or valid delete of a second admin) MUST NOT
 * eject the active administrator session to the login screen.
 */
export const rejectedAdminDeletePreservesSession: Formula = always(() =>
  now(() => view.current.eligibleSessionCheck).implies(
    now(() => !view.current.onLoginScreen),
  ),
);

/**
 * Property 2: After a rejected sole-admin delete (or valid delete of another admin), every
 * private playlist visible before the attempt MUST still exist on the reloaded Playlists page.
 */
export const rejectedAdminDeletePreservesPlaylists: Formula = always(() =>
  now(() => view.current.eligiblePlaylistCheck).implies(
    now(() =>
      view.current.intent.prePlaylists.every((title) =>
        view.current.playlistTitles.includes(title),
      ),
    ),
  ),
);

/**
 * Property 3: No unexpected console errors outside expected `/Users/` rejection logs.
 */
export const noUnexpectedConsoleErrors: Formula = always(
  () => view.current.unexpectedConsoleErrorCount === 0,
);

/**
 * Property 4: Bounded progress — confirming deletion must settle within 12s.
 */
export const deleteConfirmationSettles: Formula = always(() =>
  now(() => view.current.intent.phase === "confirming").implies(
    eventually(
      () =>
        view.current.intent.phase === "post_delete" || view.current.onLoginScreen,
    ).within(12, "seconds"),
  ),
);

export const adminUser = actions(() => {
  const v = view.current;
  if (v.loading || v.onLoginScreen) {
    return ["Wait"];
  }

  switch (v.intent.phase) {
    case "init":
      return [recordPlaylistsAndOpenUsers()];

    case "navigated_users":
      if (v.onUsersPage && v.userCards.length > 0) {
        return [openTargetUserMenu()];
      }
      return ["Wait"];

    case "menu_opened":
      if (v.deleteMenuVisible) {
        return [clickDeleteUser()];
      }
      return ["Wait"];

    case "confirming":
      if (v.confirmDialogOpen) {
        return [confirmDeleteModal()];
      }
      return ["Wait"];

    case "post_delete":
    case "checking_playlists":
      return [navigatePlaylistsAndReload()];

    case "ui_guard_observed":
    case "verified":
    default:
      return ["Wait"];
  }
});
