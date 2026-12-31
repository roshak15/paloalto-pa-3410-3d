// Palo Alto Networks PA-3410 — Main Application Orchestrator
// Connects Three.js Scene, KTX2+Meshopt GLB Model, Pure PA-3410 Sim, WebAudio FX,
// 3D Projected Hotspots, SP3 Vector Modal, Gallery Modal & window.__PA3410_QA__

import * as THREE from "three";
import { PARTS_DATA, PANEL_ITEMS, CAMERA_PRESETS } from "./hardware_data.js";
import { createSceneController } from "./src/scene.js";
import { createModelController } from "./src/model.js";
import { createPA3410Simulation } from "./src/pa3410-sim.js";
import { createAudioController } from "./src/audio-fx.js";

const canvas = document.getElementById("scene-canvas");
const hotspotsLayer = document.getElementById("hotspots-layer");
const loadingOverlay = document.getElementById("loading-overlay");
const progressFill = document.getElementById("progress-fill");
const progressText = document.getElementById("progress-text");

const sidebarEl = document.getElementById("sidebar");
const btnSidebarToggle = document.getElementById("btn-sidebar-toggle");
const btnSidebarClose = document.getElementById("btn-sidebar-close");
const qualitySelect = document.getElementById("quality-select");
const btnAudio = document.getElementById("btn-audio");
const btnSp3 = document.getElementById("btn-sp3");
const btnGallery = document.getElementById("btn-gallery");

const detailIndex = document.getElementById("detail-index");
const detailCategory = document.getElementById("detail-category");
const detailTitle = document.getElementById("detail-title");
const detailDesc = document.getElementById("detail-desc");
const detailSpecs = document.getElementById("detail-specs");
const detailActions = document.getElementById("detail-actions");
const btnFocusPart = document.getElementById("btn-focus-part");
const btnTogglePart = document.getElementById("btn-toggle-part");

const simStatusPill = document.getElementById("sim-status-pill");
const simSummary = document.getElementById("sim-summary");
const fanFaultSub = document.getElementById("fan-fault-sub");
const telePower = document.getElementById("tele-power");
const telePsu = document.getElementById("tele-psu");
const teleTemp = document.getElementById("tele-temp");
const teleRpm = document.getElementById("tele-rpm");

const partsListEl = document.getElementById("parts-list");
const btnShowAll = document.getElementById("btn-show-all");

const explodeSlider = document.getElementById("explode-slider");
const explodeValue = document.getElementById("explode-value");
const btnAssembled = document.getElementById("btn-assembled");
const btnService = document.getElementById("btn-service");
const btnExploded = document.getElementById("btn-exploded");
const btnLabels = document.getElementById("btn-labels");
const btnAutorotate = document.getElementById("btn-autorotate");
const btnReset = document.getElementById("btn-reset");

const galleryModal = document.getElementById("gallery-modal");
const sp3Modal = document.getElementById("sp3-modal");
const turntableVideo = document.getElementById("turntable-video");
const portMapTbody = document.getElementById("port-map-tbody");

// Application state
const sim = createPA3410Simulation("normal");
const audio = createAudioController();

let selectedPartId = null;
let hoveredPartId = null;
let labelsVisible = true;
let explodePct = 0;
let explodeTween = null;
let lastTelemetryDomMs = 0;
let latestTelemetry = sim.evaluate(0);
let sidebarOpen = window.innerWidth > 900;

const hotspotButtons = new Map();
const partRowElements = new Map();
const raycaster = new THREE.Raycaster();
const pointerNdc = new THREE.Vector2();
const projVec = new THREE.Vector3();

// Scene & Model controllers
const sceneCtrl = createSceneController({
  canvas,
  onWebGLError: () => {
    progressText.textContent = "WebGL není v tomto prohlížeči dostupné.";
  },
  onQualityChange: (preset) => {
    if (qualitySelect) qualitySelect.value = preset.tier;
  },
});

if (qualitySelect) {
  qualitySelect.value = sceneCtrl.getQualityTier();
}

