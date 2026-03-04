<script lang="ts">
  import { onMount } from 'svelte'
  import { wizard } from '$lib/stores/wizard'
  import { listComponents, decomposeProduct, renderPartConcept } from '$lib/api'
  import type { PartSpec, ComponentInfo } from '$lib/stores/wizard'
  import ModelViewer from '$lib/components/ModelViewer.svelte'

  let components: ComponentInfo[] = []
  let loading = true
  let decomposing = false
  let errorMsg = ''
  let extraNotes = ''
  let renderingParts: Record<string, 'loading' | 'done' | 'error'> = {}

  // Antal valgte komponenter
  $: selectedCount = $wizard.selectedComponents.length

  // Den samlede prompt foelger med fra Trin 1+2
  $: basePrompt = $wizard.revisedPrompt || $wizard.initialPrompt || ''
  $: fullDescription = [basePrompt, extraNotes.trim()].filter(Boolean).join('\n\n')

  // Grupperinger til UI
  const categoryLabels: Record<string, string> = {
    microcontroller: 'Mikrokontrollere',
    sensor: 'Sensorer',
    led: 'LED',
    actuator: 'Motorer og aktuatorer',
    display: 'Displays',
    audio: 'Lyd',
    input: 'Input',
    power: 'Stroemforsyning'
  }

  onMount(async () => {
    try {
      const res = await listComponents()
      components = res.components as unknown as ComponentInfo[]
    } catch (e: any) {
      errorMsg = 'Kunne ikke hente komponentbibliotek: ' + e.message
    } finally {
      loading = false
    }
  })

  function isSelected(id: string): boolean {
    return $wizard.selectedComponents.includes(id)
  }

  function toggle(id: string) {
    wizard.toggleComponent(id)
  }

  // Grupper komponenter efter kategori
  $: grouped = components.reduce((acc, c) => {
    const cat = c.category || 'other'
    if (!acc[cat]) acc[cat] = []
    acc[cat].push(c)
    return acc
  }, {} as Record<string, ComponentInfo[]>)

  async function doDecompose() {
    if (!fullDescription.trim()) return
    decomposing = true
    errorMsg = ''
    wizard.setGeneration({
      productDescription: fullDescription,
      decomposeStatus: 'loading'
    } as any)

    try {
      const res = await decomposeProduct(
        fullDescription,
        $wizard.selectedComponents,
        $wizard.renderedReferenceUrl ?? undefined
      )

      const parts: PartSpec[] = res.parts.map(p => ({
        name: p.name,
        description: p.description,
        role: p.role,
        components: p.components || [],
        suggested_dimensions: p.suggested_dimensions,
        interfaces: p.interfaces || []
      }))

      wizard.setDecomposition(parts, res.assembly_notes, res.print_notes, res.design_summary, res.shared_parameters)

      // Start rendering af konceptbilleder for hver del
      renderPartConcepts(parts)
    } catch (e: any) {
      errorMsg = e.message
      wizard.setGeneration({ decomposeStatus: 'error' } as any)
    } finally {
      decomposing = false
    }
  }

  // Render konceptbilleder for alle dele sekventielt (undgaar 429 rate limit)
  async function renderPartConcepts(parts: PartSpec[]) {
    // Nulstil renderingstilstand
    renderingParts = {}
    for (const p of parts) {
      renderingParts[p.name] = 'loading'
    }
    renderingParts = renderingParts

    // Hent konceptbilledet som base64 uden data:-prefix
    let conceptB64: string | undefined
    if ($wizard.renderedReferenceUrl) {
      const url = $wizard.renderedReferenceUrl
      conceptB64 = url.startsWith('data:') ? url : undefined
    }

    // Kald render-part-concept sekventielt for at undgaa rate limiting
    for (const part of parts) {
      try {
        const res = await renderPartConcept(
          part.name,
          part.description,
          part.role,
          fullDescription,
          conceptB64
        )

        const dataUrl = `data:${res.mime};base64,${res.part_image_b64}`
        wizard.setPartConceptImage(part.name, dataUrl)

        renderingParts[part.name] = 'done'
        renderingParts = renderingParts
      } catch (e: any) {
        console.error(`Fejl ved rendering af del '${part.name}':`, e.message)
        renderingParts[part.name] = 'error'
        renderingParts = renderingParts
      }
    }
  }
