/* Button feedback and public navigation. */
(() => {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const root = document.documentElement;
  const get = id => document.getElementById(id);
  const color = key => getComputedStyle(root).getPropertyValue('--' + key).trim();

  let sound = true, audio;
  const switches = [...document.querySelectorAll('.sound-control')];
  try { sound = localStorage.getItem("ft-sound") !== "off"; } catch {}
  function showSound() {
    for(const button of switches) {
      button.title = sound ? 'Mute sound effects' : 'Enable sound effects';
      button.setAttribute('aria-pressed',String(sound));
      button.innerHTML = '<svg class="glyph" aria-hidden="true"><use href="icons.svg#sound-'+(sound?'on':'off')+'"></use></svg>';
    }
  }
  showSound();
  function play(kind) {
    if (!sound || !window.AudioContext || document.hidden) return;
    try {
      audio ||= new AudioContext();
      if (audio.state==='suspended') audio.resume().catch(()=>{});
      const win = kind==='award';
      const notes = win ? [523.25,659.25,783.99,1046.5] : [kind==='switch'?670:825];
      const now = audio.currentTime;
      notes.forEach((f,i)=>{
        const at=now+i*.092, length=win?.55:.048;
        const osc=audio.createOscillator(), env=audio.createGain();
        osc.type='sine';
        osc.frequency.setValueAtTime(f,at);
        if(!win) osc.frequency.exponentialRampToValueAtTime(f*.44,at+length);
        env.gain.setValueAtTime(.0001,at);
        env.gain.exponentialRampToValueAtTime(win?.045:.036,at+(win?.014:.003));
        env.gain.exponentialRampToValueAtTime(.0001,at+length);
        osc.connect(env).connect(audio.destination);
        osc.start(at);osc.stop(at+length+.01);
        osc.onended=()=>{osc.disconnect();env.disconnect()};
      });
    } catch { /* Controls also work when audio is unavailable. */ }
  }
  document.addEventListener('click', e=>{
    const button=e.target.closest('button,label.btn,.lp-links a,#cardStage,#pieStage');
    if (!button || button.disabled || !e.isTrusted) return;
    if(button.matches(".sound-control")){
      sound=!sound;
      try { localStorage.setItem("ft-sound",sound?"on":"off"); } catch {}
      showSound();
      if(!sound && audio) {audio.close().catch(()=>{});audio=null}
    }
    play(button.matches("#cardStage,#switchCard,#nextCard")?"switch":"tap");
  },true);

  // A single announcement combines the goal and its newly earned badges.
  let dismissal;
  function closeAward(){
    clearTimeout(dismissal);
    document.querySelector(".reward")?.remove();
  }
  document.addEventListener("keydown",e=>{if(e.key==="Escape")closeAward()});
  document.addEventListener("fintract:reset",closeAward);
  document.addEventListener("fintract:award",event=>{
    const {goal,badges}=event.detail;
    if(!goal&&!badges.length)return;
    closeAward();
    const banner=document.createElement("aside");
    banner.className='reward';
    banner.setAttribute("role","status");
    banner.setAttribute("aria-live","polite");
    banner.innerHTML='<div class="seal"><svg class="glyph" aria-hidden="true"><use href="icons.svg#award"></use></svg></div>'+
      '<div class="reward-copy"><span></span><strong></strong><p></p></div>'+
      '<button type="button" aria-label="Dismiss celebration" class="icon-btn"><svg class="glyph" aria-hidden="true"><use href="icons.svg#x"></use></svg></button>';
    const names=badges.map(b=>b.name).join(' · ');
    banner.querySelector("span").textContent=goal?'Goal reached':badges.length===1?'Badge earned':'Badges earned';
    banner.querySelector("strong").textContent=goal?goal.name:names;
    banner.querySelector("p").textContent=goal?
      '₹'+Number(goal.target_amount).toLocaleString('en-IN')+' saved'+(names?' · '+names+' badge earned':' · Fully funded'):
      badges.length===1?badges[0].desc:'You earned '+badges.length+' new badges.';
    banner.querySelector("button").onclick=closeAward;
    document.body.append(banner);
    play("award");
    if(!reduced.matches && banner.animate){
      const medal=banner.querySelector(".seal");
      for (let i=0;i<18;i++) {
        const leaf=document.createElement("i");
        leaf.setAttribute('aria-hidden','true');
        medal.append(leaf);
        const a=(i/18)*Math.PI*2, radius=38+(i%5)*7;
        const px=radius*Math.cos(a),py=radius*Math.sin(a);
        const frame=(t,opacity)=>({transform:'translate('+px*t+'px,'+(py*t-41*t+58*t*t)+'px) rotate('+(i*19+t*205)+'deg)',opacity});
        leaf.animate([frame(.35,0),{...frame(.6,.9),offset:.24},frame(1.4,0)],{delay:320+i%3*42,duration:880+i%4*70,easing:'cubic-bezier(.23,.54,.46,.98)',fill:'both'});
      }
    }
    dismissal=setTimeout(()=>{
      if(reduced.matches||!banner.animate) return banner.remove();
      banner.animate([{opacity:1},{opacity:0,translate:'0 10px'}],{duration:240,fill:'forwards'}).onfinish=()=>banner.remove();
    },4700);
  });

  // Capture before individual handlers can replace a button's content or disable it.
  // Use a noninteractive overlay so the label and form submission stay intact.
  document.addEventListener('click', event => {
    const button = event.target.closest('button, label.btn, .lp-links a');
    if (!event.isTrusted || !button || button.disabled || reduced.matches || !button.animate) return;
    if (button.classList.contains("btn-primary")) {
      const sweep = document.createElement("i");
      sweep.className = "sweep";
      button.append(sweep);
      sweep.animate([{ translate: "-80% 0" }, { translate: "80% 0" }], { duration: 510 })
        .finished.then(() => sweep.remove(), () => sweep.remove());
    }
    if (button.closest(".cats")) {
      button.animate([{ boxShadow:"0 0 0 1px #eac897" }, { boxShadow:"0 0 0 10px #eac89700" }], {duration:420});
    }
    const box = button.getBoundingClientRect();
    const x = event.detail ? event.clientX - box.left : box.width / 2;
    const y = event.detail ? event.clientY - box.top : box.height / 2;
    const wave = document.createElement('span');
    wave.className = 'press-wave';
    wave.setAttribute('aria-hidden', 'true');
    const radius = Math.hypot(Math.max(x, box.width-x), Math.max(y, box.height-y));
    const center = 'px at ' + x + 'px ' + y + 'px)';
    button.append(wave);
    wave.animate([
      { clipPath: 'circle(0' + center, opacity: .22 },
      { clipPath: 'circle(' + radius + center, opacity: 0 }
    ], { duration: 410, easing: 'cubic-bezier(.17,.66,.31,1)' }).finished
      .then(() => wave.remove(), () => wave.remove());
    button.getAnimations().filter(a => a.id === 'press').forEach(a => a.cancel());
    if (button.matches('#quickAdd, .period button')) {
      button.animate([{transform:'perspective(400px) rotateX(7deg) scale(.966)'},{transform:'perspective(400px) rotateX(-2deg) scale(1.01)'},{transform:'none'}],{id:'press',duration:310,easing:'ease-out'});
      return;
    }
    button.animate([{ scale: '.965' }, { scale: '1.012', offset: .65 }, { scale: '1' }],
      { id: 'press', duration: 280, easing: 'ease-out' });
  }, true);

  const nav = get('publicLinks');
  const menu = get('publicMenu');
  function toggleMenu(open) {
    nav.classList.toggle('expanded', open);
    menu.setAttribute('aria-expanded', String(open));
  }
  menu.onclick = () => toggleMenu(!nav.classList.contains('expanded'));
  document.addEventListener('click', e => { if (!menu.contains(e.target)) toggleMenu(false); });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && nav.classList.contains('expanded')) {
      toggleMenu(false);
      menu.focus();
    }
  });


  function themeCharts() {
    Chart.defaults.font.family = color('font');
    Chart.defaults.animation.duration = reduced.matches ? 0 : 340;
  }
  reduced.addEventListener('change',themeCharts);
  themeCharts();
  Chart.defaults.color=color('text-dim');
  Chart.defaults.borderColor=color('border');
})();
