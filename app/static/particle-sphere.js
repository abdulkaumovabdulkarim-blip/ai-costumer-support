/**
 * ParticleSphere — Interactive 3D particle sphere built with Three.js.
 * Features:
 * - Points + custom ShaderMaterial with 3D Simplex Noise deformation
 * - Cool silver-white to muted steel-blue palette (light & dark theme aware)
 * - Slow autonomous rotation + subtle low-amplitude wave pulsation
 * - Smooth cursor tilt (lerp 0.05) + localized wave relief on hover
 * - Responsive density (reduced on mobile), ResizeObserver, pointer-events: none, clean dispose()
 */
import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js";

const VERTEX_SHADER = /* glsl */ `
  uniform float uTime;
  uniform float uPixelRatio;
  uniform vec3 uMouse;
  uniform float uMouseActive;
  uniform float uPointSize;

  attribute float aScale;
  attribute float aRandom;

  varying float vNoise;
  varying float vHover;
  varying float vDepth;

  // Ashima 3D Simplex Noise
  vec4 permute(vec4 x) { return mod(((x * 34.0) + 1.0) * x, 289.0); }
  vec4 taylorInvSqrt(vec4 r) { return 1.79284291400159 - 0.85373472095314 * r; }

  float snoise(vec3 v) {
    const vec2 C = vec2(1.0 / 6.0, 1.0 / 3.0);
    const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);

    vec3 i  = floor(v + dot(v, C.yyy));
    vec3 x0 = v - i + dot(i, C.xxx);

    vec3 g = step(x0.yzx, x0.xyz);
    vec3 l = 1.0 - g;
    vec3 i1 = min(g.xyz, l.zxy);
    vec3 i2 = max(g.xyz, l.zxy);

    vec3 x1 = x0 - i1 + C.xxx;
    vec3 x2 = x0 - i2 + C.yyy;
    vec3 x3 = x0 - D.yyy;

    i = mod(i, 289.0);
    vec4 p = permute(permute(permute(
              i.z + vec4(0.0, i1.z, i2.z, 1.0))
            + i.y + vec4(0.0, i1.y, i2.y, 1.0))
            + i.x + vec4(0.0, i1.x, i2.x, 1.0));

    float n_ = 1.0 / 7.0;
    vec3 ns = n_ * D.wyz - D.xzx;

    vec4 j = p - 49.0 * floor(p * ns.z * ns.z);

    vec4 x_ = floor(j * ns.z);
    vec4 y_ = floor(j - 7.0 * x_);

    vec4 x = x_ * ns.x + ns.yyyy;
    vec4 y = y_ * ns.x + ns.yyyy;
    vec4 h = 1.0 - abs(x) - abs(y);

    vec4 b0 = vec4(x.xy, y.xy);
    vec4 b1 = vec4(x.zw, y.zw);

    vec4 s0 = floor(b0) * 2.0 + 1.0;
    vec4 s1 = floor(b1) * 2.0 + 1.0;
    vec4 sh = -step(h, vec4(0.0));

    vec4 a0 = b0.xzyw + s0.xzyw * sh.xxyy;
    vec4 a1 = b1.xzyw + s1.xzyw * sh.zzww;

    vec3 p0 = vec3(a0.xy, h.x);
    vec3 p1 = vec3(a0.zw, h.y);
    vec3 p2 = vec3(a1.xy, h.z);
    vec3 p3 = vec3(a1.zw, h.w);

    vec4 norm = taylorInvSqrt(vec4(dot(p0, p0), dot(p1, p1), dot(p2, p2), dot(p3, p3)));
    p0 *= norm.x;
    p1 *= norm.y;
    p2 *= norm.z;
    p3 *= norm.w;

    vec4 m = max(0.6 - vec4(dot(x0, x0), dot(x1, x1), dot(x2, x2), dot(x3, x3)), 0.0);
    m = m * m;
    return 42.0 * dot(m * m, vec4(dot(p0, x0), dot(p1, x1), dot(p2, x2), dot(p3, x3)));
  }

  void main() {
    vec3 dir = normalize(position);

    // Subtle 3D Simplex Noise wave pulsation
    float n = snoise(dir * 1.45 + vec3(uTime * 0.16, uTime * 0.11, -uTime * 0.09));
    float detail = snoise(dir * 2.8 - vec3(uTime * 0.08)) * 0.25;
    float wave = (n + detail) * 0.14;

    // Gentle cursor-localized relief deformation
    float distToMouse = distance(dir, normalize(uMouse + vec3(0.0001)));
    float hover = exp(-distToMouse * distToMouse * 4.5) * uMouseActive;
    float relief = hover * 0.18;

    vec3 displaced = position + dir * (wave + relief);

    vec4 mvPosition = modelViewMatrix * vec4(displaced, 1.0);
    gl_Position = projectionMatrix * mvPosition;

    float size = uPointSize * aScale * uPixelRatio * (3.4 / max(-mvPosition.z, 1.0));
    gl_PointSize = clamp(size, 1.2, 9.0);

    vNoise = n * 0.5 + 0.5;
    vHover = hover;
    vDepth = smoothstep(-2.4, 2.2, displaced.z);
  }
`;

