<script lang="ts">
  import { onMount } from 'svelte'
  import { wizard } from '$lib/stores/wizard'
  import { generatePart, refinePart, compileScad, listComponents } from '$lib/api'
  import ModelViewer from '$lib/components/ModelViewer.svelte'
  import type { GeneratedPart, ComponentInfo } from '$lib/stores/wizard'

  let feedback = ''
  let errorMsg = ''
  let editMode = false
  let editedCode = ''
  let genElapsed = 0

  let compLib: ComponentInfo[] = []
  onMount(async () => {
    try {
      const res = await listComponents()
      compLib = res.components as unknown as ComponentInfo[]
    } catch (_) {}
  })

  // Hjael funktion: slaa komponent-dimensioner op
  function compDims(ids: string[]): { name: string; width: number; depth: number; height: number }[] {
    return ids
      .map(id => {
        const c = compLib.find(x => x.id === id)
        return c ? { name: c.name, width: c.dimensions.width, depth: c.dimensions.depth, height: c.dimensions.height } : null
      })
      .filter(Boolean) as { name: string; width: number; depth: number; height: number }[]
  }
  let genTimer: ReturnType<typeof setInterval> | null = null
  let genPhase: 'ai' | 'compile' | '' = ''
  let batchIndex = -1

  function startGenTimer() {
    genElapsed = 0
    genPhase = 'ai'
    genTimer = setInterval(() => { genElapsed++ }, 1000)
  }
  function stopGenTimer() {
    if (genTimer) { clearInterval(genTimer); genTimer = null }
    genPhase = ''
  }

  $: activePart = $wizard.generatedParts[$wizard.activePartIndex] ?? null
  $: partSpec = activePart?.spec ?? null
  $: totalParts = $wizard.generatedParts.length
  $: allDone = $wizard.generatedParts.every(p => p.compileSuccess)

  function selectPart(index: number) {
    wizard.setActivePart(index)
    feedback = ''
    errorMsg = ''
    editMode = false
  }

  async function doGenerate() {
    if (!partSpec) return
    const idx = $wizard.activePartIndex
    errorMsg = ''

    wizard.updatePart(idx, { status: 'generating' })
    startGenTimer()

    try {
      // Byg kontekst med designbeskrivelse fra billedanalyse
      const context = $wizard.designSummary
        ? `${$wizard.productDescription}\n\nVisuelt design (fra konceptbillede): ${$wizard.designSummary}`
        : $wizard.productDescription

      // Brug del-specifikt konceptbillede hvis tilgaengeligt, ellers fuldt produktbillede
      const partImage = $wizard.partConceptImages[partSpec.name]
        ?? $wizard.renderedReferenceUrl
        ?? undefined

      const res = await generatePart(
        partSpec,
        context,
        $wizard.wallThickness,
        $wizard.tolerance,
        $wizard.selectedComponents,
        partImage,
        $wizard.sharedParameters
      )

      genPhase = 'compile'

      wizard.updatePart(idx, {
        scadCode: res.scad_code,
        stlUrl: res.stl_url,
        compileLog: res.compile_log,
        compileSuccess: res.compile_success,
        status: res.compile_success ? 'done' : 'error',
        revisions: (activePart?.revisions ?? 0) + 1
      })

      if (!res.compile_success) {
        errorMsg = 'CAD kompilering fejlede: ' + res.compile_log
      }
    } catch (e: any) {
      wizard.updatePart(idx, { status: 'error' })
      errorMsg = e.message
    } finally {
      stopGenTimer()
    }
  }

  async function doRefine() {
    if (!feedback.trim() || !activePart?.scadCode || !partSpec) return
    const idx = $wizard.activePartIndex
    errorMsg = ''

    wizard.updatePart(idx, { status: 'generating' })
    startGenTimer()

    try {
      const res = await refinePart(activePart.scadCode, feedback, partSpec)

      genPhase = 'compile'

      wizard.updatePart(idx, {
        scadCode: res.scad_code,
        stlUrl: res.stl_url,
        compileLog: res.compile_log,
        compileSuccess: res.compile_success,
        status: res.compile_success ? 'done' : 'error',
        revisions: (activePart?.revisions ?? 0) + 1
      })

      if (res.compile_success) {
        feedback = ''
      } else {
        errorMsg = 'CAD kompilering fejlede: ' + res.compile_log
      }
    } catch (e: any) {
      wizard.updatePart(idx, { status: 'error' })
      errorMsg = e.message
    } finally {
      stopGenTimer()
    }
  }

  function startEdit() {
    editedCode = activePart?.scadCode ?? ''
    editMode = true
  }

  async function saveEdit() {
    if (!editedCode.trim()) return
    const idx = $wizard.activePartIndex
    errorMsg = ''
    wizard.updatePart(idx, { status: 'generating' })

    try {
      const res = await compileScad(editedCode, partSpec?.name)
      wizard.updatePart(idx, {
        scadCode: editedCode,
        stlUrl: res.stl_url,
        compileLog: res.log,
        compileSuccess: res.success,
        status: res.success ? 'done' : 'error',
        revisions: (activePart?.revisions ?? 0) + 1
      })

      if (res.success) {
        editMode = false
      } else {
        errorMsg = 'Kompilering fejlede: ' + res.log
      }
    } catch (e: any) {
      wizard.updatePart(idx, { status: 'error' })
      errorMsg = e.message
    }
  }

  async function generateAll() {
    batchIndex = 0
    for (let i = 0; i < totalParts; i++) {
      const part = $wizard.generatedParts[i]
      if (part.compileSuccess) { batchIndex++; continue }
      wizard.setActivePart(i)
      batchIndex = i + 1
      await new Promise(r => setTimeout(r, 100))
      await doGenerate()
    }
    batchIndex = -1
  }
