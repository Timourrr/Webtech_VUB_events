/* Check-in: HTML5 validation + AJAX submit with a little celebration. */
(function () {
    const form = document.getElementById("checkin-form");
    const input = form.querySelector("input[name=code]");
    const error = document.getElementById("code-error");
    const result = document.getElementById("checkin-result");
    const total = document.getElementById("my-points");

    input.addEventListener("input", () => {
        input.value = input.value.toUpperCase().replace(/\s/g, "");
        error.textContent = "";
    });

    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!input.checkValidity()) {
            error.textContent = input.validity.valueMissing
                ? "Type the code shown at the event."
                : input.title;
            return;
        }
        const button = form.querySelector("button");
        button.disabled = true;
        try {
            const response = await fetch(form.action || location.href, {
                method: "POST",
                body: new FormData(form),
                headers: { "X-Requested-With": "XMLHttpRequest" },
            });
            const data = await response.json();
            if (!data.ok) {
                error.textContent = data.error;
                return;
            }
            input.value = "";
            total.textContent = data.total;
            result.innerHTML = `
                <p class="points-pop">+${data.points}</p>
                <p>Checked in at <a href="${data.event_url}">${escapeHtml(data.event)}</a>${
                    data.circle ? ` for <strong>${escapeHtml(data.circle)}</strong>` : ""}!</p>`;
            result.hidden = false;
            navigator.vibrate?.(150);   // HTML5 Vibration API on phones
        } catch (_) {
            error.textContent = "Something went wrong, please try again.";
        } finally {
            button.disabled = false;
        }
    });

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text;
        return div.innerHTML;
    }
})();