const FRAGMENT_SHADER = /* glsl */ `
  uniform vec3 uColorA;
  uniform vec3 uColorB;
  uniform float uOpacity;

  varying float vNoise;
  varying float vHover;
  varying float vDepth;

  void main() {
    float d = length(gl_PointCoord - vec2(0.5));
    if (d > 0.5) discard;

    // Soft glowing circular dot
    float strength = pow(1.0 - smoothstep(0.0, 0.5, d), 1.85);
    vec3 color = mix(uColorB, uColorA, clamp(vNoise * 0.78 + vHover * 0.35, 0.0, 1.0));
    float alpha = strength * uOpacity * (0.38 + 0.62 * vDepth);

    gl_FragColor = vec4(color, alpha);
  }
`;

export class ParticleSphere {
  constructor(container, options = {}) {
    this.container = container;
    this.theme = options.theme || document.documentElement.dataset.theme || "light";
    this.reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    this.rafId = null;
    this.destroyed = false;
    this.targetRotX = 0;
    this.targetRotY = 0;
    this.mouseTarget = new THREE.Vector3(0, 0, 1);
    this.mouseCurrent = new THREE.Vector3(0, 0, 1);
    this.mouseActiveTarget = 0;
    this.mouseActiveCurrent = 0;
    this.clock = new THREE.Clock();

    this._initScene();
    this._initParticles();
    this._bindEvents();
    this._resize();

    if (this.reduceMotion) {
      this.renderer.render(this.scene, this.camera);
    } else {
      this._animate();
    }
  }

  _initScene() {
    this.scene = new THREE.Scene();
    const width = this.container.clientWidth || window.innerWidth;
    const height = this.container.clientHeight || window.innerHeight;

    this.camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    this.camera.position.set(0, 0, 5.4);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      powerPreference: "high-performance",
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(width, height);
    this.renderer.setClearColor(0x000000, 0);

    const canvas = this.renderer.domElement;
    canvas.style.width = "100%";
    canvas.style.height = "100%";
    canvas.style.display = "block";
    canvas.style.pointerEvents = "none";
    canvas.setAttribute("aria-hidden", "true");
    this.container.appendChild(canvas);
  }

  _initParticles() {
    const isMobile = window.innerWidth < 768;
    const count = isMobile ? 2200 : 6200;
    const radius = isMobile ? 1.55 : 1.95;

    const positions = new Float32Array(count * 3);
    const scales = new Float32Array(count);
    const randoms = new Float32Array(count);

    // Fibonacci sphere distribution for even, organic coverage
    const goldenAngle = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < count; i++) {
      const y = 1 - (i / (count - 1)) * 2;
      const r = Math.sqrt(Math.max(0, 1 - y * y));
      const theta = goldenAngle * i;

      const jitter = 0.97 + Math.random() * 0.06;
      positions[i * 3] = Math.cos(theta) * r * radius * jitter;
      positions[i * 3 + 1] = y * radius * jitter;
      positions[i * 3 + 2] = Math.sin(theta) * r * radius * jitter;

      scales[i] = 0.55 + Math.random() * 0.95;
      randoms[i] = Math.random();
    }

