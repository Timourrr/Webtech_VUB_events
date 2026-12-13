/* Account forms (log in, register, and on My events the account details and Change password):
   HTML5 constraint validation with inline messages, password match check and AJAX username availability. */
(function () {
    document.querySelectorAll(".auth-form, .account-form").forEach(setUp);

    function setUp(form) {
        const fields = form.querySelectorAll("input:not([type=hidden]), select, textarea");

        function messageFor(input) {
            const v = input.validity;
            if (v.valueMissing) return `Please fill in your ${labelOf(input).toLowerCase()}.`;
            if (v.tooShort) return `Use at least ${input.minLength} characters (you typed ${input.value.length}).`;
            if (v.patternMismatch) return input.title || input.validationMessage;
            if (v.typeMismatch && input.type === "email") return "Enter a valid email address, e.g. name@vub.be.";
            // "Username already taken": the availability line under the field already says it
            if (v.customError && input.dataset.checkUrl) return "";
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
        const p1 = form.querySelector("[name=password1], [name=new_password1]");
        const p2 = form.querySelector("[name=password2], [name=new_password2]");
        if (p1 && p2) {
            const checkMatch = () => {
                p2.setCustomValidity(p2.value && p1.value !== p2.value ? "Passwords do not match." : "");
                if (p2.value) show(p2);
            };
            p1.addEventListener("input", checkMatch);
            p2.addEventListener("input", checkMatch);
        }

        // ---------- Register: only show the fields this kind of account needs ----------
        const accountType = form.querySelector("#id_account_type");
        const hostKind = form.querySelector("#id_host_kind");
        const orgKind = form.querySelector("#id_organisation_kind");
        if (accountType && hostKind && orgKind) {
            const row = (name) => form.querySelector(`[data-field="${name}"]`);
            const inputOf = (name) => row(name)?.querySelector("input, select, textarea");
            const ORG_FIELDS = ["organisation_name", "organisation_kind", "official_channels", "contact_person"];
            const circleLabel = form.querySelector('label[for="id_circle"]');
            const circleHelp = row("circle")?.querySelector(".helptext");
            const STUDENT_CIRCLE_HELP = circleHelp?.textContent;
            const emailHelp = row("email")?.querySelector(".helptext");
            const EMAIL_HELP = {
                student: "Students: a confirmed VUB address gives you the ✔ VUB badge.",
                individual: "Use your VUB address (firstname.lastname@vub.be): we send you a link to activate your account.",
                organisation: "Use your organisation's official address if it has one.",
            };

            // Hidden fields must not be required, or the browser refuses to submit the form
            function toggle(name, visible, required) {
                row(name).hidden = !visible;
                const input = inputOf(name);
                if (input) input.required = visible && required;
            }

            function update() {
                const host = accountType.value === "host";
                const organisation = host && hostKind.value === "organisation";
                const circle = organisation && orgKind.value === "circle";

                toggle("host_kind", host, true);
                ORG_FIELDS.forEach((name) => toggle(name, organisation, true));
                toggle("circle", !host || circle, circle);   // students: optional, circles: which one
                if (circleLabel) circleLabel.textContent = circle ? "Which circle are you?" : "My student circle (optional)";
                if (circleHelp) circleHelp.textContent = circle ? "The circle this account speaks for." : STUDENT_CIRCLE_HELP;
                if (emailHelp) emailHelp.textContent = EMAIL_HELP[organisation ? "organisation" : host ? "individual" : "student"];
            }

            [accountType, hostKind, orgKind].forEach((select) => select.addEventListener("change", update));
            update();
        }

        // ---------- AJAX: is the username still available? ----------
        const username = form.querySelector("[data-check-url]");
        const status = username?.parentElement.querySelector(".field-status");
        if (username && status) {
            let timer;
            username.addEventListener("input", () => {
                clearTimeout(timer);
                username.setCustomValidity("");
                status.textContent = "";
                status.className = "field-status";
                if (!username.checkValidity()) return;   // let HTML5 complain first
                if (username.value === username.dataset.current) return;   // My events: the name you already have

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
    }
})();
