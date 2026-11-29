/* Discover page: AJAX filtering, map markers, geolocation and remembered filters. */
(function () {
    const form = document.getElementById("filter-form");
    const results = document.getElementById("results");
    const countEl = document.getElementById("result-count");
    const STORAGE_KEY = "vubevents.filters";

    // ---------- Map ----------
    const map = VubMap.createMap("map");
    const initialEvents = JSON.parse(document.getElementById("events-data").textContent);
    let currentEvents = initialEvents;
    let markers = VubMap.addEventMarkers(map, initialEvents);
    fitToMarkers();

    // ---------- Weather filter (forecasts come from Open-Meteo through /api/weather/) ----------
    const sunny = document.getElementById("id_sunny");

    async function applyWeatherFilter() {
        if (!sunny.checked) {
            results.querySelectorAll(".event-card").forEach((card) => (card.hidden = false));
            markers = VubMap.addEventMarkers(map, currentEvents, markers);
            countEl.textContent = currentEvents.length;
            return;
        }
        results.classList.add("loading");
        await VubWeather.load(results);
        results.classList.remove("loading");
        const good = new Set();
        results.querySelectorAll(".event-card").forEach((card) => {
            card.hidden = card.dataset.weather !== "good";
            if (!card.hidden) good.add(card.dataset.eventId);
        });
        markers = VubMap.addEventMarkers(map, currentEvents.filter((e) => good.has(String(e.id))), markers);
        countEl.textContent = good.size;
    }

    if (sunny.checked) applyWeatherFilter();

    function fitToMarkers() {
        if (markers.getLayers().length) {
            map.fitBounds(markers.getBounds(), { padding: [40, 40], maxZoom: 15 });
        }
    }

    // Hovering a card highlights its marker
    results.addEventListener("mouseover", (e) => {
        const card = e.target.closest(".event-card");
        if (!card) return;
        markers.eachLayer((m) => {
            if (String(m.eventId) === card.dataset.eventId) m.openPopup();
        });
    });

    // ---------- AJAX filtering ----------
    let debounce;
    let controller;

    function queryString() {
        const params = new URLSearchParams(new FormData(form));
        for (const [key, value] of [...params]) if (!value) params.delete(key);
        return params.toString();
    }

    async function refresh() {
        const qs = queryString();
        history.replaceState(null, "", qs ? `?${qs}` : location.pathname);
        try { localStorage.setItem(STORAGE_KEY, qs); } catch (_) { /* storage unavailable */ }

        controller?.abort();
        controller = new AbortController();
        results.classList.add("loading");
        try {
            const response = await fetch(`${form.action}?${qs}`, {
                headers: { "X-Requested-With": "XMLHttpRequest" },
                signal: controller.signal,
            });
            const data = await response.json();
            results.innerHTML = data.html;
            countEl.textContent = data.count;
            currentEvents = data.events;
            markers = VubMap.addEventMarkers(map, data.events, markers);
            fitToMarkers();
            VubWeather.load(results);
            await applyWeatherFilter();
        } catch (err) {
            if (err.name !== "AbortError") console.error(err);
        } finally {
            results.classList.remove("loading");
        }
    }

    form.addEventListener("input", (e) => {
        clearTimeout(debounce);
        debounce = setTimeout(refresh, e.target.type === "search" ? 300 : 0);
    });
    form.addEventListener("submit", (e) => {
        e.preventDefault();
        refresh();
    });
    document.getElementById("filter-reset").addEventListener("click", (e) => {
        e.preventDefault();
        form.reset();
        form.querySelectorAll("input:not([type=checkbox]), select").forEach((el) => (el.value = ""));
        form.querySelectorAll("input[type=checkbox]").forEach((el) => (el.checked = false));
        refresh();
    });

    // ---------- Local storage: restore last filters when arriving without any ----------
    if (!location.search) {
        let saved = null;
        try { saved = localStorage.getItem(STORAGE_KEY); } catch (_) { /* ignore */ }
        if (saved) {
            new URLSearchParams(saved).forEach((value, key) => {
                const field = form.elements[key];
                if (!field) return;
                if (field.type === "checkbox") field.checked = true;
                else field.value = value;
            });
            refresh();
        }
    }

    // ---------- Geolocation: "events near me" ----------
    const nearBtn = document.getElementById("near-me");
    let meMarker;
    if (!("geolocation" in navigator)) nearBtn.hidden = true;

    nearBtn.addEventListener("click", () => {
        nearBtn.disabled = true;
        nearBtn.textContent = "Locating…";
        navigator.geolocation.getCurrentPosition(
            (pos) => {
                const here = [pos.coords.latitude, pos.coords.longitude];
                meMarker?.remove();
                meMarker = L.circleMarker(here, { radius: 9, color: "#fff", weight: 3, fillColor: "#ff6600", fillOpacity: 1 })
                    .addTo(map).bindTooltip("You are here", { permanent: true, direction: "top" });
                L.circle(here, { radius: 2000, color: "#ff6600", weight: 1, fillOpacity: 0.05 }).addTo(map);
                map.setView(here, 14);
                nearBtn.textContent = "📍 Showing events within 2 km";
                nearBtn.disabled = false;
            },
            () => {
                nearBtn.textContent = "Location unavailable";
                nearBtn.disabled = false;
            },
            { enableHighAccuracy: false, timeout: 8000 },
        );
    });
})();
