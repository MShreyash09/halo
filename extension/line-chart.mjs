export function validateLineChart(spec, passage) {
  const numeric = value => Number.isFinite(value) && Math.abs(value) <= 1e6;
  const pair = value => Array.isArray(value) && value.length === 2 && value.every(numeric);
  if (!pair(spec.domain) || spec.domain[0] >= spec.domain[1] ||
      !Array.isArray(spec.series) || spec.series.length < 1 || spec.series.length > 4) {
    throw new Error("Invalid line chart specification.");
  }
  const series = spec.series.map(line => {
    if (!line || typeof line.label !== "string" || !line.label.trim() ||
        line.label.length > 40 || !passage.toLowerCase().includes(line.label.toLowerCase()) ||
        !Array.isArray(line.points) || line.points.length !== 2) {
      throw new Error("Each line needs a passage label and two observed points.");
    }
    const [[x1,y1],[x2,y2]] = line.points.map(point => {
      if (!point || !pair(point.xy) || typeof point.quote !== "string" ||
          !point.quote.trim() || !passage.includes(point.quote)) {
        throw new Error("An observed point is missing a matching passage quote.");
      }
      const values = (point.quote.match(/[+−-]?(?:\d+(?:\.\d+)?|\.\d+)/g) ?? [])
        .map(value => Number(value.replace("−","-")));
      if (!point.xy.every(value => values.includes(value))) {
        throw new Error("The observed coordinates do not appear in their source quote.");
      }
      return point.xy;
    });
    if (x1 === x2 || Math.min(x1,x2) < spec.domain[0] || Math.max(x1,x2) > spec.domain[1]) {
      throw new Error("Observed points need distinct x values inside the chart domain.");
    }
    const slope = (y2-y1)/(x2-x1), intercept = y1-slope*x1;
    if (![slope,intercept].every(Number.isFinite)) throw new Error("The line cannot be calculated.");
    return {label:line.label,slope,intercept};
  });
  return {kind:"line_chart",title:"Line chart from observed points",domain:spec.domain,series};
}
