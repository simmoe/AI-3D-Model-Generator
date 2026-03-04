<script lang="ts">
  import { onMount } from 'svelte';
  import { wizard } from '$lib/stores/wizard';
  import { renderReference, enhanceDesignPrompt, tweakReference } from '$lib/api';

  let feedbackPrompt = '';
  let tweakPrompt = '';
  let errorMsg = '';
  let rendering = false;
  let tweaking = false;
  let usedModel = '';
  let fallbackReason = '';
  let suggestion = '';
  let suggestionDismissed = false;
  let renderElapsed = 0;
  let renderTimer: ReturnType<typeof setInterval> | null = null;

  function startRenderTimer() {
    renderElapsed = 0;
    renderTimer = setInterval(() => { renderElapsed++ }, 1000);
  }
  function stopRenderTimer() {
    if (renderTimer) { clearInterval(renderTimer); renderTimer = null; }
  }

  onMount(async () => {
    // Pre-populer feedback med den originale prompt
    if ($wizard.initialPrompt && !feedbackPrompt) {
      feedbackPrompt = $wizard.initialPrompt;
    }

    // Start rendering og AI-forbedring parallelt
    const renderPromise = ($wizard.renderStatus === 'idle' || $wizard.renderStatus === 'error')
      ? doRender($wizard.initialPrompt || '')
      : Promise.resolve();

    const enhancePromise = $wizard.initialPrompt
      ? (async () => {
          try {
            const hasSketch = !!$wizard.sketchDataUrl;
            const { enhanced_prompt } = await enhanceDesignPrompt($wizard.initialPrompt, hasSketch);
            // Vis kun forslaget hvis det faktisk er anderledes end originalen
            if (enhanced_prompt && enhanced_prompt !== $wizard.initialPrompt) {
              suggestion = enhanced_prompt;
            }
          } catch (e) {
            // Stille fejl — forslaget er valgfrit
          }
        })()
      : Promise.resolve();

    await Promise.all([renderPromise, enhancePromise]);
  });

  async function doRender(prompt: string) {
    if (!$wizard.sketchDataUrl) return;
    errorMsg = '';
    rendering = true;
    startRenderTimer();
    wizard.setGeneration({ renderStatus: 'rendering' });

    try {
      const base64 = $wizard.sketchDataUrl.split(',')[1];
      const { rendered_image_b64, revised_prompt, mime, model, nano_error } = await renderReference(base64, prompt);
      usedModel = model ?? '';
      fallbackReason = nano_error ?? '';
      const mimeType = mime ?? 'image/png';
      const dataUrl = `data:${mimeType};base64,${rendered_image_b64}`;
      const entry = { prompt, imageUrl: dataUrl, timestamp: new Date() };
      wizard.setGeneration({
        renderStatus: 'done',
        renderedReferenceUrl: dataUrl,
        revisedPrompt: revised_prompt,
        renderHistory: [...$wizard.renderHistory, entry],
        // Nulstil konceptmodel ved nyt render
        generationStatus: 'idle',
        generationTaskId: null,
        conceptModelUrl: null,
        modelThumbnailUrl: null,
      });
    } catch (e: any) {
      wizard.setGeneration({ renderStatus: 'error' });
      errorMsg = e.message;
    } finally {
      rendering = false;
      stopRenderTimer();
    }
  }

  function acceptSuggestion() {
    feedbackPrompt = suggestion;
    suggestion = '';
    suggestionDismissed = true;
  }

  function dismissSuggestion() {
    suggestionDismissed = true;
  }

  async function refine() {
    if (!feedbackPrompt.trim() || rendering || tweaking) return;
    const combined = [
      $wizard.initialPrompt,
      `Modification: ${feedbackPrompt.trim()}`
    ].filter(Boolean).join('. ');
    await doRender(combined);
    feedbackPrompt = '';
  }

  async function doTweak() {
    if (!tweakPrompt.trim() || rendering || tweaking) return;
    if (!$wizard.renderedReferenceUrl) return;

    errorMsg = '';
    tweaking = true;
    startRenderTimer();
    wizard.setGeneration({ renderStatus: 'rendering' });

    try {
      // Hent base64 fra det eksisterende billede
      const existingB64 = $wizard.renderedReferenceUrl.startsWith('data:')
        ? $wizard.renderedReferenceUrl.split(',')[1]
        : $wizard.renderedReferenceUrl;

      const { rendered_image_b64, revised_prompt, mime } = await tweakReference(
        existingB64,
        tweakPrompt.trim(),
        $wizard.initialPrompt || ''
      );

      const mimeType = mime ?? 'image/jpeg';
      const dataUrl = `data:${mimeType};base64,${rendered_image_b64}`;
      const entry = { prompt: `Justering: ${tweakPrompt.trim()}`, imageUrl: dataUrl, timestamp: new Date() };
      wizard.setGeneration({
        renderStatus: 'done',
        renderedReferenceUrl: dataUrl,
        revisedPrompt: revised_prompt,
        renderHistory: [...$wizard.renderHistory, entry],
        generationStatus: 'idle',
        generationTaskId: null,
        conceptModelUrl: null,
        modelThumbnailUrl: null,
      });
      tweakPrompt = '';
    } catch (e: any) {
      wizard.setGeneration({ renderStatus: 'error' });
      errorMsg = e.message;
    } finally {
      tweaking = false;
      stopRenderTimer();
    }
  }

  async function startOver() {
    wizard.setGeneration({ renderHistory: [], revisedPrompt: null, renderedReferenceUrl: null, renderStatus: 'idle' });
    usedModel = '';
    fallbackReason = '';
    wizard.prev();
  }

  let historyStrip: HTMLDivElement;
  $: if ($wizard.renderHistory.length && historyStrip) {
    setTimeout(() => historyStrip?.scrollTo({ left: 99999, behavior: 'smooth' }), 50);
  }
