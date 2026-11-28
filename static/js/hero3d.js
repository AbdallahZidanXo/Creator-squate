// Pipeline in 3D: Sources -> Bronze (raw, some dirty rows) -> CLEANING GATE -> Silver -> Gold (star schema) -> Dashboard
(function () {
  const cv = document.getElementById('hero3d'); if (!cv || !window.THREE) return;
  const wrap = cv.parentElement;
  const ren = new THREE.WebGLRenderer({ canvas: cv, alpha: true, antialias: true });
  ren.setPixelRatio(Math.min(devicePixelRatio, 2));
  const sc = new THREE.Scene(), cam = new THREE.PerspectiveCamera(28, 1, .1, 200);
  sc.add(new THREE.HemisphereLight(0xdfe7fb, 0x0d1117, 1.05));
  const dl = new THREE.DirectionalLight(0xffffff, .85); dl.position.set(5, 10, 6); sc.add(dl);
  const root = new THREE.Group(); sc.add(root);
  const std = (c, o = {}) => new THREE.MeshStandardMaterial(Object.assign({ color: c, roughness: .5, metalness: .15 }, o));
  const box = (w, h, d, c, x, y, z, o) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), std(c, o)); m.position.set(x, y, z); root.add(m); return m; };
  const edge = (m, c = 0xffffff, op = .3) => { const e = new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry), new THREE.LineBasicMaterial({ color: c, transparent: true, opacity: op })); e.position.copy(m.position); root.add(e); };
  const line = (pts, op = .25, c = 0xaab8d8) => root.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts.map(p => new THREE.Vector3(...p))), new THREE.LineBasicMaterial({ color: c, transparent: true, opacity: op })));
  const Y = { src: -2.7, b: 0, gate: 1, s: 2, g: 4, d: 6.5 }, RED = 0xff5a5a, GREEN = 0x22d3ee;
  // layers
  [[Y.b, 0xb0763f], [Y.s, 0x9aa5b8], [Y.g, 0xd1a93c]].forEach(([y, c]) => edge(box(6, .3, 6, c, 0, y, 0, { metalness: .3, transparent: true, opacity: .96 })));
  // Bronze + Silver: 7 tables each
  [[Y.b, 0x7a4f28], [Y.s, 0x667186]].forEach(([y, c]) => { for (let i = 0; i < 7; i++) { const top = i < 4; box(.85, .12, .85, c, top ? -1.8 + i * 1.2 : -1.2 + (i - 4) * 1.2, y + .21, top ? -1 : 1); } });
  // dirty rows on Bronze (red markers)
  [[-1.8, -1.25], [-.6, -.7], [1.8, -1.3], [-1.2, 1.3], [0, .75], [1.2, 1.25]].forEach(([x, z]) => box(.16, .16, .16, RED, x, Y.b + .35, z, { emissive: RED, emissiveIntensity: .5 }));
  // CLEANING GATE between Bronze and Silver
  const gate = box(6, .04, 6, GREEN, 0, Y.gate, 0, { transparent: true, opacity: .15, emissive: GREEN, emissiveIntensity: .3 }); edge(gate, GREEN, .8);
  for (let i = -2; i <= 2; i++) line([[i * 1.2, Y.gate, -3], [i * 1.2, Y.gate, 3]], .35, GREEN);
  // Gold: star schema (1 fact + 4 dimensions)
  box(1.5, .16, 1.5, 0x8c6d1a, 0, Y.g + .23, 0);
  [[-1.9, -1.9], [1.9, -1.9], [-1.9, 1.9], [1.9, 1.9]].forEach(([x, z]) => { box(.9, .12, .9, 0xa9862a, x, Y.g + .21, z); line([[0, Y.g + .32, 0], [x, Y.g + .32, z]], .6); });
  [[-2.8, -2.8], [2.8, -2.8], [-2.8, 2.8], [2.8, 2.8]].forEach(([x, z]) => line([[x, Y.b, z], [x, Y.g, z]], .18));
  // Sources
  const SC = [0xFF0000, 0x1877F2, 0xA855F7, 0x00F2EA], SX = [-2.7, -.9, .9, 2.7];
  SX.forEach((x, i) => edge(box(1.2, .3, 1.2, SC[i], x, Y.src, 0)));
  // Dashboard
  const dash = box(3.4, .14, 2.2, 0x0d1a18, 0, Y.d, 0); edge(dash);
  [.5, .9, .65, 1.2, .85, 1.5].forEach((h, i) => box(.3, h * .5, .3, i % 2 ? 0x2dd4bf : 0xff6b4a, -1.3 + i * .52, Y.d + .07 + h * .25, .2));
  // Packets: raw (source colour) -> pass the gate -> green. Dirty ones (red) are rejected at the gate.
  const DIRTY = { '0-3': 1, '2-1': 1, '3-3': 1 }, pk = [];
  SX.forEach((x, i) => { for (let k = 0; k < 4; k++) { const m = new THREE.Mesh(new THREE.BoxGeometry(.2, .2, .2), std(SC[i], { emissive: SC[i], emissiveIntensity: .45 })); root.add(m); pk.push({ m, x, i, z: (k - 1.5) * .3, ph: k / 4 + i * .06, dirty: !!DIRTY[i + '-' + k] }); } });
  // labels (right-hand column, aligned with each layer)
  const L = [['Dashboard', Y.d, ''], ['Gold · star schema', Y.g, ''], ['Silver · clean & typed', Y.s, ''], ['Cleaning · nulls, duplicates, bad formats', Y.gate, 'warn'], ['Bronze · raw (about 10% dirty)', Y.b, 'bad'], ['Sources · 4 platforms', Y.src, '']]
    .map(([t, y, c]) => { const e = document.createElement('div'); e.className = 'lbl ' + c; e.textContent = t; wrap.appendChild(e); return { e, y }; });
  let mx = 0, t0 = performance.now(); addEventListener('mousemove', e => mx = e.clientX / innerWidth - .5);
  const tgt = new THREE.Vector3(1.8, 2.0, 0), dir = new THREE.Vector3(.55, .45, .70).normalize();
  function size() {   // fit the whole scene for any canvas size
    const w = wrap.clientWidth, h = wrap.clientHeight; if (!w || !h) return;
    ren.setSize(w, h, false); cam.aspect = w / h;
    const t = Math.tan(14 * Math.PI / 180), dist = Math.max(15.5 / (2 * t), 17.5 / (2 * t * cam.aspect));
    cam.position.copy(tgt).addScaledVector(dir, dist); cam.lookAt(tgt); cam.updateProjectionMatrix();
  }
  new ResizeObserver(size).observe(wrap); size();
  const ease = p => p < .5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2, v = new THREE.Vector3(), y0 = Y.src + .3, range = Y.d - Y.src - .5, fg = (Y.gate - y0) / range;
  (function loop() {
    const t = (performance.now() - t0) / 1000;
    root.rotation.y += ((-.5 + Math.sin(t * .2) * .08 + mx * .25) - root.rotation.y) * .05;
    pk.forEach(p => {
      const f = (t * .1 + p.ph) % 1, y = y0 + f * range;
      if (p.dirty && f > fg) {   // rejected at the gate: slides out and fades
        const u = (f - fg) * 7; p.m.position.set(p.x + u * 1.8, Y.gate - u * .9, p.z); p.m.scale.setScalar(Math.max(0, 1 - u * .7)); p.m.visible = p.m.scale.x > .03;
      } else {
        const c = Math.max(0, Math.min(1, (y - Y.g) / (Y.d - Y.g))), col = p.dirty ? RED : (y > Y.gate ? GREEN : SC[p.i]);
        p.m.scale.setScalar(1); p.m.material.color.setHex(col); p.m.material.emissive.setHex(col);
        p.m.position.set(p.x * (1 - ease(c)), y, p.z * (1 - c));
        p.m.visible = ![Y.b, Y.s, Y.g].some(s => Math.abs(y - s) < .2);
      }
      p.m.rotation.y = t;
    });
    const w = wrap.clientWidth, h = wrap.clientHeight;
    L.forEach(o => { v.set(0, o.y, 0); root.localToWorld(v); v.project(cam); o.e.style.transform = `translate(0,${(-v.y * .5 + .5) * h}px) translateY(-50%)`; });
    ren.render(sc, cam); requestAnimationFrame(loop);
  })();
})();
