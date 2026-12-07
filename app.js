(function () {
  "use strict";

  const cfg = Object.assign(
    { fundName: "", pageTitle: "Portfolio Jobs", intro: "", referralNote: "", fundWebsite: "",
      accent: "", accentInk: "", newWithinDays: 14 },
    window.BOARD_CONFIG || {}
  );
  const JOBS_PER_COMPANY = 6; // show this many, then "Show all"

  const $ = (id) => document.getElementById(id);
  const els = {
    q: $("q"), fn: $("f-function"), co: $("f-company"), wp: $("f-workplace"),
    clear: $("clear"), results: $("results"), count: $("result-count"), stats: $("stats"),
  };

  // ---- Branding ----------------------------------------------------------
  (function brand() {
    const box = $("brand");
    const holder = cfg.fundWebsite ? document.createElement("a") : document.createElement("span");
    if (cfg.fundWebsite) { holder.href = cfg.fundWebsite; holder.rel = "noopener"; }
    const showText = () => {
      const s = document.createElement("span");
      s.className = "brand-text"; s.textContent = cfg.fundName;
      holder.replaceChildren(s);
    };
    if (cfg.logoFile) {
      const img = document.createElement("img");
      img.src = cfg.logoFile; img.alt = cfg.fundName;
      img.onerror = showText;  // fall back to text if the file is missing
      holder.append(img);
    } else {
      showText();
    }
    box.append(holder);
  })();
  $("page-title").textContent = cfg.pageTitle;
  $("intro").textContent = cfg.intro;
  document.title = cfg.fundName ? `${cfg.pageTitle} · ${cfg.fundName}` : cfg.pageTitle;
  if (cfg.referralNote) { $("referral").textContent = cfg.referralNote; $("referral").hidden = false; }
  if (cfg.fundWebsite) {
    const a = document.createElement("a");
    a.href = cfg.fundWebsite; a.textContent = cfg.fundName || cfg.fundWebsite; a.rel = "noopener";
    $("footer-fund").append("← ", a);
  }

  // ---- Helpers -----------------------------------------------------------
  const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : "#");
  const norm = (s) => (s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  const daysAgo = (iso) => {
    if (!iso) return Infinity;
    const t = Date.parse(iso + "T00:00:00Z");
    return Number.isNaN(t) ? Infinity : (Date.now() - t) / 864e5;
  };
  const fmtDate = (iso) =>
    new Date(iso).toLocaleDateString(undefined, { month: "long", day: "numeric", year: "numeric" });
  const plural = (n, word) =>
    `${n.toLocaleString()} ${n === 1 ? word : word.endsWith("y") ? word.slice(0, -1) + "ies" : word + "s"}`;

  function fillSelect(select, values) {
    for (const v of values) {
      const o = document.createElement("option");
      o.value = v; o.textContent = v;
      select.append(o);
    }
  }

  // ---- State in the URL, so filtered views can be shared ------------------
  function readParams() {
    const p = new URLSearchParams(location.search);
    els.q.value = p.get("q") || "";
    els.fn.value = p.get("function") || "";
    els.co.value = p.get("company") || "";
    els.wp.value = p.get("workplace") || "";
  }
  function writeParams() {
    const p = new URLSearchParams(location.search);
    const set = (k, v) => (v ? p.set(k, v) : p.delete(k));
    set("q", els.q.value.trim()); set("function", els.fn.value);
    set("company", els.co.value); set("workplace", els.wp.value);
    const qs = p.toString();
    history.replaceState(null, "", qs ? `?${qs}` : location.pathname);
  }

  // ---- Rendering ---------------------------------------------------------
  let ALL = [];
  const expanded = new Set();

  function matches(job, terms) {
    if (els.fn.value && job.function !== els.fn.value) return false;
    if (els.co.value && job.company !== els.co.value) return false;
    if (els.wp.value && job.workplace !== els.wp.value) return false;
    if (!terms.length) return true;
    const hay = job._search;
    return terms.every((t) => hay.includes(t));
  }

  function render() {
    const terms = norm(els.q.value).split(/\s+/).filter(Boolean);
    const list = ALL.filter((j) => matches(j, terms));
    const filtered = !!(terms.length || els.fn.value || els.co.value || els.wp.value);
    els.clear.hidden = !filtered;

    const byCompany = new Map();
    for (const j of list) {
      if (!byCompany.has(j.company)) byCompany.set(j.company, []);
      byCompany.get(j.company).push(j);
    }

    els.count.textContent = filtered
      ? `${plural(list.length, "job")} at ${plural(byCompany.size, "company")} match`
      : "";

    const frag = document.createDocumentFragment();
    if (!list.length) {
      const d = document.createElement("div");
      d.className = "empty";
      d.textContent = ALL.length ? "No jobs match those filters. Try a broader search." : "No open jobs right now. Check back soon.";
      frag.append(d);
    }

    for (const [company, jobs] of byCompany) {
      const card = $("company-tpl").content.firstElementChild.cloneNode(true);
      const link = card.querySelector(".company-link");
      link.textContent = company;
      link.href = safeUrl(jobs[0].website);
      const meta = [plural(jobs.length, "open role"), jobs[0].sector].filter(Boolean).join(" · ");
      card.querySelector(".company-meta").textContent = meta;

      const ul = card.querySelector(".jobs");
      const showAll = expanded.has(company) || filtered || jobs.length <= JOBS_PER_COMPANY + 1;
      const visible = showAll ? jobs : jobs.slice(0, JOBS_PER_COMPANY);
      for (const j of visible) ul.append(jobRow(j));

      if (!showAll) {
        const btn = document.createElement("button");
        btn.type = "button"; btn.className = "more";
        btn.textContent = `Show all ${jobs.length} roles at ${company}`;
        btn.addEventListener("click", () => { expanded.add(company); render(); });
        card.append(btn);
      }
      frag.append(card);
    }
    els.results.replaceChildren(frag);
  }

  function jobRow(j) {
    const li = $("job-tpl").content.firstElementChild.cloneNode(true);
    const url = safeUrl(j.url);
    const title = li.querySelector(".job-title");
    title.textContent = j.title; title.href = url;
    li.querySelector(".apply").href = url;
    li.querySelector(".apply").setAttribute("aria-label", `View and apply: ${j.title} at ${j.company}`);
    li.querySelector(".loc").textContent = j.location || "Location not listed";

    const tags = li.querySelector(".tags");
    const add = (text, cls) => {
      const s = document.createElement("span");
      s.className = "tag" + (cls ? " " + cls : ""); s.textContent = text; tags.append(s);
    };
    if (daysAgo(j.posted) <= cfg.newWithinDays) add("New", "new");
    if (j.workplace) add(j.workplace);
    if (j.function && j.function !== "Other") add(j.function);
    return li;
  }

  // ---- Load --------------------------------------------------------------
  fetch("jobs.json", { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((data) => {
      ALL = (data.jobs || []).map((j) => Object.assign(j, {
        _search: norm([j.title, j.company, j.location, j.team, j.function, j.workplace, j.sector].join(" ")),
      }));
      const companies = [...new Set(ALL.map((j) => j.company))].sort((a, b) => a.localeCompare(b));
      const functions = [...new Set(ALL.map((j) => j.function).filter((f) => f && f !== "Other"))].sort();
      if (ALL.some((j) => j.function === "Other")) functions.push("Other");
      fillSelect(els.co, companies);
      fillSelect(els.fn, functions);

      const updated = data.updated ? ` · Updated ${fmtDate(data.updated)}` : "";
      els.stats.textContent = `${plural(ALL.length, "open role")} at ${plural(companies.length, "company")}${updated}`;

      readParams();
      render();
    })
    .catch(() => {
      els.stats.textContent = "";
      const d = document.createElement("div");
      d.className = "empty";
      d.textContent = "Jobs couldn't be loaded. Please refresh the page.";
      els.results.replaceChildren(d);
    });

  // ---- Events ------------------------------------------------------------
  let t;
  els.q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { writeParams(); render(); }, 120); });
  for (const s of [els.fn, els.co, els.wp]) s.addEventListener("change", () => { writeParams(); render(); });
  els.clear.addEventListener("click", () => {
    els.q.value = ""; els.fn.value = ""; els.co.value = ""; els.wp.value = "";
    writeParams(); render(); els.q.focus();
  });
})();
