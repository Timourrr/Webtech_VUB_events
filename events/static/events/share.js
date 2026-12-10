// Share menu on the event page (events/_share_menu.html).
// WhatsApp and X are plain links. Here: "Copy link", and Instagram, which has no share link for websites:
// on a phone the share sheet lists Instagram; on a computer we copy the link and open Instagram's messages.
(function () {
    const menu = document.querySelector(".share-menu");
    if (!menu) return;

    const { url, title, text } = menu.dataset;
    const status = document.querySelector(".share-status");
    let timer;

    function say(message) {
        status.textContent = message;
        clearTimeout(timer);
        timer = setTimeout(() => { status.textContent = ""; }, 5000);
    }

    async function copyLink() {
        try {
            await navigator.clipboard.writeText(url);
            return true;
        } catch {
            // Older browsers, or no clipboard permission: copy through a hidden text field
            const field = document.createElement("textarea");
            field.value = url;
            field.setAttribute("readonly", "");
            field.style.position = "fixed";
            field.style.opacity = "0";
            document.body.append(field);
            field.select();
            const copied = document.execCommand("copy");
            field.remove();
            return copied;
        }
    }

    const isPhone = window.matchMedia("(pointer: coarse)").matches;

    menu.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-share]");
        if (!button) {
            // WhatsApp / X open in a new tab: close the menu behind them
            if (event.target.closest(".share-options a")) menu.open = false;
            return;
        }

        if (button.dataset.share === "copy") {
            say(await copyLink() ? "✔ Link copied" : `Copy this link: ${url}`);
            menu.open = false;
        }

        if (button.dataset.share === "instagram") {
            menu.open = false;
            if (isPhone && navigator.share) {
                try { await navigator.share({ title, text, url }); } catch { /* closed the share sheet */ }
                return;
            }
            const copied = await copyLink();
            window.open("https://www.instagram.com/direct/inbox/", "_blank", "noopener");
            say(copied ? "✔ Link copied: paste it in an Instagram message or story" : `Copy this link: ${url}`);
        }
    });

    // Close the menu when clicking next to it or pressing Escape
    document.addEventListener("click", (event) => {
        if (menu.open && !menu.contains(event.target)) menu.open = false;
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && menu.open) {
            menu.open = false;
            menu.querySelector("summary").focus();
        }
    });
})();
