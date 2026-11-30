/* Host event form: pick the location on a map, and HTML5 validation messages. */
(function () {
    const latInput = document.getElementById("id_latitude");
    const lngInput = document.getElementById("id_longitude");
    const startInput = document.getElementById("id_starts_at");
    const endInput = document.getElementById("id_ends_at");

    // ---------- Location picker ----------
    const hasPosition = latInput.value && lngInput.value;
    const start = hasPosition ? [parseFloat(latInput.value), parseFloat(lngInput.value)] : VubMap.VUB_CAMPUS;
    const map = VubMap.createMap("map", { center: start, zoom: hasPosition ? 16 : 13 });
    let marker = null;

    function place(latlng) {
        latInput.value = latlng.lat.toFixed(6);
        lngInput.value = latlng.lng.toFixed(6);
        [latInput, lngInput].forEach((i) => i.dispatchEvent(new Event("input", { bubbles: true })));
        if (!marker) {
            const category = document.getElementById("id_category");
            marker = L.marker(latlng, { draggable: true, icon: VubMap.categoryIcon(category.value) }).addTo(map);
            category.addEventListener("change", () => marker.setIcon(VubMap.categoryIcon(category.value)));
            marker.on("dragend", () => place(marker.getLatLng()));
        } else {
            marker.setLatLng(latlng);
        }
    }

    if (hasPosition) place(L.latLng(start));
    map.on("click", (e) => place(e.latlng));

    // ---------- Validation (HTML5 constraint API; the server checks again) ----------
    function checkEnd() {
        const invalid = endInput.value && startInput.value && endInput.value <= startInput.value;
        endInput.setCustomValidity(invalid ? "The event must end after it starts." : "");
    }
    startInput.addEventListener("input", () => {
        if (startInput.value) endInput.min = startInput.value;
        checkEnd();
    });
    endInput.addEventListener("input", checkEnd);

    const form = document.getElementById("event-form");
    form.querySelectorAll("input, select, textarea").forEach((field) => {
        const msg = field.closest(".form-field")?.querySelector(".field-error");
        if (!msg) return;
        const show = () => (msg.textContent = field.validity.valid ? "" : field.validationMessage);
        field.addEventListener("input", show);
        field.addEventListener("invalid", show);
    });

    form.addEventListener("submit", (e) => {
        // readonly inputs are skipped by the browser's own validation, so check the map pin ourselves
        if (!latInput.value || !lngInput.value) {
            e.preventDefault();
            const msg = latInput.closest(".form-field").querySelector(".field-error");
            msg.textContent = "Click on the map to choose where the event takes place.";
            document.getElementById("map").scrollIntoView({ behavior: "smooth", block: "center" });
        }
    });
})();
