globalThis.haloMount = payload => {
  if (document.contentType === "application/pdf" ||
      document.querySelector('embed[type="application/pdf"]') && !document.body?.innerText.trim()) return false;
  globalThis.haloClose?.();
  const host = document.createElement("div");
  host.id = "halo-speakout-floating-host";
  host.style.cssText = "all:initial!important;position:fixed!important;inset:0 auto auto 0!important;z-index:2147483647!important";
  const shadow = host.attachShadow({mode:"closed"});
  const style = document.createElement("style");
  style.textContent = `
    section{position:fixed;box-sizing:border-box;width:540px;height:500px;min-width:min(340px,100vw);
    min-height:min(280px,100vh);max-width:100vw;max-height:100vh;resize:both;overflow:hidden;
    display:flex;flex-direction:column;background:linear-gradient(145deg,rgba(245,248,255,.94),rgba(218,230,251,.86) 55%,rgba(219,240,245,.91));
    backdrop-filter:blur(24px) saturate(145%);color:#172640;border:1px solid #ffffffdb;
    border-radius:22px;box-shadow:inset 0 1px white,0 16px 54px #182a4940,0 0 0 1px #42547830;font:14px/1.45 -apple-system,BlinkMacSystemFont,Inter,system-ui,sans-serif}
    header{display:flex;align-items:center;gap:8px;padding:9px 14px;background:linear-gradient(110deg,#ffffff80,#cdddf450);border-bottom:1px solid #ffffffb0;
    cursor:move;touch-action:none;user-select:none}strong{flex:1;font-size:16px;letter-spacing:-.03em}
    button{cursor:pointer;padding:6px 11px;color:#243655;background:linear-gradient(#fffffff0,#edf2facc);
    border:1px solid #a1afc780;border-radius:18px;font:inherit;box-shadow:inset 0 1px white}
    button:hover{filter:brightness(.97)}button:focus-visible{outline:3px solid #486bd1}
    main g[role=button]{cursor:pointer}main article{padding:14px;background:#ffffffab;border-radius:15px}
    @media(prefers-reduced-transparency:reduce){section{background:#edf2fb;backdrop-filter:none}}
    main{overflow:auto;padding:12px 16px 16px;flex:1;min-height:0;display:flex;flex-direction:column}
    main svg{flex:1;width:100%;height:0;min-height:0}
    main p{margin:4px 0}main button{flex-shrink:0;max-height:20%;overflow:auto}
    section::-webkit-resizer{background:repeating-linear-gradient(135deg,transparent 0 3px,#52678a 3px 5px);clip-path:polygon(100% 0,100% 100%,0 100%)}
    main button{width:100%;text-align:left;overflow-wrap:anywhere}
  `;
  const panel = document.createElement("section"), bar = document.createElement("header");
  const title = document.createElement("strong"), content = document.createElement("main");
  title.textContent = "Attention visibility";
  const undock = document.createElement("button"), close = document.createElement("button");
  undock.textContent = "Undock"; close.textContent = "✕"; close.setAttribute("aria-label","Close");
  bar.append(title, undock, close); panel.append(bar, content); shadow.append(style, panel);
  document.documentElement.append(host);
  function place(x, y) {
    panel.style.left = Math.max(0, Math.min(x, innerWidth-panel.offsetWidth)) + "px";
    panel.style.top = Math.max(0, Math.min(y, innerHeight-panel.offsetHeight)) + "px";
  }
  place(innerWidth-556, 16);
  const clamp = () => place(panel.offsetLeft, panel.offsetTop);
  const observer = new ResizeObserver(clamp);
  observer.observe(panel); window.addEventListener("resize", clamp);
  const remove = () => {observer.disconnect(); window.removeEventListener("resize",clamp); host.remove();};
  globalThis.haloClose = remove;
  close.addEventListener("click", remove);
  undock.addEventListener("click", async () => {
    try {
      const reply = await chrome.runtime.sendMessage({mode:"undock", payload});
      if (!reply?.ok) throw new Error(reply?.error);
      remove();
    } catch {undock.textContent = "Retry undock";}
  });
  let dx, dy;
  bar.addEventListener("pointerdown", e => {
    if (e.target.closest("button") || e.button !== 0) return;
    dx = e.clientX-panel.offsetLeft; dy = e.clientY-panel.offsetTop;
    bar.setPointerCapture(e.pointerId);
  });
  bar.addEventListener("pointermove", e => {
    if (bar.hasPointerCapture(e.pointerId)) place(e.clientX-dx, e.clientY-dy);
  });
  try {
    HaloDiagram.render(content, payload, quote => {
      host.hidden = true;
      try {return window.find(quote, true, false, true);}
      finally {host.hidden = false;}
    });
  } catch (error) {remove(); throw error;}
  return true;
};
