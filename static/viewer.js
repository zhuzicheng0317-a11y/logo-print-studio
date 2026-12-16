// Display transforms preserve the historical assembly and two-plate preview.
// Exported meshes are not changed by this viewer.
function bounds(meshes) {
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  for (const mesh of meshes) for (const vertex of mesh.vertices) {
    for (let i = 0; i < 3; i++) {
      lo[i] = Math.min(lo[i], vertex[i]);
      hi[i] = Math.max(hi[i], vertex[i]);
    }
  }
  if (!Number.isFinite(lo[0])) return {lo: [0, 0, 0], hi: [0, 0, 0], mid: [0, 0, 0]};
  return {lo, hi, mid: lo.map((value, i) => (value + hi[i]) / 2)};
}

function layout(meshes, mode) {
  const groups = ['Pot', 'Soil', 'Stem', 'Logo'].map(prefix => meshes.filter(mesh => mesh.name.startsWith(prefix)));
  // Unknown part sets remain viewable without assuming standard-part names.
  if (groups.some(group => !group.length)) return meshes;
  const boxes = groups.map(bounds);
  const [pot, soil, stem, logo] = boxes;
  const platePositions = [[55, 55], [190, 55], [55, 190], [397.2, 90]];
  return groups.flatMap((group, i) => group.map(mesh => ({
    ...mesh,
    vertices: mesh.vertices.map(([x, y, z]) => {
      const box = boxes[i];
      x -= box.mid[0];
      y -= box.mid[1];
      z -= box.lo[2];
      if (mode === 'plates') return [x + platePositions[i][0], y + platePositions[i][1], z];
      if (i === 0) return [x, y, z];
      if (i === 1) return [x, y, z + pot.hi[2] - pot.lo[2] - (soil.hi[2] - soil.lo[2])];
      const height = pot.hi[2] - pot.lo[2] - 5;
      if (i === 2) return [x, -z + 2.2, y + (stem.hi[1] - stem.lo[1]) / 2 + height];
      return [x, -z + 2.2, y + (logo.hi[1] - logo.lo[1]) / 2 + height + (stem.hi[1] - stem.lo[1]) - 3];
    }),
  })));
}

