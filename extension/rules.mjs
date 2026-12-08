export const examples = [
  ["Each token can see itself and every earlier token.", "Causal attention", (i,j) => j <= i],
  ["Each token can see itself and only its immediate predecessor.", "Local attention", (i,j) => j <= i && j >= i-1],
  ["Each token can see every token in the sequence.", "Bidirectional attention", () => true]
];

export function explain(passage, question) {
  const query = question.trim().match(/^which (?:positions|tokens) can token (\d+) (?:attend to|see)\??$/i);
  if (!query || +query[1] < 1 || +query[1] > 4) return {message:"Try: Which positions can token 3 attend to? Choose token 1 through 4."};
  const normalized = passage.trim().replace(/\s+/g," ").replace(/[.!]$/,"").toLowerCase();
  const rule = examples.find(([text]) => text.slice(0,-1).toLowerCase() === normalized);
  if (!rule) return {message:"This local prototype cannot establish a supported attention rule from this passage. Use an example to explore the grid."};
  const positions = [1,2,3,4];
  return {title:rule[1], quote:passage.trim(), focus:+query[1], rows:positions.map(i => positions.filter(j => rule[2](i,j)))};
}