</script>

<div class="step">
  <div class="step-header">
    <span class="tag">Trin 2</span>
    <h1>Renderer referencebillede</h1>
    <p>AI'en renderer et professionelt referencebillede fra din skitse. Giv feedback i tekstfeltet for at justere — eller godkend og gå videre til 3D-generering.</p>
  </div>

  <div class="main-grid">

    <!-- Venstre: skitse + historik -->
    <div class="left-col">
      <div class="card sketch-card">
        <p class="label">Din originale skitse</p>
        {#if $wizard.sketchDataUrl}
          <img src={$wizard.sketchDataUrl} alt="Skitse" class="sketch-img" />
        {/if}
        {#if $wizard.initialPrompt}
          <p class="original-prompt">"{$wizard.initialPrompt}"</p>
        {/if}
      </div>

      {#if $wizard.renderHistory.length > 1}
        <div class="card history-card">
          <p class="label">Versioner ({$wizard.renderHistory.length})</p>
          <div class="history-strip" bind:this={historyStrip}>
            {#each $wizard.renderHistory as entry, i}
              <!-- svelte-ignore a11y-click-events-have-key-events -->
              <!-- svelte-ignore a11y-no-static-element-interactions -->
              <div
                class="history-thumb"
                class:current={entry.imageUrl === $wizard.renderedReferenceUrl}
                on:click={() => wizard.setGeneration({ renderedReferenceUrl: entry.imageUrl, renderStatus: 'done' })}
                title="v{i+1}: {entry.prompt.slice(0,60)}"
              >
                <img src={entry.imageUrl} alt="v{i+1}" />
                <span class="vbadge">v{i+1}</span>
              </div>
            {/each}
          </div>
        </div>
      {/if}
    </div>

    <!-- Højre: render + feedback -->
    <div class="right-col">
      <div class="card render-card">
        <p class="label">
          Referencebillede
          {#if $wizard.renderHistory.length > 0}
            <span class="vtag">version {$wizard.renderHistory.length}</span>
          {/if}
        </p>

        {#if rendering || $wizard.renderStatus === 'rendering'}
          <div class="render-loading">
            <div class="spinner large"></div>
            <p class="status-title pulse">Renderer{$wizard.renderHistory.length > 0 ? ' ny version' : ''}...</p>
            <p class="status-sub">
              {#if renderElapsed < 15}
                AI renderer billede. Typisk 10-30 sekunder.
              {:else if renderElapsed < 45}
                Stadig i gang... {renderElapsed}s
              {:else}
                Tager længere end normalt ({renderElapsed}s) — kan skyldes kø hos AI-tjenesten.
              {/if}
            </p>
          </div>

        {:else if $wizard.renderStatus === 'done' && $wizard.renderedReferenceUrl}
          <img src={$wizard.renderedReferenceUrl} alt="Referencebillede" class="render-img" />
          {#if usedModel === 'flux-dev'}
            <div class="fallback-notice">
              <span>Info:</span>
              <p>Renderet med <strong>FLUX-dev</strong> (fallback). Den primære model (nano-banana) kunne ikke bruges{fallbackReason ? `: ${fallbackReason}` : ''}. FLUX giver et brugbart referencebillede, men kender ikke din skitse som input. Prøv evt. at forfine med feedback nedenfor.</p>
            </div>
          {/if}

        {:else if $wizard.renderStatus === 'error'}
          <div class="error-box">
            <span>Fejl:</span>
            <div>
              <p class="status-title">Rendering mislykkedes</p>
              <p class="status-sub">{errorMsg}</p>
            </div>
          </div>
        {/if}
      </div>

      <!-- Feedback-loop panel -->
      <div class="card feedback-card">
        <p class="label">Beskriv dit design — jo mere præcist, jo bedre resultat</p>

        {#if suggestion && !suggestionDismissed}
          <div class="suggestion-box">
            <div class="suggestion-header">
              <span class="suggestion-label">AI-forslag til mere præcis beskrivelse</span>
              <button class="dismiss-btn" on:click={dismissSuggestion} title="Luk">x</button>
            </div>
            <p class="suggestion-text">{suggestion}</p>
            <div class="suggestion-actions">
              <button class="btn btn-primary btn-sm" on:click={acceptSuggestion}>Brug dette</button>
              <button class="btn btn-ghost btn-sm" on:click={dismissSuggestion}>Nej tak, jeg skriver selv</button>
            </div>
          </div>
        {/if}

        <textarea
          rows="4"
          placeholder="Beskriv form, materialer, maal og funktion. Eks: En rund skaal med haandtag, 10 cm diameter, glat overflade til noedder. Indeholder M5StickC Plus (48x26mm)."
          bind:value={feedbackPrompt}
          disabled={rendering || tweaking}
          on:keydown={(e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) refine(); }}
        ></textarea>

        {#if $wizard.renderStatus === 'done' && $wizard.renderedReferenceUrl}
          <div class="tweak-section">
            <p class="label tweak-label">Juster det nuvaerende billede</p>
            <p class="tweak-hint">Behold designet, men tilfoeej en lille aendring. Fx: "tilfoeej et haandtag", "goer den hoejere", "afrund kanterne".</p>
            <div class="tweak-row">
              <input
                type="text"
                placeholder="Hvad vil du aendre?"
                bind:value={tweakPrompt}
                disabled={rendering || tweaking}
                on:keydown={(e) => { if (e.key === 'Enter') doTweak(); }}
              />
              <button
                class="btn btn-accent"
                on:click={doTweak}
                disabled={!tweakPrompt.trim() || rendering || tweaking}
              >
                {#if tweaking}<div class="spinner small white"></div>{/if}
                Juster
              </button>
            </div>
          </div>
        {/if}

        <p class="hint">Ctrl+Enter sender ny version fra bunden / "Juster" bevarer det eksisterende design</p>

        <div class="tip-3d">
          <span class="tip-icon">Tip:</span>
          <span>Hver gang du sender får du en ny version. Tilføj detaljer som mål, form og funktion — det gør 3D-modellen meget bedre bagefter.</span>
        </div>

        <div class="actions">
          <button class="btn btn-ghost" on:click={startOver} disabled={rendering || tweaking}>
            Start forfra
          </button>
          <button class="btn btn-secondary" on:click={refine} disabled={!feedbackPrompt.trim() || rendering || tweaking}>
            {#if rendering}<div class="spinner small"></div>{/if}
            Send — render ny version
          </button>
          <button class="btn btn-primary" disabled={$wizard.renderStatus !== 'done' || rendering || tweaking} on:click={() => wizard.next()}>
            Opdel produkt
          </button>
        </div>
      </div>
    </div>

  </div>

  <div class="step-nav">
    <button class="btn btn-secondary" on:click={() => wizard.prev()}>← Tilbage til skitse</button>
  </div>
</div>

<style>
  .main-grid {
    display: grid;
    grid-template-columns: 1fr 1.5fr;
    gap: 20px;
    align-items: start;
  }
  .left-col, .right-col { display: flex; flex-direction: column; gap: 16px; }

  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px;
  }

  .sketch-img, .render-img {
    width: 100%;
    border-radius: 8px;
    display: block;
    background: #fff;
  }
  .render-img { box-shadow: 0 4px 20px rgba(0,0,0,0.25); }

  .fallback-notice {
    display: flex; gap: 8px; align-items: flex-start;
    background: rgba(245, 158, 11, 0.1);
    border: 1px solid rgba(245, 158, 11, 0.3);
    border-radius: 8px;
    padding: 10px 12px;
    margin-top: 10px;
    font-size: 12px;
    color: var(--text-muted);
    line-height: 1.5;
  }
  .fallback-notice span { font-size: 14px; flex-shrink: 0; margin-top: 1px; }
  .fallback-notice strong { color: var(--warning); }

  .original-prompt {
    margin: 10px 0 0;
    font-size: 12px;
    font-style: italic;
    color: var(--text-muted);
  }

  /* Historik */
  .history-strip {
    display: flex;
    gap: 8px;
    overflow-x: auto;
    padding-bottom: 4px;
    scrollbar-width: thin;
  }
  .history-thumb {
    position: relative;
    flex-shrink: 0;
    width: 70px; height: 70px;
    border-radius: 8px;
    overflow: hidden;
    cursor: pointer;
    border: 2px solid var(--border);
    opacity: 0.6;
    transition: opacity 0.15s, border-color 0.15s;
  }
  .history-thumb:hover { opacity: 0.9; }
  .history-thumb.current { border-color: var(--accent); opacity: 1; }
  .history-thumb img { width: 100%; height: 100%; object-fit: cover; }
  .vbadge {
    position: absolute; bottom: 2px; right: 4px;
    font-size: 9px; font-weight: 700;
    color: #fff; text-shadow: 0 1px 3px rgba(0,0,0,0.8);
  }

  /* Loading */
  .render-loading {
    display: flex; flex-direction: column;
    align-items: center; gap: 12px; padding: 52px 0;
  }

  .vtag {
    font-size: 10px; font-weight: 600;
    background: var(--accent-dim); color: var(--accent-hover);
    padding: 2px 8px; border-radius: 99px;
    margin-left: 8px;
    text-transform: none; letter-spacing: 0;
  }

  /* Feedback */
  textarea {
    width: 100%; box-sizing: border-box;
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: 8px;
    color: var(--text);
    font-size: 14px; font-family: inherit;
    padding: 10px 12px;
    resize: vertical;
  }
  textarea:focus { outline: none; border-color: var(--accent); }
  textarea:disabled { opacity: 0.5; }

  .hint { font-size: 11px; color: var(--text-muted); margin: 4px 0 12px; }

  .tip-3d {
    display: flex; gap: 8px; align-items: flex-start;
    background: rgba(99,102,241,0.08);
    border: 1px solid rgba(99,102,241,0.2);
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 12px;
    color: var(--text-muted);
    margin-bottom: 12px;
    line-height: 1.5;
  }
  .tip-icon { font-size: 14px; flex-shrink: 0; margin-top: 1px; }

  .actions {
    display: flex; gap: 8px; align-items: center; flex-wrap: wrap;
  }
  .actions .btn-primary { margin-left: auto; }

  /* AI-forslag */
  .suggestion-box {
    background: rgba(99, 102, 241, 0.06);
    border: 1px solid rgba(99, 102, 241, 0.25);
    border-radius: 8px;
    padding: 12px;
    margin-bottom: 12px;
  }
  .suggestion-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
  }
  .suggestion-label {
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: var(--accent);
  }
  .dismiss-btn {
    background: none; border: none;
    color: var(--text-muted); cursor: pointer;
    font-size: 14px; padding: 2px 6px;
    border-radius: 4px;
    line-height: 1;
  }
  .dismiss-btn:hover { background: var(--surface2); color: var(--text); }
  .suggestion-text {
    font-size: 13px;
    line-height: 1.6;
    color: var(--text);
    margin: 0 0 10px;
    white-space: pre-wrap;
  }
  .suggestion-actions {
    display: flex; gap: 8px;
  }
  .btn-sm {
    padding: 6px 12px;
    font-size: 12px;
  }

  .error-box {
    display: flex; gap: 12px; padding: 14px;
    background: rgba(239,68,68,0.08);
    border-radius: 8px; align-items: flex-start; font-size: 20px;
  }

  /* Spinners */
  .spinner {
    width: 22px; height: 22px;
    border: 3px solid var(--border);
    border-top-color: var(--accent);
    border-radius: 50%;
    animation: spin 0.7s linear infinite;
    flex-shrink: 0;
  }
  .spinner.large { width: 44px; height: 44px; border-width: 4px; }
  .spinner.small { width: 14px; height: 14px; border-width: 2px; }
  @keyframes spin { to { transform: rotate(360deg); } }

  .status-title { font-weight: 600; color: var(--text); margin: 0; }
  .status-sub   { font-size: 13px; color: var(--text-muted); margin: 4px 0 0; }
  .pulse        { animation: pulse 1.5s ease-in-out infinite; }
  @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.5} }

  .label {
    font-size: 11px; font-weight: 700;
    letter-spacing: 0.08em; text-transform: uppercase;
    color: var(--text-muted);
    margin: 0 0 10px;
    display: flex; align-items: center;
  }

  .step-nav { padding-top: 16px; border-top: 1px solid var(--border); }

  .btn-ghost {
    background: none;
    border: 1px solid var(--border);
    color: var(--text-muted);
    padding: 8px 14px; border-radius: 8px;
    font-size: 13px; cursor: pointer;
    transition: all 0.15s;
  }
  .btn-ghost:hover:not(:disabled) { border-color: var(--text-muted); color: var(--text); }
  .btn-ghost:disabled { opacity: 0.4; cursor: default; }

  /* Tweak-sektion */
  .tweak-section {
    margin-top: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--border);
  }
  .tweak-label { margin-bottom: 4px; }
  .tweak-hint {
    font-size: 12px;
    color: var(--text-muted);
    margin: 0 0 8px;
  }
  .tweak-row {
    display: flex;
    gap: 8px;
    align-items: center;
  }
  .tweak-row input {
    flex: 1;
    padding: 8px 12px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--bg);
    color: var(--text);
    font-size: 14px;
    font-family: inherit;
  }
  .tweak-row input:focus {
    outline: none;
    border-color: var(--accent);
    box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.2);
  }
  .btn-accent {
    padding: 8px 16px;
    border-radius: 8px;
    border: none;
    background: var(--accent);
    color: white;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    display: flex;
    align-items: center;
    gap: 6px;
    transition: all 0.15s;
    white-space: nowrap;
  }
  .btn-accent:hover:not(:disabled) { filter: brightness(1.1); }
  .btn-accent:disabled { opacity: 0.5; cursor: default; }
  .spinner.white { border-color: rgba(255,255,255,0.3); border-top-color: white; }
</style>

