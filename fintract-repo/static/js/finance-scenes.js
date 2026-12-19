/* Shared renderer. Only the current screen owns a canvas or animation loop. */
window.Scenes = (() => {
const $ = s => document.querySelector(s);
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const fmt = n => '₹' + Math.round(n).toLocaleString('en-IN');
const swatches = ['#e1b578','#92877a','#f8e7c9','#b4724e','#b9afa1','#9c815d','#ede1d1','#716254','#d5ab8f','#a39384'];
let moving = false, queued = false;
let idx = 0, front = 0, focus = -1, data = null, metric = 'savings', amounts = [], categories = [], series = [], active = 'landing';
let failed = false, visible = true;
const remaining = 84250, bank = 27500;
const T=window.THREE, PI=Math.PI, tau=PI*2, V=T?.Vector3;
let renderer,scene,cam,stage,space,art,model,ent=0,start=0,raf=0,rx=0,ry=0,dx=0,dy=0,baseW=7.6,baseH=6.3,observer,oldFrame=0,charge=0;
const smooth=t=>Math.max(0,Math.min(1,t)),ease=t=>1-(1-smooth(t))**3;
const group=(p,x=0,y=0,z=0)=>{let a=new T.Group();p.add(a);a.position.set(x,y,z);return a};
const mat=(color,r=.36,m=.05,opts={})=>new T.MeshStandardMaterial({color,roughness:r,metalness:m,...opts});
function mesh(p,g,m,x=0,y=0,z=0){let o=new T.Mesh(g,m);o.position.set(x,y,z);p.add(o);return o}
function ball(p,m,x,y,z,a,b=a,c=a){let o=mesh(p,new T.SphereGeometry(1,40,28),m,x,y,z);o.scale.set(a,b,c);return o}
function cyl(p,m,x,y,z,rt,rb,h,segments=64){return mesh(p,new T.CylinderGeometry(rt,rb,h,segments),m,x,y,z)}
function tex(w,h,paint){let a=document.createElement('canvas');a.width=w;a.height=h;let c=a.getContext('2d');paint(c,w,h);let t=new T.CanvasTexture(a);t.colorSpace=T.SRGBColorSpace;t.anisotropy=4;return t}
function shine(){let t=tex(512,256,(c,w,h)=>{
 c.fillStyle='#535465';c.fillRect(0,0,w,h);
 let g=c.createLinearGradient(0,0,0,256);['#6e7788','#eeeeff','#505767','#16161c','#616376','#898893'].forEach((x,i)=>g.addColorStop(i/5,x));c.fillStyle=g;c.fillRect(0,0,512,256);
 c.fillStyle='#fff';for(let x of [0,48,180,300,400])c.fillRect(x,18,28,107);c.fillRect(0,105,512,9);c.fillStyle='#000';c.fillRect(273,118,91,120)
 });t.mapping=T.EquirectangularReflectionMapping;return t}
function rounded(w,h,r){let x=-w/2,y=-h/2,s=new T.Shape();s.moveTo(x+r,y);s.lineTo(x+w-r,y);s.quadraticCurveTo(x+w,y,x+w,y+r);s.lineTo(x+w,y+h-r);s.quadraticCurveTo(x+w,y+h,x+w-r,y+h);s.lineTo(x+r,y+h);s.quadraticCurveTo(x,y+h,x,y+h-r);s.lineTo(x,y+r);s.quadraticCurveTo(x,y,x+r,y);return s}
function slab(p,shape,m,d,b,x=0,y=0,z=0){let geo=new T.ExtrudeGeometry(shape,{depth:d,bevelEnabled:true,bevelSegments:4,steps:1,bevelSize:b,bevelThickness:b,curveSegments:28});geo.translate(0,0,-d/2);return mesh(p,geo,m,x,y,z)}
function path3D(p,points,r,m){return mesh(p,new T.TubeGeometry(new T.CatmullRomCurve3(points.map(a=>new V(...a))),32,r,9,false),m)}
function shadow(p,x,y,z,w,h,opacity=.35,color=0x26160a){let t=tex(128,128,c=>{let g=c.createRadialGradient(64,64,0,64,64,64);g.addColorStop(0,'white');g.addColorStop(.45,'#ffffffa0');g.addColorStop(1,'#ffffff00');c.fillStyle=g;c.fillRect(0,0,128,128)});let sprite=new T.Sprite(new T.SpriteMaterial({map:t,color,opacity,depthWrite:false}));p.add(sprite);sprite.scale.set(w,h,1);sprite.position.set(x,y,z);return sprite}
function light(x,y,z,pow,color){let l=new T.DirectionalLight(color,pow);l.position.set(x,y,z);scene.add(l)}
function cards(){
 baseW=8.87;baseH=7.35;stage.rotation.set(-.17,-.52,.22);
 const colors=[['#50545a','#18191c','#e9c79d','#101115'],['#eadbbe','#aa8355','#412f20','#b8956b'],['#656769','#3c3b3c','#f3e2ce','#19191b']];
 let cards=colors.map(([p1,p2,gold,p3],i)=>{
 let p=group(stage);let shape=rounded(5.15,3.13,.205);
 slab(p,shape,mat(i===1?'#dac39a':'#b7afa2',.19,.92),.044,.029);
 let t=tex(1030,626,(c,w,h)=>{
 let bg=c.createLinearGradient(0,0,w*.89,h*1.12);bg.addColorStop(0,p1);bg.addColorStop(.48,p2);bg.addColorStop(1,p3);c.fillStyle=bg;c.fillRect(0,0,w,h);
 let seed=137;for(let i=0;i<50000;i++){seed=seed*16807%2147483647;let px=seed%1030;seed=seed*16807%2147483647;c.fillStyle='rgba(255,255,255,.063)';c.fillRect(px,seed%626,1.4,1.4)}
 c.strokeStyle=i===1?'#60452540':'#efdbbf40';c.lineWidth=1.35;
 for(let k=0;k<52;k++){c.beginPath();c.moveTo(280+k*9,700);c.bezierCurveTo(660+k*9,480,620+k*5,110+k*13,1120,110+k*6);c.stroke()}
 c.fillStyle=gold;c.font='650 50px "DM Sans",Arial';c.fillText('FinTract',122,110);
 c.save();c.translate(54,68);c.transform(1,0,-.34,1,12,0);c.fillRect(0,0,14,49);c.fillRect(0,0,45,12);c.fillRect(20,19,20,11);c.fillRect(20,37,12,11);c.restore();
 c.font='500 20px Mono,monospace';c.fillText(['P E R S O N A L','S A V I N G S','S P E N D I N G'][i],754,97);
 c.font='500 26px "DM Sans",Arial';c.fillText(['Available balance','Saved so far','This month'][i],65,446);
 c.fillStyle=i===1?'#312112':'#fff9ee';c.font='600 77px "DM Sans",Arial';c.fillText(fmt([remaining,bank,42500][i]),60,540);
 c.strokeStyle=gold;c.lineWidth=5;c.lineCap='round';for(let r=14;r<65;r+=13){c.beginPath();c.arc(902,502,r,-.70,.70);c.stroke()}
 });let geo=new T.ShapeGeometry(shape),pos=geo.attributes.position;for(let j=0;j<pos.count;j++)geo.attributes.uv.setXY(j,pos.getX(j)/5.15+.5,pos.getY(j)/3.13+.5);mesh(p,geo,mat(0xffffff,.36,.26,{map:t}),0,0,.053);
 let chip=group(p,-1.91,.2,.061);slab(chip,rounded(.54,.40,.059),mat('#eac590',.23,.76),.012,.008);
 let groove=mat(0x675032,.4,.4);for(let k of [-1,1]){mesh(chip,new T.BoxGeometry(.008,.39,.004),groove,k*.125,0,.017);for(let y of [-.075,.075])mesh(chip,new T.BoxGeometry(.14,.009,.004),groove,k*.195,y,.017)}
 slab(chip,rounded(.195,.21,.04),mat('#f7d098',.32,.62),.007,.004,0,0,.019);
 return p});
 shadow(space,.1,-2.63,-3,6.8,.76,.65,0x000000);
 // The middle of the turn has two separate lanes in camera space. The card
 // changes depth only while there is daylight between the two silhouettes.
 const curve = x => {x=smooth(x);return x*x*(3-2*x)};
 const mix = (a,b,t)=>a+(b-a)*t;
 const inverse=new T.Quaternion(), lane=new T.Quaternion(), position=new V();
 return (t,u,k)=>{
   stage.position.set(-.18,-.16+.06*Math.sin(t*1.19)-.18*(1-ease(u)),0);
   stage.rotation.y=-.45+.05*Math.sin(.8*t);
   inverse.copy(space.quaternion).multiply(stage.quaternion).invert();
   const lift=curve(k/.405),settle=curve((k-.595)/.405);
   const clearance=lift-settle, shift=curve((k-.405)/.19);
   for(const [i,card] of cards.entries()){
     const target=(i-front+3)%3;
     const initial=moving?(target+1)%3:target;
     const v=initial+(target-initial)*shift;
     card.position.set(-.36+v*.55,(v-1)*.747+.07+.045*Math.cos(.86*t+i),.7-v*.79);
     card.rotation.set(.12+v*.08,-.06+v*.11,.02+v*.11);
     card.scale.setScalar(1);
     if (!moving || clearance<=0) continue;
     const high=initial===0;
     const slot=initial-1;
     position.set(high?mix(-.47,.38,shift):-.35+.59*slot,
                  high?1.84+.07*Math.sin(shift*PI):-1.86+.62*slot,
                  high?mix(2.05,-2.05,shift):.35-slot*1.06);
     position.applyQuaternion(space.quaternion.clone().invert()).sub(stage.position)
       .applyQuaternion(stage.quaternion.clone().invert());
     card.position.lerp(position,clearance);
     lane.setFromEuler(new T.Euler(-.05,-.32,high?.105:.09+.025*slot)).premultiply(inverse);
     card.quaternion.slerp(lane,clearance);
     card.scale.setScalar(1-.20*clearance);
   }
   if (moving && k>=1) {
     moving=false;
     if (queued){queued=false;queueMicrotask(()=>{if(active==="landing")switchCard()})}
   }
 };
}
function studio(){
 baseW=9.25;baseH=4.8;
 stage.rotation.x=.36;let cols=[];
 for(let i=0;i<6;i++){
 let x=(i-2.5)*1.29;let p=group(stage,x,-1.67);
 let s=rounded(.88,.85,.12),m=mat('#a08a6b',.31,.38);
 let column=slab(p,s,m,1,.039,0,.524);column.rotation.set(-PI/2,-.34,0,"YXZ");
 let rim=slab(p,rounded(.825,.80,.11),mat('#ccbba4',.30,.28),.012,.025,0,1.052);rim.rotation.copy(column.rotation);
 let floor=shadow(space,x+.13,-1.67,-1,1.9,.62,.25,0x070706);
 cols.push(p);
 }
 return (t,u,k)=>{cols.forEach((p,i)=>{const peak=i===series.indexOf(Math.max(...series));p.children[0].material.color.set(peak?"#edb965":"#847969");p.children[1].material.color.set(peak?"#fce3b6":"#c4b299");let v=series[i]/Math.max(1,...series)*3.22;let w=Math.min(u,k);let growth=ease((w-i*.06)/.67);p.scale.y=.025+growth*v})}
}
function fixedDistance(piece, target, dt) {
 const prev=piece.userData.r ?? target;
 piece.userData.r = reduced.matches ? target : prev+(target-prev)*(1-Math.exp(-13*dt));
 return piece.userData.r;
}
function orbit(){
 baseW=7.8;baseH=6.32;
 let obj=group(stage);obj.rotation.x=-.84;obj.rotation.y=-.18;obj.rotation.z=-.1;
 let slices=[],a=.59;
 amounts.forEach((v,i)=>{
 let span=v/amounts.reduce((m,n)=>m+n,0)*tau;
 let b=a+span, s=new T.Shape(), gap=Math.min(.034,span*.065);
 s.absarc(0,0,2.29,a+gap,b-gap,false);s.absarc(0,0,1.198,b-gap*1.65,a+gap*1.65,true);s.closePath();
 let c=new T.Color(swatches[i%swatches.length]);
 let piece=slab(obj,s,mat(c,.235,.32,{emissive:c.clone().multiplyScalar(.105)}),.53,Math.min(.077,span*.047));piece.userData.slice=i;
 let ang=(a+b)*.5;slices.push({piece,ang});a=b;
 });
 let gems=[];
 for(let j=0;j<9;j++){let c=swatches[j%4];let r=[.11,.036,.047,.17,.042,.081,.16,.05,.11][j];let star=ball(space,mat(c,.14,.54,{emissive:new T.Color(c).multiplyScalar(.12)}),0,0,0,r);gems.push(star)}
 shadow(space,0,-1.99,-3,5.6,1.45,.64,0x120f0b);
 return(t,u,k,dt)=>{
 let growth=ease(u);obj.rotation.z=-.23+.15*Math.sin(t*.48)+(1-growth)*1.31;obj.position.y=.08*Math.sin(t);
 slices.forEach(({piece,ang},i)=>{
 let sel=i===focus;
 let travel=sel?.40:.08;
 let distance=fixedDistance(piece,travel,dt)+(1-growth)*.55;
 piece.position.x=Math.cos(ang)*distance;piece.position.y=Math.sin(ang)*distance;piece.position.z=(sel?.47:0)+.062*Math.sin(i+t*1.45)+.18*Math.sin(PI*k);
 piece.scale.z=sel?1.22:1;piece.material.color.set(swatches[i%swatches.length]).multiplyScalar(focus===-1||sel?1:.42);
 });
 gems.forEach((g,j)=>{let f=t*.082+j/9*tau;g.position.set(Math.cos(f)*3.35,Math.sin(f)*2.53+.54*Math.cos(f),Math.sin(f)*2.71)});
 };
}
function draw(ms){
 if(!renderer||!model||!visible)return;
 let dt=Math.min(.1,(ms-oldFrame)*.001);oldFrame=ms;
 let u=(ms-ent)/1100,k=(ms-start)/940,now=ms*.001;
 let fixed=reduced.matches;
 if(fixed){u=k=1;now=1.6;rx=ry=dx=dy=0}
 rx+=(dx-rx)*.086;ry+=(dy-ry)*.086;
 space.rotation.y=rx;space.rotation.x=ry;
 model(now,smooth(u),smooth(k),dt);renderer.render(scene,cam);
 if(!fixed&&visible&&!document.hidden&&(idx!==1||u<1||k<1))raf=requestAnimationFrame(draw);
}

function refresh(){cancelAnimationFrame(raf);if(!renderer||!model||!visible)return;oldFrame=performance.now();draw(oldFrame)}
function resize(){
 if(!renderer||!art||!scene)return;
 let w=art.clientWidth,h=art.clientHeight;if(w<2||h<2)return;
 let ht=Math.max(baseH,baseW*h/w),wd=ht*w/h;
 if(idx===1){let span=7.74*w/wd;$(".months").style.setProperty("--plot",span+"px")}Object.assign(cam,{left:-wd/2,right:wd/2,top:ht/2,bottom:-ht/2});
 cam.updateProjectionMatrix();
 renderer.setPixelRatio(Math.min(devicePixelRatio||1,1.6));renderer.setSize(w,h,false);refresh()
}
function cleanup(){
 moving=false;queued=false;
 cancelAnimationFrame(raf);observer?.disconnect();renderer?.domElement.remove();if(!scene)return;
 scene.traverse(m=>{if(m.geometry&&m.type!=='Sprite')m.geometry.dispose();if(m.material){m.material.map?.dispose();m.material.dispose()}});
 scene.environment?.dispose();scene=null;stage=null;model=null;
}
function mount(){
 cleanup();
 art=$(['#cardStage', '#barsStage', '#pieStage'][idx]);
 art.replaceChildren();
 dx=dy=rx=ry=0;
 if (failed || !T) {fallback(); return}
 try{
 if(!renderer){
   const canvas=document.createElement("canvas");
   const options={alpha:true,antialias:true,preserveDrawingBuffer:false,powerPreference:'low-power'};
   const context=canvas.getContext("webgl2",options);
   if(!context){failed=true;fallback();return}
   renderer=new T.WebGLRenderer({...options,canvas,context});
 }
 art.prepend(renderer.domElement);renderer.setClearColor(0,0);
 cam=new T.OrthographicCamera(-4,4,3,-3,.1,60);cam.position.set(0,0,18);
 scene=new T.Scene();scene.environment=shine();
 scene.add(new T.HemisphereLight(0xffffff,0xddd5cb,idx===0?.63:.83));
 light(-4,7,5,2.1,0xfff7ed);light(4,1,4,.73,0xfff8ff);light(3,6,-5,2.55,0xffffff);
 space=group(scene);stage=group(space);model=[cards,studio,orbit][idx]();
 ent=performance.now();start=ent;resize();observer=new ResizeObserver(resize);observer.observe(art);
 art.onpointermove=e=>{
  if(idx===1||e.pointerType==='touch')return;
  let b=art.getBoundingClientRect();dx=(e.clientX-b.left-b.width/2)/b.width*.57;dy=(e.clientY-b.top-b.height/2)/b.height*.39
 };art.onpointerleave=()=>{dx=dy=0};
 } catch(e) {
   console.warn("Falling back to accessible chart view.",e.message);
   failed = true;
   cleanup();
   fallback();
 }
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
reduced.addEventListener('change',refresh);

// Accessible labels and controls are kept outside the WebGL renderer.
function fallback(){
 art.replaceChildren();
 if(idx===0){
   for(let i=0;i<3;i++){
     const el=document.createElement("div");el.className="still-card card-metal-"+i;
     el.innerHTML='<strong>FinTract <small>'+['Personal','Savings','Spending'][i]+'</small></strong><i></i><div>'+["Available balance","Saved so far","This month"][i]+'<b>'+fmt([remaining,bank,42500][i])+'</b></div>';
     Object.assign(el.style,restPose((i-front+3)%3));
     art.append(el);
   }
 }else if(idx===1){
   const bars=document.createElement("div");bars.className="plain-bars";
   for(const val of series){
     const col=document.createElement("i");col.classList.toggle("best",val===Math.max(...series));col.style.height=(val/Math.max(1,...series)*100)+"%";bars.append(col);
   }
   art.append(bars);
 }else{
   let sum=0, total=amounts.reduce((x,y)=>x+y,0);
   const ring=document.createElement("div");ring.className="plain-donut";
   ring.style.background="conic-gradient("+amounts.map((v,i)=>{
     const prev=sum;sum+=v/total*100;return (focus>=0&&i!==focus?"#5d574e":swatches[i%swatches.length])+" "+prev+"% "+sum+"%";
   }).join(",")+")";
   art.append(ring);
 }
}
function restPose(layer){
 return {transform:'translate('+(-14+layer*13)+'%,'+(21-layer*23)+'%) rotate('+(-18-layer*4)+'deg)',zIndex:String(3-layer)};
}
function moveStillCards(){
 const turns=[];
 for(const [i,el] of [...art.children].entries()){
   const target=(i-front+3)%3, initial=(target+1)%3;
   const high=initial===0;
   const pose=restPose(target);
   Object.assign(el.style,pose);
   if(reduced.matches||!el.animate) continue;
   const transit = (after) => ({
     transform:high?'translate('+(after?6:-9)+'%,-59%) rotate(-6deg) scale(.76)':
       'translate('+(initial===1?-6:6)+'%,'+(initial===1?56:39)+'%) rotate(-6deg) scale(.76)',
     zIndex:String(3-(after?target:initial)),offset:after?.595:.405,easing:"ease-in-out"
   });
   turns.push(el.animate([{...restPose(initial),easing:"ease-in-out"},transit(false),transit(true),pose],{duration:940}).finished);
 }
 moving=turns.length>0;
 const token=start;
 Promise.allSettled(turns).then(()=>{
   if(active!=="landing"||token!==start)return;
   moving=false;
   if(queued){queued=false;switchCard()}
 });
}
function switchCard(){
 if (active!=="landing") return;
 if(moving && performance.now()-start<940 && !reduced.matches){ queued=true;return }
 moving=!!model && !reduced.matches;
 queued=false;
 front=(front+1)%3;
 $("#cardName").textContent=["01 / Available","02 / Savings","03 / Spending"][front];
 document.querySelectorAll(".ticks i").forEach((item,i)=>item.classList.toggle("lit",i===front));
 start=performance.now();
 if(!model)moveStillCards();else refresh();
}
$("#switchCard").onclick=$("#nextCard").onclick=$("#cardStage").onclick=switchCard;
$(".ticks i").classList.add("lit");
function bars(){
 series=data.spending.map((amount,i)=>metric==="spend"?amount:Math.max(0,data.income[i]-amount));
 const best=series.indexOf(Math.max(...series));
 $("#chartTitle").textContent=metric==="spend"?"Monthly spending":"Monthly savings";
 const read=i=>$("#peak").textContent=data.months[i]+" · "+fmt(series[i])+(i===best&&series[i]>0?"  /  Highest":"");
 read(series[best]>0?best:series.length-1);
 $(".months").replaceChildren(...data.months.map((m,i)=>{
  const button=document.createElement("button");button.textContent=m;
  button.title=m+" · "+fmt(series[i]);button.setAttribute("aria-label",button.title);
  button.onmouseenter=button.onfocus=button.onclick=()=>read(i);
  return button;
 }));
 document.querySelectorAll("[data-metric]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.metric===metric));
}
document.querySelectorAll("[data-metric]").forEach(b=>b.onclick=()=>{
 if(!data)return;
 metric=b.dataset.metric;bars();
 start=ent=performance.now();
 if(!model)fallback();else refresh();
});
function pick(i){
 focus=i;
 const entry=categories[focus], total=amounts.reduce((a,b)=>a+b,0);
 $("#total").textContent=fmt(entry?entry.value:total);
 $("#totalLabel").textContent=entry?entry.name+" · "+(entry.value/total*100).toFixed(1)+"% of spend":"All categories";
 document.querySelectorAll("#cats button").forEach((btn,i)=>btn.setAttribute("aria-pressed",i===focus));
 $("#clearSlice").disabled=focus<0;
 $("#categoryActivity").firstChild.nodeValue=entry?"View "+entry.name.toLowerCase()+" expenses ":"View all expenses ";
 start=performance.now();
 if(!model&&amounts.length)fallback();
 else refresh();
}
function pie(){
 categories=data.categories.filter(c=>c.value>0);
 amounts=categories.map(c=>c.value);
 const total=amounts.reduce((a,b)=>a+b,0);
 $("#orbitPeriod").textContent=total&&!data.spending.at(-1)?"All recorded expenses":"Last 30 days";
 const list=$("#cats");list.replaceChildren();
 categories.forEach((item,i)=>{
   const row=document.createElement("button");
   row.style.setProperty("--slice",swatches[i%swatches.length]);row.innerHTML="<i></i><span></span><b></b><small></small>";
   row.querySelector("span").textContent=item.name;
   row.querySelector("b").textContent=fmt(item.value);
   const pct=item.value/total*100;
   row.querySelector("small").textContent=pct<1?"<1%":Math.round(pct)+"%";
   row.onclick=()=>pick(focus===i?-1:i);
   list.append(row);
 });
 if(!total)list.textContent="Add your first expense to see the breakdown here.";
 $("#clearSlice").hidden=!total;
}
$("#clearSlice").onclick=()=>pick(-1);
$("#pieStage").onclick=e=>{
 if(!model||!amounts.length)return;
 const rect=art.getBoundingClientRect(),ray=new T.Raycaster();
 ray.setFromCamera({x:2*(e.clientX-rect.left)/rect.width-1,y:1-2*(e.clientY-rect.top)/rect.height},cam);
 const hit=ray.intersectObjects(stage.children,true).find(h=>h.object.userData.slice!=null);
 if(hit)pick(focus===hit.object.userData.slice?-1:hit.object.userData.slice);
};
const watcher=new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;if(visible)refresh();else cancelAnimationFrame(raf)});
function show(view){
 active=view;
 watcher.disconnect();visible=true;cleanup();
 if(view==="landing"){
   idx=0;
   $("#cardName").textContent=["01 / Available","02 / Savings","03 / Spending"][front];
   document.querySelectorAll(".ticks i").forEach((item,i)=>item.classList.toggle("lit",i===front));
 }
 else if(view==="overview"&&data){idx=1;bars()}
 else if(view==="analytics"&&data){
   idx=2;pie();
   if(!amounts.length){
    $("#pieStage").innerHTML='<div class="plain-donut"></div>';pick(-1);return;
   }
 } else return;
 mount();
 watcher.observe(art);
 if(idx===2)pick(-1);
}
function update(d){data=d;if(active==="overview"||active==="analytics")show(active)}
function reset(){data=null;focus=-1;metric="savings";front=0;cleanup()}
document.fonts.ready.then(()=>{if(active==="landing")show(active)});
show(active);
return {show,update,reset,swatches,category:()=>categories[focus]?.name||"All"};
})();
