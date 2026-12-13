/* My events: ✎ turns the Account details into boxes with the current data, Apply saves them.
   Without JavaScript the ✎ link opens ?edit and the server shows the same form. */
(function () {
    const card = document.getElementById("account-details");
    if (!card) return;
    const pen = card.querySelector("[data-edit-details]");
    const details = card.querySelector(".details");
    const form = card.querySelector(".details-form");
    const FIRST_FIELD = "input:not([type=hidden]):not(:disabled), select:not(:disabled), textarea:not(:disabled)";

    function open(fieldName) {
        details.hidden = true;
        pen.hidden = true;
        form.hidden = false;
        // The field the link asked for (the VUB badge card asks for "email"), else the first one
        (form.elements[fieldName] || form.querySelector(FIRST_FIELD)).focus();
    }

    function close() {
        form.reset();   // back to the saved data
        form.querySelectorAll("input, select, textarea").forEach((field) => field.setCustomValidity(""));
        form.querySelectorAll(".field-error, .field-status").forEach((msg) => {
            msg.textContent = "";
            msg.classList.remove("ok", "bad");
        });
        form.hidden = true;
        details.hidden = false;
        pen.hidden = false;
        pen.focus();
        if (location.search) history.replaceState(null, "", location.pathname);   // a reload shows the details again
    }

    // ✎, and "change your email" in the VUB badge card
    document.querySelectorAll("[data-edit-details]").forEach((link) => {
        link.addEventListener("click", (e) => {
            e.preventDefault();
            open(link.dataset.editDetails);
        });
    });

    form.querySelector("[data-cancel-edit]").addEventListener("click", (e) => {
        // After a failed Apply the boxes hold what you typed, not the saved data: then the link reloads the page
        if (form.querySelector(".has-error")) return;
        e.preventDefault();
        close();
    });

    // After a failed Apply or password change: go to the first mistake (on a phone it can be far down the page)
    document.querySelector(".account-form .has-error :is(input, select, textarea)")?.focus();
})();
