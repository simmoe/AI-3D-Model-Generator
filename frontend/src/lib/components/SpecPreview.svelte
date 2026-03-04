<script lang="ts">
  import { onMount, onDestroy } from 'svelte'
  import * as THREE from 'three'
  // @ts-ignore
  import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'

  // Del-specifikation med dimensioner
  export let width = 60
  export let depth = 60
  export let height = 30

  // Komponenter der skal vises indeni (id + dimensioner)
  export let components: { name: string; width: number; depth: number; height: number }[] = []

  export let viewHeight = 250

  let container: HTMLDivElement
  let renderer: THREE.WebGLRenderer
  let scene: THREE.Scene
  let camera: THREE.PerspectiveCamera
  let controls: OrbitControls
  let animId: number

  // Farver til komponenter
  const compColors = [0x6366f1, 0x22c55e, 0xf59e0b, 0xef4444, 0x06b6d4, 0xa855f7]

  onMount(() => {
    initScene()
    buildPreview()
  })

  onDestroy(() => {
    cancelAnimationFrame(animId)
    renderer?.dispose()
    controls?.dispose()
  })

  $: if (renderer && scene) {
    clearObjects()
    buildPreview()
  }

  function initScene() {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    renderer.setSize(container.clientWidth, viewHeight)
    renderer.outputColorSpace = THREE.SRGBColorSpace
    container.appendChild(renderer.domElement)

    scene = new THREE.Scene()
    scene.background = new THREE.Color(0x1a1d27)

    // Grid (skaleret til mm -> visuelle enheder)
    const gridSize = Math.max(width, depth) * 1.5 / 10
    const grid = new THREE.GridHelper(gridSize, 10, 0x2e3148, 0x2e3148)
    scene.add(grid)

    // Lights
    const ambient = new THREE.AmbientLight(0xffffff, 1.2)
    scene.add(ambient)
    const dirLight = new THREE.DirectionalLight(0xffffff, 2.0)
    dirLight.position.set(5, 8, 5)
    scene.add(dirLight)
    const fillLight = new THREE.DirectionalLight(0xffffff, 0.8)
    fillLight.position.set(-3, 2, -4)
    scene.add(fillLight)

    // Kamera
    const maxDim = Math.max(width, depth, height) / 10
    camera = new THREE.PerspectiveCamera(45, container.clientWidth / viewHeight, 0.01, 200)
    camera.position.set(maxDim * 1.2, maxDim * 1.0, maxDim * 1.5)

    controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controls.dampingFactor = 0.08
    controls.autoRotate = true
    controls.autoRotateSpeed = 1.5
    controls.target.set(0, (height / 10) / 2, 0)

    animate()
  }

  function animate() {
    animId = requestAnimationFrame(animate)
    controls?.update()
    renderer?.render(scene, camera)
  }

  function clearObjects() {
    // Fjern alt undtagen grid og lyskilder
    const toRemove: THREE.Object3D[] = []
    scene.traverse(obj => {
      if (obj instanceof THREE.Mesh) toRemove.push(obj)
      if (obj instanceof THREE.LineSegments) toRemove.push(obj)
    })
    toRemove.forEach(obj => {
      scene.remove(obj)
      if ((obj as THREE.Mesh).geometry) (obj as THREE.Mesh).geometry.dispose()
    })
  }

  function buildPreview() {
    // Konverter mm til scene-enheder (1 enhed = 10mm)
    const s = 1 / 10
    const w = width * s
    const d = depth * s
    const h = height * s

    // Ydre kasse — wireframe + semi-transparent
    const outerGeo = new THREE.BoxGeometry(w, h, d)

    // Semi-transparent fyld
    const outerMat = new THREE.MeshPhysicalMaterial({
      color: 0x6366f1,
      transparent: true,
      opacity: 0.08,
      roughness: 0.5,
      side: THREE.DoubleSide,
      depthWrite: false
    })
    const outerMesh = new THREE.Mesh(outerGeo, outerMat)
    outerMesh.position.set(0, h / 2, 0)
    scene.add(outerMesh)

    // Wireframe kant
    const edgesGeo = new THREE.EdgesGeometry(outerGeo)
    const edgesMat = new THREE.LineBasicMaterial({ color: 0x6366f1, linewidth: 1 })
    const edges = new THREE.LineSegments(edgesGeo, edgesMat)
    edges.position.copy(outerMesh.position)
    scene.add(edges)

    // Vaegtykkelse-illustration (indre hulrum)
    const wallT = 2 * s // 2mm vaeg
    if (w > wallT * 4 && d > wallT * 4 && h > wallT * 4) {
      const innerGeo = new THREE.BoxGeometry(w - wallT * 2, h - wallT, d - wallT * 2)
      const innerEdges = new THREE.EdgesGeometry(innerGeo)
      const innerEdgesMat = new THREE.LineBasicMaterial({ color: 0x4a4e6a, linewidth: 1 })
      const innerLines = new THREE.LineSegments(innerEdges, innerEdgesMat)
      innerLines.position.set(0, h / 2 + wallT / 2, 0)
      scene.add(innerLines)
    }

    // Komponenter som farvede bokse indeni
    if (components.length > 0) {
      // Enkel layout: stabl dem vertikalt fra bunden
      let yOffset = wallT * 10 + 1 // Start over bunden (i mm)
      components.forEach((comp, i) => {
        const cw = comp.width * s
        const cd = comp.depth * s
        const ch = comp.height * s

        const cGeo = new THREE.BoxGeometry(cw, ch, cd)
        const color = compColors[i % compColors.length]
        const cMat = new THREE.MeshPhysicalMaterial({
          color,
          transparent: true,
          opacity: 0.6,
          roughness: 0.3
        })
        const cMesh = new THREE.Mesh(cGeo, cMat)
        const yPos = (yOffset * s) + ch / 2
        cMesh.position.set(0, yPos, 0)
        scene.add(cMesh)

        // Wireframe for komponent
        const cEdges = new THREE.EdgesGeometry(cGeo)
        const cEdgesMat = new THREE.LineBasicMaterial({ color, linewidth: 1 })
        const cLines = new THREE.LineSegments(cEdges, cEdgesMat)
        cLines.position.copy(cMesh.position)
        scene.add(cLines)

        yOffset += comp.height + 2 // 2mm mellemrum
      })
    }

    // Opdater kamera target
    controls.target.set(0, h / 2, 0)
    controls.update()
  }
</script>

<div class="spec-preview" bind:this={container} style="height: {viewHeight}px">
</div>

<style>
  .spec-preview {
    width: 100%;
    border-radius: 8px;
    overflow: hidden;
    background: var(--bg);
  }
</style>
