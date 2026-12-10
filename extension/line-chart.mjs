export function validateLineChart(spec) {
  const pair = (value, limit) => Array.isArray(value) && value.length === 2 &&
    value.every(n => Number.isFinite(n) && Math.abs(n) <= limit);
  if (!pair(spec.domain, 1e6) || spec.domain[0] >= spec.domain[1] ||
      !Array.isArray(spec.series) || spec.series.length < 1 || spec.series.length > 4 ||
      !spec.series.every(line => line && typeof line.label === "string" &&
        line.label.trim() && line.label.length <= 40 && pair([line.slope,line.intercept], 1e9))) {
    throw new Error("Invalid line chart specification.");
  }
  return {kind:"line_chart",title:"Model-generated line chart",domain:spec.domain,series:spec.series};
}
