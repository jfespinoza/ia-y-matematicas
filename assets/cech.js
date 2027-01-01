"use strict";
(() => {
  const dist2 = (p,q) => (p.x-q.x)**2 + (p.y-q.y)**2;

  // Radio cuadrado del disco mínimo. En un triángulo rectángulo u obtuso
  // el diámetro es el lado mayor. En el caso agudo se usa la circunferencia circunscrita.
  function threshold(p, q, s) {
    const a=dist2(p,q), b=dist2(q,s), c=dist2(s,p), m=Math.max(a,b,c);
    if (2*m >= a+b+c) return m/4;
    const cross=(q.x-p.x)*(s.y-p.y)-(q.y-p.y)*(s.x-p.x);
    return a*b*c/(4*cross*cross);
  }

  function complex(points, radius) {
    const n=points.length, edges=[], faces=[], roots=points.map((_,i)=>i);
    const labels=Array.from({length:n},()=>[]);
    let b0=n;
    const root = i => {
      while (roots[i]!==i) { roots[i]=roots[roots[i]]; i=roots[i]; }
      return i;
    };
    for (let i=0;i<n;i++) for (let j=i+1;j<n;j++) {
      if (dist2(points[i],points[j]) > 4*radius*radius) continue;
      const a=root(i), b=root(j);
      if (a!==b) { roots[a]=b; b0--; }
      labels[i][j]=1n << BigInt(edges.length);
      edges.push([i,j]);
    }
    // Reducción de las columnas de la frontera de dimensión 2 sobre F₂.
    // Para H₀ y H₁ basta el 2-esqueleto, aun si hay símplices de dimensión superior.
    const pivots=new Map();
    for (const [i,j] of edges) for (let k=j+1;k<n;k++) {
      if (!labels[j][k] || !labels[i][k]) continue;
      if (threshold(points[i],points[j],points[k]) > radius*radius+1e-9) continue;
      faces.push([i,j,k]);
      let column=labels[i][j] | labels[j][k] | labels[i][k];
      while(column) {
        const bit=column & -column;
        if (!pivots.has(bit)) { pivots.set(bit,column); break; }
        column ^= pivots.get(bit);
      }
    }
    return {edges, faces, b0, b1:edges.length-n+b0-pivots.size};
  }
  if (typeof module!=="undefined" && module.exports) { module.exports={complex,threshold}; return; }
  const byId=id=>document.getElementById(id);
  const canvas=byId("nube");
  if (!canvas) return;
  const ctx=canvas.getContext("2d"), W=520, H=295;
  ctx.scale(2,2);
  const radio=byId("radio"), disks=byId("discos"), pause=byId("pausa");
  const motion=matchMedia("(prefers-reduced-motion: reduce)");
  let running=!motion.matches, time=0, points=[], frame=0, last=0;
  function initial() {
    time=0;
    // Disco elíptico con un pequeño vacío central y desfase de ángulo áureo.
    points=Array.from({length:42},(_,i)=>{
      const a=i*2.39996323, r=Math.sqrt((i+3)/45);
      return {x:W/2+208*r*Math.cos(a),y:H/2+116*r*Math.sin(a),
              vx:-24*Math.sin(a)+9*Math.cos(5*a),vy:18*Math.cos(a)+5*Math.sin(3*a),tail:[]};
    });
  }

  function evolve(dt) {
    time+=dt;
    const velocities=points.map((p,i)=>{
      let fx=0, fy=0, x=0, y=0, vx=0, vy=0, count=0;
      for (const q of points) {
        if (q===p) continue;
        const dx=p.x-q.x, dy=p.y-q.y, d2=dx*dx+dy*dy;
        if (d2<42*42) {
          const d=Math.max(Math.sqrt(d2),.01), repel=(42-d)*3.5/d;
          fx+=dx*repel; fy+=dy*repel;
        }
        if (d2<84*84) { x+=q.x; y+=q.y; vx+=q.vx; vy+=q.vy; count++; }
      }
      if (count) {
        fx+=(x/count-p.x)*.28+(vx/count-p.vx)*.47;
        fy+=(y/count-p.y)*.28+(vy/count-p.vy)*.47;
      }
      const dx=(p.x-W/2)/209, dy=(p.y-H/2)/115;
      const radial=Math.hypot(dx,dy), force=90*Math.max(0,radial-.93);
      fx+=-dy*15-dx*force + 10*Math.sin(.64*time+dy*4+i*.64);
      fy+= dx*9-dy*force +  9*Math.cos(.55*time+dx*4+i*.49);
      const u=p.vx+fx*dt, v=p.vy+fy*dt, speed=Math.hypot(u,v);
      const factor=Math.min(1,34/Math.max(speed,.001))*(1-.13*dt);
      return [u*factor,v*factor];
    });
    points.forEach((p,i)=>{
      p.tail.unshift([p.x,p.y]);
      if(p.tail.length>17)p.tail.pop();
      [p.vx,p.vy]=velocities[i];
      p.x+=p.vx*dt; p.y+=p.vy*dt;
      if (p.x<21 || p.x>W-21) { p.x=Math.max(21,Math.min(W-21,p.x)); p.vx*=-.8; }
      if (p.y<21 || p.y>H-21) { p.y=Math.max(21,Math.min(H-21,p.y)); p.vy*=-.8; }
    });
  }
  function paint() {
    const radius=+radio.value;
    const {edges,faces,b0,b1}=complex(points,radius);
    ctx.clearRect(0,0,W,H);
    const circle=(p,r)=>{ctx.beginPath();ctx.arc(p.x,p.y,r,0,Math.PI*2);};
    if (disks.checked) for (const p of points) {
      circle(p,radius); ctx.fillStyle="rgba(89,201,179,.055)";ctx.fill();
      ctx.lineWidth=.78; ctx.strokeStyle="rgba(151,229,216,.36)";ctx.stroke();
    }
    ctx.fillStyle="rgba(61,208,183,.30)";
    for (const [i,j,k] of faces) {
      ctx.beginPath();ctx.moveTo(points[i].x,points[i].y);
      ctx.lineTo(points[j].x,points[j].y);ctx.lineTo(points[k].x,points[k].y);ctx.closePath();ctx.fill();
    }
    ctx.lineWidth=1.35;ctx.strokeStyle="rgba(160,243,220,.84)";ctx.beginPath();
    for (const [i,j] of edges) {
      ctx.moveTo(points[i].x,points[i].y);ctx.lineTo(points[j].x,points[j].y);
    }
    ctx.stroke();
    for (const p of points) {
      ctx.beginPath();ctx.moveTo(p.x,p.y);
      for(const [x,y] of p.tail)ctx.lineTo(x,y);
      ctx.strokeStyle="rgba(255,194,126,.48)";ctx.lineWidth=1.85;ctx.stroke();
      circle(p,3.65);ctx.fillStyle="#ffcc91";ctx.fill();ctx.strokeStyle="#102f34";ctx.lineWidth=1.2;ctx.stroke();
    }
    for(const [id,n] of Object.entries({aristas:edges.length,caras:faces.length,b0,b1,valor:radius})) {
      const field=byId(id), s=String(n).replace(".",",");
      if(field.textContent!==s)field.textContent=s;
    }
  }
  function animate(now) {
    if (now-last>=1000/30) {
      evolve(last?Math.min(.07,(now-last)/1000):1/30);
      last=now;paint();
    }
    frame=requestAnimationFrame(animate);
  }
  function sync() {
    cancelAnimationFrame(frame);
    pause.textContent=running?"Pausar":"Animar";
    last=0;
    const bounds=canvas.getBoundingClientRect();
    if (running && !document.hidden && bounds.bottom>0 && bounds.top<innerHeight) frame=requestAnimationFrame(animate);
  }
  pause.onclick=()=>{running=!running;sync();};
  radio.oninput=disks.onchange=paint;
  byId("reiniciar").onclick=()=>{initial();radio.value="28";disks.checked=true;paint();sync();};
  motion.addEventListener("change",e=>{if(e.matches){running=false;sync();}});
  document.addEventListener("visibilitychange",sync);
  new IntersectionObserver(sync).observe(canvas);
  initial();paint();sync();
})();
