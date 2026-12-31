// Three.js Scene, Lighting, Quality Tiers (Crisp 2x / Balanced / Low),
// RoomEnvironment, AgXToneMapping, Camera Tweening & Desktop Sidebar ViewOffset

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

export const QUALITY_PRESETS = {
  high: {
    tier: "high",
    label: "Crisp 2x",
    maxDpr: 2.0,
    shadows: true,
    shadowRes: 2048,
    contactShadowOpacity: 0.24,
  },
  medium: {
    tier: "medium",
    label: "Balanced",
    maxDpr: 2.0,
    shadows: false,
    shadowRes: 1024,
    contactShadowOpacity: 0.56,
  },
  low: {
    tier: "low",
    label: "Low",
    maxDpr: 1.0,
    shadows: false,
    shadowRes: 512,
    contactShadowOpacity: 0.62,
  },
};

export function normalizeQualityTier(q) {
  const s = String(q || "").toLowerCase().trim();
  if (s === "high" || s === "crisp" || s === "crisp2x" || s === "crisp 2x") return "high";
  if (s === "medium" || s === "balanced") return "medium";
  if (s === "low") return "low";
  return null;
}

export function detectDefaultQuality() {
  const params = new URLSearchParams(window.location.search);
  const explicit = normalizeQualityTier(params.get("quality"));
  if (explicit) return explicit;

  const isMobile =
    /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || window.innerWidth <= 900;
  const mem = navigator.deviceMemory || 8;
  const cores = navigator.hardwareConcurrency || 8;

  if (isMobile) {
    if (mem <= 3 || cores <= 3) return "low";
    return "medium";
  }
  if (mem <= 4 && cores <= 4) return "medium";
  return "high";
}

function easeOutCubic(t) {
  return 1 - Math.pow(1 - t, 3);
}

