function addProbe(container, svg, {start, end, px, py, top, bottom, series}) {
  const label = document.createElement("label");
  label.textContent = "Explore x";
  const slider = document.createElement("input");
  slider.type = "range";
  slider.min = start;
  slider.max = end;
  slider.step = (end - start) / 240;
  slider.value = Math.min(end, Math.max(start, 0));
  const readout = document.createElement("output");
  label.append(slider);
  container.append(label, readout);

  function mark(tag, attributes) {
    const node = document.createElementNS(svg.namespaceURI, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    svg.append(node);
    return node;
  }

  const guide = mark("line", {y1:top,y2:bottom,stroke:"#56677a","stroke-dasharray":"4 3"});
  const dots = series.map(({color}) => mark("circle", {r:5,fill:color,stroke:"white","stroke-width":2}));
  const format = number => Number(number.toPrecision(6));
  function update() {
    const x = Number(slider.value), screenX = px(x);
    guide.setAttribute("x1",screenX);
    guide.setAttribute("x2",screenX);
    const values = series.map(({label,value},i) => {
      const y = value(x);
      dots[i].setAttribute("cx",screenX);
      dots[i].setAttribute("cy",py(y));
      return label + " = " + format(y);
    });
    readout.textContent = ["x = " + format(x), ...values].join(" · ");
  }
  slider.addEventListener("input",update);
  update();
}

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
  addProbe(container, svg, {start:-1,end:2,px,py,top:26,bottom:158,
    series:[{label:"y",value,color:"#13705e"}]});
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
  const colors=["#13705e","#315eac","#ac4a27","#7951a1"];
  series.forEach((line,i)=>{
    const color=colors[i];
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
  addProbe(container, svg, {start,end,px:x,py:y,top:26,bottom:166,
    series:series.map((line,i)=>({label:line.label,value:t=>value(line,t),color:colors[i]}))});
}
