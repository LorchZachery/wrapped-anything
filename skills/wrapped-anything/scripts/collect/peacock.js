// Wrapped Anything: collect Peacock watch progress from the user's own signed-in browser.
// Peacock has no data download. Each show page marks how much of every episode the profile watched,
// so this reads those progress bars, season by season, and keeps them in this browser until you save
// peacock-watched.csv for scripts/wrapped.py. Nothing is sent anywhere.
//
// Use (an agent with a browser tool, or a person in the browser console):
//   1. Sign in to peacocktv.com and pick the profile to recap.
//   2. Open a show from Continue Watching (or search for it) so its /watch/asset/tv/... page is showing.
//   3. Run this whole file, then: await wrappedPeacock.collectShow()   -> {show, episodes, watched}
//      Repeat 2 and 3 for every show the profile has watched.
//   4. await wrappedPeacock.continueWatching()  on the home page lists shows to visit.
//   5. wrappedPeacock.download()  saves peacock-watched.csv (or wrappedPeacock.csv() returns the text).
//   wrappedPeacock.reset() clears what was collected.
// Read only: it opens the season list and switches seasons. It never presses Watch, Resume or My Stuff.
(function () {
  const KEY = "wrappedAnythingPeacock";
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const text = (el) => (el && el.innerText ? el.innerText : "").replace(/\s+/g, " ").trim();
  const load = () => { try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch (e) { return []; } };
  const save = (rows) => localStorage.setItem(KEY, JSON.stringify(rows));

  async function waitFor(fn, ms) {
    const end = Date.now() + (ms || 8000);
    while (Date.now() < end) { const v = fn(); if (v) return v; await sleep(200); }
    return null;
  }

  function showName() {
    // the page title is "<show> - Peacock"; show names can hold dashes and colons, so only cut that suffix
    const t = (document.title || "").replace(/\s+[-|]\s+Peacock\s*$/i, "").trim();
    return t && !/^peacock$/i.test(t) ? t : null;
  }

  function seasonButton() {
    return [...document.querySelectorAll("button")].find((b) => /^season \d+$/i.test(text(b)));
  }

  function scrape(season) {
    const out = [];
    document.querySelectorAll('[class*="progress-"]').forEach((p) => {
      const pct = parseFloat(((p.getAttribute("style") || "").match(/width:\s*([\d.]+)%/) || [])[1] || "0");
      let tile = p;
      for (let i = 0; i < 8 && tile && !/S\d+\s*E\d+/.test(text(tile)); i++) tile = tile.parentElement;
      const m = text(tile).match(/^(.*?)\s*S(\d+)\s*E(\d+)\s*•\s*(?:(\d+)h\s*)?(\d+)m/);
      if (!m || !(pct > 0)) return;
      if (season && +m[2] !== season) return;
      out.push({ season: +m[2], episode: +m[3], title: m[1], minutes: (+(m[4] || 0)) * 60 + +m[5], pct });
    });
    return out;
  }

  async function collectShow() {
    if (!/\/watch\/asset\/tv\//.test(location.pathname)) throw new Error("Open a Peacock show page (/watch/asset/tv/...) first.");
    const show = await waitFor(showName, 8000);
    const found = {};
    let total = 0;
    const btn = await waitFor(seasonButton, 8000);
    if (!btn) {
      scrape().forEach((e) => (found[e.season + "x" + e.episode] = e));
    } else {
      btn.click();
      const modal = await waitFor(() => document.querySelector('[data-testid="season-picker-modal"]'), 5000);
      const seasons = modal ? [...modal.querySelectorAll("*")].filter((el) => /^season \d+$/i.test(text(el)) && el.children.length === 0)
        .map((el) => +text(el).match(/\d+/)[0]) : [];
      if (modal) total = [...text(modal).matchAll(/(\d+)\s+Episodes?/gi)].reduce((a, m) => a + +m[1], 0);
      for (const n of [...new Set(seasons)]) {
        let m = document.querySelector('[data-testid="season-picker-modal"]');
        if (!m) { const b = seasonButton(); if (b) b.click(); m = await waitFor(() => document.querySelector('[data-testid="season-picker-modal"]'), 4000); }
        const item = m && [...m.querySelectorAll("*")].find((el) => new RegExp("^season " + n + "$", "i").test(text(el)) && el.children.length === 0);
        if (!item) continue;
        (item.closest("button,a,li,[role=button]") || item).click();
        await waitFor(() => !document.querySelector('[data-testid="season-picker-modal"]'), 4000);
        await waitFor(() => { const b = seasonButton(); return b && new RegExp("^season " + n + "$", "i").test(text(b)); }, 4000);
        // wait until this season's episode tiles are on the page, then let the progress bars draw
        const tiles = new RegExp("\\bS" + n + "\\s*E\\d+\\s*•");
        await waitFor(() => tiles.test(text(document.querySelector("main") || document.body)), 6000);
        await sleep(600);
        let got = scrape(n);
        if (!got.length) { await sleep(1200); got = scrape(n); }
        got.forEach((e) => (found[e.season + "x" + e.episode] = e));
      }
    }
    const eps = Object.values(found);
    const rows = load().filter((r) => r.show !== show);
    eps.forEach((e) => rows.push({ show, season: e.season, episode: e.episode, episode_title: e.title,
      runtime_minutes: e.minutes, watched_percent: e.pct, show_episodes: total || "" }));
    save(rows);
    return { show, episodes: total || null, watched: eps.filter((e) => e.pct >= 90).length, started: eps.length, saved_rows: rows.length };
  }

  async function continueWatching() {
    const h = await waitFor(() => [...document.querySelectorAll("h2")].find((x) => text(x) === "Continue Watching"), 8000);
    if (!h) return [];
    h.scrollIntoView();
    await sleep(800);
    let s = h;
    for (let i = 0; i < 6 && s && !s.querySelector("li"); i++) s = s.parentElement;
    const names = [...(s ? s.querySelectorAll("li img[alt]") : [])].map((i) => i.alt.replace(/,\s*(S\d+\s*E\d+,?)?\s*$/i, "").trim());
    return [...new Set(names.filter((n) => n && !/^presented by/i.test(n)))];
  }

  function csv() {
    const cols = ["show", "season", "episode", "episode_title", "runtime_minutes", "watched_percent", "show_episodes"];
    const q = (v) => (/[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v));
    return [cols.join(",")].concat(load().map((r) => cols.map((c) => q(r[c] ?? "")).join(","))).join("\n") + "\n";
  }

  function download() {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv()], { type: "text/csv" }));
    a.download = "peacock-watched.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    return load().length + " rows saved to peacock-watched.csv";
  }

  window.wrappedPeacock = { collectShow, continueWatching, csv, download, rows: load, reset: () => save([]) };
  return "wrappedPeacock ready";
})();