const modelCtrl = createModelController({
  renderer: sceneCtrl.renderer,
  scene: sceneCtrl.scene,
  requestRender: sceneCtrl.requestRender,
});

// Sync sidebar open/collapsed state + camera.setViewOffset compensation
function setSidebarOpen(nextOpen) {
  sidebarOpen = Boolean(nextOpen);
  sidebarEl.classList.toggle("collapsed", !sidebarOpen);
  const w = sidebarEl.offsetWidth || 336;
  sceneCtrl.setSidebarCompensation(sidebarOpen, w);
}

// Initialize sidebar state
setSidebarOpen(sidebarOpen);

// Build 1-14 Port Map Table in SP3 Modal
function renderPortMapTable() {
  if (!portMapTbody) return;
  portMapTbody.innerHTML = "";
  PANEL_ITEMS.forEach((item) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${item.item}</td>
      <td>${item.side}</td>
      <td><strong>${item.name}</strong></td>
      <td>${item.spec}</td>
    `;
    portMapTbody.appendChild(tr);
  });
}

// Build 12-Part Interactive List & 3D Hotspot Buttons
function buildPartsAndHotspots() {
  partsListEl.innerHTML = "";
  hotspotsLayer.innerHTML = "";

  PARTS_DATA.forEach((part) => {
    // Sidebar row
    const row = document.createElement("div");
    row.className = "part-row";
    row.setAttribute("role", "listitem");
    row.dataset.partId = part.id;
    row.innerHTML = `
      <span class="part-num">${part.num}</span>
      <div class="part-meta">
        <span class="part-name">${part.shortName}</span>
        <span class="part-sub">${part.category}</span>
      </div>
      <button class="btn-eye" type="button" title="Skrýt nebo zobrazit díl" aria-label="Viditelnost ${part.shortName}">👁</button>
    `;

    row.addEventListener("click", (e) => {
      if (e.target.closest(".btn-eye")) return;
      selectPart(part.id, true);
    });

    const eyeBtn = row.querySelector(".btn-eye");
    eyeBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      togglePartVisibility(part.id);
    });

    partsListEl.appendChild(row);
    partRowElements.set(part.id, row);

    // 3D Hotspot pin
    const pin = document.createElement("button");
    pin.type = "button";
    pin.className = "hotspot";
    pin.dataset.partId = part.id;
    pin.innerHTML = `
      <span class="hotspot-dot">${part.num}</span>
      <span class="hotspot-label">${part.shortName}</span>
    `;
    pin.addEventListener("click", (e) => {
      e.stopPropagation();
      selectPart(part.id, true);
    });
    hotspotsLayer.appendChild(pin);
    hotspotButtons.set(part.id, pin);
  });
}

function syncPartListUI() {
  PARTS_DATA.forEach((part) => {
    const hidden = modelCtrl.isPartHidden(part.id);
    const active = part.id === selectedPartId;

    const row = partRowElements.get(part.id);
    if (row) {
      row.classList.toggle("active", active);
      row.classList.toggle("dimmed", hidden);
      const eye = row.querySelector(".btn-eye");
      if (eye) eye.textContent = hidden ? "🙈" : "👁";
    }

    const pin = hotspotButtons.get(part.id);
    if (pin) {
      pin.classList.toggle("active", active);
      pin.classList.toggle("dimmed", hidden);
    }
  });

  if (selectedPartId) {
    const hidden = modelCtrl.isPartHidden(selectedPartId);
    btnTogglePart.textContent = hidden ? "Zobrazit díl" : "Skrýt díl";
  }
}

function selectPart(partId, playSound = false) {
  const part = PARTS_DATA.find((p) => p.id === partId);
  if (!part) {
    selectedPartId = null;
    detailIndex.textContent = "•";
    detailCategory.textContent = "Vyber díl ve 3D nebo seznamu";
    detailTitle.textContent = "Palo Alto Networks PA-3410";
    detailDesc.textContent =
      "Otáčej 1RU firewall myší nebo prstem, posuvníkem dole ho rozlož do Servisního (35 %) nebo Exploded View a klikni na libovolný z 12 dílů.";
    detailSpecs.innerHTML = "";
    detailActions.classList.add("hidden");
    modelCtrl.updatePartHighlights(null, hoveredPartId);
    syncPartListUI();
    return;
  }

  selectedPartId = part.id;
  detailIndex.textContent = String(part.num);
  detailCategory.textContent = part.category;
  detailTitle.textContent = part.name;
  detailDesc.textContent = part.description;
  detailSpecs.innerHTML = part.specs.map((s) => `<li>${s}</li>`).join("");
  detailActions.classList.remove("hidden");

  if (playSound) audio.playLatchClick();
  modelCtrl.updatePartHighlights(selectedPartId, hoveredPartId);
  syncPartListUI();

  const activeRow = partRowElements.get(part.id);
  if (activeRow) {
    activeRow.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
}

function togglePartVisibility(partId) {
  const currentlyHidden = modelCtrl.isPartHidden(partId);
  modelCtrl.setPartVisibility(partId, currentlyHidden);
  audio.playLatchClick();
  syncPartListUI();
  modelCtrl.updatePartHighlights(selectedPartId, hoveredPartId);
}

function focusSelectedPart() {
  if (!selectedPartId) return;
  const part = PARTS_DATA.find((p) => p.id === selectedPartId);
  if (!part) return;

  if (typeof part.camera?.recommendedExplode === "number") {
    tweenExplodeTo(part.camera.recommendedExplode, 450);
  }
  const center = modelCtrl.getPartWorldCenter(part.id);
  if (part.camera) {
    const target = center ? center.toArray() : part.camera.target;
    sceneCtrl.tweenCamera(part.camera.pos, target, 650);
  }
  audio.playLatchClick();
}

// Explode slider & smooth preset transitions
function setExplodeImmediate(pct) {
  const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
  explodePct = clamped;
  explodeSlider.value = String(clamped);
  explodeValue.textContent = `${Math.round(clamped)} %`;

  btnAssembled.classList.toggle("active", clamped <= 2);
  btnService.classList.toggle("active", clamped >= 30 && clamped <= 42);
  btnExploded.classList.toggle("active", clamped >= 98);

  modelCtrl.applyExplodeNorm(clamped / 100, selectedPartId);
}

function tweenExplodeTo(targetPct, durationMs = 520) {
  const target = Math.max(0, Math.min(100, Number(targetPct) || 0));
  if (sceneCtrl.prefersReducedMotion || durationMs <= 0) {
    explodeTween = null;
    setExplodeImmediate(target);
    return;
  }
  explodeTween = {
    start: explodePct,
    end: target,
    startTime: performance.now(),
    duration: durationMs,
  };
  sceneCtrl.requestRender();
}

// Camera presets
function applyCameraPreset(presetId) {
  const preset = CAMERA_PRESETS[presetId];
  if (!preset) return;

  document.querySelectorAll("[data-cam]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.cam === presetId);
  });

  if (typeof preset.recommendedExplode === "number") {
    tweenExplodeTo(preset.recommendedExplode, 500);
  }
  sceneCtrl.tweenCamera(preset.pos, preset.target, 680);
  audio.playLatchClick();
}

// Scenario switcher & live telemetry DOM update
function applyScenario(scenarioId, opts = {}) {
  sim.setScenario(scenarioId, opts);
  const activeId = sim.getScenario();

  document.querySelectorAll("[data-scenario]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.scenario === activeId);
  });

  const isFanFault = activeId === "fan_fault";
  fanFaultSub.classList.toggle("hidden", !isFanFault);
  if (isFanFault) {
    const failed = sim.getFailedFanCount();
    document.querySelectorAll("[data-fans]").forEach((b) => {
      b.classList.toggle("active", Number(b.dataset.fans) === failed);
    });
  }

  latestTelemetry = sim.evaluate(performance.now() * 0.001);
  updateTelemetryDom(latestTelemetry);
  modelCtrl.applyLedState(latestTelemetry.ledMaterials);
  audio.updateFanRpm(latestTelemetry.cooling.rpm);
  audio.playLatchClick();
  sceneCtrl.requestRender();
}

function updateTelemetryDom(tel) {
  if (!tel) return;
  telePower.textContent = `${Math.round(tel.power.totalW)} W`;
  telePsu.textContent = `${tel.power.loadSharePct[0]} / ${tel.power.loadSharePct[1]} %`;
  teleTemp.textContent = `${tel.cooling.tempC.toFixed(1)} °C`;
  teleRpm.textContent = `${tel.cooling.rpm.toLocaleString("cs-CZ")} RPM`;

  simSummary.textContent = tel.summary;
  simStatusPill.className = `status-pill status-${tel.severity}`;
  simStatusPill.textContent =
    tel.severity === "critical"
      ? "SHUTDOWN"
      : tel.severity === "warn"
      ? "ALARM"
      : tel.severity === "info"
      ? "ZTP"
      : "OK";
}

// Project 3D Hotspot Pins
function updateHotspotPositions() {
  if (!labelsVisible || !sceneCtrl.camera) return;
  const w = window.innerWidth;
  const h = window.innerHeight;

  PARTS_DATA.forEach((part) => {
    const pin = hotspotButtons.get(part.id);
    if (!pin) return;
    const center = modelCtrl.getPartWorldCenter(part.id);
    if (!center || modelCtrl.isPartHidden(part.id)) {
      pin.style.display = "none";
      return;
    }

    projVec.copy(center).project(sceneCtrl.camera);
    if (projVec.z > 1 || projVec.z < -1) {
      pin.style.display = "none";
      return;
    }

    const x = (projVec.x * 0.5 + 0.5) * w;
    const y = (-projVec.y * 0.5 + 0.5) * h;

    if (x < 12 || x > w - 12 || y < 60 || y > h - 90) {
      pin.style.display = "none";
      return;
    }

    pin.style.display = "inline-flex";
    pin.style.transform = `translate(-50%, -50%) translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
  });
}

