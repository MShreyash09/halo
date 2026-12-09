export function drawLine(container, {slope,intercept,quote}) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 320 190");
  svg.setAttribute("role","img");
  svg.setAttribute("aria-label","Graph of "+quote);
  function add(tag, attrs, label) {
    const node = document.createElementNS(svg.namespaceURI,tag);
    for (const [key,value] of Object.entries(attrs)) node.setAttribute(key,value);
    if (label !== undefined) node.textContent=label;
    svg.append(node);
  }
  const value = x => slope*x+intercept;
  const lo=Math.min(0,value(-1),value(2)), hi=Math.max(0,value(-1),value(2));
  const pad=(hi-lo || 1)*0.15;
  const px=x=>32+(x+1)*83, py=y=>158-132*(y-lo+pad)/(hi-lo+2*pad);
  function segment(x1,y1,x2,y2,color,dash="") {
    add("line",{x1:px(x1),y1:py(y1),x2:px(x2),y2:py(y2),stroke:color,"stroke-width":2,"stroke-dasharray":dash});
  }
  segment(-1,0,2,0,"#84938b"); segment(0,lo-pad,0,hi+pad,"#84938b");
  segment(0,intercept,1,intercept,"#bb7120","4 3");
  segment(1,intercept,1,value(1),"#bb7120","4 3");
  segment(-1,value(-1),2,value(2),"#13705e");
  for(const x of [0,1]) {
    add("circle",{cx:px(x),cy:py(value(x)),r:4,fill:"#16483d"});
    add("text",{x:px(x)+6,y:py(value(x))-7,"font-size":12}, "("+x+", "+Number(value(x).toPrecision(8))+")");
  }
  add("text",{x:293,y:py(0)+4},"x"); add("text",{x:px(0)-13,y:18},"y");
  container.append(svg);
}
