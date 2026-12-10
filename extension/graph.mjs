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

export function drawLineChart(container, {domain:[start,end],series}) {
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 360 205");
  svg.setAttribute("role","img");
  svg.setAttribute("aria-label","Line chart of " + series.map(line=>line.label).join(", "));
  const value=(line,x)=>line.slope*x+line.intercept;
  const bounds=series.flatMap(line=>[value(line,start),value(line,end)]);
  const lo=Math.min(0,...bounds), hi=Math.max(0,...bounds);
  const span=hi-lo || 1;
  const x=n=>48+280*(n-start)/(end-start), y=n=>166-140*(n-lo)/span;
  function add(tag,attrs,text) {
    const node=document.createElementNS(svg.namespaceURI,tag);
    for (const [key,val] of Object.entries(attrs)) node.setAttribute(key,val);
    if (text !== undefined) node.textContent=text;
    svg.append(node);
  }
  const fmt=n=>String(Number(n.toPrecision(5)));
  for(let i=0;i<=4;i++){
    const t=start+(end-start)*i/4, v=lo+span*i/4;
    add("line",{x1:48,x2:328,y1:y(v),y2:y(v),stroke:"#bac6d3"});
    add("text",{x:44,y:y(v)+4,"text-anchor":"end","font-size":11},fmt(v));
    add("text",{x:x(t),y:184,"text-anchor":"middle","font-size":11},fmt(t));
  }
  const legend=document.createElement("ul");
  series.forEach((line,i)=>{
    const color=["#13705e","#315eac","#ac4a27","#7951a1"][i];
    add("line",{x1:x(start),y1:y(value(line,start)),x2:x(end),y2:y(value(line,end)),stroke:color,"stroke-width":3});
    const item=document.createElement("li");
    item.style.color=color;
    item.textContent=line.label+": y = "+fmt(line.slope)+"x "+(line.intercept<0?"− ":"+ ")+fmt(Math.abs(line.intercept));
    legend.append(item);
  });
  if(series.length===2 && series[0].slope!==series[1].slope){
    const t=(series[1].intercept-series[0].intercept)/(series[0].slope-series[1].slope);
    if(t>=start && t<=end){
      const v=value(series[0],t);
      add("circle",{cx:x(t),cy:y(v),r:4,fill:"#152437"});
      const item=document.createElement("li");
      item.textContent="Intersection: ("+fmt(t)+", "+fmt(v)+")";
      legend.append(item);
    }
  }
  container.append(svg,legend);
}
