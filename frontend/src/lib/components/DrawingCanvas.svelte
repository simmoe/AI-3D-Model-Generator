<script lang="ts">
  import { onMount, createEventDispatcher } from 'svelte';

  export let width = 600;
  export let height = 450;

  const dispatch = createEventDispatcher<{ change: string }>();

  let canvas: HTMLCanvasElement;
  let ctx: CanvasRenderingContext2D;
  let painting = false;
  let tool: 'pen' | 'eraser' = 'pen';
  let color = '#e2e8f0';
  let lineWidth = 4;
  let lastX = 0;
  let lastY = 0;

  onMount(() => {
    ctx = canvas.getContext('2d')!;
    ctx.fillStyle = '#1a1d27';
    ctx.fillRect(0, 0, width, height);
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
  });

  function getPos(e: MouseEvent | TouchEvent) {
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    if (e instanceof TouchEvent) {
      const t = e.touches[0];
      return { x: (t.clientX - rect.left) * scaleX, y: (t.clientY - rect.top) * scaleY };
    }
    return { x: (e.clientX - rect.left) * scaleX, y: (e.clientY - rect.top) * scaleY };
  }

  function startDraw(e: MouseEvent | TouchEvent) {
    e.preventDefault();
    painting = true;
    const { x, y } = getPos(e);
    lastX = x; lastY = y;
  }

  function draw(e: MouseEvent | TouchEvent) {
    e.preventDefault();
    if (!painting) return;
    const { x, y } = getPos(e);

    ctx.globalCompositeOperation = tool === 'eraser' ? 'destination-out' : 'source-over';
    ctx.strokeStyle = color;
    ctx.lineWidth = tool === 'eraser' ? lineWidth * 4 : lineWidth;
    ctx.beginPath();
    ctx.moveTo(lastX, lastY);
    ctx.lineTo(x, y);
    ctx.stroke();

    lastX = x; lastY = y;
  }

  function stopDraw() {
    if (painting) {
      painting = false;
      dispatch('change', canvas.toDataURL('image/png'));
    }
  }

  export function getDataUrl(): string {
    return canvas.toDataURL('image/png');
  }

  function clearCanvas() {
    ctx.globalCompositeOperation = 'source-over';
    ctx.fillStyle = '#1a1d27';
    ctx.fillRect(0, 0, width, height);
    dispatch('change', canvas.toDataURL('image/png'));
  }
</script>

<div class="canvas-wrap">
  <div class="toolbar">
    <button class="tool-btn" class:active={tool === 'pen'} on:click={() => tool = 'pen'} title="Pen">
      Pen
    </button>
    <button class="tool-btn" class:active={tool === 'eraser'} on:click={() => tool = 'eraser'} title="Viskelæder">
      ◻
    </button>
    <div class="divider"></div>
    <label class="color-picker" title="Farve">
      <input type="color" bind:value={color} />
      <span class="color-preview" style="background:{color}"></span>
    </label>
    <div class="divider"></div>
    <label class="size-label">
      <span>Størrelse</span>
      <input type="range" min="1" max="20" bind:value={lineWidth} />
      <span class="size-val">{lineWidth}px</span>
    </label>
    <div class="divider"></div>
    <button class="tool-btn danger" on:click={clearCanvas} title="Ryd alt">Ryd</button>
  </div>

  <canvas
    bind:this={canvas}
    {width}
    {height}
    class="drawing-canvas"
    style="cursor: {tool === 'eraser' ? 'cell' : 'crosshair'}"
    on:mousedown={startDraw}
    on:mousemove={draw}
    on:mouseup={stopDraw}
    on:mouseleave={stopDraw}
    on:touchstart={startDraw}
    on:touchmove={draw}
    on:touchend={stopDraw}
  ></canvas>
</div>

<style>
  .canvas-wrap {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 8px;
  }
  .toolbar {
    display: flex;
    align-items: center;
    gap: 6px;
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 6px 10px;
    flex-wrap: wrap;
  }
  .tool-btn {
    background: none;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 16px;
    cursor: pointer;
    color: var(--text);
    transition: all 0.15s;
  }
  .tool-btn:hover { background: var(--border); }
  .tool-btn.active { background: var(--accent-dim); border-color: var(--accent); }
  .tool-btn.danger:hover { background: rgba(239,68,68,0.15); }
  .divider { width: 1px; height: 24px; background: var(--border); margin: 0 2px; }
  .color-picker {
    display: flex;
    align-items: center;
    cursor: pointer;
    gap: 4px;
  }
  .color-picker input { display: none; }
  .color-preview {
    width: 24px; height: 24px;
    border-radius: 50%;
    border: 2px solid var(--border);
    display: block;
    cursor: pointer;
  }
  .size-label {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--text-muted);
  }
  .size-label input { width: 80px; accent-color: var(--accent); }
  .size-val { font-size: 11px; color: var(--text-muted); min-width: 28px; }
  .drawing-canvas {
    border: 1px solid var(--border);
    border-radius: var(--radius);
    display: block;
    touch-action: none;
    max-width: 100%;
  }
</style>
