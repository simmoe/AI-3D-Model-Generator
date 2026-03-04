<script lang="ts">
  import { wizard, partStlUrls, allPartsReady } from '$lib/stores/wizard'
  import ModelViewer from '$lib/components/ModelViewer.svelte'

  let activePreview: number | null = null

  $: parts = $wizard.generatedParts
  $: readyParts = parts.filter(p => p.compileSuccess && p.stlUrl)
</script>

<div class="step">
  <div class="step-header">
    <span class="tag">Trin 5</span>
    <h1>Saml og kontroller</h1>
    <p>Se alle dele samlet. Kontroller at dimensioner passer, slots er korrekte, og delene kan samles som planlagt.</p>
  </div>

  <div class="content-row">
    <!-- Venstre: Del-oversigt -->
    <div class="left-col">
      <div class="card">
        <p class="label">Genererede dele ({readyParts.length}/{parts.length})</p>
        <div class="part-list">
          {#each parts as part, i}
            <div
              class="part-card"
              class:ready={part.compileSuccess}
              class:active={activePreview === i}
              on:click={() => activePreview = activePreview === i ? null : i}
              on:keydown={e => e.key === 'Enter' && (activePreview = activePreview === i ? null : i)}
              role="button"
              tabindex="0"
            >
              <div class="part-info">
                <div class="part-status-dot" class:ok={part.compileSuccess}></div>
                <div>
                  <strong>{part.spec.name}</strong>
                  <p class="part-meta">{part.spec.role}</p>
                </div>
              </div>
              {#if part.spec.suggested_dimensions}
                <span class="part-dims">
                  {part.spec.suggested_dimensions.width ?? '?'}x{part.spec.suggested_dimensions.depth ?? '?'}x{part.spec.suggested_dimensions.height ?? '?'}mm
                </span>
              {/if}
            </div>
          {/each}
        </div>
      </div>

      {#if $wizard.assemblyNotes}
        <div class="card">
          <p class="label">Samlingsvejledning</p>
          <p class="notes-text">{$wizard.assemblyNotes}</p>
        </div>
      {/if}

      {#if $wizard.printNotes}
        <div class="card">
          <p class="label">Print-anbefalinger</p>
          <p class="notes-text">{$wizard.printNotes}</p>
        </div>
      {/if}

      <div class="card checklist">
        <p class="label">Tjekliste foer print</p>
        <ul>
          <li class:checked={readyParts.length === parts.length}>
            Alle {parts.length} dele er genereret
          </li>
          <li>Dimensioner er kontrolleret</li>
          <li>Slots passer til valgte komponenter</li>
          <li>Samlingsmekanismer er kompatible</li>
          <li>Ingen overhaeng over 45 grader</li>
        </ul>
      </div>
    </div>

    <!-- Hoejre: 3D preview -->
    <div class="right-col">
      {#if activePreview !== null && parts[activePreview]?.stlUrl}
        <div class="card viewer-card">
          <p class="label">Preview: {parts[activePreview].spec.name}</p>
          <ModelViewer modelUrl={parts[activePreview].stlUrl} height={400} />
        </div>
      {:else if readyParts.length > 0}
        <div class="card viewer-card">
          <p class="label">Klik en del til venstre for at se den i 3D</p>
          {#if readyParts[0]?.stlUrl}
            <ModelViewer modelUrl={readyParts[0].stlUrl} height={400} />
          {/if}
        </div>
      {:else}
        <div class="card preview-placeholder">
          <p>Ingen dele genereret endnu. Gaa tilbage til Trin 4.</p>
        </div>
      {/if}

      <!-- STL-download links -->
      {#if readyParts.length > 0}
        <div class="card download-card">
          <p class="label">Download STL-filer</p>
          <div class="download-grid">
            {#each readyParts as part}
              <a href={part.stlUrl} class="download-link" target="_blank" download>
                {part.spec.name}.stl
              </a>
            {/each}
          </div>
        </div>
      {/if}
    </div>
  </div>

  <!-- Navigation -->
  <div class="actions-bar">
    <button class="btn btn-secondary" on:click={() => wizard.prev()}>← Tilbage til design</button>
    <button class="btn btn-ghost" on:click={() => wizard.goTo(4)}>
      ↺ Juster dele
    </button>
    <button
      class="btn btn-primary"
      on:click={() => wizard.next()}
      disabled={readyParts.length === 0}
    >
      Gaa til print →
    </button>
  </div>
</div>

<style>
  .step { display: flex; flex-direction: column; gap: 24px; }
  .step-header { display: flex; flex-direction: column; gap: 8px; }
  .step-header h1 { font-size: 24px; font-weight: 700; }
  .step-header p { color: var(--text-muted); }

  .content-row {
    display: grid;
    grid-template-columns: 380px 1fr;
    gap: 24px;
    align-items: start;
  }
  @media (max-width: 900px) { .content-row { grid-template-columns: 1fr; } }

  .left-col, .right-col { display: flex; flex-direction: column; gap: 16px; }

  .part-list { display: flex; flex-direction: column; gap: 6px; }
  .part-card {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 10px 12px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--surface);
    cursor: pointer;
    transition: all 0.15s;
  }
  .part-card:hover { border-color: var(--accent); }
  .part-card.active { border-color: var(--accent); background: var(--accent-dim); }
  .part-info { display: flex; align-items: center; gap: 10px; }
  .part-status-dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--border);
    flex-shrink: 0;
  }
  .part-status-dot.ok { background: var(--success); }
  .part-meta { font-size: 12px; color: var(--text-muted); }
  .part-dims { font-size: 11px; color: var(--text-muted); font-variant-numeric: tabular-nums; }

  .notes-text { font-size: 13px; color: var(--text-muted); line-height: 1.5; }

  .checklist ul { list-style: none; padding: 0; display: flex; flex-direction: column; gap: 6px; }
  .checklist li {
    font-size: 13px;
    padding: 6px 0;
    padding-left: 24px;
    position: relative;
    color: var(--text-muted);
  }
  .checklist li::before {
    content: '○';
    position: absolute;
    left: 0;
    color: var(--border);
  }
  .checklist li.checked::before {
    content: '●';
    color: var(--success);
  }
  .checklist li.checked { color: var(--text); }

  .viewer-card { display: flex; flex-direction: column; gap: 8px; }
  .preview-placeholder {
    height: 400px;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--text-muted);
  }

  .download-card { display: flex; flex-direction: column; gap: 8px; }
  .download-grid { display: flex; flex-wrap: wrap; gap: 8px; }
  .download-link {
    padding: 6px 14px;
    border-radius: 6px;
    background: var(--surface2);
    color: var(--accent);
    font-size: 13px;
    text-decoration: none;
    border: 1px solid var(--border);
    transition: all 0.15s;
  }
  .download-link:hover { border-color: var(--accent); background: var(--accent-dim); }

  .actions-bar {
    display: flex;
    gap: 12px;
    align-items: center;
    padding-top: 8px;
    border-top: 1px solid var(--border);
  }
</style>
