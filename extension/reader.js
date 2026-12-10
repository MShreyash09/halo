import {examples, explain} from "./rules.mjs";
import {linearPlot} from "./linear.mjs";
import {drawLine} from "./graph.mjs";
import {askDeployedModel} from "./model.mjs";
const el = id => document.getElementById(id);
const passage = el("passage"), question = el("question");
const sourceTab = chrome.tabs.query({active:true,currentWindow:true}).then(([tab]) => tab.id);
let payload;
let captureBlocked = false;
async function openView(mode) {
  try {
    const reply = await chrome.runtime.sendMessage({mode:captureBlocked ? "undock" : mode, tabId:await sourceTab, payload});
    if (!reply?.ok) throw new Error(reply?.error || "The viewer did not open.");
  } catch (error) {el("answer").textContent = error.message;}
}
el("float").addEventListener("click", () => openView("float"));
el("undock").addEventListener("click", () => openView("undock"));
let exampleIndex = 0;
function render(result) {
  el("rawReply").hidden = typeof result.raw !== "string";
  el("rawText").textContent = result.raw ?? "";
  payload = null;
  el("actions").hidden = true;
  el("matrix").replaceChildren();
  el("quote").hidden = true;
  el("heading").textContent = result.title || "";
  el("answer").textContent = result.message || "";
  if (result.kind === "linear_plot") {
    el("editor").open = false;
    drawLine(el("matrix"), result);
    el("answer").textContent = "At x = 0, y = " + result.intercept + ". Each step of +1 in x changes y by " + result.slope + ".";
    el("quote").textContent = result.quote;
    el("quote").hidden = false;
    return;
  }
  const spec = result.spec || (result.rows && {kind:"mask", n:result.rows.length,
    visible:result.rows, focus:result.focus, quote:result.quote});
  if (!spec) return;
  payload = {spec, passage:passage.value, question:question.value,
    meta:{source:result.spec ? "model" : "local"}};
  HaloDiagram.render(el("matrix"), payload, quote => {
    el("editor").open = true;
    passage.focus();
    const start = passage.value.indexOf(quote);
    if (start < 0) return false;
    passage.setSelectionRange(start, start + quote.length);
    return true;
  });
  el("actions").hidden = false;
  el("editor").open = false;
}
document.querySelector("form").onsubmit = async event => {
  event.preventDefault();
  if (!passage.value.trim()) {render({message:"No passage selected. Highlight text or paste a passage."}); return;}
  if (event.submitter?.id !== "live") {
    render(linearPlot(passage.value) || explain(passage.value, question.value));
    if (payload) await openView("float");
    return;
  }
  const controls = [...event.target.elements].filter(control => !control.disabled);
  controls.forEach(control => control.disabled = true);
  render({message:"Waiting for the deployed model..."});
  try {
    const data = await askDeployedModel({
      passage: passage.value,
      question: question.value,
      adapter: el("adapter").value
    });
    if (data.validationError) {
      render({title:"Response validation failed",message:data.validationError,raw:data.raw});
      return;
    }
    render(data);
    if (payload) await openView("float");
  } catch (error) {
    render({message:error instanceof TypeError ? "Cannot reach the local backend. Start the team bridge and try again." : error.message});
  } finally {
    controls.forEach(control => control.disabled = false);
  }
};
el("example").onclick = () => {
  passage.value=examples[exampleIndex++ % examples.length][0];
  question.value="Which positions can token 3 attend to?";
  render(explain(passage.value,question.value));
};
for(const field of [passage,question]) field.oninput=()=>render({});
async function readSelection(){
  try {
    const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
    const [selection]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>window.getSelection()?.toString() || ""});
    if (!passage.value) passage.value=selection.result || "";
    if (!passage.value) el("answer").textContent="No passage selected. Highlight text or paste a passage.";
  } catch {captureBlocked = true; if(!passage.value) el("answer").textContent="Paste a passage or use an example on this page.";}
}
readSelection();

passage.addEventListener("invalid", () => {
  if (!passage.value.trim()) render({message:"No passage selected. Highlight text or paste a passage."});
});
const talk = el("talk");
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!Recognition) {
  talk.disabled = true;
  talk.title = "Speech recognition is unavailable in this browser.";
} else {
  let recording;
  function start() {
    if (recording) return;
    const recognition = new Recognition();
    recording = recognition;
    recognition.interimResults = true;
    recognition.continuous = true;
    recognition.onresult = event => {
      question.value = Array.from(event.results, result => result[0].transcript).join(" ").trim();
      render({});
    };
    recognition.onerror = event => render({message:"Speech input: " + event.error + ". You can type your question."});
    recognition.onend = () => {recording = null; talk.textContent = "Hold to speak";};
    try {recognition.start(); talk.textContent = "Listening…";}
    catch {recognition.onend(); render({message:"Microphone unavailable. Type your question."});}
  }
  talk.addEventListener("pointerdown", event => {
    talk.setPointerCapture(event.pointerId); start();
  });
  talk.addEventListener("lostpointercapture", () => recording?.stop());
  talk.addEventListener("keydown", event => {
    if ([" ", "Enter"].includes(event.key)) {event.preventDefault(); if (!event.repeat) start();}
  });
  talk.addEventListener("keyup", () => recording?.stop());
  talk.addEventListener("blur", () => recording?.stop());
}

