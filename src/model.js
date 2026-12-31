// GLB Model Loader (KTX2Loader + MeshoptDecoder), 12-Node Registry,
// Max Anisotropy + LinearMipmapLinearFilter, Frame 1..60 @ 24fps AnimationMixer,
// Non-Destructive Selection (emissive <= 0.24 + glowing ring) & 8-Material PBR LED Updates

import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { KTX2Loader } from "three/addons/loaders/KTX2Loader.js";
import { MeshoptDecoder } from "three/addons/libs/meshopt_decoder.module.js";
import { PARTS_DATA, LED_MATERIALS } from "../hardware_data.js";

const GLB_URL = "./assets/paloalto_pa3410.glb?v=2";
const BASIS_TRANSCODER_PATH =
  "https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/libs/basis/";

// Frame 1..60 @ 24fps from docs/spec.json
const DEFAULT_ANIM_START = 1 / 24;
const DEFAULT_ANIM_END = 60 / 24;
export const SERVICE_EXPLODE_PCT = Math.round(((22 - 1) / (60 - 1)) * 100); // 36% (~35%)

const TEXTURE_SLOTS = [
  "map",
  "normalMap",
  "roughnessMap",
  "metalnessMap",
  "emissiveMap",
  "aoMap",
];

function collectOwnMeshes(node, allPartIds) {
  const result = [];
  if (node.isMesh) result.push(node);
  node.children.forEach((child) => {
    if (allPartIds.has(child.name)) return;
    result.push(...collectOwnMeshes(child, allPartIds));
  });
  return result;
}

export function getWorldBox(obj) {
  const box = new THREE.Box3();
  if (!obj) return box;
  obj.updateWorldMatrix(true, true);
  box.setFromObject(obj);
  return box;
}

