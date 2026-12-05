function mountStadium(canvas, listeners) {
  const context = canvas.getContext('2d');
  if (!context) return;
  let angle = -0.52;
  let tilt = 0.58;
  let pointer;

  function draw() {
    const w = Math.round(canvas.clientWidth * devicePixelRatio);
    const h = Math.round(canvas.clientHeight * devicePixelRatio);
    if (!w || !h) return;
    canvas.width = w;
    canvas.height = h;
    const scale = Math.min(w / 205, h / 100);
    const cos = Math.cos(angle), sin = Math.sin(angle);
    const project = ([x, y, z]) => {
      const horizontal = x * cos - z * sin;
      const depth = x * sin + z * cos;
      const perspective = 330 / (330 + depth);
      return [w / 2 + horizontal * perspective * scale, h * 0.57 + (depth * tilt - y) * perspective * scale];
    };
    function path(points, stroke, fill) {
      context.beginPath();
      for (const [index, point] of points.entries()) {
        const [x, y] = project(point);
        if (index) context.lineTo(x, y); else context.moveTo(x, y);
      }
      if (fill) { context.closePath(); context.fillStyle = fill; context.fill(); }
      context.lineWidth = Math.max(1, devicePixelRatio);
      context.strokeStyle = stroke;
      context.stroke();
    }
    const rectangle = (x, z, y) => [[-x,y,-z],[x,y,-z],[x,y,z],[-x,y,z],[-x,y,-z]];
    const rings = [rectangle(80,49,0), rectangle(89,58,10), rectangle(94,62,18)];
    path(rings[0], '#6c9389', '#172c32');
    for (const ring of rings.slice(1)) path(ring, '#6c9389');
    rings[0].slice(0,4).forEach((p, i) => path([p, rings[1][i], rings[2][i]], '#688378'));
    path(rectangle(62,35,1), '#bddcb7', '#244e3b');
    path([[0,1,-35],[0,1,35]], '#bddcb7');
    path(Array.from({length:33}, (_, i) => [10 * Math.cos(i * Math.PI / 16),1,10 * Math.sin(i * Math.PI / 16)]), '#bddcb7');
    for (const side of [-1, 1]) {
      path([[side*62,1,-16],[side*43,1,-16],[side*43,1,16],[side*62,1,16]], '#bddcb7');
    }
  }

  function rotate(dx, dy) {
    angle += dx * 0.014;
    tilt = Math.max(.32, Math.min(.78, tilt + dy * .007));
    draw();
  }
  canvas.addEventListener('pointerdown', event => {
    pointer = [event.clientX, event.clientY];
    canvas.setPointerCapture(event.pointerId);
  }, listeners);
  canvas.addEventListener('pointermove', event => {
    if (!pointer) return;
    rotate(event.clientX - pointer[0], event.clientY - pointer[1]);
    pointer = [event.clientX, event.clientY];
  }, listeners);
  canvas.addEventListener('lostpointercapture', () => { pointer = null; }, listeners);
  canvas.addEventListener('keydown', event => {
    const movement = {ArrowLeft:[-10,0],ArrowRight:[10,0],ArrowUp:[0,-5],ArrowDown:[0,5]}[event.key];
    if (!movement) return;
    event.preventDefault();
    rotate(...movement);
  }, listeners);
  const resize = new ResizeObserver(draw);
  resize.observe(canvas);
  listeners.signal.addEventListener('abort', () => resize.disconnect(), {once:true});
}