// Modals
function openModal(name) {
  closeModals();
  if (name === "gallery") {
    galleryModal.classList.remove("hidden");
  } else if (name === "sp3") {
    sp3Modal.classList.remove("hidden");
  }
  audio.playLatchClick();
}

function closeModals() {
  galleryModal.classList.add("hidden");
  sp3Modal.classList.add("hidden");
  if (turntableVideo && !turntableVideo.paused) {
    turntableVideo.pause();
  }
}

// 3D Pointer Picking (Click + Hover without interfering with OrbitControls drag)
let pointerDownPos = null;

function pickPartAtClient(clientX, clientY) {
  if (!sceneCtrl.camera) return null;
  const rect = canvas.getBoundingClientRect();
  pointerNdc.x = ((clientX - rect.left) / rect.width) * 2 - 1;
  pointerNdc.y = -((clientY - rect.top) / rect.height) * 2 + 1;
  raycaster.setFromCamera(pointerNdc, sceneCtrl.camera);
  const hits = raycaster.intersectObjects(modelCtrl.getAllInteractiveMeshes(), false);
  if (hits.length > 0) {
    return hits[0].object.userData.partId || null;
  }
  return null;
}

canvas.addEventListener("pointerdown", (e) => {
  pointerDownPos = { x: e.clientX, y: e.clientY };
  sceneCtrl.cancelCameraTween();
});

