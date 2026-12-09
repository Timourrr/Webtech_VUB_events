/* Routing inside the event map. You pick how you travel and where you start (your location,
   a VUB campus or an address); Django asks the free OpenStreetMap services (events/routing.py)
   and we draw the route + the steps here. Exposes window.VubRoute.attach(map, card). */
(function () {
    const MODE_ICONS = { foot: "🚶", bike: "🚲", car: "🚗" };
    const ORANGE = "#ff6600";
    const BLUE = "#003399";

    function formatDistance(meters) {
        return meters < 1000 ? `${Math.round(meters / 10) * 10} m` : `${(meters / 1000).toFixed(1)} km`;
    }

    function formatDuration(seconds) {
        const minutes = Math.max(1, Math.round(seconds / 60));
        if (minutes < 60) return `${minutes} min`;
        return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")} min`;
    }

    function attach(map, card) {
        if (!card) return;
        const find = (selector) => card.querySelector(selector);
        const message = find(".route-message");
        const result = find(".route-result");
        const summary = find(".route-summary");
        const stepsList = find(".route-steps");
        const places = find(".route-places");
        const mapElement = map.getContainer();
        const home = { center: map.getCenter(), zoom: map.getZoom() };
        const layer = L.featureGroup().addTo(map);

        let mode = "foot";
        let start = null;      // { lat, lng, label }
        let requestNumber = 0; // ignore answers to older requests
        let highlight = null;

        function say(text, isError = false) {
            message.textContent = text;
            message.classList.toggle("route-error", isError);
        }

        // ---------- how you travel ----------
        card.querySelectorAll("[data-mode]").forEach((button) => {
            button.addEventListener("click", () => {
                mode = button.dataset.mode;
                card.querySelectorAll("[data-mode]").forEach((other) => {
                    other.setAttribute("aria-pressed", String(other === button));
                });
                if (start) planRoute();
            });
        });

        // ---------- where you start ----------
        card.querySelectorAll("[data-start]").forEach((button) => {
            button.addEventListener("click", () => {
                if (button.dataset.start === "me") return useMyLocation();
                const [lat, lng] = button.dataset.start.split(",").map(Number);
                setStart(lat, lng, button.dataset.label);
            });
        });

        function useMyLocation() {
            if (!navigator.geolocation) {
                say("Your browser can't share your location. Type an address instead.", true);
                return;
            }
            say("Finding your location…");
            navigator.geolocation.getCurrentPosition(
                (position) => setStart(position.coords.latitude, position.coords.longitude, "your location"),
                (error) => say(error.code === error.PERMISSION_DENIED
                    ? "Allow your location in the browser, or type an address."
                    : "Couldn't find your location. Type an address instead.", true),
                { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
            );
        }

        find(".route-search").addEventListener("submit", async (event) => {
            event.preventDefault();
            const query = find("#route-address").value.trim();
            places.hidden = true;
            places.replaceChildren();
            say("Searching…");
            try {
                const response = await fetch(`${card.dataset.geocodeUrl}?q=${encodeURIComponent(query)}`);
                const data = await response.json();
                if (!response.ok) return say(data.error || "Address search is unavailable right now.", true);
                if (!data.results.length) return say(`No address found for “${query}”. Try adding the town.`, true);
                if (data.results.length === 1) {
                    const place = data.results[0];
                    return setStart(place.lat, place.lng, place.label);
                }
                say("Which one do you mean?");
                data.results.forEach((place) => {
                    const item = document.createElement("li");
                    const button = document.createElement("button");
                    button.type = "button";
                    button.textContent = place.label;
                    button.addEventListener("click", () => {
                        places.hidden = true;
                        setStart(place.lat, place.lng, place.label);
                    });
                    item.append(button);
                    places.append(item);
                });
                places.hidden = false;
            } catch {
                say("Address search is unavailable right now.", true);
            }
        });

        function setStart(lat, lng, label) {
            start = { lat, lng, label };
            planRoute();
        }

        // ---------- the route ----------
        async function planRoute() {
            const mine = ++requestNumber;
            say(`Planning your route from ${start.label}…`);
            try {
                const response = await fetch(`${card.dataset.routeUrl}?from=${start.lat},${start.lng}&mode=${mode}`);
                const data = await response.json();
                if (mine !== requestNumber) return;
                if (data.status === "ok") return showRoute(data);
                clearRoute(false);
                say(data.status === "no_route"
                    ? "No route found from there. Try another start point."
                    : data.error || "The route service is unavailable right now. Try again later.", true);
            } catch {
                if (mine === requestNumber) say("The route service is unavailable right now. Try again later.", true);
            }
        }

        function showRoute(data) {
            layer.clearLayers();
            highlight = null;
            mapElement.classList.add("map-routing");  // a bigger map while a route is shown
            map.invalidateSize();

            L.polyline(data.path, { color: "#ffffff", weight: 9, opacity: 0.9 }).addTo(layer);
            L.polyline(data.path, { color: ORANGE, weight: 5 }).addTo(layer);
            L.circleMarker([start.lat, start.lng], { radius: 8, color: "#ffffff", weight: 3, fillColor: BLUE, fillOpacity: 1 })
                .bindTooltip(`Start: ${start.label}`)
                .addTo(layer);
            map.fitBounds(layer.getBounds(), { padding: [30, 30] });
            mapElement.scrollIntoView({ behavior: "smooth", block: "nearest" });

            const total = document.createElement("strong");
            total.textContent = `${MODE_ICONS[data.mode]} ${formatDistance(data.distance_m)} · ${formatDuration(data.duration_s)}`;
            const from = document.createElement("span");
            from.className = "muted";
            from.textContent = ` from ${start.label}`;
            summary.replaceChildren(total, from);

            stepsList.replaceChildren(...data.steps.map((step) => {
                const item = document.createElement("li");
                const button = document.createElement("button");
                button.type = "button";
                button.textContent = step.instruction;
                if (step.distance_m) {
                    const distance = document.createElement("span");
                    distance.className = "route-step-distance";
                    distance.textContent = formatDistance(step.distance_m);
                    button.append(" ", distance);
                }
                button.addEventListener("click", () => showStep(step));
                item.append(button);
                return item;
            }));
            result.hidden = false;
            say("");
        }

        function showStep(step) {
            if (highlight) highlight.remove();
            highlight = L.circleMarker(step.location, { radius: 9, color: ORANGE, weight: 3, fillColor: "#ffffff", fillOpacity: 1 })
                .bindTooltip(step.instruction, { permanent: true, direction: "top", offset: [0, -8] })
                .addTo(layer);
            map.flyTo(step.location, 17);
            mapElement.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }

        function clearRoute(forgetStart = true) {
            layer.clearLayers();
            highlight = null;
            result.hidden = true;
            stepsList.replaceChildren();
            if (!forgetStart) return;
            start = null;
            requestNumber++;
            say("");
            mapElement.classList.remove("map-routing");
            map.invalidateSize();
            map.setView(home.center, home.zoom);
        }

        find(".route-clear").addEventListener("click", () => clearRoute());
    }

    window.VubRoute = { attach };
})();