function makeContactShadowTexture() {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 256;
  const ctx = c.getContext("2d");
  const grad = ctx.createRadialGradient(128, 128, 18, 128, 128, 122);
  grad.addColorStop(0.0, "rgba(0, 0, 0, 0.85)");
  grad.addColorStop(0.55, "rgba(0, 0, 0, 0.42)");
  grad.addColorStop(0.84, "rgba(0, 0, 0, 0.12)");
  grad.addColorStop(1.0, "rgba(0, 0, 0, 0.0)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export function createSceneController({ canvas, onWebGLError, onQualityChange }) {
  const prefersReducedMotion = Boolean(
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );

  let renderer = null;
  let scene = null;
  let camera = null;
  let controls = null;
  let keyLight = null;
  let contactShadowMesh = null;

  let currentQuality = detectDefaultQuality();
  let camTween = null;
  let needsRender = true;
  let lastRenderMs = 0;

  // Desktop sidebar compensation state
  let sidebarOpen = false;
  let sidebarWidthPx = 336;
  let viewOffsetActive = false;

  function requestRender() {
    needsRender = true;
  }

  function updateViewOffset() {
    if (!camera) return;
    const w = Math.max(1, window.innerWidth);
    const h = Math.max(1, window.innerHeight);
    camera.aspect = w / h;

    // Desktop sidebar compensation ONLY when sidebar is open AND viewport > 900px
    if (sidebarOpen && w > 900 && sidebarWidthPx > 0) {
      const offsetX = Math.round(sidebarWidthPx * 0.48);
      camera.setViewOffset(w, h, offsetX, 0, w, h);
      viewOffsetActive = true;
    } else {
      camera.clearViewOffset();
      viewOffsetActive = false;
    }
    camera.updateProjectionMatrix();
    requestRender();
  }

  function setSidebarCompensation(isOpen, widthPx = 336) {
    sidebarOpen = Boolean(isOpen);
    if (typeof widthPx === "number" && widthPx > 0) {
      sidebarWidthPx = widthPx;
    }
    updateViewOffset();
  }

  function applyQualityTier(tier) {
    const resolved = normalizeQualityTier(tier) || "medium";
    const preset = QUALITY_PRESETS[resolved] || QUALITY_PRESETS.medium;
    currentQuality = preset.tier;

    if (renderer) {
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, preset.maxDpr));
      renderer.shadowMap.enabled = preset.shadows;
      if (preset.shadows) {
        renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      }
      renderer.shadowMap.needsUpdate = true;
    }

    if (keyLight) {
      keyLight.castShadow = preset.shadows;
      if (keyLight.shadow.mapSize.x !== preset.shadowRes) {
        keyLight.shadow.mapSize.set(preset.shadowRes, preset.shadowRes);
        if (keyLight.shadow.map) {
          keyLight.shadow.map.dispose();
          keyLight.shadow.map = null;
        }
      }
    }

    if (contactShadowMesh) {
      contactShadowMesh.material.opacity = preset.contactShadowOpacity;
      contactShadowMesh.visible = true;
    }

    if (onQualityChange) onQualityChange(preset);
    requestRender();
    return currentQuality;
  }

  try {
    renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: true,
      powerPreference: "high-performance",
    });
    const initPreset = QUALITY_PRESETS[currentQuality];
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, initPreset.maxDpr));
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping =
      typeof THREE.AgXToneMapping !== "undefined"
        ? THREE.AgXToneMapping
        : THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.06;
    renderer.shadowMap.enabled = initPreset.shadows;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  } catch (err) {
    console.error("WebGL initialization failed:", err);
    if (onWebGLError) onWebGLError(err);
  }

  if (renderer) {
    scene = new THREE.Scene();

    // RoomEnvironment PMREM for crisp brushed-metal & anodized reflections
    const pmrem = new THREE.PMREMGenerator(renderer);
    const envTex = pmrem.fromScene(new RoomEnvironment(), 0.03).texture;
    scene.environment = envTex;
    scene.environmentIntensity = 0.88;
    pmrem.dispose();

    camera = new THREE.PerspectiveCamera(
      36,
      window.innerWidth / Math.max(1, window.innerHeight),
      0.005,
      18
    );
    camera.position.set(0.44, 0.34, 0.56);

    controls = new OrbitControls(camera, canvas);
    controls.target.set(0.0, 0.04, 0.0);
    controls.enableDamping = true;
    controls.dampingFactor = 0.075;
    controls.minDistance = 0.14;
    controls.maxDistance = 2.2;
    controls.maxPolarAngle = Math.PI * 0.54;
    controls.autoRotateSpeed = 1.1;
    controls.addEventListener("change", requestRender);
    controls.update();

    // Crisp Studio Rim-Lighting Rig (no milky wash / no bloom haze)
    const hemiLight = new THREE.HemisphereLight(0xe2eefc, 0x0b1019, 0.52);
    scene.add(hemiLight);

    const initPreset = QUALITY_PRESETS[currentQuality];
    keyLight = new THREE.DirectionalLight(0xfff7f0, 2.45);
    keyLight.position.set(-0.85, 1.35, 1.15);
    keyLight.castShadow = initPreset.shadows;
    keyLight.shadow.mapSize.set(initPreset.shadowRes, initPreset.shadowRes);
    keyLight.shadow.camera.near = 0.1;
    keyLight.shadow.camera.far = 4.5;
    const sc = 0.55;
    keyLight.shadow.camera.left = -sc;
    keyLight.shadow.camera.right = sc;
    keyLight.shadow.camera.top = sc;
    keyLight.shadow.camera.bottom = -sc;
    keyLight.shadow.bias = -0.0003;
    keyLight.shadow.normalBias = 0.004;
    scene.add(keyLight);

    // Crisp cyan rim light separating dark metal bevels
    const rimLight = new THREE.DirectionalLight(0x38bdf8, 1.75);
    rimLight.position.set(1.05, 0.85, -0.95);
    scene.add(rimLight);

    // Subtle warm Palo Alto coral fill on front-right edges
    const fillLight = new THREE.DirectionalLight(0xffe4d6, 0.78);
    fillLight.position.set(0.9, 0.55, 1.0);
    scene.add(fillLight);

    // Matte dark studio floor + contact shadow + subtle technical grid
    const floorGeo = new THREE.CircleGeometry(1.65, 64);
    floorGeo.rotateX(-Math.PI / 2);
    const floorMat = new THREE.MeshStandardMaterial({
      color: 0x080c14,
      roughness: 0.34,
      metalness: 0.25,
    });
    const floorMesh = new THREE.Mesh(floorGeo, floorMat);
    floorMesh.position.set(0, -0.052, 0);
    floorMesh.receiveShadow = true;
    scene.add(floorMesh);

    const csGeo = new THREE.PlaneGeometry(0.68, 0.54);
    csGeo.rotateX(-Math.PI / 2);
    const csMat = new THREE.MeshBasicMaterial({
      map: makeContactShadowTexture(),
      transparent: true,
      opacity: initPreset.contactShadowOpacity,
      depthWrite: false,
    });
    contactShadowMesh = new THREE.Mesh(csGeo, csMat);
    contactShadowMesh.position.set(0, -0.0505, 0);
    scene.add(contactShadowMesh);

    const gridHelper = new THREE.GridHelper(2.2, 22, 0x26384d, 0x131d2c);
    gridHelper.position.set(0, -0.051, 0);
    gridHelper.material.transparent = true;
    gridHelper.material.opacity = 0.3;
    scene.add(gridHelper);
  }

  function adjustPresetForViewport(posArr, targetArr) {
    const aspect = window.innerWidth / Math.max(1, window.innerHeight);
    const pos = new THREE.Vector3(...posArr);
    const target = new THREE.Vector3(...targetArr);
    if (aspect < 0.85) {
      const factor = THREE.MathUtils.clamp(1.02 / Math.max(aspect, 0.44), 1.24, 1.68);
      const offset = pos.clone().sub(target).multiplyScalar(factor);
      pos.copy(target).add(offset);
    }
    return { pos, target };
  }

  function tweenCamera(posArr, targetArr, durationMs = 680, applyPortraitAdapt = true) {
    if (!camera || !controls) return;
    const resolved = applyPortraitAdapt
      ? adjustPresetForViewport(posArr, targetArr)
      : { pos: new THREE.Vector3(...posArr), target: new THREE.Vector3(...targetArr) };

    if (prefersReducedMotion || durationMs <= 0) {
      camera.position.copy(resolved.pos);
      controls.target.copy(resolved.target);
      controls.update();
      camTween = null;
      requestRender();
      return;
    }

    camTween = {
      startPos: camera.position.clone(),
      endPos: resolved.pos,
      startTarget: controls.target.clone(),
      endTarget: resolved.target,
      startTime: performance.now(),
      duration: durationMs,
    };
    requestRender();
  }

  function cancelCameraTween() {
    camTween = null;
  }

  function handleResize() {
    if (!renderer || !camera) return;
    const preset = QUALITY_PRESETS[currentQuality];
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, preset.maxDpr));
    renderer.setSize(window.innerWidth, window.innerHeight);
    updateViewOffset();
  }

  window.addEventListener("resize", handleResize);

  function startLoop({ onTick }) {
    let prevNow = performance.now();

    function frame(nowMs) {
      requestAnimationFrame(frame);
      if (!renderer || !scene || !camera || !controls) return;

      const dt = Math.min(0.05, Math.max(0.001, (nowMs - prevNow) * 0.001));
      prevNow = nowMs;

      if (document.hidden) return;

      let hasContinuousMotion = false;
      if (camTween) {
        const t = Math.min(1, (nowMs - camTween.startTime) / camTween.duration);
        const e = easeOutCubic(t);
        camera.position.lerpVectors(camTween.startPos, camTween.endPos, e);
        controls.target.lerpVectors(camTween.startTarget, camTween.endTarget, e);
        if (t >= 1) camTween = null;
        hasContinuousMotion = true;
      }

      const appActive = onTick ? Boolean(onTick(dt, nowMs)) : false;
      if (appActive || controls.autoRotate) {
        hasContinuousMotion = true;
      }

      controls.update();

      const idleHeartbeat =
        !hasContinuousMotion && !prefersReducedMotion && nowMs - lastRenderMs > 180;

      if (needsRender || hasContinuousMotion || idleHeartbeat) {
        renderer.render(scene, camera);
        lastRenderMs = nowMs;
        needsRender = false;
      }
    }

    requestAnimationFrame(frame);
  }

  return {
    renderer,
    scene,
    camera,
    controls,
    prefersReducedMotion,
    requestRender,
    setSidebarCompensation,
    isViewOffsetActive: () => viewOffsetActive,
    adjustPresetForViewport,
    tweenCamera,
    cancelCameraTween,
    applyQualityTier,
    getQualityTier: () => currentQuality,
    getQualityConfig: () => QUALITY_PRESETS[currentQuality],
    getPixelRatio: () => (renderer ? renderer.getPixelRatio() : 1),
    getMaxAnisotropy: () => (renderer ? renderer.capabilities.getMaxAnisotropy() : 1),
    startLoop,
  };
}
