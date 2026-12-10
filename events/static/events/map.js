/* Shared Leaflet helpers for VUB Events. Exposes window.VubMap. */
(function () {
    const VUB_CAMPUS = [50.8225, 4.3955];

    const CATEGORY_COLORS = {
        cantus: "#ff6600",
        td: "#d6336c",
        gala: "#7048e8",
        talk: "#003399",
        workshop: "#0c8599",
        sport: "#2f9e44",
        culture: "#e8590c",
        other: "#495057",
    };

    function createMap(elementId, options = {}) {
        const map = L.map(elementId, { scrollWheelZoom: false, ...options })
            .setView(options.center || VUB_CAMPUS, options.zoom || 13);

        // OpenStreetMap blocks tile requests without a Referer, and Django's
        // default Referrer-Policy (same-origin) strips it, so allow it for tiles
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
            maxZoom: 19,
            referrerPolicy: "strict-origin-when-cross-origin",
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        }).addTo(map);

        // Fixed reference point: the main VUB campus
        L.marker(VUB_CAMPUS, { icon: campusIcon(), keyboard: false, zIndexOffset: -100 })
            .addTo(map)
            .bindTooltip("VUB Campus Etterbeek");

        // Only zoom with the scroll wheel once the user has clicked the map
        map.on("click", () => map.scrollWheelZoom.enable());
        map.on("mouseout", () => map.scrollWheelZoom.disable());
        return map;
    }

    function campusIcon() {
        return L.divIcon({ className: "campus-marker", html: "VUB", iconSize: [36, 22] });
    }

    function categoryIcon(category) {
        const color = CATEGORY_COLORS[category] || CATEGORY_COLORS.other;
        return L.divIcon({
            className: "event-marker",
            html: `<span style="background:${color}"></span>`,
            iconSize: [22, 22],
            iconAnchor: [11, 22],
            popupAnchor: [0, -20],
        });
    }

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text ?? "";
        return div.innerHTML;
    }

    function popupHtml(event) {
        const date = new Date(event.starts_at).toLocaleString("en-GB", {
            weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
        });
        const price = event.price === 0 ? "Free" : `€${event.price.toFixed(2)}`;
        return `
            <div class="map-popup">
                <span class="event-tag tag-${escapeHtml(event.category)}">${escapeHtml(event.category_label)}</span>
                <strong><a href="${escapeHtml(event.url)}">${escapeHtml(event.title)}</a></strong>
                <span>📅 ${date}</span>
                <span>📍 ${escapeHtml(event.location_name)} · ${price}</span>
            </div>`;
    }

    /** Draw markers for a list of events; returns a LayerGroup you can clear(). */
    function addEventMarkers(map, events, layer) {
        layer = layer || L.featureGroup().addTo(map);
        layer.clearLayers();
        events.forEach((event) => {
            L.marker([event.latitude, event.longitude], { icon: categoryIcon(event.category), title: event.title })
                .bindPopup(popupHtml(event))
                .addTo(layer)
                .eventId = event.id;
        });
        return layer;
    }

    window.VubMap = { createMap, addEventMarkers, categoryIcon, VUB_CAMPUS };
})();
