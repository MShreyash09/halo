import {examples, explain} from "./rules.mjs";
import {linearPlot} from "./linear.mjs";
import {drawLine} from "./graph.mjs";
const el = id => document.getElementById(id);
const passage = el("passage"), question = el("question");
let exampleIndex = 0;
function render(result) {
  el("tokens").replaceChildren();
  el("matrix").replaceChildren();
  el("quote").hidden = true;
  el("heading").textContent = result.title || "";
  el("answer").textContent = result.message || "";
  if (result.kind === "linear_plot") {
    drawLine(el("matrix"), result);
    el("answer").textContent = "At x = 0, y = " + result.intercept + ". Each step of +1 in x changes y by " + result.slope + ".";
    el("quote").textContent = result.quote;
    el("quote").hidden = false;
    return;
  }
  if (!result.rows) return;
  const {rows,focus} = result;
  el("answer").textContent = "Token " + focus + " can use positions " + rows[focus-1].join(", ") + ". Select a token to inspect its row.";
  const table = document.createElement("table");
  table.createCaption().textContent = "Rows read · columns are visible positions";
  const labels = table.createTHead().insertRow();
  for (const label of ["Token", ...rows.map((_,i) => i+1)]) {
    const cell = document.createElement("th"); cell.scope="col"; cell.textContent=label; labels.append(cell);
  }
  const body = table.createTBody();
  rows.forEach((allowed,index) => {
    const token = index+1, button = document.createElement("button");
    button.textContent = "Token " + token;
    button.setAttribute("aria-pressed",String(token === focus));
    button.onclick = () => {question.value = "Which positions can token "+token+" attend to?"; render({...result,focus:token});};
    el("tokens").append(button);
    const row = body.insertRow(), label = document.createElement("th");
    label.scope="row"; label.textContent=token; row.append(label);
    if (token === focus) row.className="selected";
    for (let j=1;j<=rows.length;j++) {
      const cell=row.insertCell(), visible=allowed.includes(j);
      cell.textContent=visible?"Yes":"No"; if(visible) cell.className="visible";
    }
  });
  el("matrix").append(table);
  el("quote").textContent=result.quote; el("quote").hidden=false;
}
document.querySelector("form").onsubmit = async event => {
  event.preventDefault();
  if (event.submitter?.id !== "live") {
    render(linearPlot(passage.value) || explain(passage.value, question.value));
    return;
  }
  const controls = [...event.target.elements];
  controls.forEach(control => control.disabled = true);
  render({message:"Waiting for the deployed model..."});
  try {
    const response = await fetch("http://127.0.0.1:8765/explain", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({passage:passage.value, question:question.value})
    });
    const data = await response.json();
    if (response.status === 422 && typeof data.raw === "string") {
      render({title:"Response validation failed",message:data.error});
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = "View raw model reply";
      const pre = document.createElement("pre");
      pre.style.whiteSpace = "pre-wrap";
      pre.style.overflowWrap = "anywhere";
      pre.textContent = data.raw;
      details.append(summary,pre);
      el("matrix").append(details);
      return;
    }
    if (!response.ok) throw new Error(data.error || "Model request failed.");
    render(data);
  } catch (error) {
    render({message:error instanceof TypeError ? "Cannot reach the local backend. Start backend/server.mjs and try again." : error.message});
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
    if (!passage.value) passage.value=selection.result;
  } catch {if(!passage.value) el("answer").textContent="Paste a passage or use an example on this page.";}
}
readSelection();
