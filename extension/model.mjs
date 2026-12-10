import "./diagram.js";
import {linearPlot} from "./linear.mjs";

export const MODAL_ENDPOINT = "https://shreyashmandlapure09--halospeakout-trained-trained-chat.us-east.modal.run";

export const ATTENTION_PROMPT = `You are an attention-mask extractor for AI paper passages.
Given a Passage and a Question, return ONLY a single valid JSON object with no markdown fences, comments, extra keys, or extra text.
Use 1-based indexing for all token positions (1..n).

If the passage explicitly specifies the attention visibility rule, return:
{"kind":"mask","n":<int 2..8>,"focus":<int 1..n>,"visible":[[...], ...],"quote":"<exact verbatim substring from Passage supporting the rule>"}
Rules for "mask":
- Use the sequence length n stated in the Question; if none is stated, choose a small integer n in 2..8 (prefer 5 when valid) that includes the queried token.
- Set focus to the 1-based token position asked about in the Question (or 1 if no single token is asked).
- visible must have exactly n rows; visible[i-1] is the sorted list of unique 1-based key positions in 1..n that query token i may attend to.

If the passage does not specify enough information to determine the attention mask, do not invent a rule and omit all mask fields. Return ONLY:
{"kind":"insufficient","reason":"<brief explanation of what is missing>"}`;

export const EQUATION_PROMPT = 'Return only JSON. For an explicit equation y = mx + b and a request to draw or explain it, return {"kind":"linear_plot","slope":m,"intercept":b} with numeric coefficients. Otherwise return {"kind":"insufficient","reason":"brief explanation"}.';

export function validateInputs(passage, question) {
  if (typeof passage !== "string" || !passage.trim() || passage.length > 6000 ||
      typeof question !== "string" || !question.trim() || question.length > 500) {
    throw new Error("Enter a passage under 6001 characters and a question under 501.");
  }
}

export function diagram(content, passage) {
  const spec = typeof content === "string" ? JSON.parse(content) : content;
  if (spec?.kind === "linear_plot") {
    const plot = linearPlot(passage);
    if (!plot || spec.slope !== plot.slope || spec.intercept !== plot.intercept) {
      throw new Error("Equation mismatch");
    }
    return {...plot, title: "Model-generated linear plot"};
  }
  return {spec: globalThis.HaloDiagram.validate(spec, passage)};
}

export function extractModelReply(data) {
  if (typeof data === "string") return data;
  if (!data || typeof data !== "object") return null;
  if (typeof data.kind === "string") return JSON.stringify(data);
  const candidates = [
    data.choices?.[0]?.message?.content,
    data.message?.content,
    data.response,
    data.reply,
    data.content,
    data.output,
    data.text
  ];
  return candidates.find(value => typeof value === "string") ?? null;
}

export async function askDeployedModel({
  passage,
  question,
  endpoint = MODAL_ENDPOINT,
  fetchImpl = fetch
}) {
  validateInputs(passage, question);
  const body = {
    model: "Qwen/Qwen3-4B-Instruct-2507",
    temperature: 0,
    seed: 42,
    max_tokens: 550,
    messages: [
      {role: "system", content: linearPlot(passage) ? EQUATION_PROMPT : ATTENTION_PROMPT},
      {role: "user", content: "Passage: " + passage + "\nQuestion: " + question}
    ]
  };
  let response;
  try {
    response = await fetchImpl(endpoint, {
      method: "POST",
      signal: AbortSignal.timeout(90000),
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body)
    });
  } catch (error) {
    if (error?.name === "TimeoutError") {
      throw new Error("Modal endpoint timed out. Check the deployment status and try again.");
    }
    throw error;
  }
  const text = await response.text();
  let parsed = null;
  try {
    parsed = JSON.parse(text);
  } catch {
    parsed = null;
  }
  if (!response.ok) {
    const detail = typeof parsed?.error === "string"
      ? parsed.error
      : typeof parsed?.detail === "string"
        ? parsed.detail
        : text.trim();
    throw new Error(detail || ("Modal endpoint returned HTTP " + response.status + "."));
  }
  const raw = extractModelReply(parsed ?? text);
  if (typeof raw !== "string") {
    return {validationError: "The reply is not valid JSON.", raw: "(No text returned)"};
  }
  try {
    return {...diagram(raw, passage), raw};
  } catch (error) {
    const reason = error instanceof SyntaxError ? "The reply is not valid JSON." : error.message;
    return {validationError: reason, raw};
  }
}
