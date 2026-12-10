async function showDiagram({mode, tabId, payload}) {
  if (mode === "float") {
    try {
      const target = {tabId};
      await chrome.scripting.executeScript({target, files:["diagram.js", "floating.js"]});
      const [mounted] = await chrome.scripting.executeScript({
        target, func: data => globalThis.haloMount(data), args:[payload]
      });
      if (mounted?.result === true) return;
    } catch { /* Restricted tabs use the extension viewer. */ }
  }
  await chrome.storage.session.set({activeDiagram:payload});
  await chrome.windows.create({url:chrome.runtime.getURL("viewer.html"), type:"popup",
    width:700, height:640, focused:true});
}
chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (!["float", "undock"].includes(message.mode)) return;
  showDiagram(message).then(() => respond({ok:true}), error => respond({error:error.message}));
  return true;
});