canvas.addEventListener("pointermove", (e) => {
  if (e.buttons !== 0) return;
  const hitId = pickPartAtClient(e.clientX, e.clientY);
  if (hitId !== hoveredPartId) {
    hoveredPartId = hitId;
    canvas.style.cursor = hitId ? "pointer" : "grab";
    modelCtrl.updatePartHighlights(selectedPartId, hoveredPartId);
  }
});

canvas.addEventListener("pointerup", (e) => {
  if (!pointerDownPos) return;
  const dx = e.clientX - pointerDownPos.x;
  const dy = e.clientY - pointerDownPos.y;
  pointerDownPos = null;
  if (Math.hypot(dx, dy) > 6) return;

  const hitId = pickPartAtClient(e.clientX, e.clientY);
  if (hitId) {
    selectPart(hitId, true);
  }
});

// UI Event Listeners
btnSidebarToggle.addEventListener("click", () => setSidebarOpen(!sidebarOpen));
btnSidebarClose.addEventListener("click", () => setSidebarOpen(false));

qualitySelect.addEventListener("change", (e) => {
  sceneCtrl.applyQualityTier(e.target.value);
});

btnAudio.addEventListener("click", () => {
  const muted = audio.toggleMute();
  btnAudio.textContent = muted ? "Zvuk: Vyp" : "Zvuk: Zap";
  btnAudio.classList.toggle("active", !muted);
  btnAudio.setAttribute("aria-pressed", String(!muted));
  if (!muted) {
    audio.updateFanRpm(latestTelemetry.cooling.rpm);
    audio.playLatchClick();
  }
});

