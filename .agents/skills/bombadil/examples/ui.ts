import { extract, always, now } from "@antithesishq/bombadil";
import { actions, registerCustomAction, weighted } from "@antithesishq/bombadil/browser";

// The HTML fixture controls completion order independently of wall time.
const view = extract(({document}) => ({
    step: Number(document.body?.dataset.step ?? -1),
    selected: document.querySelector("select")?.value ?? "",
    shown: document.querySelector("output")?.textContent ?? ""
}));
export const latestWins = always(() =>
    now(() => view.current.step === 3).implies(now(() =>
        view.current.selected === "Green" && view.current.shown === "Green"))
);
const advance = registerCustomAction("advance", (document) => {
    document.querySelector("button")!.click();
});
export const user = weighted([
    [6, actions(() => [0,1,2].includes(view.current.step) ? [advance()] : [])],
    [1, actions(() => ["Wait"])]
]);
