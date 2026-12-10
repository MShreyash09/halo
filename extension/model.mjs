export const LOCAL_ENDPOINT = "http://127.0.0.1:8765/explain";

export function validateInputs(passage, question) {
  if (typeof passage !== "string" || !passage.trim() || passage.length > 6000 ||
      typeof question !== "string" || !question.trim() || question.length > 500) {
    throw new Error("Enter a passage under 6001 characters and a question under 501.");
  }
}

export async function askDeployedModel({
  passage,
  question,
  adapter = "4b",
  endpoint = LOCAL_ENDPOINT,
  fetchImpl = fetch
}) {
  validateInputs(passage, question);
  const response = await fetchImpl(endpoint, {
    method: "POST",
    signal: AbortSignal.timeout(95000),
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({passage, question, adapter})
  });
  const data = await response.json();
  if (response.status === 422) return {validationError: data.error, raw: data.raw};
  if (!response.ok) throw new Error(data.error || ("Local backend returned HTTP " + response.status + "."));
  return data.rows ? {...data, spec: {kind:"mask", n:data.rows.length,
    visible:data.rows, focus:data.focus, quote:data.quote}} : data;
}
