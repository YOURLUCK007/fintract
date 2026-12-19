/* Shared interactions and the public, illustrative savings preview. */
(() => {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const root = document.documentElement;
  const get = id => document.getElementById(id);
  const color = key => getComputedStyle(root).getPropertyValue('--' + key).trim();

  // Capture before individual handlers can replace a button's content or disable it.
  // Use a noninteractive overlay so the label and form submission stay intact.
  document.addEventListener('click', event => {
    const button = event.target.closest('button, label.btn, .lp-links a');
    if (!button || button.disabled || reduced.matches || !button.animate) return;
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

  // A static, deterministic illustration. Render on resize or a theme change, never per frame.
  const canvas = get('landscape');
  function paintLandscape() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const ratio = Math.min(2, devicePixelRatio || 1);
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    const ctx = canvas.getContext('2d');
    ctx.scale(ratio, ratio);
    const night = root.dataset.theme === 'dark';
    const phone = w <= 800;
    const palette = night
      ? ['#172d30','#385054','#2f514c','#28504b','#1e433f','#143a33','#0b2b26','#081f1b']
      : ['#d4e8da','#b8d9c9','#9dc8b9','#79ae9d','#528d7e','#2f6a60','#174b45','#0a3634'];
    let seed = 411;
    const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const sunX = w * (phone ? .90 : .856), sunY = h * (phone ? .47 : .35);
    const halo = ctx.createRadialGradient(sunX,sunY,8,sunX,sunY,Math.min(360,w*.31));
    halo.addColorStop(0, night ? '#90bec138' : '#ffe1a78c');
    halo.addColorStop(1, night ? '#90bec100' : '#ffe1a700');
    ctx.fillStyle = halo;
    ctx.fillRect(0,0,w,h);
    ctx.beginPath();
    ctx.arc(sunX,sunY,Math.min(w*.041,60),0,2*Math.PI);
    ctx.fillStyle = night ? '#e2fff3' : '#fffcdf';
    ctx.fill();

    // Uneven crests, mist and broken pine silhouettes give each ridge a distinct scale.
    function pine(x,y,height) {
      ctx.moveTo(x,y-height);
      for (const side of [1,-1]) {
        for (let k=1; k<=8; k++) {
          const t = (side===1 ? k : 9-k)/8;
          const edge = height * (.03 + t*.16) * (.74 + rand()*.48);
          ctx.lineTo(x + side*edge, y-height*(1-t*.98));
          ctx.lineTo(x + side*edge*.38, y-height*(1-t*.98+.043*side));
        }
        if (side===1) ctx.lineTo(x,y+1);
      }
      ctx.closePath();
    }
    const ridges = [
      [.36,.44,.39,.51,.47,.49,.44,.42,.35,.38,.28],
      [.29,.36,.47,.44,.56,.58,.54,.43,.48,.39,.38],
      [.43,.40,.50,.58,.63,.62,.54,.58,.47,.46,.36],
      [.41,.50,.55,.64,.67,.64,.66,.56,.56,.49,.46],
      [.53,.55,.64,.66,.72,.74,.70,.61,.65,.58,.50],
      [.57,.66,.68,.78,.8,.81,.74,.68,.71,.65,.63],
      [.68,.73,.81,.85,.9,.87,.82,.85,.81,.75,.70],
      [.83,.85,.90,.94,1,1,1,.96,.89,.86,.79]
    ];
    ridges.forEach((points,index) => {
      let drift = 0;
      const gradient = ctx.createLinearGradient(0,h*(.30+index*.063),0,h*(.63+index*.056));
      gradient.addColorStop(0, palette[index]);
      gradient.addColorStop(1, index < 5 ? palette[Math.max(0,index-2)] : palette[index]);
      ctx.fillStyle = gradient;
      const size = [0,0,4,8,14,26,52,96][index] * (phone ? .42 : 1);
      const step = Math.max(.75, size*.065);
      const line = [];
      for(let x=-2; x<w+step+2; x+=step) {
        const f = Math.min(9.999,Math.max(0,x/w*10)), i = Math.floor(f);
        const t = f-i;
        drift = drift * .945 + (rand()-.5)*2.1;
        let y = (points[i]*(1-t)+points[i+1]*t) * h;
        y += 5*Math.sin(x*.038+index*2)+2*Math.cos(x*.077-index)+drift;
        if(phone) y = .50*h + (y-.34*h)*.77;
        line.push([x,y]);
      }
      ctx.beginPath();
      ctx.moveTo(-3,h);
      for(const [x,y] of line) ctx.lineTo(x,y);
      ctx.lineTo(w+3,h);
      ctx.closePath();
      ctx.fill();
      if(size) {
        ctx.beginPath();
        for(const [x,y] of line) {
          if (index>=4 && x>.22*w && x<.78*w) continue;
          pine(x,y+size*.12,size*(.26+.85*rand()**2));
        }
        ctx.fill();
      }
    });
    if (w < 850) return;
    ctx.strokeStyle = night ? '#c7e6df' : '#365e55';
    ctx.lineCap='round';
    for (const [x,y,r] of [[.144,.285,8],[.17,.253,5.5],[.195,.278,4],[.119,.315,4.5]]) {
      const cx = x*w, cy = y*h, a = r;
      ctx.lineWidth = Math.max(1,a*.19);
      ctx.beginPath();
      ctx.moveTo(cx-a,cy-a*.26);
      ctx.quadraticCurveTo(cx-a*.4,cy-a*.26,cx,cy+a*.21);
      ctx.quadraticCurveTo(cx+a*.3,cy-a*.45,cx+a,cy-a*.59);
      ctx.stroke();
    }
  }
  new ResizeObserver(paintLandscape).observe(canvas);

  // Illustrative INR balances only. Never sent to the API or mixed with account data.
  const data = [167500,174300,172400,182900,186000,183100,193800,195500,190800,
    196000,195200,198100,200000,205600,205000,211300,214500,209900,217600,
    220400,219900,225100,231800,228200,230000,234100,230200,235800,236600,
    241200,239300,237100,239600,242300,241100,246700,248650];
  const chart = get('sampleCurve');
  let months = 6;
  let curve;
  function preview() {
    const values = data.slice(-months * 3 - 1);
    const last = values[values.length-1];
    get('change').textContent = '+' + ((last/values[0]-1)*100).toFixed(1) + '%';
    const labels = values.map((_,i) => {
      const date = new Date(2026, 11-months+Math.floor(i/3), 1+(i%3)*10);
      return date.toLocaleDateString('en-IN', months===1 ? {day:'numeric',month:'short'} : {month:'short'});
    });
    chart.setAttribute('aria-label','Sample savings over '+months+' months, from ₹'+values[0].toLocaleString('en-IN')+' to ₹2,48,650');
    if (!window.Chart) return;
    const line = color('accent');
    const set = {
      data: values, borderColor: line, borderWidth: 3, tension: .34, fill: true,
      pointRadius: context => context.dataIndex === values.length-1 ? 4 : 0,
      pointBorderWidth: 2, pointBackgroundColor: line, pointBorderColor: color('surface'),
      pointHoverRadius: 5, pointHitRadius: 12,
      backgroundColor: ({chart}) => {
        const g = chart.ctx.createLinearGradient(0,0,0,chart.height);
        g.addColorStop(0,line+'4d');
        g.addColorStop(1,line+'00');
        return g;
      }
    };
    if (curve) curve.destroy();
    curve = new Chart(chart, {
      type:'line', data:{ labels, datasets:[set] },
      options:{
        responsive:true, maintainAspectRatio:false, animation:reduced.matches ? false : {duration:380},
        interaction:{intersect:false,mode:'index'},
        layout:{padding:{right:6}},
        plugins:{legend:{display:false},tooltip:{displayColors:false, callbacks:{label:c=>'₹'+c.raw.toLocaleString('en-IN')}}},
        scales:{
          x:{border:{display:false},grid:{display:false},ticks:{color:color('muted'),maxRotation:0,autoSkip:false,
            callback:(_,i) => (i % (months===1?1:months===3?3:months===6?3:6) === 0) ? labels[i] : ''}},
          y:{grid:{color:color('border'),drawTicks:false},border:{display:false,dash:[4,4]},ticks:{color:color('muted'),maxTicksLimit:5,padding:9,callback:n=>'₹'+(n/1000)+'k'}}
        }
      }
    });
  }
  document.querySelectorAll('[data-months]').forEach(btn => btn.onclick = () => {
    months = Number(btn.dataset.months);
    for(const item of document.querySelectorAll('[data-months]')) item.setAttribute('aria-pressed',String(item===btn));
    preview();
  });
  const refresh = () => {
    if (window.Chart) {
      Chart.defaults.font.family = color('font');
      Chart.defaults.animation.duration = reduced.matches ? 0 : 360;
    }
    paintLandscape();
    preview();
  };
  reduced.addEventListener('change',refresh);
  document.addEventListener('fintract:theme',refresh);
})();
