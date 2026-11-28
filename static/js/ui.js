// Theme toggle
(function () {
  const root = document.documentElement;
  const saved = localStorage.getItem('cs-theme');
  if (saved === 'light') root.setAttribute('data-theme', 'light');
  const btn = document.getElementById('themeBtn');
  if (btn) {
    btn.addEventListener('click', () => {
      const next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
      if (next === 'light') root.setAttribute('data-theme', 'light');
      else root.removeAttribute('data-theme');
      localStorage.setItem('cs-theme', next);
      window.dispatchEvent(new CustomEvent('cs-theme'));
    });
  }
})();

// Mobile nav
(function () {
  const toggle = document.getElementById('navToggle');
  const links = document.getElementById('navLinks');
  if (!toggle || !links) return;
  toggle.addEventListener('click', () => {
    const open = links.classList.toggle('open');
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
  });
  links.querySelectorAll('a,button.link').forEach(el => {
    el.addEventListener('click', () => {
      links.classList.remove('open');
      toggle.setAttribute('aria-expanded', 'false');
    });
  });
})();

// Tilt – softer on home
document.addEventListener('mousemove', e => {
  const isHome = document.body.dataset.bg === 'hero';
  const strength = isHome ? 5 : 9;
  document.querySelectorAll('.tilt').forEach(el => {
    if (el.querySelector('button,input,select,textarea,a')) { el.style.transform = ''; return; }
    const r = el.getBoundingClientRect();
    if (e.clientX < r.left - 40 || e.clientX > r.right + 40 || e.clientY < r.top - 40 || e.clientY > r.bottom + 40) {
      el.style.transform = '';
      return;
    }
    const x = (e.clientX - r.left) / r.width - .5;
    const y = (e.clientY - r.top) / r.height - .5;
    if (Math.abs(x) <= .6 && Math.abs(y) <= .6) {
      el.style.transform = `perspective(900px) rotateY(${x * strength}deg) rotateX(${-y * strength}deg) translateZ(${isHome ? 6 : 12}px)`;
    }
  });
});

document.addEventListener('submit', e => {
  const b = e.target.querySelector('button.btn,button.link');
  if (b && !b.dataset.busy) {
    b.dataset.busy = 1;
    setTimeout(() => { b.disabled = true; b.textContent = 'Please wait...'; }, 0);
  }
});

// Background – original colors (purple / cyan / pink), quieter on home
(function () {
  const cv = document.getElementById('bg');
  if (!cv || !window.THREE) return;

  const isHome = document.body.dataset.bg === 'hero';
  const N = isHome ? 14 : 12;

  const ren = new THREE.WebGLRenderer({ canvas: cv, alpha: true, antialias: true });
  ren.setPixelRatio(Math.min(devicePixelRatio, 1.8));

  const sc = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(58, 1, .1, 100);
  cam.position.z = 14;

  sc.add(new THREE.AmbientLight(0x4444aa, .5));
  const l1 = new THREE.PointLight(0x8b5cff, isHome ? 2.2 : 2.1, 55);
  l1.position.set(8, 7, 10); sc.add(l1);
  const l2 = new THREE.PointLight(0x2de8ff, isHome ? 1.9 : 1.8, 50);
  l2.position.set(-9, -5, 8); sc.add(l2);
  if (!isHome) {
    const l3 = new THREE.PointLight(0xff3d9a, 1.2, 45);
    l3.position.set(0, 8, 5); sc.add(l3);
  }

  const geos = [
    new THREE.IcosahedronGeometry(1, 0),
    new THREE.OctahedronGeometry(1.05, 0),
    new THREE.TorusGeometry(.8, .28, 14, 36),
    new THREE.TorusKnotGeometry(.6, .18, 64, 10),
    new THREE.BoxGeometry(1.2, 1.2, 1.2)
  ];
  // Exact original palette
  const cols = [0x8b5cff, 0x2de8ff, 0xff3d9a, 0xffb84d];
  const items = [];

  for (let i = 0; i < N; i++) {
    const wire = Math.random() > .55;
    const c = cols[i % 4];
    const mat = wire
      ? new THREE.MeshBasicMaterial({ color: c, wireframe: true, transparent: true, opacity: isHome ? .5 : .48 })
      : new THREE.MeshStandardMaterial({
          color: c, metalness: .6, roughness: .3,
          transparent: true, opacity: isHome ? .7 : .6
        });
    const m = new THREE.Mesh(geos[i % geos.length], mat);
    m.position.set(
      (Math.random() - .5) * (isHome ? 24 : 28),
      (Math.random() - .5) * (isHome ? 14 : 16),
      (Math.random() - .5) * 10 - 2
    );
    m.scale.setScalar(.5 + Math.random() * (isHome ? 1.1 : 1.4));
    m.userData = { r: [Math.random() * .008, Math.random() * .008], f: Math.random() * 5, y: m.position.y };
    sc.add(m); items.push(m);
  }

  const pg = new THREE.BufferGeometry();
  const nPts = isHome ? 900 : 800;
  const pts = new Float32Array(nPts);
  for (let i = 0; i < nPts; i++) pts[i] = (Math.random() - .5) * 50;
  pg.setAttribute('position', new THREE.BufferAttribute(pts, 3));
  sc.add(new THREE.Points(pg, new THREE.PointsMaterial({ color: 0xaab4ff, size: .045, transparent: true, opacity: .55 })));

  let mx = 0, my = 0, t = 0;
  addEventListener('mousemove', e => {
    mx = e.clientX / innerWidth - .5;
    my = e.clientY / innerHeight - .5;
  });

  function size() {
    ren.setSize(innerWidth, innerHeight, false);
    cam.aspect = innerWidth / innerHeight;
    cam.updateProjectionMatrix();
  }
  addEventListener('resize', size); size();

  (function loop() {
    t += isHome ? .007 : .009;
    items.forEach(m => {
      m.rotation.x += m.userData.r[0];
      m.rotation.y += m.userData.r[1];
      m.position.y = m.userData.y + Math.sin(t + m.userData.f) * (isHome ? .35 : .5);
    });
    const follow = isHome ? 1.6 : 2.8;
    cam.position.x += (mx * follow - cam.position.x) * .035;
    cam.position.y += (-my * follow * .7 - cam.position.y) * .035;
    cam.lookAt(0, 0, 0);
    ren.render(sc, cam);
    requestAnimationFrame(loop);
  })();
})();
