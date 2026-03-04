<script lang="ts">
  import { wizard } from '$lib/stores/wizard';
  import DrawingCanvas from '$lib/components/DrawingCanvas.svelte';

  let mode: 'draw' | 'upload' = 'draw';
  let canvas: DrawingCanvas;
  let uploadPreview: string | null = null;
  let promptText = '';

  function handleCanvasChange(e: CustomEvent<string>) {
    // canvas is live – we read on proceed
  }

  function handleFileUpload(e: Event) {
    const file = (e.target as HTMLInputElement).files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      uploadPreview = reader.result as string;
      wizard.setSketch(reader.result as string, file);
    };
    reader.readAsDataURL(file);
  }

  function proceed() {
    const dataUrl = mode === 'draw' ? canvas.getDataUrl() : uploadPreview;
    if (!dataUrl) return;
    wizard.setSketch(dataUrl);
    wizard.setInitialPrompt(promptText);
    wizard.next();
  }

  $: canProceed = mode === 'upload' ? !!uploadPreview : true;
</script>

<div class="step">
  <div class="step-header">
    <span class="tag">Trin 1</span>
    <h1>Upload eller tegn din skitse</h1>
    <p>Start med en håndtegning, et foto af en skitse eller tegn direkte på skærmen. AI'en bruger det som udgangspunkt for 3D-generering.</p>
  </div>

  <div class="mode-tabs card">
    <button class="tab" class:active={mode === 'draw'} on:click={() => { mode = 'draw'; uploadPreview = null; }}>
      Tegn på skærmen
    </button>
    <button class="tab" class:active={mode === 'upload'} on:click={() => mode = 'upload'}>
      Upload billede
    </button>
  </div>

  <div class="content-row">
    <div class="left-col">
      {#if mode === 'draw'}
        <DrawingCanvas bind:this={canvas} width={560} height={420} on:change={handleCanvasChange} />
      {:else}
        <label class="upload-zone" class:has-preview={!!uploadPreview}>
          {#if uploadPreview}
            <img src={uploadPreview} alt="Uploadet skitse" />
          {:else}
            <div class="upload-prompt">
              <span class="upload-icon">+</span>
              <span>Klik for at vælge billede</span>
              <span class="upload-hint">PNG, JPG, WEBP – op til 10 MB</span>
            </div>
          {/if}
          <input type="file" accept="image/*" on:change={handleFileUpload} />
        </label>
      {/if}
    </div>

    <div class="right-col card">
      <p class="label">Beskriv hvad du vil lave (valgfrit)</p>
      <textarea
        rows="5"
        placeholder="Eks: En rund skål med et håndtag på siden, ca. 10 cm i diameter. Glat overflade, skal bruges til nødder."
        bind:value={promptText}
      ></textarea>
      <p class="hint-text">
        Tip: Prompt + skitse giver AI'en det bedste udgangspunkt. Du kan forfine modellen i næste trin.
      </p>

      <div class="proceed-area">
        <button class="btn btn-primary" on:click={proceed} disabled={!canProceed}>
          Render referencebillede →
        </button>
      </div>
    </div>
  </div>
</div>

<style>
  .step { display: flex; flex-direction: column; gap: 24px; }
  .step-header { display: flex; flex-direction: column; gap: 8px; }
  .step-header h1 { font-size: 24px; font-weight: 700; }
  .step-header p { color: var(--text-muted); max-width: 620px; }

  .mode-tabs {
    display: flex;
    gap: 0;
    padding: 6px;
    width: fit-content;
  }
  .tab {
    background: none;
    border: none;
    padding: 8px 18px;
    border-radius: 8px;
    font-size: 14px;
    font-weight: 600;
    color: var(--text-muted);
    cursor: pointer;
    transition: all 0.15s;
  }
  .tab.active {
    background: var(--accent-dim);
    color: var(--accent-hover);
  }

  .content-row {
    display: grid;
    grid-template-columns: 1fr 320px;
    gap: 24px;
    align-items: start;
  }
  @media (max-width: 800px) {
    .content-row { grid-template-columns: 1fr; }
  }

  .upload-zone {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 100%;
    min-height: 420px;
    border: 2px dashed var(--border);
    border-radius: var(--radius-lg);
    cursor: pointer;
    overflow: hidden;
    background: var(--surface);
    transition: border-color 0.15s;
  }
  .upload-zone:hover { border-color: var(--accent); }
  .upload-zone.has-preview { border-style: solid; }
  .upload-zone img { max-width: 100%; max-height: 420px; object-fit: contain; }
  .upload-zone input { display: none; }
  .upload-prompt {
    display: flex; flex-direction: column; align-items: center; gap: 8px;
    color: var(--text-muted);
  }
  .upload-icon { font-size: 36px; }
  .upload-hint { font-size: 12px; }

  .right-col { display: flex; flex-direction: column; gap: 14px; }
  .hint-text { font-size: 12px; color: var(--text-muted); line-height: 1.5; }
  .proceed-area { margin-top: auto; padding-top: 8px; }
  .proceed-area .btn { width: 100%; justify-content: center; }
</style>