    this.geometry = new THREE.BufferGeometry();
    this.geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    this.geometry.setAttribute("aScale", new THREE.BufferAttribute(scales, 1));
    this.geometry.setAttribute("aRandom", new THREE.BufferAttribute(randoms, 1));

    const isLight = this.theme === "light";
    // Cool silver-white to muted steel-blue (adapted for contrast on light vs dark)
    const colorA = isLight ? new THREE.Color("#8fb0d1") : new THREE.Color("#e6eff8");
    const colorB = isLight ? new THREE.Color("#3b5f87") : new THREE.Color("#5b7fa6");

    this.material = new THREE.ShaderMaterial({
      vertexShader: VERTEX_SHADER,
      fragmentShader: FRAGMENT_SHADER,
      transparent: true,
      depthWrite: false,
      blending: isLight ? THREE.NormalBlending : THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uPixelRatio: { value: Math.min(window.devicePixelRatio || 1, 2) },
        uMouse: { value: new THREE.Vector3(0, 0, 1) },
        uMouseActive: { value: 0 },
        uPointSize: { value: isMobile ? 4.2 : 4.8 },
        uColorA: { value: colorA },
        uColorB: { value: colorB },
        uOpacity: { value: isLight ? 0.55 : 0.72 },
      },
    });

    this.points = new THREE.Points(this.geometry, this.material);
    this.scene.add(this.points);
  }

  _bindEvents() {
    this._onPointerMove = (e) => {
      const rect = this.container.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      const ny = -(((e.clientY - rect.top) / rect.height) * 2 - 1);

      this.targetRotY = nx * 0.35;
      this.targetRotX = -ny * 0.25;
      this.mouseTarget.set(nx, ny, 0.85).normalize();
      this.mouseActiveTarget = 1;
    };

    this._onPointerLeave = () => {
      this.targetRotX = 0;
      this.targetRotY = 0;
      this.mouseActiveTarget = 0;
    };

    window.addEventListener("pointermove", this._onPointerMove, { passive: true });
    window.addEventListener("pointerleave", this._onPointerLeave, { passive: true });

    this._resizeObserver = new ResizeObserver(() => this._resize());
    this._resizeObserver.observe(this.container);
  }

  _resize() {
    if (this.destroyed) return;
    const width = this.container.clientWidth || window.innerWidth;
    const height = this.container.clientHeight || window.innerHeight;
    if (!width || !height) return;

    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    const pr = Math.min(window.devicePixelRatio || 1, 2);
    this.renderer.setPixelRatio(pr);
    this.renderer.setSize(width, height);
    if (this.material) {
      this.material.uniforms.uPixelRatio.value = pr;
    }
  }

  _animate() {
    if (this.destroyed) return;
    this.rafId = requestAnimationFrame(() => this._animate());

    const elapsed = this.clock.getElapsedTime();
    this.material.uniforms.uTime.value = elapsed;

    // Smooth cursor tilt (lerp 0.05) + slow autonomous rotation
    this.points.rotation.y += 0.0008 + (this.targetRotY - this.points.rotation.y) * 0.05;
    this.points.rotation.x += (this.targetRotX - this.points.rotation.x) * 0.05;

    this.mouseCurrent.lerp(this.mouseTarget, 0.05);
    this.mouseActiveCurrent += (this.mouseActiveTarget - this.mouseActiveCurrent) * 0.05;
    this.material.uniforms.uMouse.value.copy(this.mouseCurrent);
    this.material.uniforms.uMouseActive.value = this.mouseActiveCurrent;

    this.renderer.render(this.scene, this.camera);
  }

  destroy() {
    this.destroyed = true;
    if (this.rafId) cancelAnimationFrame(this.rafId);
    window.removeEventListener("pointermove", this._onPointerMove);
    window.removeEventListener("pointerleave", this._onPointerLeave);
    if (this._resizeObserver) this._resizeObserver.disconnect();

    if (this.geometry) this.geometry.dispose();
    if (this.material) this.material.dispose();
    if (this.renderer) {
      this.renderer.dispose();
      if (this.renderer.domElement && this.renderer.domElement.parentNode) {
        this.renderer.domElement.parentNode.removeChild(this.renderer.domElement);
      }
    }
  }
}
