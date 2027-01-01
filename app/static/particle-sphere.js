/**
 * ParticleSphere — Liquid water-droplet 3D particle sphere on Three.js.
 * Features:
 * - Fixed full-viewport canvas: follows the cursor anywhere on the site
 * - Liquid droplet physics in GLSL: velocity-driven squash & stretch, viscous trailing drag,
 *   and surface ripples that gently settle when at rest
 * - Crisp, well-defined particles in deep slate (#1e293b) + accent blue (#0284c7)
 * - Continuous idle rotation + subtle breathing, ResizeObserver, pointer-events: none, clean dispose()
 */
import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js";

const VERTEX_SHADER = /* glsl */ `
  uniform float uTime;
  uniform float uPixelRatio;
  uniform vec3 uMouse;
  uniform float uMouseActive;
  uniform vec3 uVelocity;
  uniform float uSpeed;
  uniform float uPointSize;

  attribute float aScale;
  attribute float aRandom;

  varying float vNoise;
  varying float vHover;
  varying float vDepth;
  varying float vRim;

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

    // Organic idle liquid undulation
    float n = snoise(dir * 1.15 + vec3(uTime * 0.18, uTime * 0.12, -uTime * 0.1));
    float detail = snoise(dir * 2.1 - vec3(uTime * 0.09)) * 0.2;
    float wave = (n + detail) * 0.11;

    vec3 displaced = position + dir * wave;

    // Liquid droplet physics when swimming through water
    float speed = clamp(uSpeed, 0.0, 1.4);
    if (speed > 0.001) {
      vec3 velDir = normalize(uVelocity);
      float along = dot(displaced, velDir);
      vec3 parallel = velDir * along;
      vec3 perp = displaced - parallel;

      // Volume-preserving squash & stretch along motion axis
      float stretch = 1.0 + speed * 0.26;
      float squash = 1.0 / sqrt(stretch);
      displaced = parallel * stretch + perp * squash;

      // Viscous trailing drag: back of droplet lags softly behind
      float tailMask = smoothstep(0.35, -0.95, dot(dir, velDir));
      float lag = (0.14 + aRandom * 0.12) * speed * tailMask;
      displaced -= velDir * lag;

      // Gentle water-surface ripple traveling across the droplet
      float ripple = sin(dot(dir, velDir) * 5.5 - uTime * 5.0 + aRandom * 1.2) * 0.055 * speed;
      displaced += dir * ripple;
    }

    // Subtle cursor-localized relief
    float distToMouse = distance(dir, normalize(uMouse + vec3(0.0001)));
    float hover = exp(-distToMouse * distToMouse * 4.8) * uMouseActive;
    displaced += dir * (hover * 0.09);

    vec4 mvPosition = modelViewMatrix * vec4(displaced, 1.0);
    gl_Position = projectionMatrix * mvPosition;

    float size = uPointSize * aScale * uPixelRatio * (3.8 / max(-mvPosition.z, 1.0));
    gl_PointSize = clamp(size, 2.4, 13.0);

    vNoise = n * 0.5 + 0.5;
    vHover = hover + speed * 0.25;
    vDepth = smoothstep(-2.0, 2.0, displaced.z);
    vec3 viewDir = normalize(normalMatrix * dir);
    vRim = pow(1.0 - abs(viewDir.z), 1.6);
  }
`;

const FRAGMENT_SHADER = /* glsl */ `
  uniform vec3 uColorA;
  uniform vec3 uColorB;

  varying float vNoise;
  varying float vHover;
  varying float vDepth;
  varying float vRim;

  void main() {
    float d = length(gl_PointCoord - vec2(0.5));
    if (d > 0.5) discard;

    // Crisp circular dot with subtle watermark alpha (0.04–0.06 center/back, up to 0.16 on rim & wave crests)
    float strength = smoothstep(0.5, 0.26, d);
    vec3 color = mix(uColorB, uColorA, clamp(vNoise * 0.72 + vHover * 0.3, 0.0, 1.0));
    float crest = smoothstep(0.45, 0.95, vNoise);
    float contour = clamp(vRim * 0.7 + crest * 0.3, 0.0, 1.0);
    float baseAlpha = mix(0.04, 0.06, vDepth);
    float alpha = strength * mix(baseAlpha, 0.16, contour * (0.45 + 0.55 * vDepth));

    gl_FragColor = vec4(color, alpha);
  }
`;

export class ParticleSphere {
  constructor(container) {
    this.container = container;
    this.reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    this.rafId = null;
    this.destroyed = false;

    this.targetPosX = 0;
    this.targetPosY = 0;
    this.baseRotY = 0;
    this.tiltX = 0;
    this.tiltY = 0;
    this.targetRotX = 0;
    this.targetRotY = 0;

    this.smoothVelocity = new THREE.Vector3(0, 0, 0);
    this.localVelocity = new THREE.Vector3(0, 0, 0);
    this.invQuat = new THREE.Quaternion();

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
    this.camera.position.set(0, 0, 6.2);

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
    const count = isMobile ? 650 : 1400;
    const radius = isMobile ? 1.45 : 1.8;

    const positions = new Float32Array(count * 3);
    const scales = new Float32Array(count);
    const randoms = new Float32Array(count);

    // Fibonacci sphere distribution with minimal jitter
    const goldenAngle = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < count; i++) {
      const y = 1 - (i / (count - 1)) * 2;
      const r = Math.sqrt(Math.max(0, 1 - y * y));
      const theta = goldenAngle * i;

      const jitter = 0.992 + Math.random() * 0.016;
      positions[i * 3] = Math.cos(theta) * r * radius * jitter;
      positions[i * 3 + 1] = y * radius * jitter;
      positions[i * 3 + 2] = Math.sin(theta) * r * radius * jitter;

      scales[i] = 0.65 + Math.random() * 0.65;
      randoms[i] = Math.random();
    }

