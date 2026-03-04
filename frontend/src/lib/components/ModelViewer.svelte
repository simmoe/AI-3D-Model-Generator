<script lang="ts">
  import { onMount, onDestroy } from 'svelte';
  import * as THREE from 'three';
  // @ts-ignore – three/examples/jsm is not included in older TS paths
  import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
  // @ts-ignore
  import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
  // @ts-ignore
  import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js';
  // @ts-ignore
  import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js';
  // @ts-ignore
  import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

  export let modelUrl: string | null = null;
  export let height = 380;

  let container: HTMLDivElement;
  let renderer: THREE.WebGLRenderer;
  let scene: THREE.Scene;
  let camera: THREE.PerspectiveCamera;
  let controls: OrbitControls;
  let animId: number;
  let currentObject: THREE.Object3D | null = null;
  let loading = false;
  let error = '';

  onMount(() => {
    initScene();
    if (modelUrl) loadModel(modelUrl);
  });

  onDestroy(() => {
    cancelAnimationFrame(animId);
    renderer?.dispose();
    controls?.dispose();
  });

  $: if (modelUrl && renderer) {
    loadModel(modelUrl);
  }

  function initScene() {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(container.clientWidth, height);
    renderer.shadowMap.enabled = true;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    // Tone mapping — afgørende for at PBR GLB-materialer ser korrekte ud
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.8;
    container.appendChild(renderer.domElement);

    scene = new THREE.Scene();
    scene.background = new THREE.Color(0x1a1d27);

    // Environment map (RoomEnvironment) — giver korrekt IBL-belysning til GLB PBR-materialer
    const pmrem = new THREE.PMREMGenerator(renderer);
    pmrem.compileEquirectangularShader();
    scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;

    // Grid helper
    const grid = new THREE.GridHelper(10, 20, 0x2e3148, 0x2e3148);
    scene.add(grid);

    // Lights — stærkere for at supplere environment map
    const ambient = new THREE.AmbientLight(0xffffff, 1.5);
    scene.add(ambient);
    const dirLight = new THREE.DirectionalLight(0xffffff, 2.5);
    dirLight.position.set(5, 8, 5);
    dirLight.castShadow = true;
    scene.add(dirLight);
    const fillLight = new THREE.DirectionalLight(0xffffff, 1.0);
    fillLight.position.set(-5, 3, -3);
    scene.add(fillLight);
    const backLight = new THREE.DirectionalLight(0xffffff, 0.6);
    backLight.position.set(0, -2, -5);
    scene.add(backLight);

    camera = new THREE.PerspectiveCamera(45, container.clientWidth / height, 0.01, 100);
    camera.position.set(0, 2, 4);

    controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.autoRotate = true;
    controls.autoRotateSpeed = 1.2;

    animate();

    window.addEventListener('resize', onResize);
  }

  function animate() {
    animId = requestAnimationFrame(animate);
    controls?.update();
    renderer?.render(scene, camera);
  }

  function onResize() {
    if (!container || !renderer) return;
    camera.aspect = container.clientWidth / height;
    camera.updateProjectionMatrix();
    renderer.setSize(container.clientWidth, height);
  }

  function loadModel(url: string) {
    loading = true;
    error = '';

    if (currentObject) {
      scene.remove(currentObject);
      currentObject = null;
    }

    const isGlb = url.match(/\.(glb|gltf)/i);
    const isStl = url.match(/\.stl/i);

    const onLoad = (obj: THREE.Object3D) => {
      // Fjern meshes med NaN-positions (kan komme fra repareret OBJ)
      obj.traverse((child: any) => {
        if (child instanceof THREE.Mesh && child.geometry) {
          const pos = child.geometry.attributes.position;
          if (pos) {
            let hasNaN = false;
            for (let i = 0; i < pos.array.length; i++) {
              if (isNaN(pos.array[i])) { hasNaN = true; break; }
            }
            if (hasNaN) {
              child.visible = false;
              child.geometry = new THREE.BufferGeometry(); // tom, ingen NaN
            }
          }
        }
      });

      // Auto-center and scale
      const box = new THREE.Box3();
      obj.traverse((child: any) => {
        if (child instanceof THREE.Mesh && child.visible && child.geometry.attributes.position) {
          box.expandByObject(child);
        }
      });

      if (box.isEmpty()) {
        error = 'Modellen indeholder ingen gyldige vertices';
        loading = false;
        return;
      }

      const size = box.getSize(new THREE.Vector3());
      const center = box.getCenter(new THREE.Vector3());
      const maxDim = Math.max(size.x, size.y, size.z);
      const scale = 2 / maxDim;
      obj.scale.setScalar(scale);
      obj.position.sub(center.multiplyScalar(scale));
      obj.position.y += size.y * scale * 0.5;

      scene.add(obj);
      currentObject = obj;
      loading = false;
      controls.autoRotate = true;
    };

    if (isStl) {
      new STLLoader().load(
        url,
        (geometry: THREE.BufferGeometry) => {
          const material = new THREE.MeshStandardMaterial({
            color: 0xd1d5db,
            roughness: 0.45,
            metalness: 0.1
          });
          const mesh = new THREE.Mesh(geometry, material);
          const group = new THREE.Group();
          group.add(mesh);
          onLoad(group);
        },
        undefined,
        (e: any) => { error = String(e); loading = false; }
      );
    } else if (isGlb) {
      new GLTFLoader().load(
        url,
        (gltf: any) => {
          const obj = gltf.scene;
          // Fallback: erstat ikke-PBR / sorte materialer med grå MeshStandardMaterial
          obj.traverse((child: any) => {
            if (child instanceof THREE.Mesh) {
              const mats = Array.isArray(child.material) ? child.material : [child.material];
              const needsFallback = mats.every(
                (m: any) =>
                  !m ||
                  m instanceof THREE.MeshBasicMaterial ||
                  (m.color && m.color.r === 0 && m.color.g === 0 && m.color.b === 0 && !m.map)
              );
              if (needsFallback) {
                child.material = new THREE.MeshStandardMaterial({
                  color: 0xd1d5db,
                  roughness: 0.55,
                  metalness: 0.05
                });
              }
            }
          });
          onLoad(obj);
        },
        undefined,
        (e: any) => { error = String(e); loading = false; }
      );
    } else {
      new OBJLoader().load(
        url,
        (obj: THREE.Object3D) => {
          // Apply a default material so OBJ looks decent
          obj.traverse((child) => {
            if (child instanceof THREE.Mesh) {
              child.material = new THREE.MeshStandardMaterial({
                color: 0x9ca3af,
                roughness: 0.6,
                metalness: 0.2
              });
            }
          });
          onLoad(obj);
        },
        undefined,
        (e: any) => { error = String(e); loading = false; }
      );
    }
  }
</script>

<div class="viewer-wrap">
  <div bind:this={container} class="viewer-container" style="height:{height}px">
    {#if !modelUrl}
      <div class="placeholder">
        <span>3D model vises her</span>
      </div>
    {/if}
    {#if loading}
      <div class="overlay"><div class="spinner"></div><span>Indlæser model…</span></div>
    {/if}
    {#if error}
      <div class="overlay error">Fejl: {error}</div>
    {/if}
  </div>
  {#if modelUrl}
    <p class="hint">Træk for at rotere · Scroll for at zoome · Højreklik for at panorere</p>
  {/if}
</div>

<style>
  .viewer-wrap { width: 100%; }
  .viewer-container {
    position: relative;
    width: 100%;
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    overflow: hidden;
  }
  .placeholder, .overlay {
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 12px;
    color: var(--text-muted);
    font-size: 14px;
    pointer-events: none;
  }
  .overlay {
    background: rgba(15,17,23,0.7);
    backdrop-filter: blur(4px);
    z-index: 5;
  }
  .overlay.error { color: var(--error); }
  .hint {
    text-align: center;
    font-size: 11px;
    color: var(--text-muted);
    margin-top: 6px;
  }
</style>