btnSp3.addEventListener("click", () => openModal("sp3"));
btnGallery.addEventListener("click", () => openModal("gallery"));

document.querySelectorAll("[data-close-modal]").forEach((el) => {
  el.addEventListener("click", closeModals);
});

document.querySelectorAll("#gallery-modal .tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const tab = btn.dataset.tab;
    document.querySelectorAll("#gallery-modal .tab-btn").forEach((b) => {
      b.classList.toggle("active", b === btn);
    });
    document.querySelectorAll("#gallery-modal .tab-panel").forEach((p) => {
      p.classList.toggle("active", p.dataset.panel === tab);
    });
    if (tab !== "video" && turntableVideo && !turntableVideo.paused) {
      turntableVideo.pause();
    }
  });
});

btnFocusPart.addEventListener("click", focusSelectedPart);
btnTogglePart.addEventListener("click", () => {
  if (selectedPartId) togglePartVisibility(selectedPartId);
});

btnShowAll.addEventListener("click", () => {
  PARTS_DATA.forEach((p) => modelCtrl.setPartVisibility(p.id, true));
  syncPartListUI();
  modelCtrl.updatePartHighlights(selectedPartId, hoveredPartId);
  audio.playLatchClick();
});

document.querySelectorAll("[data-scenario]").forEach((btn) => {
  btn.addEventListener("click", () => applyScenario(btn.dataset.scenario));
});

document.querySelectorAll("[data-fans]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const count = Number(btn.dataset.fans);
    applyScenario("fan_fault", { failedFanCount: count });
  });
});

explodeSlider.addEventListener("input", (e) => {
  explodeTween = null;
  setExplodeImmediate(parseFloat(e.target.value));
});

btnAssembled.addEventListener("click", () => {
  tweenExplodeTo(0, 500);
  audio.playLatchClick();
});
btnService.addEventListener("click", () => {
  tweenExplodeTo(35, 500);
  audio.playLatchClick();
});
btnExploded.addEventListener("click", () => {
  tweenExplodeTo(100, 550);
  audio.playLatchClick();
});

document.querySelectorAll("[data-cam]").forEach((btn) => {
  btn.addEventListener("click", () => applyCameraPreset(btn.dataset.cam));
});

btnLabels.addEventListener("click", () => {
  labelsVisible = !labelsVisible;
  hotspotsLayer.classList.toggle("hidden", !labelsVisible);
  btnLabels.classList.toggle("active", labelsVisible);
  btnLabels.setAttribute("aria-pressed", String(labelsVisible));
  if (labelsVisible) updateHotspotPositions();
});

btnAutorotate.addEventListener("click", () => {
  if (!sceneCtrl.controls) return;
  sceneCtrl.controls.autoRotate = !sceneCtrl.controls.autoRotate;
  btnAutorotate.classList.toggle("active", sceneCtrl.controls.autoRotate);
  btnAutorotate.setAttribute("aria-pressed", String(sceneCtrl.controls.autoRotate));
  sceneCtrl.requestRender();
});

