/* "Are you sure?" in the site's own style, instead of the browser's confirm() box.
 *
 * Works for every form with data-confirm="question" (loaded on every page by base.html). Optional:
 *   data-confirm-title="Log out?"   bold title above the question
 *   data-confirm-ok="Log out"       text of the confirm button (default "OK")
 *
 * Uses the HTML5 <dialog> element: showModal() keeps focus inside it, and Esc or a click
 * next to it means Cancel. Browsers without <dialog> fall back to confirm().
 */
(function () {
    let dialog = null;

    function build() {
        dialog = document.createElement("dialog");
        dialog.className = "confirm-dialog";
        dialog.setAttribute("aria-labelledby", "confirm-dialog-title");
        dialog.innerHTML = `
            <form method="dialog">
                <h2 id="confirm-dialog-title" class="confirm-dialog-title"></h2>
                <p class="confirm-dialog-message"></p>
                <div class="confirm-dialog-actions">
                    <button type="submit" value="cancel" class="btn btn-outline btn-small">Cancel</button>
                    <button type="submit" value="ok" class="btn btn-primary btn-small confirm-dialog-ok">OK</button>
                </div>
            </form>`;
        // A click on the dark backdrop (outside the box) closes it, like Cancel
        dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close("cancel"); });
        document.body.append(dialog);
    }

    /* Show the dialog; resolves to true when the user confirms. */
    function ask({ title, message, ok }) {
        if (typeof HTMLDialogElement !== "function") return Promise.resolve(window.confirm(message));
        if (!dialog) build();
        const titleEl = dialog.querySelector(".confirm-dialog-title");
        titleEl.textContent = title || "";
        titleEl.hidden = !title;
        dialog.querySelector(".confirm-dialog-message").textContent = message;
        dialog.querySelector(".confirm-dialog-ok").textContent = ok || "OK";
        dialog.returnValue = "cancel";  // Esc keeps this value
        dialog.showModal();
        dialog.querySelector(".confirm-dialog-ok").focus();
        return new Promise((resolve) => {
            dialog.addEventListener("close", () => resolve(dialog.returnValue === "ok"), { once: true });
        });
    }

    // Capture phase: runs before any other submit handler on the page
    document.addEventListener("submit", async (e) => {
        const form = e.target;
        if (!form.matches("form[data-confirm]")) return;
        if (form.dataset.confirmed) {  // the second, confirmed submit goes through
            delete form.dataset.confirmed;
            return;
        }
        e.preventDefault();
        e.stopImmediatePropagation();
        const yes = await ask({
            title: form.dataset.confirmTitle, message: form.dataset.confirm, ok: form.dataset.confirmOk,
        });
        if (yes) {
            form.dataset.confirmed = "1";
            form.requestSubmit(e.submitter);  // keeps the clicked button and runs the other handlers
        }
    }, true);

    window.VubConfirm = ask;  // for scripts that want to ask something themselves
})();
