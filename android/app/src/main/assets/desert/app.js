const canvas=document.querySelector('#scene'), hint=document.querySelector('#hint');
const add=(a,b)=>a.map((x,i)=>x+b[i]), sub=(a,b)=>a.map((x,i)=>x-b[i]);
const mul=(a,s)=>a.map(x=>x*s), dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const cross=([x,y,z],[a,b,c])=>[y*c-z*b,z*a-x*c,x*b-y*a];
const unit=a=>mul(a,1/Math.hypot(...a));
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const mix=(a,b,t)=>add(mul(a,1-t),mul(b,t));
const up=[0,0,1];

async function start(){
  const response=await fetch('cliff.json');
  if(!response.ok)throw Error('사막 데이터를 불러올 수 없습니다.');
  const scene=await response.json();
  const gl=canvas.getContext('webgl',{alpha:true,antialias:true});
  if(!gl)throw Error('이 장면을 보려면 브라우저에서 WebGL을 켜 주세요.');
  const program=gl.createProgram();
  function shader(type,source){
    const obj=gl.createShader(type);gl.shaderSource(obj,source);gl.compileShader(obj);
    if(!gl.getShaderParameter(obj,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(obj));
    gl.attachShader(program,obj);
  }
  shader(gl.VERTEX_SHADER,`attribute vec3 position,color; varying lowp vec3 tint;
    uniform vec3 eye,rightAxis,upAxis,forward;uniform vec2 focal;
    void main(){vec3 v=position-eye;float z=dot(v,forward);
      gl_Position=vec4(dot(v,rightAxis)*focal.x,dot(v,upAxis)*focal.y,1.0002*z-.10001,z);tint=color;}`);
  shader(gl.FRAGMENT_SHADER,'precision mediump float;varying lowp vec3 tint;void main(){gl_FragColor=vec4(tint,1.0);}');
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);gl.enable(gl.DEPTH_TEST);
  const uniforms=Object.fromEntries(['eye','rightAxis','upAxis','forward','focal'].map(k=>[k,gl.getUniformLocation(program,k)]));
  const pos=gl.getAttribLocation(program,'position'),col=gl.getAttribLocation(program,'color');
  gl.enableVertexAttribArray(pos);gl.enableVertexAttribArray(col);
  const landBuffer=gl.createBuffer(), paperBuffer=gl.createBuffer(), landscape=[];
  let garden={plants:[],ready:false,id:''}, pending=null;
  const notify=(event,id='',slot='')=>{location.href='sprout://'+event+'?id='+encodeURIComponent(id)+'&slot='+slot};
  for(const o of scene.objects){
    for(const [a,b,c,m] of o.t){
      const verts=[o.v[a],o.v[b],o.v[c]];
      const n=unit(cross(sub(verts[1],verts[0]),sub(verts[2],verts[0])));
      const light=o.name==='setting sun'?1:.62+.25*Math.abs(dot(n,[.38,.44,.81]));
      const color=o.c[m].map((x,i)=>x*light*[1,.87,.78][i]);
      for(const v of verts)landscape.push(...v,...color);
    }
  }
  gl.bindBuffer(gl.ARRAY_BUFFER,landBuffer);
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(landscape),gl.STATIC_DRAW);
  function draw(buffer,count){
    gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    gl.vertexAttribPointer(pos,3,gl.FLOAT,false,24,0);gl.vertexAttribPointer(col,3,gl.FLOAT,false,24,12);
    gl.drawArrays(gl.TRIANGLES,0,count);
  }
  const home=scene.eye, initial=scene.direction;
  const homeYaw=Math.atan2(initial[0],initial[1]),homePitch=Math.asin(initial[2]);
  let yaw=homeYaw,pitch=homePitch,zoom=0,eye,forward,right,vertical,fx,fy;
  let state='ready',flight=null,drag=null,plane,raf=0;
  const launchPoint=add(add(home,mul(initial,5)),[1.6,0,-.45]);
  const aimHint='비행기를 위로 밀어 날리기 · 배경을 드래그해 둘러보기';
  hint.textContent=aimHint;
  function camera(){
    // Optical zoom keeps the observer on the cliff, even when looking steeply down.
    eye=home;
    const az=yaw;
    const el=pitch;
    forward=[Math.sin(az)*Math.cos(el),Math.cos(az)*Math.cos(el),Math.sin(el)];
    right=unit(cross(forward,up));vertical=cross(right,forward);
    const aspect=canvas.clientWidth/canvas.clientHeight;
    fx=(1+3*zoom)/Math.tan(scene.fov/2)/Math.max(1,aspect/(4/3));fy=fx*aspect;
  }
  function project(p){
    const v=sub(p,eye),z=dot(v,forward);
    return [(1+dot(v,right)*fx/z)*canvas.clientWidth/2,(1-dot(v,vertical)*fy/z)*canvas.clientHeight/2,z];
  }
  function positionAt(t){
    const p=mix(launchPoint,flight.rest,t);
    p[2]+=Math.sin(t*Math.PI)*(8+flight.power*5);
    p[0]+=Math.sin(t*Math.PI)*flight.bank;
    return p;
  }
  function render(now=performance.now()){
    raf=0;
    // Android WebView can resolve percentage/dvh canvas heights to zero during layout.
    canvas.style.height=window.innerHeight+'px';
    const dpr=Math.min(devicePixelRatio,2),w=Math.round(canvas.clientWidth*dpr),h=Math.round(canvas.clientHeight*dpr);
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
    const t=flight?clamp((now-flight.start)/flight.duration,0,1):0;
    if(state==='air' && flight){
      const current=positionAt(t), delta=sub(current,home);
      yaw=clamp(Math.atan2(delta[0],delta[1]),homeYaw-Math.PI/2,homeYaw+Math.PI/2);
    }
    camera();gl.viewport(0,0,w,h);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    for(const [key,value] of Object.entries({eye,rightAxis:right,upAxis:vertical,forward}))gl.uniform3fv(uniforms[key],value);
    gl.uniform2f(uniforms.focal,fx,fy);draw(landBuffer,landscape.length/6);
    if(t===1&&state==='air'){
      state='landed';hint.textContent='새싹을 눌러 이 편지의 명언을 읽어보세요.';
    }
    plane=flight?positionAt(t):launchPoint.slice();
    if(drag?.kind==='throw')plane=add(plane,add(mul(right,drag.dx*.002),mul(vertical,-drag.dy*.002)));
    const data=[];
    function tri(a,b,c,color){for(const v of [a,b,c])data.push(...v,...color)}
    // Rebuild leaves from stable Blender slots; roots and quotes are joined by the native record ID.
    for(const plant of garden.plants){
      const p=scene.slots[plant.slot]?.p;
      if(!p || (flight?.id===plant.id && state==='air'))continue;
      const growth=flight?.id===plant.id?clamp((now-flight.start-flight.duration)/400,0,1):1;
      const k=Math.max(1,project(p)[2]/(fy*canvas.clientHeight)*9)*growth;
      const tip=(x,z)=>add(p,add(mul(right,x*k),mul(up,z*k)));
      for(const sign of [-1,1]){
        tri(tip(0,.02),tip(sign*.23,.95),tip(sign*1.12,1.66),[.26,.60,.22]);
        tri(tip(0,.02),tip(sign*1.12,1.66),tip(sign*.82,.51),[.53,.76,.26]);
      }
      if(growth<1)invalidate();
    }
    const depth=project(plane)[2];
    // A minimum apparent size keeps the physical note identifiable from the high cliff.
    const size=Math.max(.52,depth*2/(fy*canvas.clientHeight)*12);
    const heading=flight?unit(sub(flight.rest,launchPoint)):[.15,.86,.48];
    const normal=flight?unit(mix(up,flight.ground.normal,t)):up;
    const side=unit(cross(heading,normal)),along=unit(cross(normal,side));
    const vertex=(x,y,z)=>add(plane,mul(add(add(mul(side,x),mul(along,y)),mul(normal,z)),size));
    const nose=vertex(0,1.45,.02), keel=vertex(0,-.84,.02);
    if(state==='air'||(state==='ready' && garden.ready))for(const s of [-1,1]){
      const ridge=vertex(s*.18,-1,.32),wing=vertex(s*1.08,-1,.29);
      tri(nose,keel,ridge,[.69,.55,.38]);tri(nose,ridge,wing,s>0?[1,.94,.78]:[.94,.80,.60]);
    }
    if(flight){
      // Trail, ring and paper share world coordinates and the landscape depth buffer.
      const count=Math.ceil(36*t);
      for(let i=0;i<count;i+=2){
        const a=positionAt(i/36),b=positionAt(Math.min(t,(i+1)/36));
        const half=mul(right,Math.max(.035,project(a)[2]/(fy*canvas.clientHeight)));
        tri(sub(a,half),add(a,half),add(b,half),[1,.84,.55]);
        tri(sub(a,half),add(b,half),sub(b,half),[1,.84,.55]);
      }
    }
    gl.bindBuffer(gl.ARRAY_BUFFER,paperBuffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.DYNAMIC_DRAW);
    draw(paperBuffer,data.length/6);
    if(state==='air')invalidate();
  }
  function invalidate(){if(!raf)raf=requestAnimationFrame(render)}
  function resetView(){yaw=homeYaw;pitch=homePitch;zoom=0;invalidate()}
  function launch(dx,dy){
    if(state!=='ready'||!garden.ready||pending)return;
    const power=clamp(-dy/canvas.clientHeight*3,0,1),bank=Math.tanh(dx/65);
    const neighbor=scene.slots[garden.neighbor];
    const angle=(neighbor?.angle??garden.angle)+bank*5;
    const radius=(neighbor?.radius??116)+(power-.5)*14;
    const used=new Set(garden.plants.map(p=>p.slot));
    let slot=-1,best=Infinity;
    scene.slots.forEach((site,index)=>{
      if(used.has(index))return;
      const cost=(site.angle-angle)**2+((site.radius-radius)*.5)**2;
      if(cost<best){slot=index;best=cost}
    });
    if(slot<0){hint.textContent='착지할 자리가 모두 찼어요.';return}
    pending={id:garden.id,slot,power,bank:bank*6};
    notify('plant',garden.id,slot);
    setTimeout(()=>{if(pending){pending=null;hint.textContent='저장을 확인하지 못했어요. 다시 날려 주세요.'}},6000);
  }
  window.desertSync=next=>{
    // A second letter starts at the cliff even when the first flight ended on another hillside.
    if (next.id !== garden.id) {
      pending=null;flight=null;state='ready';resetView();
    }
    const focus=next.plants.find(p=>p.id===next.id);
    if(focus && garden.id!==next.id && !pending) {
      const point=scene.slots[focus.slot]?.p;
      if(point) yaw=Math.atan2(point[0]-home[0],point[1]-home[1]);
    }
    garden=next;
    const confirmed=pending && next.plants.find(p=>p.id===pending.id && p.slot===pending.slot);
    if(confirmed){
      const p=scene.slots[pending.slot].p;
      flight={...pending,ground:{point:p,normal:up},rest:add(p,[0,0,.08]),start:performance.now(),
        duration:matchMedia('(prefers-reduced-motion: reduce)').matches?350:2500};
      pending=null;zoom=0;pitch=homePitch;state='air';hint.textContent='편지가 모래언덕으로 날아가고 있어요.';
    }else if(state!=='air'){
      hint.textContent=next.ready?aimHint:next.plants.length?'새싹을 눌러 명언 읽기 · 드래그해 둘러보기':'배경을 드래그해 사막을 둘러보세요.';
    }
    invalidate();
  };
  const pointers=new Map();let pinch=0,lastTap=0;
  const distance=()=>Math.hypot(...sub(...Array.from(pointers.values()).slice(0,2)));
  canvas.onpointerdown=e=>{
    canvas.focus();canvas.setPointerCapture(e.pointerId);pointers.set(e.pointerId,[e.clientX,e.clientY]);
    if(pointers.size>=2){drag=null;pinch=distance();return}
    const [x,y,z]=project(plane);
    const hit=garden.ready&&state==='ready'&&z>0&&Math.hypot(x-e.clientX,y-e.clientY)<Math.max(32,fy*canvas.clientHeight*.36/z);
    drag={kind:hit?'throw':'look',x:e.clientX,y:e.clientY,yaw,pitch,dx:0,dy:0};
  };
  canvas.onpointermove=e=>{
    if(!pointers.has(e.pointerId))return;
    pointers.set(e.pointerId,[e.clientX,e.clientY]);
    if(pointers.size===2){const d=distance();zoom=clamp(zoom+(d-pinch)/canvas.clientWidth,0,.92);pinch=d}
    else if(drag){
      drag.dx=e.clientX-drag.x;drag.dy=e.clientY-drag.y;
      if(drag.kind==='look'){yaw=clamp(drag.yaw-drag.dx*.004,homeYaw-Math.PI/2,homeYaw+Math.PI/2);pitch=clamp(drag.pitch+drag.dy*.003,-1.2,.45)}
    }
    invalidate();
  };
  canvas.onpointerup=e=>{
    if(drag){
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
      if(drag.kind==='throw'&&dy< -15)launch(dx,dy);
      if(Math.hypot(dx,dy)<8){
        let closest=null,best=26;
        for(const plant of garden.plants){
          if(state==='air'&&plant.id===flight.id)continue;
          const p=scene.slots[plant.slot]?.p;
          if(!p)continue;
          const [x,y,z]=project(add(p,[0,0,1]));
          const distance=Math.hypot(x-e.clientX,y-e.clientY);
          if(z>0&&distance<best){best=distance;closest=plant}
        }
        if(closest)notify('open',closest.id);
        else if(performance.now()-lastTap<340)resetView();lastTap=performance.now()}
    }
    pointers.delete(e.pointerId);drag=null;invalidate();
  };
  canvas.onpointercancel=e=>{pointers.delete(e.pointerId);drag=null;invalidate()};
  canvas.onwheel=e=>{e.preventDefault();zoom=clamp(zoom-e.deltaY*.0012,0,.92);invalidate()};
  canvas.onkeydown=e=>{
    const keys=['ArrowLeft','ArrowRight','ArrowUp','ArrowDown',' ','Home','+','-'];
    if(!keys.includes(e.key))return;e.preventDefault();
    if(e.key===' ')launch(0,-100);
    if(e.key==='Home')resetView();
    if(e.key.startsWith('Arrow')){yaw+=({'ArrowLeft':-.045,'ArrowRight':.045}[e.key]||0);pitch=clamp(pitch+({'ArrowUp':.04,'ArrowDown':-.04}[e.key]||0),-1.2,.45)}
    if(e.key==='+'||e.key==='-')zoom=clamp(zoom+(e.key==='+'?.08:-.08),0,.92);
    invalidate();
  };
  addEventListener('resize',invalidate);render();notify('ready');
}
start().catch(e=>{hint.textContent=e.message});
