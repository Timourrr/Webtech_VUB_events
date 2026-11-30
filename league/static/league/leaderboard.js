/* Kringpunten leaderboard: canvas bar chart, territory map and live polling. */
(function () {
    const API = document.getElementById("leaderboard-script").dataset.api;
    const REFRESH_MS = 30000;
    let data = JSON.parse(document.getElementById("league-data").textContent);

    // ---------- HTML5 canvas bar chart ----------
    const canvas = document.getElementById("standings-chart");
    const ctx = canvas.getContext("2d");
    let shown = [];        // current animated heights
    let frame;

    function resizeCanvas() {
        // Draw crisp on retina screens and follow the card width
        const ratio = window.devicePixelRatio || 1;
        const width = canvas.parentElement.clientWidth - 2;
        const height = Math.min(280, Math.max(200, width * 0.5));
        canvas.style.width = `${width}px`;
        canvas.style.height = `${height}px`;
        canvas.width = width * ratio;
        canvas.height = height * ratio;
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    }

    function drawChart(progress = 1) {
        const circles = data.circles;
        const width = canvas.clientWidth;
        const height = canvas.clientHeight;
        const top = 46, bottom = 34;   // room for the value + crown above the bars
        const max = Math.max(10, ...circles.map((c) => c.points));
        const slot = width / Math.max(circles.length, 1);
        const barWidth = Math.min(70, slot * 0.6);

        ctx.clearRect(0, 0, width, height);
        ctx.strokeStyle = "#e5e7eb";
        ctx.beginPath();
        ctx.moveTo(0, height - bottom + 0.5);
        ctx.lineTo(width, height - bottom + 0.5);
        ctx.stroke();

        circles.forEach((c, i) => {
            const from = shown[i] ?? 0;
            const value = from + (c.points - from) * progress;
            const barHeight = (value / max) * (height - top - bottom);
            const x = slot * i + (slot - barWidth) / 2;
            const y = height - bottom - barHeight;

            ctx.fillStyle = c.color;
            roundedBar(x, y, barWidth, barHeight, 6);

            ctx.fillStyle = "#1f2937";
            ctx.font = "700 13px Roboto, sans-serif";
            ctx.textAlign = "center";
            ctx.fillText(Math.round(value), x + barWidth / 2, y - 6);
            ctx.fillText(c.short_name, x + barWidth / 2, height - bottom + 20);
            if (i === 0 && c.points > 0) ctx.fillText("👑", x + barWidth / 2, y - 22);
        });
    }

    function roundedBar(x, y, w, h, r) {
        if (h <= 0) return;
        r = Math.min(r, h);
        ctx.beginPath();
        ctx.moveTo(x, y + h);
        ctx.lineTo(x, y + r);
        ctx.quadraticCurveTo(x, y, x + r, y);
        ctx.lineTo(x + w - r, y);
        ctx.quadraticCurveTo(x + w, y, x + w, y + r);
        ctx.lineTo(x + w, y + h);
        ctx.closePath();
        ctx.fill();
    }

    function animateChart() {
        cancelAnimationFrame(frame);
        const start = performance.now();
        const step = (now) => {
            const t = Math.min(1, (now - start) / 700);
            drawChart(1 - Math.pow(1 - t, 3));      // ease-out
            if (t < 1) frame = requestAnimationFrame(step);
            else shown = data.circles.map((c) => c.points);
        };
        frame = requestAnimationFrame(step);
    }

    // ---------- Territory map ----------
    const map = VubMap.createMap("territory-map", { zoom: 12 });
    const territory = L.featureGroup().addTo(map);

    function drawTerritory() {
        territory.clearLayers();
        data.venues.forEach((v) => {
            const ranking = v.ranking.map((r) => `${r.circle}: ${r.n}`).join(" · ");
            L.circleMarker([v.latitude, v.longitude], {
                radius: 8 + Math.min(v.total, 20),
                color: "#ffffff",
                weight: 2,
                fillColor: v.color,
                fillOpacity: 0.8,
            })
                .bindPopup(`<strong>${escapeHtml(v.name)}</strong><br>${
                    v.owner ? `Owned by <strong>${escapeHtml(v.owner)}</strong>` : "Contested"}<br><small>${escapeHtml(ranking)}</small>`)
                .addTo(territory);
        });
        if (territory.getLayers().length) map.fitBounds(territory.getBounds(), { padding: [40, 40], maxZoom: 14 });
    }

    // ---------- Lists ----------
    function renderLists() {
        document.getElementById("standings").innerHTML = data.circles.map((c) => `
            <li><span class="swatch" style="background:${c.color}"></span>
                <strong>${escapeHtml(c.short_name)}</strong> <span class="muted">${escapeHtml(c.name)}</span>
                <span class="pts">${c.points} pts</span></li>`).join("");
        document.getElementById("top-students").innerHTML = data.students.length
            ? data.students.map((s) => `
                <li><span>${escapeHtml(s.username)}</span>
                    ${s.circle ? `<span class="circle-chip" style="background:${s.color}">${escapeHtml(s.circle)}</span>` : ""}
                    <span class="pts">${s.points}</span></li>`).join("")
            : `<li class="muted">No check-ins yet this semester.</li>`;
    }

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text ?? "";
        return div.innerHTML;
    }

    // ---------- Live updates (AJAX polling, paused when the tab is hidden) ----------
    async function poll() {
        if (document.hidden) return;
        try {
            const fresh = await (await fetch(API)).json();
            const changed = JSON.stringify(fresh) !== JSON.stringify(data);
            data = fresh;
            if (changed) {
                renderLists();
                animateChart();
                drawTerritory();
            }
        } catch (_) { /* try again next time */ }
    }

    resizeCanvas();
    animateChart();
    drawTerritory();
    setInterval(poll, REFRESH_MS);
    document.addEventListener("visibilitychange", poll);
    window.addEventListener("resize", () => {
        resizeCanvas();
        drawChart();
    });
})();