</script>

<div class="step">
  <div class="step-header">
    <span class="tag">Trin 3</span>
    <h1>Opdel dit produkt</h1>
    <p>Vaelg de elektronikkomponenter der skal integreres, beskriv produktet, og lad AI'en foreslaa en opdeling i printbare dele.</p>
  </div>

  <div class="content-row">
    <!-- Venstre: Reference + produktbeskrivelse -->
    <div class="left-col">
      {#if $wizard.renderedReferenceUrl}
        <div class="card reference-card">
          <p class="label">Dit referencebillede</p>
          <img src={$wizard.renderedReferenceUrl} alt="Reference" class="reference-img" />
          {#if $wizard.initialPrompt}
            <p class="reference-prompt">"{$wizard.initialPrompt}"</p>
          {/if}
        </div>
      {/if}

      <div class="card">
        <p class="label">Din beskrivelse (fra Trin 1 og 2)</p>
        <div class="prompt-display">{basePrompt || '(ingen beskrivelse endnu)'}</div>
        <p class="label extra-label">Tilfoej detaljer (valgfrit)</p>
        <textarea
          rows="3"
          placeholder="Tilfoej tekniske detaljer som AI'en skal bruge ved opdeling, fx: knappen skal sidde paa toppen, batteriet i bunden, display fremad."
          bind:value={extraNotes}
          disabled={decomposing}
        ></textarea>
      </div>

      {#if $wizard.decomposeStatus === 'done' && $wizard.parts.length > 0}
        <div class="card parts-card">
          <p class="label">AI-forslag til opdeling ({$wizard.parts.length} dele)</p>
          <div class="parts-list">
            {#each $wizard.parts as part, i}
              <div class="part-item">
                <div class="part-header">
                  <span class="part-num">{i + 1}</span>
                  <strong>{part.name}</strong>
                  <span class="part-role">{part.role}</span>
                </div>
                <p class="part-desc">{part.description}</p>
                {#if part.components.length > 0}
                  <p class="part-components">Komponenter: {part.components.join(', ')}</p>
                {/if}
                {#if part.suggested_dimensions}
                  <p class="part-dims">
                    Maal: {part.suggested_dimensions.width ?? '?'} x {part.suggested_dimensions.depth ?? '?'} x {part.suggested_dimensions.height ?? '?'} mm
                  </p>
                {/if}
                {#if part.interfaces && part.interfaces.length > 0}
                  <div class="part-interfaces">
                    {#each part.interfaces as iface}
                      <span class="interface-chip" title={iface.description || ''}>
                        {iface.type.replace(/_/g, ' ')} med {iface.connects_to}
                      </span>
                    {/each}
                  </div>
                {/if}
                <div class="part-preview-wrap">
                  {#if $wizard.partConceptImages[part.name]}
                    <img
                      src={$wizard.partConceptImages[part.name]}
                      alt="Konceptbillede af {part.name}"
                      class="part-concept-img"
                    />
                  {:else if renderingParts[part.name] === 'loading'}
                    <div class="part-img-loading">
                      <div class="spinner small"></div>
                      <span>Genererer konceptbillede...</span>
                    </div>
                  {:else if renderingParts[part.name] === 'error'}
                    <div class="part-img-error">
                      Konceptbillede kunne ikke genereres
                    </div>
                  {/if}
                </div>
              </div>
            {/each}
          </div>

          {#if $wizard.assemblyNotes}
            <div class="notes-box">
              <p class="label">Samling</p>
              <p>{$wizard.assemblyNotes}</p>
            </div>
          {/if}

          {#if Object.keys($wizard.sharedParameters).length > 0}
            <div class="notes-box shared-params">
              <p class="label">Delte maal (sikrer dele passer sammen)</p>
              <div class="param-grid">
                {#each Object.entries($wizard.sharedParameters) as [key, val]}
                  <div class="param-entry">
                    <span class="param-key">{key.replace(/_/g, ' ')}</span>
                    <span class="param-val">{val} mm</span>
                  </div>
                {/each}
              </div>
            </div>
          {/if}

          {#if $wizard.printNotes}
            <div class="notes-box">
              <p class="label">Print-anbefalinger</p>
              <p>{$wizard.printNotes}</p>
            </div>
          {/if}
        </div>
      {/if}
    </div>

    <!-- Hoejre: Komponentbibliotek -->
    <div class="right-col">
      <div class="card">
        <div class="library-header">
          <p class="label">Komponentbibliotek</p>
          {#if selectedCount > 0}
            <span class="selected-badge">{selectedCount} valgt</span>
          {/if}
        </div>
        <p class="help-text">Klik paa en komponent for at markere den. Dimensioner bruges automatisk naar AI'en genererer OpenSCAD-kode.</p>

        {#if loading}
          <div class="loading-row"><div class="spinner"></div> Henter komponenter...</div>
        {:else}
          {#each Object.entries(grouped) as [category, items]}
            <div class="component-group">
              <p class="group-label">{categoryLabels[category] ?? category}</p>
              {#each items as comp}
                <button
                  class="component-card"
                  class:selected={isSelected(comp.id)}
                  on:click={() => toggle(comp.id)}
                >
                  <div class="comp-header">
                    <span class="comp-check">
                      {#if isSelected(comp.id)}
                        <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
                          <rect width="20" height="20" rx="4" fill="#6366f1" />
                          <path d="M5 10L8.5 13.5L15 6.5" stroke="white" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" />
                        </svg>
                      {:else}
                        <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
                          <rect x="1" y="1" width="18" height="18" rx="3" stroke="#94a3b8" stroke-width="2" />
                        </svg>
                      {/if}
                    </span>
                    <strong>{comp.name}</strong>
                  </div>
                  <p class="comp-dims">
                    {comp.dimensions.width} x {comp.dimensions.depth} x {comp.dimensions.height} mm
                  </p>
                  <p class="comp-desc">{comp.description}</p>
                </button>
              {/each}
            </div>
          {/each}
        {/if}

        {#if selectedCount > 0}
          <div class="selected-summary">
            <p class="sub-label">Valgte komponenter:</p>
            <div class="selected-chips">
              {#each $wizard.selectedComponents as id}
                {@const comp = components.find(c => c.id === id)}
                {#if comp}
                  <span class="chip">
                    {comp.name}
                    <button class="chip-remove" on:click|stopPropagation={() => toggle(id)}>x</button>
                  </span>
                {/if}
              {/each}
            </div>
          </div>
        {/if}
      </div>
    </div>
  </div>

  {#if errorMsg}
    <div class="error-bar">Fejl: {errorMsg}</div>
  {/if}

  <!-- Handlinger -->
  <div class="actions-bar">
    <button class="btn btn-secondary" on:click={() => wizard.prev()}>← Tilbage</button>

    <button
      class="btn btn-primary"
      on:click={doDecompose}
      disabled={decomposing || !fullDescription.trim()}
    >
      {#if decomposing}
        <div class="spinner small white"></div>
        AI analyserer...
      {:else if $wizard.decomposeStatus === 'done'}
        ↺ Generer ny opdeling
      {:else}
        Opdel med AI →
      {/if}
    </button>

    {#if $wizard.decomposeStatus === 'done' && $wizard.parts.length > 0}
      <button class="btn btn-primary" on:click={() => wizard.next()}>
        Design dele →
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
    grid-template-columns: 1fr 1fr;
    gap: 24px;
    align-items: start;
  }
  @media (max-width: 800px) { .content-row { grid-template-columns: 1fr; } }

  .left-col, .right-col { display: flex; flex-direction: column; gap: 16px; }

  textarea {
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

  .reference-card { text-align: center; }
  .reference-img {
    width: 100%;
    border-radius: 8px;
    display: block;
    background: #fff;
    box-shadow: 0 2px 12px rgba(0,0,0,0.2);
  }
  .reference-prompt {
    margin-top: 8px;
    font-size: 12px;
    font-style: italic;
    color: var(--text-muted);
  }

  .library-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .selected-badge {
    font-size: 11px;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 99px;
    background: var(--accent-dim);
    color: var(--accent);
  }

  .help-text { font-size: 13px; color: var(--text-muted); margin-bottom: 12px; }

  .component-group { margin-bottom: 16px; }
  .group-label {
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--text-muted);
    margin-bottom: 8px;
  }

  .component-card {
    display: block;
    width: 100%;
    text-align: left;
    padding: 10px 12px;
    margin-bottom: 6px;
    border-radius: 8px;
    border: 2px solid var(--border);
    background: var(--surface);
    cursor: pointer;
    transition: all 0.15s;
  }
  .component-card:hover { border-color: var(--accent); }
  .component-card.selected {
    border-color: var(--accent);
    background: var(--accent-dim);
    box-shadow: 0 0 0 1px var(--accent), 0 0 8px rgba(99, 102, 241, 0.25);
  }
  .comp-header { display: flex; align-items: center; gap: 8px; }
  .comp-header strong { color: var(--text); }
  .comp-check {
    width: 22px;
    height: 22px;
    min-width: 22px;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 4px;
    border: none;
  }
  .comp-dims { font-size: 12px; color: var(--accent); margin: 4px 0 2px 26px; font-variant-numeric: tabular-nums; }
  .comp-desc { font-size: 12px; color: var(--text-muted); margin-left: 26px; }

  .selected-summary {
    margin-top: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--border);
  }
  .sub-label {
    font-size: 11px;
    font-weight: 600;
    color: var(--text-muted);
    margin-bottom: 8px;
  }
  .selected-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px 10px;
    border-radius: 99px;
    background: var(--accent-dim);
    color: var(--accent);
    font-size: 12px;
    font-weight: 600;
  }
  .chip-remove {
    background: none;
    border: none;
    color: var(--accent);
    cursor: pointer;
    font-size: 12px;
    padding: 0 2px;
    opacity: 0.6;
    line-height: 1;
  }
  .chip-remove:hover { opacity: 1; }

  .parts-list { display: flex; flex-direction: column; gap: 10px; }
  .part-item {
    padding: 12px;
    border-radius: 8px;
    background: var(--bg);
    border: 1px solid var(--border);
  }
  .part-header { display: flex; align-items: center; gap: 8px; }
  .part-num {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: var(--accent);
    color: white;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 12px;
    font-weight: 700;
    flex-shrink: 0;
  }
  .part-role {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 4px;
    background: var(--surface2);
    color: var(--text-muted);
  }
  .part-desc { font-size: 13px; color: var(--text-muted); margin: 6px 0 0 32px; }
  .part-components { font-size: 12px; color: var(--accent); margin: 4px 0 0 32px; }
  .part-dims { font-size: 12px; color: var(--text-muted); margin: 2px 0 0 32px; font-variant-numeric: tabular-nums; }
  .part-preview-wrap { margin: 8px 0 0 32px; border-radius: 8px; overflow: hidden; }

  .part-concept-img {
    width: 100%;
    max-width: 280px;
    border-radius: 8px;
    display: block;
    background: #fff;
    box-shadow: 0 2px 8px rgba(0,0,0,0.15);
  }
  .part-img-loading {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 16px 0;
    font-size: 13px;
    color: var(--text-muted);
  }
  .part-img-error {
    padding: 12px 0;
    font-size: 13px;
    color: var(--error);
  }

  .notes-box {
    margin-top: 12px;
    padding: 10px;
    border-radius: 8px;
    background: var(--surface2);
  }
  .notes-box p:not(.label) { font-size: 13px; color: var(--text-muted); }
  .shared-params { background: rgba(99, 102, 241, 0.06); border: 1px solid rgba(99, 102, 241, 0.15); }
  .param-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
    gap: 6px;
    margin-top: 6px;
  }
  .param-entry {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 4px 8px;
    background: rgba(99, 102, 241, 0.06);
    border-radius: 4px;
    font-size: 13px;
  }
  .param-key { color: var(--text-muted); text-transform: capitalize; }
  .param-val { font-weight: 600; color: var(--text); }
  .part-interfaces {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    margin-top: 4px;
  }
  .interface-chip {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 4px;
    background: rgba(99, 102, 241, 0.1);
    color: #6366f1;
    cursor: help;
    text-transform: capitalize;
  }

  .loading-row { display: flex; align-items: center; gap: 10px; color: var(--text-muted); }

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
</style>
