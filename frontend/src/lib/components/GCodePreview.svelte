<script lang="ts">
  import { onMount, onDestroy } from 'svelte';

  export let gcodeUrl: string;

  let canvas: HTMLCanvasElement;
  let loading = true;
  let error = '';
  let preview: any;
  let currentLayer = 0;
  let totalLayers = 0;

  onMount(async () => {
    if (gcodeUrl) await initPreview();
  });

  onDestroy(() => {
    preview?.dispose?.();
  });

  $: if (gcodeUrl && canvas && !loading) {
    initPreview();
  }

  async function initPreview() {
    loading = true;
    error = '';
    try {
      const { WebGLPreview } = await import('gcode-preview');
      const res = await fetch(gcodeUrl);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const gcodeText = await res.text();

      preview?.dispose?.();
      preview = new WebGLPreview({
        canvas,
        backgroundColor: '#1a1d27',
        buildVolume: { x: 250, y: 210, z: 210 },
      });

      await preview.processGCode(gcodeText);
      totalLayers = preview.maxLayer ?? preview.layers?.length ?? 0;
      currentLayer = totalLayers;
      if (totalLayers > 0) preview.endLayer = totalLayers;
      preview.render();
      loading = false;
    } catch (e: any) {
      error = e.message;
      loading = false;
    }
  }

  function setLayer(val: number) {
    currentLayer = val;
    if (preview) {
      preview.endLayer = val;
      preview.render();
    }
  }
</script>

<div class="gcode-wrap">
  {#if loading}
    <div class="overlay"><div class="spinner"></div><span>Indlæser G-code preview…</span></div>
  {:else if error}
    <div class="overlay error"><span>Fejl: {error}</span></div>
  {/if}

  <canvas bind:this={canvas} class="gcode-canvas" width="800" height="500"></canvas>

  {#if !loading && !error && totalLayers > 0}
    <div class="layer-ctrl">
      <span class="layer-label">Lag: {currentLayer} / {totalLayers}</span>
      <input
        type="range"
        min="1"
        max={totalLayers}
        step="1"
        value={currentLayer}
        on:input={(e) => setLayer(parseInt(e.currentTarget.value))}
        class="layer-slider"
      />
    </div>
  {/if}
</div>

<style>
  .gcode-wrap {
    position: relative;
    width: 100%;
    background: #1a1d27;
    border-radius: var(--radius, 8px);
    overflow: hidden;
  }
  .gcode-canvas {
    width: 100%;
    height: 500px;
    display: block;
  }
  .overlay {
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 12px;
    background: rgba(26,29,39,0.85);
    color: var(--text, #fff);
    font-size: 14px;
    z-index: 2;
  }
  .overlay.error { color: #f87171; }
  .layer-ctrl {
    padding: 10px 16px;
    display: flex;
    align-items: center;
    gap: 12px;
    background: rgba(0,0,0,0.4);
  }
  .layer-label { font-size: 13px; color: #9ca3af; min-width: 110px; }
  .layer-slider {
    flex: 1;
    accent-color: var(--accent, #6366f1);
    cursor: pointer;
  }

  .spinner {
    width: 24px; height: 24px;
    border: 3px solid rgba(255,255,255,0.2);
    border-top-color: var(--accent, #6366f1);
    border-radius: 50%;
    animation: spin 0.8s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }
</style>