export function createModelController({ renderer, scene, requestRender }) {
  let rootModel = null;
  let mixer = null;
  let animActions = [];
  let animStart = DEFAULT_ANIM_START;
  let animEnd = DEFAULT_ANIM_END;
  let appliedMaxAnisotropy = 1;
  let currentExplodeNorm = 0;

  const partNodes = new Map();
  const partMeshes = new Map();
  const partHidden = new Map();
  const loadedNodes = [];
  const originalEmissive = new WeakMap();

  // Map<ledMaterialName, Array<THREE.Material>>
  const ledMaterials = new Map(LED_MATERIALS.map((n) => [n, []]));
  const ledMatSet = new WeakSet();

  PARTS_DATA.forEach((p) => partHidden.set(p.id, false));

  // Subtle glowing selection ring positioned under the selected part
  let selectionRing = null;
  if (scene) {
    const ringGeo = new THREE.RingGeometry(0.86, 1.0, 64);
    ringGeo.rotateX(-Math.PI / 2);
    const ringMat = new THREE.MeshBasicMaterial({
      color: 0x38bdf8,
      transparent: true,
      opacity: 0.72,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    selectionRing = new THREE.Mesh(ringGeo, ringMat);
    selectionRing.visible = false;
    selectionRing.renderOrder = 2;
    scene.add(selectionRing);
  }

  // Non-destructive highlight: NEVER overwrite material.color (PBR albedo), emissive intensity <= 0.24
  function applyMeshEmissive(mesh, hexColor, intensity) {
    const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    const safeIntensity = Math.min(0.24, Math.max(0, intensity || 0));
    mats.forEach((m) => {
      if (!m || !("emissive" in m) || ledMatSet.has(m)) return;
      if (!originalEmissive.has(m)) {
        originalEmissive.set(m, {
          color: m.emissive.clone(),
          intensity: m.emissiveIntensity ?? 1,
        });
      }
      const orig = originalEmissive.get(m);
      if (hexColor === null) {
        m.emissive.copy(orig.color);
        m.emissiveIntensity = orig.intensity;
      } else {
        m.emissive.setHex(hexColor);
        m.emissiveIntensity = safeIntensity;
      }
    });
  }

  function updateSelectionRing(selectedPartId) {
    if (!selectionRing) return;
    if (!selectedPartId || partHidden.get(selectedPartId)) {
      selectionRing.visible = false;
      return;
    }
    const node = partNodes.get(selectedPartId);
    if (!node) {
      selectionRing.visible = false;
      return;
    }
    const box = getWorldBox(node);
    if (box.isEmpty()) {
      selectionRing.visible = false;
      return;
    }
    const center = new THREE.Vector3();
    const size = new THREE.Vector3();
    box.getCenter(center);
    box.getSize(size);

    const rx = Math.max(0.032, size.x * 0.56);
    const rz = Math.max(0.032, size.z * 0.56);
    selectionRing.position.set(center.x, box.min.y - 0.002, center.z);
    selectionRing.scale.set(rx, 1, rz);
    selectionRing.visible = true;
  }

  function updatePartHighlights(selectedPartId, hoveredPartId) {
    PARTS_DATA.forEach((part) => {
      const meshes = partMeshes.get(part.id) || [];
      const isSelected = part.id === selectedPartId;
      const isHovered = !isSelected && part.id === hoveredPartId;
      meshes.forEach((m) => {
        if (isSelected) {
          applyMeshEmissive(m, 0xfa582d, 0.2); // <= 0.24 Palo Alto coral accent
        } else if (isHovered) {
          applyMeshEmissive(m, 0x38bdf8, 0.11); // <= 0.24 crisp cyan hover
        } else {
          applyMeshEmissive(m, null, 0);
        }
      });
    });
    updateSelectionRing(selectedPartId);
    if (requestRender) requestRender();
  }

  function pulseSelectionRing(timeSec) {
    if (!selectionRing || !selectionRing.visible) return;
    selectionRing.material.opacity = 0.52 + 0.24 * (0.5 + 0.5 * Math.sin(timeSec * 3.4));
  }

  function applyExplodeNorm(value01, selectedPartId = null) {
    const clamped = THREE.MathUtils.clamp(value01, 0, 1);
    currentExplodeNorm = clamped;
    if (mixer && animActions.length > 0) {
      const t = THREE.MathUtils.lerp(animStart, animEnd, clamped);
      for (const action of animActions) {
        const clipDuration = action.getClip().duration;
        action.enabled = true;
        action.paused = true;
        action.time = THREE.MathUtils.clamp(t, 0, Math.max(0, clipDuration - 1e-4));
      }
      mixer.update(0);
      if (rootModel) {
        rootModel.updateMatrixWorld(true);
      }
    }
    if (selectedPartId) {
      updateSelectionRing(selectedPartId);
    }
    if (requestRender) requestRender();
    return clamped;
  }

  function getPartWorldCenter(partId) {
    const node = partNodes.get(partId);
    if (!node) return null;
    const box = getWorldBox(node);
    if (box.isEmpty()) return null;
    const c = new THREE.Vector3();
    box.getCenter(c);
    return c;
  }

  function setPartVisibility(partId, visible) {
    partHidden.set(partId, !visible);
    const meshes = partMeshes.get(partId) || [];
    meshes.forEach((m) => {
      m.visible = visible;
    });
    if (!visible && selectionRing && selectionRing.visible) {
      selectionRing.visible = false;
    }
    if (requestRender) requestRender();
  }

  function isPartHidden(partId) {
    return Boolean(partHidden.get(partId));
  }

  function applyLedState(ledMaterialMap) {
    if (!ledMaterialMap) return;
    for (const [matName, cfg] of Object.entries(ledMaterialMap)) {
      const mats = ledMaterials.get(matName);
      if (!mats || mats.length === 0) continue;
      for (const m of mats) {
        if ("emissive" in m) {
          m.emissive.setHex(cfg.hex);
          m.emissiveIntensity = cfg.intensity;
        }
      }
    }
  }

  function getAllInteractiveMeshes() {
    const list = [];
    for (const [partId, meshes] of partMeshes.entries()) {
      if (partHidden.get(partId)) continue;
      for (const m of meshes) {
        if (m.visible) list.push(m);
      }
    }
    return list;
  }

  function load({ onProgress, onLoaded, onError }) {
    if (!renderer || !scene) return;

    const ktx2Loader = new KTX2Loader();
    ktx2Loader.setTranscoderPath(BASIS_TRANSCODER_PATH);
    ktx2Loader.detectSupport(renderer);

    const gltfLoader = new GLTFLoader();
    gltfLoader.setKTX2Loader(ktx2Loader);
    gltfLoader.setMeshoptDecoder(MeshoptDecoder);

    gltfLoader.load(
      GLB_URL,
      (gltf) => {
        rootModel = gltf.scene;
        scene.add(rootModel);

        // Enforce hardware max anisotropy + crisp LinearMipmapLinearFilter on ALL loaded textures
        appliedMaxAnisotropy = renderer.capabilities.getMaxAnisotropy();

        rootModel.traverse((obj) => {
          if (!obj.isMesh) return;
          obj.castShadow = true;
          obj.receiveShadow = true;

          const cloneAndRegister = (mat) => {
            if (!mat) return mat;
            const origName = mat.name || "";
            const cloned = mat.clone();

            for (const slot of TEXTURE_SLOTS) {
              const tex = cloned[slot];
              if (tex) {
                tex.anisotropy = appliedMaxAnisotropy;
                tex.minFilter = THREE.LinearMipmapLinearFilter;
                tex.magFilter = THREE.LinearFilter;
                tex.needsUpdate = true;
              }
            }

            if (ledMaterials.has(origName)) {
              ledMaterials.get(origName).push(cloned);
              ledMatSet.add(cloned);
            }
            return cloned;
          };

          if (Array.isArray(obj.material)) {
            obj.material = obj.material.map(cloneAndRegister);
          } else if (obj.material) {
            obj.material = cloneAndRegister(obj.material);
          }
        });

        rootModel.updateMatrixWorld(true);

        // Map all 12 canonical PARTS_DATA GLB nodes
        const allPartIds = new Set(PARTS_DATA.map((p) => p.id));
        PARTS_DATA.forEach((part) => {
          const node = rootModel.getObjectByName(part.id);
          if (node) {
            partNodes.set(part.id, node);
            loadedNodes.push(part.id);
            const ownMeshes = collectOwnMeshes(node, allPartIds);
            partMeshes.set(part.id, ownMeshes);
            ownMeshes.forEach((m) => {
              m.userData.partId = part.id;
            });
          }
        });

        // Configure AnimationMixer across Frame 1..60 @ 24fps
        if (gltf.animations && gltf.animations.length > 0) {
          mixer = new THREE.AnimationMixer(rootModel);
          let minT = Infinity;
          let maxT = -Infinity;

          animActions = gltf.animations.map((clip) => {
            clip.tracks.forEach((tr) => {
              if (tr.times && tr.times.length > 0) {
                minT = Math.min(minT, tr.times[0]);
                maxT = Math.max(maxT, tr.times[tr.times.length - 1]);
              }
            });
            const action = mixer.clipAction(clip);
            action.setLoop(THREE.LoopOnce, 1);
            action.clampWhenFinished = true;
            action.enabled = true;
            action.paused = true;
            action.play();
            return action;
          });

          if (Number.isFinite(minT) && Number.isFinite(maxT) && maxT > minT) {
            animStart = minT;
            animEnd = maxT;
          }
        }

        // Start in assembled state (0%)
        applyExplodeNorm(0.0);

        ktx2Loader.dispose();
        if (onLoaded) {
          onLoaded({
            rootModel,
            loadedNodes: [...loadedNodes],
            appliedMaxAnisotropy,
            ledCounts: Object.fromEntries(
              Array.from(ledMaterials.entries()).map(([k, v]) => [k, v.length])
            ),
          });
        }
      },
      (xhr) => {
        if (onProgress) onProgress(xhr);
      },
      (err) => {
        ktx2Loader.dispose();
        if (onError) onError(err);
      }
    );
  }

  return {
    load,
    getRootModel: () => rootModel,
    getAppliedMaxAnisotropy: () => appliedMaxAnisotropy,
    getExplodeNorm: () => currentExplodeNorm,
    partNodes,
    partMeshes,
    loadedNodes,
    applyExplodeNorm,
    updatePartHighlights,
    updateSelectionRing,
    pulseSelectionRing,
    getPartWorldCenter,
    setPartVisibility,
    isPartHidden,
    applyLedState,
    getAllInteractiveMeshes,
  };
}
