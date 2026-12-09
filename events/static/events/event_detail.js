/* Event detail: location map with routing, and AJAX "I'm going" button. */
(function () {
    const event = JSON.parse(document.getElementById("event-data").textContent);
    const map = VubMap.createMap("map", { center: [event.latitude, event.longitude], zoom: 15 });
    VubMap.addEventMarkers(map, [event]);
    VubRoute.attach(map, document.getElementById("route"));  // route.js

    loadWeather();
    setupFullscreenCode();

    // ---------- Weather forecast (Open-Meteo via our API) ----------
    async function loadWeather() {
        const card = document.getElementById("weather");
        if (!card) return;
        let html;
        try {
            const f = await (await fetch(card.dataset.url)).json();
            if (f.status === "ok") {
                const when = new Date(f.time).toLocaleString("en-GB", { weekday: "short", hour: "2-digit", minute: "2-digit" });
                html = `
                    <div class="weather-now">
                        <span class="weather-icon" aria-hidden="true">${f.icon}</span>
                        <div><strong class="weather-temp">${f.temperature}°C</strong><br>${f.label}</div>
                    </div>
                    <p>💧 ${f.rain_probability}% chance of rain · ${when}</p>
                    ${f.warning ? `<p class="weather-alert">☔ Rain is likely and this is an outdoor event. Bring a rain jacket!</p>` : ""}`;
            } else if (f.status === "too_far") {
                const from = new Date(f.available_from).toLocaleDateString("en-GB", { day: "numeric", month: "long" });
                html = `<p class="muted">Forecast available from ${from}.</p>`;
            } else if (f.status === "past") {
                html = `<p class="muted">This event is over.</p>`;
            } else {
                html = `<p class="muted">Forecast currently unavailable.</p>`;
            }
        } catch (_) {
            html = `<p class="muted">Forecast currently unavailable.</p>`;
        }
        card.querySelector(".weather-loading").outerHTML = html;
        card.insertAdjacentHTML("beforeend", `<p class="weather-credit">Weather data by <a href="https://open-meteo.com/" target="_blank" rel="noopener">Open-Meteo</a></p>`);
    }

    // ---------- Host: show the check-in code full screen (HTML5 Fullscreen API) ----------
    function setupFullscreenCode() {
        const button = document.getElementById("fullscreen-code");
        const code = document.getElementById("checkin-code");
        if (!button || !code) return;
        if (!document.fullscreenEnabled) {
            button.hidden = true;
            return;
        }
        button.addEventListener("click", () => code.requestFullscreen());
        code.addEventListener("click", () => document.fullscreenElement && document.exitFullscreen());
    }

    const form = document.getElementById("attend-form");
    if (!form) return;
    const button = document.getElementById("attend-btn");
    const countEl = document.getElementById("going-count");
    const bar = document.getElementById("capacity-bar");
    const errorEl = document.getElementById("attend-error");

    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        button.disabled = true;
        errorEl.textContent = "";
        try {
            const response = await fetch(form.action, {
                method: "POST",
                body: new FormData(form),  // includes the CSRF token
                headers: { "X-Requested-With": "XMLHttpRequest" },
            });
            const data = await response.json();
            countEl.textContent = data.count;
            if (bar) bar.value = data.count;
            if (data.error) errorEl.textContent = data.error;
            button.textContent = data.going ? "✔ You're going" : "I'm going";
            button.classList.toggle("btn-going", data.going);
            button.classList.toggle("btn-primary", !data.going);
        } catch (err) {
            errorEl.textContent = "Something went wrong, please try again.";
        } finally {
            button.disabled = false;
        }
    });
})();
