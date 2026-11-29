/* Weather badges on event cards. Data comes from our /api/weather/ endpoint,
   which gets it from the Open-Meteo web service (and caches it). Exposes window.VubWeather. */
(function () {
    const URL = "/api/weather/";
    const known = {};   // event id → forecast, so re-renders don't refetch

    function badgeText(f) {
        if (f.status === "ok") return `${f.icon} ${f.temperature}° · ${f.rain_probability}% rain`;
        return "";
    }

    function apply(root) {
        root.querySelectorAll("[data-weather-for]").forEach((badge) => {
            const forecast = known[badge.dataset.weatherFor];
            const card = badge.closest(".event-card");
            if (!forecast || forecast.status !== "ok") {
                badge.hidden = true;
                if (card) card.dataset.weather = forecast ? forecast.status : "loading";
                return;
            }
            badge.textContent = badgeText(forecast);
            badge.title = forecast.label;
            badge.classList.toggle("weather-good", forecast.good);
            badge.classList.toggle("weather-warning", forecast.warning);
            badge.hidden = false;
            if (card) card.dataset.weather = forecast.good ? "good" : "bad";
        });
    }

    /** Load forecasts for every card inside root; resolves with {id: forecast}. */
    async function load(root = document) {
        const ids = [...root.querySelectorAll("[data-weather-for]")]
            .map((el) => el.dataset.weatherFor)
            .filter((id) => !(id in known));
        if (ids.length) {
            try {
                const response = await fetch(`${URL}?ids=${[...new Set(ids)].join(",")}`);
                Object.assign(known, await response.json());
            } catch (err) {
                console.warn("Weather unavailable", err);
            }
        }
        apply(root);
        return known;
    }

    window.VubWeather = { load, known };
    document.addEventListener("DOMContentLoaded", () => load());
})();