btnReset.addEventListener("click", () => {
  PARTS_DATA.forEach((p) => modelCtrl.setPartVisibility(p.id, true));
  selectPart(null, false);
  if (sceneCtrl.controls) {
    sceneCtrl.controls.autoRotate = false;
    btnAutorotate.classList.remove("active");
    btnAutorotate.setAttribute("aria-pressed", "false");
  }
  tweenExplodeTo(0, 480);
  applyCameraPreset("iso");
  syncPartListUI();
});

window.addEventListener("resize", () => {
  const w = sidebarEl.offsetWidth || 336;
  sceneCtrl.setSidebarCompensation(sidebarOpen, w);
});

window.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeModals();
});

// Initialize UI & Load GLB
renderPortMapTable();
buildPartsAndHotspots();
applyScenario("normal");

modelCtrl.load({
  onProgress: (xhr) => {
    if (xhr.lengthComputable && xhr.total > 0) {
      const pct = Math.min(100, Math.round((xhr.loaded / xhr.total) * 100));
      progressFill.style.width = `${pct}%`;
      progressText.textContent = `${pct} %`;
    }
  },
  onLoaded: () => {
    progressFill.style.width = "100%";
    progressText.textContent = "100 %";
    loadingOverlay.classList.add("done");
    applyCameraPreset("iso");
    updateHotspotPositions();
    sceneCtrl.requestRender();
  },
  onError: (err) => {
    console.error("Failed to load PA-3410 GLB:", err);
    progressText.textContent = "Model ./assets/paloalto_pa3410.glb zatím není dostupný.";
    setTimeout(() => loadingOverlay.classList.add("done"), 1400);
  },
});

// Main Render & Simulation Loop
sceneCtrl.startLoop({
  onTick: (_dt, nowMs) => {
    let active = false;

    if (explodeTween) {
      const t = Math.min(1, (nowMs - explodeTween.startTime) / explodeTween.duration);
      const ease = 1 - Math.pow(1 - t, 3);
      const val = explodeTween.start + (explodeTween.end - explodeTween.start) * ease;
      setExplodeImmediate(val);
      if (t >= 1) explodeTween = null;
      active = true;
    }

    const timeSec = nowMs * 0.001;
    latestTelemetry = sim.evaluate(timeSec);
    modelCtrl.applyLedState(latestTelemetry.ledMaterials);
    modelCtrl.pulseSelectionRing(timeSec);

    if (nowMs - lastTelemetryDomMs >= 250) {
      updateTelemetryDom(latestTelemetry);
      audio.updateFanRpm(latestTelemetry.cooling.rpm);
      lastTelemetryDomMs = nowMs;
    }

    if (labelsVisible) {
      updateHotspotPositions();
    }

    return active;
  },
});

// Expose Playwright QA Hook
window.__PA3410_QA__ = {
  get dpr() {
    return sceneCtrl.getPixelRatio();
  },
  get maxAnisotropy() {
    return modelCtrl.getAppliedMaxAnisotropy();
  },
  get viewOffsetActive() {
    return sceneCtrl.isViewOffsetActive();
  },
  get loadedNodes() {
    return [...modelCtrl.loadedNodes];
  },
  get selectedPartId() {
    return selectedPartId;
  },
  get explodePct() {
    return explodePct;
  },
  get scenario() {
    return sim.getScenario();
  },
  get quality() {
    return sceneCtrl.getQualityTier();
  },
  get audioMuted() {
    return audio.isMuted();
  },
  get sidebarOpen() {
    return sidebarOpen;
  },
  get telemetry() {
    return latestTelemetry;
  },
  setPreset(presetId) {
    applyCameraPreset(presetId);
    return presetId;
  },
  setExplode(pct) {
    explodeTween = null;
    setExplodeImmediate(pct);
    return explodePct;
  },
  setScenario(id, opts) {
    applyScenario(id, opts);
    return sim.getScenario();
  },
  selectPart(id) {
    selectPart(id, false);
    return selectedPartId;
  },
  setQuality(tier) {
    return sceneCtrl.applyQualityTier(tier);
  },
  setSidebarOpen(open) {
    setSidebarOpen(open);
    return sidebarOpen;
  },
  openModal(name) {
    openModal(name);
  },
  closeModals() {
    closeModals();
  },
};
