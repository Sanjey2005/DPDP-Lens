// Read-only: what the page's links and form controls look like. Nothing is changed,
// focused, typed or clicked. Attributes are read through Element.prototype because an
// input named "action" or "method" hides the form property of the same name.
() => {
  const cut = (s, n = 300) => String(s || "").replace(/\s+/g, " ").trim().slice(0, n);
  const text = (e, n) => cut(e.innerText || e.textContent, n);
  const attr = (e, name) => Element.prototype.getAttribute.call(e, name);
  // Keep both ends of a very long list: footer links come last.
  const ends = (list, n = 1500) =>
    list.length > 2 * n ? list.slice(0, n).concat(list.slice(-n)) : list;
  const clickable = "a, button, [role=button], [role=link]";

  const link = (a) => ({
    tag: a.tagName.toLowerCase(),
    text: text(a) || cut(attr(a, "aria-label") || attr(a, "title") ||
                         a.querySelector("img[alt]")?.getAttribute("alt")),
    raw: cut(attr(a, "href"), 2000),
    url: typeof a.href === "string" ? a.href.slice(0, 2000) : "",
    hreflang: cut(attr(a, "hreflang"), 20),
    lang: cut(attr(a, "lang"), 20),
    footer: !!a.closest("footer, [role=contentinfo], [id*=footer i], [class*=footer i]"),
  });

  // Links inside the form, beside it, or in a small wrapper around it.
  const near = (form) => {
    const around = [form];
    for (const step of ["previousElementSibling", "nextElementSibling"]) {
      for (let e = form[step], i = 0; e && i < 2; e = e[step], i++) around.push(e);
    }
    const up = form.parentElement;
    if (up && !["BODY", "MAIN", "HTML"].includes(up.tagName) &&
        up.querySelectorAll("form").length === 1 && text(up, 3000).length < 2000) {
      around.push(up);
    }
    const found = around.flatMap((e) =>
      e.matches("a") ? [e] : [...e.querySelectorAll("a")]);
    // A footer, header or menu link is not "beside" a form that is outside it.
    return [...new Set(found)].filter((a) => {
      const zone = a.closest("footer, header, nav");
      return form.contains(a) ||
        ((!zone || zone.contains(form)) && !a.closest("form"));
    }).slice(0, 50);
  };

  const control = (c) => {
    const type = (attr(c, "type") || (c.tagName === "INPUT" ? "text" : c.tagName))
      .toLowerCase();
    const box = type === "checkbox" || attr(c, "role") === "checkbox";
    const parts = [...(c.labels || [])].map((l) => text(l));
    parts.push(attr(c, "aria-label"));
    for (const id of (attr(c, "aria-labelledby") || "").split(/\s+/)) {
      const e = id && document.getElementById(id);
      if (e) parts.push(text(e));
    }
    let label = cut(parts.filter(Boolean).join(" "));
    // A box with no label of its own often has its words beside it.
    const up = c.parentElement;
    if (box && !label && up &&
        up.querySelectorAll("input, [role=checkbox]").length <= 1) {
      label = text(up);
    }
    return {
      type: box ? "checkbox" : type,
      name: cut(attr(c, "name"), 100),
      id: cut(attr(c, "id"), 100),
      autocomplete: cut(attr(c, "autocomplete"), 100),
      placeholder: cut(attr(c, "placeholder"), 200),
      label,
      checked: box && (c.checked === true || attr(c, "aria-checked") === "true"),
    };
  };

  const groups = new Map(); // form element (null: no form) -> its controls
  const all = document.querySelectorAll("input, select, textarea, [role=checkbox]");
  for (const c of [...all].slice(0, 1000)) {
    const form = c.form || c.closest("form");
    if (!groups.has(form)) groups.set(form, []);
    groups.get(form).push(c);
  }

  return {
    base: document.baseURI,
    title: cut(document.title),
    heading: cut(document.querySelector("h1")?.textContent),
    lang: cut(document.documentElement.getAttribute("lang"), 20),
    links: ends([...document.querySelectorAll(clickable)]).map(link),
    alternates: [...document.querySelectorAll("link[rel~=alternate][hreflang]")]
      .slice(0, 100)
      .map((l) => ({ hreflang: cut(attr(l, "hreflang"), 20), url: l.href })),
    choices: ends([...document.querySelectorAll("option, " + clickable)], 500)
      .map((e) => text(e, 60)),
    forms: [...groups].slice(0, 100).map(([form, list]) => ({
      orphan: !form,
      action: form ? attr(form, "action") || "" : "",
      formactions: form
        ? [...form.querySelectorAll("[formaction]")].map((e) => attr(e, "formaction"))
        : [],
      method: form ? (attr(form, "method") || "get").toLowerCase() : "",
      search: !!form && (attr(form, "role") === "search" || !!form.closest("[role=search]")),
      text: form ? text(form, 3000) : "",
      links: form ? near(form).map(link) : [],
      controls: list.map(control),
    })),
  };
}