</script>

<div class="step">
  <div class="step-header">
    <span class="tag">Trin 4</span>
    <h1>Design dele</h1>
    <p>AI'en genererer parametrisk CAD-kode (Python/build123d) for hver del. Du kan justere med feedback eller redigere koden direkte.</p>
  </div>

  <div class="content-row">
    <!-- Venstre: Del-liste + handlinger -->
    <div class="left-col">
      <div class="card">
        <div class="part-list-header">
          <p class="label">Dele ({$wizard.generatedParts.filter(p => p.compileSuccess).length}/{totalParts} faerdige)</p>
          {#if $wizard.generatedParts.some(p => !p.compileSuccess)}
            <button class="btn btn-secondary btn-sm" on:click={generateAll}>
              Generer alle →
            </button>
          {/if}
        </div>

        <div class="part-tabs">
          {#each $wizard.generatedParts as part, i}
            <button
              class="part-tab"
              class:active={$wizard.activePartIndex === i}
              class:done={part.compileSuccess}
              class:error={part.status === 'error'}
              class:generating={part.status === 'generating'}
              on:click={() => selectPart(i)}
            >
              <span class="tab-status">
                {#if part.status === 'generating'}
                  <div class="spinner tiny"></div>
                {:else if part.compileSuccess}
                  ✓
                {:else if part.status === 'error'}
                  !
                {:else}
                  {i + 1}
                {/if}
              </span>
              <span class="tab-name">{part.spec.name}</span>
            </button>
          {/each}
        </div>
      </div>

      {#if partSpec}
        <div class="card spec-card">
          <p class="label">Specifikation: {partSpec.name}</p>
          <p class="spec-role">{partSpec.role}</p>
          <p class="spec-desc">{partSpec.description}</p>
          {#if partSpec.components.length > 0}
            <p class="spec-components">Komponenter: {partSpec.components.join(', ')}</p>
          {/if}
          {#if partSpec.suggested_dimensions}
            <p class="spec-dims">
              Maal: {partSpec.suggested_dimensions.width ?? '?'} x {partSpec.suggested_dimensions.depth ?? '?'} x {partSpec.suggested_dimensions.height ?? '?'} mm
            </p>
          {/if}

          <div class="param-row">
            <label>Vaegtykkelse: <input type="number" bind:value={$wizard.wallThickness} min="1" max="5" step="0.5" /> mm</label>
            <label>Tolerance: <input type="number" bind:value={$wizard.tolerance} min="0.1" max="1" step="0.1" /> mm</label>
          </div>

          {#if !activePart?.scadCode}
            <button
              class="btn btn-primary"
              on:click={doGenerate}
              disabled={activePart?.status === 'generating'}
            >
              {#if activePart?.status === 'generating'}
                <div class="spinner small white"></div>
                Genererer...
              {:else}
                Generer CAD-kode →
              {/if}
            </button>
          {:else}
            <!-- Forfin med feedback -->
            <div class="refine-section">
              <textarea
                rows="3"
                placeholder="Beskriv hvad der skal aendres. Fx: Goer vaeggen 3mm tykkere, tilfoej ventilationshuller i toppen."
                bind:value={feedback}
                disabled={activePart?.status === 'generating'}
              ></textarea>
              <div class="refine-btns">
                <button
                  class="btn btn-primary"
                  on:click={doRefine}
                  disabled={!feedback.trim() || activePart?.status === 'generating'}
                >
                  {#if activePart?.status === 'generating'}
                    <div class="spinner small white"></div>
                  {/if}
                  Opdater del
                </button>
                <button
                  class="btn btn-secondary"
                  on:click={doGenerate}
                  disabled={activePart?.status === 'generating'}
                >
                  ↺ Generer forfra
                </button>
                <button class="btn btn-ghost" on:click={startEdit}>
                  Rediger kode
                </button>
              </div>
            </div>
          {/if}
        </div>
      {/if}

      {#if errorMsg}
        <div class="error-bar">Fejl: {errorMsg}</div>
      {/if}
    </div>

    <!-- Hoejre: 3D preview + kode -->
    <div class="right-col">
      {#if activePart?.stlUrl && activePart.compileSuccess}
        <ModelViewer modelUrl={activePart.stlUrl} height={350} />
      {:else if activePart?.status === 'generating'}
        <div class="card preview-placeholder generating">
          <div class="spinner large"></div>
          <div class="gen-status">
            {#if genPhase === 'ai'}
              <p class="status-title pulse">AI skriver CAD-kode...</p>
              <p class="status-sub">
                {#if genElapsed < 8}
                  Analyserer del-specifikation og komponenter
                {:else if genElapsed < 20}
                  Genererer parametrisk kode... {genElapsed}s
                {:else}
                  Stadig i gang ({genElapsed}s) — komplekse dele tager laengere
                {/if}
              </p>
            {:else if genPhase === 'compile'}
              <p class="status-title pulse">Kompilerer med build123d...</p>
              <p class="status-sub">Konverterer kode til 3D-mesh</p>
            {:else}
              <p class="status-title pulse">Arbejder...</p>
            {/if}
            {#if batchIndex >= 0}
              <p class="batch-progress">Del {batchIndex} af {totalParts}</p>
            {/if}
          </div>
        </div>
      {:else}
        <div class="card">
          {#if $wizard.partConceptImages[partSpec?.name ?? '']}
            <p class="label">Konceptbillede</p>
            <img
              src={$wizard.partConceptImages[partSpec?.name ?? '']}
              alt="Konceptbillede af {partSpec?.name}"
              class="part-concept-img"
            />
            <p class="preview-hint">AI-genereret konceptbillede af denne del. Klik "Generer" for den rigtige 3D-model.</p>
          {:else if partSpec?.suggested_dimensions}
            <p class="label">Dimensioner</p>
            <p class="dim-text">
              {partSpec.suggested_dimensions.width ?? '?'} x {partSpec.suggested_dimensions.depth ?? '?'} x {partSpec.suggested_dimensions.height ?? '?'} mm
            </p>
            <p class="preview-hint">Klik "Generer" for at se 3D-preview.</p>
          {:else}
            <div class="preview-placeholder">
              <p>Vaelg en del og klik "Generer" for at se 3D-preview.</p>
            </div>
          {/if}
        </div>
      {/if}

      {#if editMode && activePart}
        <div class="card code-card">
          <p class="label">Python CAD-kode (rediger direkte)</p>
          <textarea
            class="code-editor"
            rows="20"
            bind:value={editedCode}
            spellcheck="false"
          ></textarea>
          <div class="code-btns">
            <button class="btn btn-primary" on:click={saveEdit}>Kompiler og vis →</button>
            <button class="btn btn-secondary" on:click={() => editMode = false}>Annuller</button>
          </div>
        </div>
      {:else if activePart?.scadCode}
        <div class="card code-card">
          <div class="code-header">
            <p class="label">Python CAD-kode</p>
            <span class="revision-badge">v{activePart.revisions}</span>
          </div>
          <pre class="code-view">{activePart.scadCode}</pre>
        </div>
      {/if}
    </div>
  </div>

  <!-- Navigation -->
  <div class="actions-bar">
    <button class="btn btn-secondary" on:click={() => wizard.prev()}>← Tilbage til opdeling</button>
    {#if allDone}
      <button class="btn btn-primary" on:click={() => wizard.next()}>
        Se samlet model →
      </button>
    {:else}
      <button class="btn btn-ghost" disabled>
        Generer alle dele foerst
      </button>
    {/if}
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

  .part-list-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }

  .part-tabs { display: flex; flex-direction: column; gap: 4px; }
  .part-tab {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 12px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--surface);
    cursor: pointer;
    text-align: left;
    transition: all 0.15s;
  }
  .part-tab:hover { border-color: var(--accent); }
  .part-tab.active { border-color: var(--accent); background: var(--accent-dim); }
  .part-tab.done .tab-status { color: var(--success); font-weight: 700; }
  .part-tab.error .tab-status { color: var(--error); font-weight: 700; }
  .tab-status { width: 20px; text-align: center; font-size: 14px; }
  .tab-name { font-size: 14px; }

  .spec-card { display: flex; flex-direction: column; gap: 8px; }
  .spec-role { font-size: 12px; padding: 2px 8px; border-radius: 4px; background: var(--surface2); color: var(--text-muted); width: fit-content; }
  .spec-desc { font-size: 13px; color: var(--text-muted); }
  .spec-components { font-size: 12px; color: var(--accent); }
  .spec-dims { font-size: 12px; color: var(--text-muted); font-variant-numeric: tabular-nums; }

  .param-row {
    display: flex;
    gap: 16px;
    margin: 8px 0;
  }
  .param-row label {
    font-size: 13px;
    color: var(--text-muted);
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .param-row input {
    width: 60px;
    padding: 4px 8px;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: var(--bg);
    color: var(--text);
    font-size: 13px;
    text-align: right;
  }

  .refine-section { display: flex; flex-direction: column; gap: 8px; }
  .refine-section textarea {
    width: 100%;
    padding: 10px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--bg);
    color: var(--text);
    font-size: 14px;
    resize: vertical;
    font-family: inherit;
  }
  .refine-btns { display: flex; gap: 8px; flex-wrap: wrap; }

  .preview-placeholder {
    height: 350px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 12px;
    color: var(--text-muted);
  }
  .preview-hint {
    font-size: 11px;
    color: var(--text-muted);
    text-align: center;
    margin-top: 6px;
  }
  .part-concept-img {
    width: 100%;
    border-radius: 8px;
    display: block;
    background: #fff;
    box-shadow: 0 2px 12px rgba(0,0,0,0.15);
  }
  .dim-text {
    font-size: 14px;
    color: var(--text);
    font-variant-numeric: tabular-nums;
    text-align: center;
    padding: 12px 0;
  }

  .code-card { display: flex; flex-direction: column; gap: 8px; }
  .code-header { display: flex; justify-content: space-between; align-items: center; }
  .revision-badge {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 4px;
    background: var(--accent-dim);
    color: var(--accent);
  }
  .code-view {
    font-family: 'JetBrains Mono', 'Fira Code', monospace;
    font-size: 12px;
    line-height: 1.5;
    padding: 12px;
    border-radius: 8px;
    background: var(--bg);
    border: 1px solid var(--border);
    overflow-x: auto;
    max-height: 400px;
    overflow-y: auto;
    white-space: pre-wrap;
    word-break: break-all;
  }
  .code-editor {
    font-family: 'JetBrains Mono', 'Fira Code', monospace;
    font-size: 12px;
    line-height: 1.5;
    padding: 12px;
    border-radius: 8px;
    background: var(--bg);
    border: 1px solid var(--border);
    color: var(--text);
    resize: vertical;
    width: 100%;
    min-height: 300px;
  }
  .code-btns { display: flex; gap: 8px; }

  .error-bar {
    padding: 10px 16px;
    border-radius: 8px;
    background: rgba(239, 68, 68, 0.1);
    color: var(--error);
    font-size: 14px;
  }

  .actions-bar {
    display: flex;
    gap: 12px;
    align-items: center;
    padding-top: 8px;
    border-top: 1px solid var(--border);
  }

  .btn-sm { padding: 4px 10px; font-size: 12px; }
  .spinner.tiny { width: 14px; height: 14px; }
</style>
