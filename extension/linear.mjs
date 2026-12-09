// Recognize an explicit slope-intercept equation without executing page text.
export function linearPlot(passage) {
  const match = /^y\s*=\s*([+-]?)\s*((?:\d+(?:\.\d+)?|\.\d+)?)\s*\*?\s*x(?:\s*([+-])\s*(\d+(?:\.\d+)?|\.\d+))?$/i.exec(passage.trim().replaceAll("\u2212","-"));
  if (!match) return null;
  const slope = (match[1] === "-" ? -1 : 1) * Number(match[2] || 1);
  const intercept = (match[3] === "-" ? -1 : 1) * Number(match[4] || 0);
  if (![slope,intercept].every(v => Number.isFinite(v) && Math.abs(v) <= 1e9)) return null;
  return {kind:"linear_plot",title:"Linear equation",slope,intercept,quote:passage.trim()};
}
