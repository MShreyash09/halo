import {readFileSync} from "node:fs";
import http from "node:http";
import {pathToFileURL} from "node:url";

import {validateLineChart} from "../extension/line-chart.mjs";
import {linearPlot} from "../extension/linear.mjs";

const attentionPrompt = readFileSync(new URL("../benchmark/attention-v1/prompt.txt", import.meta.url), "utf8")
  .replaceAll("\r\n", "\n").trim();
const equationPrompt = 'Return only JSON. For an explicit equation y = mx + b and a request to draw or explain it, return {"kind":"linear_plot","slope":m,"intercept":b} with numeric coefficients. Otherwise return {"kind":"insufficient","reason":"brief explanation"}.';

const chartPrompt = 'Extract the two original observed data points for each linear series. Return only bare JSON {"kind":"line_chart","domain":[start,end],"series":[{"label":"series name verbatim from passage","points":[{"xy":[x1,y1],"quote":"exact passage substring containing both numbers"},{"xy":[x2,y2],"quote":"exact passage substring containing both numbers"}]}]}. For time and volume use time as x and volume as y. Copy observed numbers exactly. Use the stated test range if available. Only extract a linear series if the passage states a constant rate or linear relationship. If insufficient, return {"kind":"insufficient","reason":"brief explanation"}.';

export function diagram(content, passage, allowChart = false) {
  const spec = JSON.parse(content);
  if (allowChart && spec?.kind === "line_chart") return validateLineChart(spec, passage);
  if (spec?.kind === "linear_plot") {
    const plot = linearPlot(passage);
    if (!plot || spec.slope !== plot.slope || spec.intercept !== plot.intercept)
      throw new Error("Equation mismatch");
    return {...plot,title:"Model-generated linear plot"};
  }
  if (spec?.kind === "insufficient" && typeof spec.reason === "string" && spec.reason.trim())
    return {title:"Model response", message:spec.reason};
  const {n,focus,visible,quote} = spec ?? {};
  const position = x => Number.isInteger(x) && x >= 1 && x <= n;
  if (spec?.kind !== "mask") throw new Error("Unsupported diagram kind or missing abstention reason.");
  if (!Number.isInteger(n) || n < 1 || n > 8) throw new Error("Invalid sequence length.");
  if (!position(focus)) throw new Error("Focus is outside the sequence.");
  if (!Array.isArray(visible) || visible.length !== n) throw new Error("Expected one visibility list per token.");
  for (const [i,row] of visible.entries()) {
    if (!Array.isArray(row) || !row.every(position) || new Set(row).size !== row.length)
      throw new Error("Invalid or repeated key position in row " + (i+1) + ".");
  }
  if (typeof quote !== "string" || !quote.trim() || !passage.includes(quote))
    throw new Error("Supporting quote is missing or does not match the selected passage exactly.");
  return {title:"Model-generated attention mask", rows:visible, focus, quote};
}

export function backend(endpoint, token, request = fetch) {
  return http.createServer(async (req,res) => {
    const reply = (status, body) => {
      res.writeHead(status, {"Content-Type":"application/json","Cache-Control":"no-store"});
      res.end(JSON.stringify(body));
    };
    if (req.method !== "POST" || req.url !== "/explain") return reply(404,{error:"Unknown route."});
    if (req.headers.host !== "127.0.0.1:8765" || !/^chrome-extension:\/\/[a-p]{32}$/.test(req.headers.origin || "") ||
        req.headers["content-type"] !== "application/json") return reply(403,{error:"Use the extension."});
    let input;
    try {
      let raw="";
      req.setEncoding("utf8");
      for await (const chunk of req) {
        raw += chunk;
        if (raw.length > 24000) return reply(413,{error:"Shorten the selection."});
      }
      input=JSON.parse(raw);
      if (![input.passage,input.question].every(x=>typeof x==="string" && x.trim()) ||
          input.passage.length>6000 || input.question.length>500) throw Error();
    } catch {return reply(400,{error:"Enter a passage under 6001 characters and a question under 501."});}
    try {
      if (input.adapter !== undefined && !["4b", "32b"].includes(input.adapter))
        return reply(400,{error:"Unknown trained model."});
      const chart = !linearPlot(input.passage) && /\b(plot|graph|chart|linear|lines)\b/i.test(input.question);
      const response=await request(endpoint,{
        method:"POST", signal:AbortSignal.timeout(90000),
        headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
        body:JSON.stringify({model:"Qwen/Qwen3-4B-Instruct-2507",...(input.adapter ? {adapter:input.adapter} : {}),temperature:0,seed:42,max_tokens:550,messages:[
          {role:"system",content:linearPlot(input.passage) ? equationPrompt : chart ? chartPrompt : attentionPrompt},
          {role:"user",content:"Passage: "+input.passage+"\nQuestion: "+input.question}
        ]})
      });
      if (!response.ok) return reply(502,{error:"HF endpoint returned HTTP "+response.status+". Check endpoint status and token permissions."});
      const data=await response.json();
      const raw = data.choices?.[0]?.message?.content;
      try {return reply(200,{...diagram(raw,input.passage,chart),raw});}
      catch (error) {
        const reason = error instanceof SyntaxError ? "The reply is not valid JSON." : error.message;
        return reply(422,{error:reason,raw:typeof raw === "string" ? raw : "(No text returned)"});
      }
    } catch {return reply(502,{error:"Endpoint unreachable or timed out. Check the URL and endpoint status."});}
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const endpoint = process.env.HF_ENDPOINT?.trim();
  const url = endpoint && URL.parse(endpoint);
  let error;
  if (!endpoint) error = "HF_ENDPOINT is empty. Export the inference URL from the endpoint API tab in this terminal.";
  else if (!url || url.protocol !== "https:" || !url.hostname.endsWith(".endpoints.huggingface.cloud"))
    error = "HF_ENDPOINT must be the HTTPS inference URL ending in .endpoints.huggingface.cloud.";
  else if (!process.env.HF_TOKEN?.trim()) error = "HF_TOKEN is empty. Set your own Hugging Face token in this terminal.";
  if (error) {
    console.error(error);
    process.exit(1);
  }
  backend(new URL("/v1/chat/completions",url),process.env.HF_TOKEN)
    .listen(8765,"127.0.0.1",()=>console.log("Halo Speak Out listening on 127.0.0.1:8765"));
}
