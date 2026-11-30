/* Login + register: HTML5 constraint validation with inline messages,
   password match check and AJAX username availability. */
(function () {
    const form = document.querySelector(".auth-form");
    if (!form) return;

    const fields = form.querySelectorAll("input:not([type=hidden]), select");

    function messageFor(input) {
        const v = input.validity;
        if (v.valueMissing) return `Please fill in your ${labelOf(input).toLowerCase()}.`;
        if (v.tooShort) return `Use at least ${input.minLength} characters (you typed ${input.value.length}).`;
        if (v.patternMismatch) return input.title || input.validationMessage;
        if (v.typeMismatch && input.type === "email") return "Enter a valid email address, e.g. name@vub.be.";
        return input.validationMessage;
    }

    function labelOf(input) {
        const label = form.querySelector(`label[for="${input.id}"]`);
        return label ? label.textContent.replace(":", "").trim() : "this field";
    }

    function show(input) {
        const msg = input.parentElement.querySelector(".field-error");
        if (msg) msg.textContent = input.validity.valid ? "" : messageFor(input);
    }

    fields.forEach((input) => {
        input.addEventListener("input", () => show(input));
        input.addEventListener("blur", () => show(input));
        // Show our inline message instead of the browser's tooltip bubble
        input.addEventListener("invalid", (e) => {
            e.preventDefault();
            show(input);
        });
    });

    form.addEventListener("submit", (e) => {
        if (!form.checkValidity()) {
            e.preventDefault();
            fields.forEach(show);
            form.querySelector(":invalid")?.focus();
        }
    });

    // ---------- Passwords must match (HTML5 has no attribute for this) ----------
    const p1 = document.getElementById("id_password1");
    const p2 = document.getElementById("id_password2");
    if (p1 && p2) {
        const checkMatch = () => {
            p2.setCustomValidity(p2.value && p1.value !== p2.value ? "Passwords do not match." : "");
            if (p2.value) show(p2);
        };
        p1.addEventListener("input", checkMatch);
        p2.addEventListener("input", checkMatch);
    }

    // ---------- AJAX: is the username still available? ----------
    const username = form.querySelector("[data-check-url]");
    const status = document.getElementById("username-status");
    if (username && status) {
        let timer;
        username.addEventListener("input", () => {
            clearTimeout(timer);
            username.setCustomValidity("");
            status.textContent = "";
            status.className = "field-status";
            if (!username.checkValidity()) return;   // let HTML5 complain first

            timer = setTimeout(async () => {
                const url = `${username.dataset.checkUrl}?username=${encodeURIComponent(username.value)}`;
                try {
                    const data = await (await fetch(url)).json();
                    if (data.username !== username.value) return;   // user kept typing
                    status.textContent = data.available ? "✔ Username available" : "✖ Username already taken";
                    status.classList.add(data.available ? "ok" : "bad");
                    username.setCustomValidity(data.available ? "" : "This username is already taken.");
                } catch (_) { /* server will check anyway */ }
            }, 350);
        });
    }
})();
