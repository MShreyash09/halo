// A classic script so the same implementation can run in an isolated tab world.
globalThis.HaloDiagram = (() => {
  function validate(spec, passage) {
    if (spec?.kind === "insufficient") {
      if (typeof spec.reason !== "string" || !spec.reason.trim() ||
          ["visible", "n", "focus", "quote"].some(key => key in spec))
        throw new Error("An insufficient response needs a reason and must omit mask fields.");
      return spec;
    }
    if (spec?.kind !== "mask") throw new Error("Expected a mask or insufficient response.");
    const {n, focus, visible, quote} = spec;
    const position = x => Number.isInteger(x) && x >= 1 && x <= n;
    if (!Number.isInteger(n) || n < 2 || n > 8 || !position(focus))
      throw new Error("Expected 2–8 tokens and a focus within the sequence.");
    if (!Array.isArray(visible) || visible.length !== n ||
        !visible.every(row => Array.isArray(row) && row.every((key, i) =>
          position(key) && (!i || row[i - 1] < key))))
      throw new Error("Expected one sorted list of unique key positions per token.");
    if (typeof quote !== "string" || !quote.trim() || !passage.includes(quote))
      throw new Error("The supporting quote must match the passage exactly.");
    return spec;
  }

  function render(root, {spec, passage}, jump = quote => window.find(quote, true)) {
    root.replaceChildren();
    validate(spec, passage);
    if (spec.kind === "insufficient") {
      const card = document.createElement("article");
      const title = document.createElement("strong");
      title.textContent = "Unsupported passage";
      const reason = document.createElement("p");
      reason.textContent = spec.reason;
      card.append(title, reason);
      root.append(card);
      return;
    }
    const svgNS = "http://www.w3.org/2000/svg";
    function svg(tag, attrs, parent, label) {
      const node = document.createElementNS(svgNS, tag);
      for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
      if (label !== undefined) node.textContent = label;
      parent.append(node);
      return node;
    }
    const size = (spec.n + 1) * 40;
    const grid = svg("svg", {viewBox: '0 0 ' + size + ' ' + size, width:"100%", role:"group",
      "aria-label":"Attention visibility", "font-family":"system-ui", "font-size":13}, root);
    const summary = document.createElement("p");
    summary.setAttribute("aria-live", "polite");
    const rows = [];
    function select(focus) {
      rows.forEach(({group, background}, i) => {
        group.setAttribute("aria-pressed", i + 1 === focus);
        background.setAttribute("fill", i + 1 === focus ? "#cadcf7" : "transparent");
      });
      summary.textContent = "Q" + focus + " can see " +
        (spec.visible[focus-1].map(key => "K" + key).join(", ") || "no keys") + ".";
    }
    spec.visible.forEach((keys, i) => {
      const token = i + 1, y = token * 40;
      svg("text", {x:y + 18, y:26, "text-anchor":"middle"}, grid, "K" + token);
      const group = svg("g", {role:"button", tabindex:0, "aria-label":"Q" + token}, grid);
      const background = svg("rect", {x:0, y, width:size, height:40, rx:5}, group);
      svg("text", {x:5, y:y+26}, group, "Q" + token);
      for (let key = 1; key <= spec.n; key++) {
        const visible = keys.includes(key);
        svg("rect", {x:key*40+2, y:y+4, width:32, height:32, rx:8,
          fill:visible ? "#365b91" : "#dce4f0"}, group);
        if (visible) svg("text", {x:key*40+18, y:y+26, fill:"white","text-anchor":"middle"}, group,"✓");
      }
      rows.push({group, background});
      group.addEventListener("click", () => select(token));
      group.addEventListener("keydown", event => {
        if ([" ", "Enter"].includes(event.key)) { event.preventDefault(); select(token); }
      });
    });
    select(spec.focus);
    const quote = document.createElement("button");
    quote.type = "button";
    quote.textContent = spec.quote;
    quote.title = "Find supporting passage";
    quote.addEventListener("click", () => {
      if (!jump(spec.quote)) summary.textContent = "Could not locate this excerpt.";
    });
    root.append(summary, quote);
  }
  return {validate, render};
})();
