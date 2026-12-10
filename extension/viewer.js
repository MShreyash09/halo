const grip = document.getElementById("resize");
const currentWindow = chrome.windows.getCurrent();
let drag;
let pending;
let updating = false;

// Keep the latest mouse position while Chrome applies the previous bounds.
async function applySize() {
  if (updating) return;
  updating = true;
  try {
    const {id} = await currentWindow;
    while (pending) {
      const bounds = pending;
      pending = null;
      await chrome.windows.update(id, bounds);
    }
  } finally { updating = false; }
}
grip.addEventListener("pointerdown", event => {
  if (event.button !== 0 || drag) return;
  drag = {id:event.pointerId, x:event.screenX, y:event.screenY, width:outerWidth, height:outerHeight};
  grip.setPointerCapture(event.pointerId);
  event.preventDefault();
});
function resizeToPointer(event) {
  if (drag?.id !== event.pointerId) return;
  pending = {
    width:Math.max(340, Math.round(drag.width + event.screenX - drag.x)),
    height:Math.max(280, Math.round(drag.height + event.screenY - drag.y))
  };
  void applySize();
}
grip.addEventListener("pointermove", resizeToPointer);
grip.addEventListener("pointerup", resizeToPointer);
grip.addEventListener("lostpointercapture", () => { drag = null; });

(async () => {
  const root = document.getElementById("matrix"), source = document.getElementById("source");
  try {
    const {activeDiagram} = await chrome.storage.session.get("activeDiagram");
    if (!activeDiagram) {root.textContent = "Open a diagram from the reader first."; return;}
    const passage = source.querySelector("p");
    passage.textContent = activeDiagram.passage;
    HaloDiagram.render(root, activeDiagram, quote => {
      source.open = true;
      const start = activeDiagram.passage.indexOf(quote);
      const range = document.createRange();
      range.setStart(passage.firstChild, start);
      range.setEnd(passage.firstChild, start + quote.length);
      const selection = window.getSelection();
      selection.removeAllRanges(); selection.addRange(range);
      passage.scrollIntoView({block:"center"});
      return true;
    });
    source.hidden = false;
  } catch (error) {root.textContent = "Invalid diagram: " + error.message;}
})();
