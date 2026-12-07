// Runs inside a browser page (Playwright during the daily refresh).
// Reads job listings from a careers page using a rule from scrapers.json.
// Returns [{title, location, team, url}].
(rule) => {
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  const abs = (href) => { try { return new URL(href, location.href).href; } catch (e) { return ""; } };
  // Text of an element, with line breaks kept as spaces even when the element is hidden
  // (e.g. a job listed under a tab that isn't open).
  const text = (el) => {
    const c = el.cloneNode(true);
    c.querySelectorAll("br").forEach((b) => b.replaceWith(" "));
    return clean(c.textContent);
  };
  const pick = (card, sel, idx) => {
    if (!sel) return "";
    if (sel === ":self") return text(card);
    const el = card.querySelectorAll(sel)[idx || 0];
    return el ? text(el) : "";
  };
  const applyRegex = (text, patterns) => {
    if (!text || !patterns || !patterns.length) return text;
    for (const p of patterns) {
      const m = text.match(new RegExp(p));
      if (m) return clean(m[1] !== undefined ? m[1] : m[0]);
    }
    return text;
  };

  // --- Y Combinator company job pages carry their jobs as JSON in a data-page attribute.
  if (rule.kind === "yc") {
    const el = document.querySelector("[data-page]");
    if (!el) return [];
    const data = JSON.parse(el.getAttribute("data-page"));
    return ((data.props && data.props.jobPostings) || []).map((j) => ({
      title: clean(j.title),
      location: clean(j.location),
      team: clean(j.prettyRole),
      url: abs(j.url),
    }));
  }

  // --- Generic: one "card" per job, fields found inside it with CSS selectors.
  const root = rule.within ? document.querySelector(rule.within) : document;
  if (!root) return [];
  const out = [];
  for (const card of root.querySelectorAll(rule.cards)) {
    const title = applyRegex(pick(card, rule.title || ":self", rule.title_index), rule.title_regex);
    if (!title) continue;
    let url = "";
    if (rule.link === "page" || (rule.link === "self_or_page" && card.tagName !== "A")) {
      url = location.href.split("#")[0] + (rule.link_hash || "");
    } else if (rule.link === "self_or_page") {
      url = abs(card.getAttribute("href"));
    } else if (rule.link) {
      const a = rule.link === ":self" ? card : card.querySelector(rule.link);
      url = a && a.getAttribute("href") ? abs(a.getAttribute("href")) : "";
    } else {
      const a = card.tagName === "A" ? card : card.querySelector("a[href]");
      url = a ? abs(a.getAttribute("href")) : location.href;
    }
    if (!/^https?:/.test(url)) url = location.href.split("#")[0];
    out.push({
      title,
      location: applyRegex(pick(card, rule.location, rule.location_index), rule.location_regex),
      team: applyRegex(pick(card, rule.team, rule.team_index), rule.team_regex),
      url,
    });
  }

  // Merge duplicates (same title + link), e.g. one role shown under several tabs or
  // repeated for desktop/mobile layouts. Different locations are combined.
  const merged = new Map();
  for (const j of out) {
    const key = j.title.toLowerCase().replace(/\s+/g, "") + "|" + j.url;
    if (!merged.has(key)) { merged.set(key, j); continue; }
    const m = merged.get(key);
    if (j.location && !m.location.split("; ").includes(j.location)) {
      m.location = m.location ? `${m.location}; ${j.location}` : j.location;
    }
    if (!m.team && j.team) m.team = j.team;
  }
  return [...merged.values()];
}