    this.geometry = new THREE.BufferGeometry();
    this.geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    this.geometry.setAttribute("aScale", new THREE.BufferAttribute(scales, 1));
    this.geometry.setAttribute("aRandom", new THREE.BufferAttribute(randoms, 1));

    this.material = new THREE.ShaderMaterial({
      vertexShader: VERTEX_SHADER,
      fragmentShader: FRAGMENT_SHADER,
      transparent: true,
      depthWrite: false,
      blending: THREE.NormalBlending,
      uniforms: {
        uTime: { value: 0 },
        uPixelRatio: { value: Math.min(window.devicePixelRatio || 1, 2) },
        uMouse: { value: new THREE.Vector3(0, 0, 1) },
        uMouseActive: { value: 0 },
        uVelocity: { value: new THREE.Vector3(0, 0, 0) },
        uSpeed: { value: 0 },
        uPointSize: { value: isMobile ? 7.2 : 8.5 },
        uColorA: { value: new THREE.Color("#0284c7") }, // Accent blue (matches "never")
        uColorB: { value: new THREE.Color("#1e293b") }, // Deep slate graphite
        uOpacity: { value: 0.42 },
      },
    });

    this.points = new THREE.Points(this.geometry, this.material);
    this.scene.add(this.points);
  }

  _bindEvents() {
    this._onPointerMove = (e) => {
      const width = window.innerWidth || 1;
      const height = window.innerHeight || 1;

      const nx = (e.clientX / width) * 2 - 1;
      const ny = -(e.clientY / height) * 2 + 1;

      // Project [-1, 1] viewport cursor coordinates to world-space on z = 0 plane
      const vFov = THREE.MathUtils.degToRad(this.camera.fov);
      const viewHeight = 2 * Math.tan(vFov / 2) * this.camera.position.z;
      const viewWidth = viewHeight * this.camera.aspect;

      this.targetPosX = nx * (viewWidth * 0.5);
      this.targetPosY = ny * (viewHeight * 0.5);

      this.targetRotY = nx * 0.3;
      this.targetRotX = -ny * 0.22;
      this.mouseTarget.set(nx, ny, 0.85).normalize();
      this.mouseActiveTarget = 1;
    };

    this._onPointerLeave = () => {
      this.targetPosX = 0;
      this.targetPosY = 0;
      this.targetRotX = 0;
      this.targetRotY = 0;
      this.mouseActiveTarget = 0;
    };

    window.addEventListener("pointermove", this._onPointerMove, { passive: true });
    document.addEventListener("pointerleave", this._onPointerLeave, { passive: true });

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

    const delta = Math.min(this.clock.getDelta(), 0.05);
    const elapsed = this.clock.getElapsedTime();
    this.material.uniforms.uTime.value = elapsed;

    // Smooth inertial follow on z = 0 plane (lerp 0.045 — viscous water feel)
    const prevX = this.points.position.x;
    const prevY = this.points.position.y;
    const dx = this.targetPosX - prevX;
    const dy = this.targetPosY - prevY;
    this.points.position.x += dx * 0.045;
    this.points.position.y += dy * 0.045;

    // Compute smoothed world velocity for liquid droplet deformation
    const vx = (this.points.position.x - prevX) / Math.max(delta, 0.008);
    const vy = (this.points.position.y - prevY) / Math.max(delta, 0.008);
    this.smoothVelocity.x += (vx - this.smoothVelocity.x) * 0.1;
    this.smoothVelocity.y += (vy - this.smoothVelocity.y) * 0.1;

    // Continuous autonomous rotation & gentle breathing even at rest
    this.baseRotY += delta * 0.25;
    const baseRotX = Math.sin(elapsed * 0.3) * 0.2;
    const breath = 1 + Math.sin(elapsed * 0.9) * 0.035;
    this.points.scale.setScalar(breath);

    // Subtle cursor/movement tilt layered on top of autonomous rotation
    const moveTiltY = THREE.MathUtils.clamp(dx * 0.12, -0.35, 0.35);
    const moveTiltX = THREE.MathUtils.clamp(-dy * 0.12, -0.3, 0.3);
    this.tiltY += (this.targetRotY + moveTiltY - this.tiltY) * 0.05;
    this.tiltX += (this.targetRotX + moveTiltX - this.tiltX) * 0.05;

    this.points.rotation.y = this.baseRotY + this.tiltY;
    this.points.rotation.x = baseRotX + this.tiltX;

    // Transform world velocity into sphere's local space so squash/stretch aligns with motion
    this.invQuat.copy(this.points.quaternion).invert();
    this.localVelocity.copy(this.smoothVelocity).applyQuaternion(this.invQuat);
    this.material.uniforms.uVelocity.value.copy(this.localVelocity);
    this.material.uniforms.uSpeed.value = Math.min(this.smoothVelocity.length() * 0.22, 1.4);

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
    document.removeEventListener("pointerleave", this._onPointerLeave);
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