export class ModelViewer {
  constructor(canvas, onUnavailable = () => {}) {
    this.canvas = canvas;
    this.meshes = [];
    this.mode = 'assembly';
    this.angle = .25;
    this.tilt = .28;
    this.vertexCount = 0;
    this.gl = canvas.getContext('webgl', {antialias: true});
    this.onUnavailable = onUnavailable;
    if (this.gl) {
      try { this.initialize(); } catch (_) { this.gl = null; }
    }
    let dragging = false;
    canvas.addEventListener('pointerdown', event => {
      dragging = true;
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener('pointerup', () => { dragging = false; });
    canvas.addEventListener('pointercancel', () => { dragging = false; });
    canvas.addEventListener('lostpointercapture', () => { dragging = false; });
    canvas.addEventListener('pointermove', event => {
      if (!dragging) return;
      this.angle += event.movementX * .01;
      this.tilt = Math.max(-1.5, Math.min(1.5, this.tilt + event.movementY * .01));
      this.draw();
    });
    canvas.addEventListener('webglcontextlost', event => {
      event.preventDefault();
      this.onUnavailable('三维预览暂时不可用；已经生成的 3MF 仍可下载。');
    });
    canvas.addEventListener('webglcontextrestored', () => {
      try {
        this.initialize();
        this.upload();
      } catch (_) { this.onUnavailable('三维预览不可用；已经生成的 3MF 仍可下载。'); }
    });
    if (typeof ResizeObserver !== 'undefined') {
      this.observer = new ResizeObserver(() => this.draw());
      this.observer.observe(canvas);
    } else window.addEventListener('resize', () => this.draw());
    this.clear();
  }

  initialize() {
    const gl = this.gl;
    const compile = (type, source) => {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error('Shader compilation failed');
      return shader;
    };
    const vertex = compile(gl.VERTEX_SHADER, `
      attribute vec3 position;
      attribute vec3 color;
      uniform vec3 center;
      uniform float scale;
      uniform float aspect;
      uniform float angle;
      uniform float tilt;
      uniform float facing;
      varying vec3 vColor;
      void main() {
        vec3 q = position - center;
        float a = q.x * cos(angle) - q.y * sin(angle);
        float d = (q.x * sin(angle) + q.y * cos(angle)) * facing;
        gl_Position = vec4(a * scale / aspect, (q.z * cos(tilt) - d * sin(tilt)) * scale,
          -(d * cos(tilt) + q.z * sin(tilt)) * scale * 0.5, 1.0);
        vColor = color;
      }
    `);
    const fragment = compile(gl.FRAGMENT_SHADER, `
      precision mediump float;
      varying vec3 vColor;
      void main() { gl_FragColor = vec4(vColor, 1.0); }
    `);
    this.program = gl.createProgram();
    gl.attachShader(this.program, vertex);
    gl.attachShader(this.program, fragment);
    gl.linkProgram(this.program);
    if (!gl.getProgramParameter(this.program, gl.LINK_STATUS)) throw new Error('Shader link failed');
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    gl.useProgram(this.program);
    this.buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buffer);
    for (const [name, offset] of [['position', 0], ['color', 12]]) {
      const location = gl.getAttribLocation(this.program, name);
      gl.enableVertexAttribArray(location);
      gl.vertexAttribPointer(location, 3, gl.FLOAT, false, 24, offset);
    }
    this.uniforms = Object.fromEntries(['center', 'scale', 'aspect', 'angle', 'tilt', 'facing'].map(name => [name, gl.getUniformLocation(this.program, name)]));
    gl.enable(gl.DEPTH_TEST);
    gl.clearColor(.967, .973, .953, 1);
  }

  clear() {
    this.meshes = [];
    this.vertexCount = 0;
    this.draw();
  }

  setData(meshes) {
    this.meshes = meshes;
    if (!this.gl) {
      this.onUnavailable('浏览器未启用 WebGL，三维预览不可用；3MF 仍可下载。');
      return false;
    }
    this.upload();
    return true;
  }

  setMode(mode) {
    this.mode = mode;
    this.angle = mode === 'plates' ? 0 : .25;
    this.tilt = mode === 'plates' ? 1.45 : .28;
    this.upload();
  }

  upload() {
    if (!this.gl || !this.meshes.length) return;
    const meshes = layout(this.meshes, this.mode);
    this.box = bounds(meshes);
    this.span = Math.max(1, ...this.box.hi.map((value, i) => value - this.box.lo[i]));
    const count = meshes.reduce((sum, mesh) => sum + mesh.faces.length * 3, 0);
    const points = new Float32Array(count * 6);
    let offset = 0;
    for (const mesh of meshes) {
      const hex = /^#[0-9a-f]{6}$/i.test(mesh.color) ? mesh.color : '#AAAAAA';
      const color = [1, 3, 5].map(index => parseInt(hex.slice(index, index + 2), 16) / 255);
      for (const face of mesh.faces) for (const index of face) {
        const vertex = mesh.vertices[index];
        for (const value of vertex) points[offset++] = value;
        for (const value of color) points[offset++] = value;
      }
    }
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buffer);
    gl.bufferData(gl.ARRAY_BUFFER, points, gl.STATIC_DRAW);
    this.vertexCount = count;
    this.draw();
  }

  draw() {
    const gl = this.gl;
    if (!gl) return;
    const rect = this.canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(1, Math.round(rect.width * dpr));
    const height = Math.max(1, Math.round(rect.height * dpr));
    if (this.canvas.width !== width || this.canvas.height !== height) {
      this.canvas.width = width;
      this.canvas.height = height;
    }
    gl.viewport(0, 0, width, height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!this.vertexCount || !this.box) return;
    gl.useProgram(this.program);
    gl.uniform3fv(this.uniforms.center, this.box.mid);
    gl.uniform1f(this.uniforms.scale, 1.65 / this.span);
    gl.uniform1f(this.uniforms.aspect, width / height);
    gl.uniform1f(this.uniforms.angle, this.angle);
    gl.uniform1f(this.uniforms.tilt, this.tilt);
    // In the assembled display, the colored face points toward negative Y.
    // View that face by default; plate placement and exported meshes stay intact.
    gl.uniform1f(this.uniforms.facing, this.mode === 'assembly' ? -1 : 1);
    gl.drawArrays(gl.TRIANGLES, 0, this.vertexCount);
  }
}
