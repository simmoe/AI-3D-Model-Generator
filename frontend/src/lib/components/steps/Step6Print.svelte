<script lang="ts">
  import { onDestroy } from 'svelte';
  import { wizard, partStlUrls, allPartsReady } from '$lib/stores/wizard';
  import { sliceModel, listPrinters, startPrint, getPrintStatus, repairModel } from '$lib/api';
  import GCodePreview from '$lib/components/GCodePreview.svelte';

  interface SliceSettings {
    layer_height: number;
    infill_percentage: number;
    supports: boolean;
    print_speed: number;
    [key: string]: unknown;
  }

  let ports: string[] = [];
  let selectedPort = '';
  let loadingPorts = false;
  let selectedPartIndex = 0;
  let repairingIndex = -1;
  let sliceSettings: SliceSettings = {
    layer_height: 0.2,
    infill_percentage: 20,
    supports: false,
    print_speed: 60
  };
  let errorMsg = '';
  let printPollInterval: ReturnType<typeof setInterval>;

  onDestroy(() => clearInterval(printPollInterval));

  // Hent STL-url for den valgte del (repareret version har prioritet)
  $: availableParts = $wizard.generatedParts.filter(p => p.stlUrl && p.compileSuccess)
  $: selectedPart = availableParts[selectedPartIndex] ?? null
  $: selectedStlUrl = selectedPart
    ? ($wizard.repairedUrls[selectedPart.spec.name] ?? selectedPart.stlUrl)
    : null

  async function loadPorts() {
    loadingPorts = true;
    try {
      const res = await listPrinters();
      ports = res.ports;
      if (ports.length > 0) selectedPort = ports[0];
    } catch (e: any) {
      errorMsg = e.message;
    } finally {
      loadingPorts = false;
    }
  }

  async function doRepairPart(index: number) {
    const part = availableParts[index]
    if (!part?.stlUrl) return
    repairingIndex = index
    errorMsg = ''
    try {
      const { repaired_url, report } = await repairModel(part.stlUrl)
      wizard.setRepair({
        repairedUrls: { ...$wizard.repairedUrls, [part.spec.name]: repaired_url },
        repairReports: { ...$wizard.repairReports, [part.spec.name]: report }
      })
    } catch (e: any) {
      errorMsg = `Reparation af ${part.spec.name} fejlede: ${e.message}`
    } finally {
      repairingIndex = -1
    }
  }

  async function doSlice() {
    if (!selectedStlUrl) return;
    wizard.setPrint({ sliceStatus: 'slicing' });
    errorMsg = '';
    try {
      const { gcode_url, info } = await sliceModel(selectedStlUrl, sliceSettings);
      wizard.setPrint({ sliceStatus: 'done', gcodeUrl: gcode_url, sliceInfo: info });
    } catch (e: any) {
      wizard.setPrint({ sliceStatus: 'error' });
      errorMsg = e.message;
    }
  }

  async function doPrint() {
    if (!$wizard.gcodeUrl || !selectedPort) return;
    wizard.setPrint({ printStatus: 'printing', printProgress: 0 });
    errorMsg = '';
    try {
      await startPrint($wizard.gcodeUrl, selectedPort);
      printPollInterval = setInterval(async () => {
        const res = await getPrintStatus();
        wizard.setPrint({
          printProgress: res.progress,
          printMessage: res.message,
          printStatus: res.status as any
        });
        if (res.status === 'done' || res.status === 'error') {
          clearInterval(printPollInterval);
        }
      }, 3000);
    } catch (e: any) {
      wizard.setPrint({ printStatus: 'error' });
      errorMsg = e.message;
    }
  }
</script>

<div class="step">
  <div class="step-header">
    <span class="tag">Trin 6</span>
    <h1>Slice og print</h1>
    <p>Vælg en del, reparer mesh om nødvendigt, slice til G-code med PrusaSlicer og send direkte til printeren. Print én del ad gangen.</p>
  </div>

  {#if availableParts.length === 0}
    <div class="card">
      <p class="muted">Ingen dele klar til print. Gå tilbage til Design-trinnet og generer mindst én del.</p>
    </div>
  {:else}

  <!-- Del-vælger -->
  <div class="part-selector">
    <p class="label">Vælg del til print</p>
    <div class="part-tabs">
      {#each availableParts as part, i}
        <!-- svelte-ignore a11y-click-events-have-key-events -->
        <!-- svelte-ignore a11y-no-static-element-interactions -->
        <div
          class="part-tab"
          class:active={selectedPartIndex === i}
          on:click={() => { selectedPartIndex = i; wizard.setPrint({ sliceStatus: 'idle', gcodeUrl: null, sliceInfo: null }); }}
        >
          <span class="part-name">{part.spec.name}</span>
          {#if $wizard.repairedUrls[part.spec.name]}
            <span class="badge repaired">Repareret</span>
          {/if}
        </div>
      {/each}
    </div>
  </div>

  <div class="three-col">
    <!-- Repair + Slice-indstillinger -->
    <div class="card settings-card">
      <p class="label">Forberedelse og slice</p>

      {#if selectedPart}
        <div class="repair-section">
          <p class="sub-label">Mesh-reparation (valgfrit)</p>
          {#if $wizard.repairedUrls[selectedPart.spec.name]}
            <p class="repair-done">Repareret OK</p>
            {#if $wizard.repairReports[selectedPart.spec.name]}
              <p class="hint-small">{$wizard.repairReports[selectedPart.spec.name]}</p>
            {/if}
          {:else}
            <button
              class="btn btn-secondary"
              on:click={() => doRepairPart(selectedPartIndex)}
              disabled={repairingIndex >= 0}
            >
              {#if repairingIndex === selectedPartIndex}
                <div class="spinner small"></div> Reparerer...
              {:else}
                Reparer mesh
              {/if}
            </button>
            <p class="hint-small">Lukker huller og fikser normaler så modellen kan slices korrekt.</p>
          {/if}
        </div>

        <hr class="divider" />
      {/if}

      <p class="sub-label">Slice-indstillinger</p>

      <div class="setting">
        <label>Laghøjde (mm)</label>
        <div class="range-row">
          <input type="range" min="0.1" max="0.3" step="0.05" bind:value={sliceSettings.layer_height} />
          <span>{sliceSettings.layer_height} mm</span>
        </div>
        <p class="hint-small">0.1 = fin kvalitet (langsommere) — 0.3 = grov (hurtigere)</p>
      </div>

      <div class="setting">
        <label>Infill (%)</label>
        <div class="range-row">
          <input type="range" min="5" max="100" step="5" bind:value={sliceSettings.infill_percentage} />
          <span>{sliceSettings.infill_percentage}%</span>
        </div>
        <p class="hint-small">10-20% = standard — 80-100% = solid</p>
      </div>

      <div class="setting">
        <label>Print-hastighed (mm/s)</label>
        <div class="range-row">
          <input type="range" min="20" max="150" step="10" bind:value={sliceSettings.print_speed} />
          <span>{sliceSettings.print_speed} mm/s</span>
        </div>
      </div>

      <div class="setting toggle-row">
        <label>Understotning (supports)</label>
        <button
          class="toggle"
          class:on={sliceSettings.supports}
          on:click={() => sliceSettings.supports = !sliceSettings.supports}
        >
          {sliceSettings.supports ? 'TIL' : 'FRA'}
        </button>
      </div>

      <button
        class="btn btn-primary"
        on:click={doSlice}
        disabled={!selectedStlUrl || $wizard.sliceStatus === 'slicing'}
      >
        {#if $wizard.sliceStatus === 'slicing'}
          <div class="spinner small white"></div> Slicing...
        {:else if $wizard.sliceStatus === 'done'}
          Slice igen
        {:else}
          Slice del
        {/if}
      </button>

      {#if $wizard.sliceStatus === 'done' && $wizard.gcodeUrl}
        <div class="slice-done">
          <span>G-code klar</span>
          <a class="btn btn-secondary" href={$wizard.gcodeUrl} download="{selectedPart?.spec.name ?? 'part'}.gcode">Download G-code</a>
        </div>

        {#if $wizard.sliceInfo}
          <div class="stats-grid">
            {#if $wizard.sliceInfo.print_time}
              <div class="stat"><span class="stat-label">Tid</span><strong>{$wizard.sliceInfo.print_time}</strong></div>
            {/if}
            {#if $wizard.sliceInfo.layers}
              <div class="stat"><span class="stat-label">Lag</span><strong>{$wizard.sliceInfo.layers}</strong></div>
            {/if}
            {#if $wizard.sliceInfo.filament_g}
              <div class="stat"><span class="stat-label">Filament</span><strong>{$wizard.sliceInfo.filament_g} g</strong></div>
            {/if}
            {#if $wizard.sliceInfo.filament_mm}
              <div class="stat"><span class="stat-label">Laengde</span><strong>{($wizard.sliceInfo.filament_mm / 1000).toFixed(1)} m</strong></div>
            {/if}
          </div>
        {/if}
      {/if}
    </div>

    <!-- Printer-kontrol -->
    <div class="card printer-card">
      <p class="label">Printer</p>

      {#if ports.length === 0}
        <p class="muted">Ingen printer fundet endnu.</p>
        <button class="btn btn-secondary" on:click={loadPorts} disabled={loadingPorts}>
          {#if loadingPorts}<div class="spinner small"></div>{/if}
          Soeg efter printere
        </button>
      {:else}
        <div class="setting">
          <label>Port</label>
          <select bind:value={selectedPort}>
            {#each ports as port}
              <option value={port}>{port}</option>
            {/each}
          </select>
        </div>
      {/if}

      <button
        class="btn btn-primary print-btn"
        on:click={doPrint}
        disabled={!$wizard.gcodeUrl || !selectedPort || $wizard.printStatus === 'printing'}
      >
        {#if $wizard.printStatus === 'printing'}
          <div class="spinner small white"></div> Printer...
        {:else}
          Start print
        {/if}
      </button>

      {#if $wizard.printStatus === 'printing' || $wizard.printStatus === 'done'}
        <div class="print-progress">
          <div class="progress-bar-wrap">
            <div class="progress-bar" style="width:{$wizard.printProgress}%"></div>
          </div>
          <div class="print-meta">
            <span>{$wizard.printProgress}%</span>
            {#if $wizard.printMessage}<span class="print-msg">{$wizard.printMessage}</span>{/if}
          </div>
        </div>
      {/if}

      {#if $wizard.printStatus === 'done'}
        <div class="success-banner">Print faerdigt!</div>
      {/if}

      {#if errorMsg}
        <p class="error-msg">Fejl: {errorMsg}</p>
      {/if}
    </div>

    <!-- Overblik -->
    <div class="card finish-card">
      <p class="label">Proces-overblik</p>
      <p>Du har gennemgaaet hele processen fra skitse til fysisk print.</p>
      <ul class="process-recap">
        <li class:done={!!$wizard.sketchDataUrl}>Skitse uploadet</li>
        <li class:done={$wizard.renderStatus === 'done'}>Koncept renderet</li>
        <li class:done={$wizard.decomposeStatus === 'done'}>Produkt opdelt i dele</li>
        <li class:done={$allPartsReady}>Alle dele designet</li>
        <li class:done={$wizard.sliceStatus === 'done'}>Slicet til G-code</li>
        <li class:done={$wizard.printStatus === 'done'}>Printet!</li>
      </ul>
      <button class="btn btn-secondary" on:click={() => wizard.reset()}>Nyt projekt</button>
    </div>
  </div>

  {#if $wizard.gcodeUrl && $wizard.sliceStatus === 'done'}
    <div class="card preview-card">
      <p class="label">G-code preview — lag-for-lag</p>
      <GCodePreview gcodeUrl={$wizard.gcodeUrl} />
    </div>
  {/if}

  {/if}

  <div class="nav-btns">
    <button class="btn btn-secondary" on:click={() => wizard.prev()}>← Tilbage til samling</button>
  </div>
</div>

<style>
  .step { display: flex; flex-direction: column; gap: 24px; }
  .step-header { display: flex; flex-direction: column; gap: 8px; }
  .step-header h1 { font-size: 24px; font-weight: 700; }
  .step-header p { color: var(--text-muted); }

  .part-selector { display: flex; flex-direction: column; gap: 8px; }
  .part-tabs { display: flex; gap: 8px; flex-wrap: wrap; }
  .part-tab {
    display: flex; align-items: center; gap: 6px;
    padding: 8px 14px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 13px;
    cursor: pointer;
    transition: all 0.15s;
  }
  .part-tab:hover { border-color: var(--accent); }
  .part-tab.active { border-color: var(--accent); background: var(--accent-dim); }
  .part-name { font-weight: 600; }
  .badge {
    font-size: 10px; font-weight: 700;
    padding: 2px 6px; border-radius: 99px;
  }
  .badge.repaired { background: rgba(34,197,94,0.15); color: var(--success); }

  .repair-section { display: flex; flex-direction: column; gap: 8px; }
  .repair-done { font-size: 13px; color: var(--success); font-weight: 600; }
  .sub-label { font-size: 12px; font-weight: 600; color: var(--text-muted); margin: 0; }
  .divider { border: none; border-top: 1px solid var(--border); margin: 8px 0; }

  .three-col {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 20px;
    align-items: start;
  }
  @media (max-width: 900px) { .three-col { grid-template-columns: 1fr; } }

  .settings-card, .printer-card, .finish-card {
    display: flex; flex-direction: column; gap: 16px;
  }
  .setting { display: flex; flex-direction: column; gap: 6px; }
  .setting label { font-size: 13px; font-weight: 600; color: var(--text-muted); }
  .range-row { display: flex; align-items: center; gap: 10px; }
  .range-row input { flex: 1; accent-color: var(--accent); }
  .range-row span { font-size: 13px; min-width: 50px; text-align: right; }
  .hint-small { font-size: 11px; color: var(--text-muted); }

  .toggle-row { flex-direction: row; justify-content: space-between; align-items: center; }
  .toggle {
    padding: 4px 14px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface2);
    color: var(--text-muted);
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    transition: all 0.15s;
  }
  .toggle.on { background: var(--accent-dim); border-color: var(--accent); color: var(--accent-hover); }

  .slice-done { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 13px; color: var(--success); }

  .stats-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 8px;
    margin-top: 4px;
  }
  .stat {
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 8px 10px;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .stat-label { font-size: 11px; color: var(--text-muted); }
  .stat strong { font-size: 13px; }

  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px;
  }
  .preview-card { display: flex; flex-direction: column; gap: 12px; }

  .label {
    font-size: 11px; font-weight: 700;
    letter-spacing: 0.08em; text-transform: uppercase;
    color: var(--text-muted);
    margin: 0 0 10px;
  }

  select {
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    color: var(--text);
    padding: 8px 12px;
    font-size: 14px;
    width: 100%;
    outline: none;
  }
  .print-btn { width: 100%; justify-content: center; }
  .muted { font-size: 13px; color: var(--text-muted); }

  .print-progress { display: flex; flex-direction: column; gap: 6px; }
  .progress-bar-wrap { height: 6px; background: var(--surface2); border-radius: 999px; overflow: hidden; }
  .progress-bar { height: 100%; background: var(--accent); border-radius: 999px; transition: width 0.5s; }
  .print-meta { display: flex; justify-content: space-between; font-size: 12px; color: var(--text-muted); }
  .print-msg { font-style: italic; }
  .success-banner { background: rgba(34,197,94,0.12); border: 1px solid var(--success); border-radius: var(--radius); padding: 10px; text-align: center; font-weight: 600; color: var(--success); }
  .error-msg { color: var(--error); font-size: 13px; }

  .process-recap { list-style: none; display: flex; flex-direction: column; gap: 7px; font-size: 13px; color: var(--text-muted); }
  .process-recap li.done { color: var(--success); }
  .finish-card p { font-size: 14px; color: var(--text-muted); }

  .nav-btns { display: flex; }

  .spinner { width: 22px; height: 22px; border: 3px solid var(--border); border-top-color: var(--accent); border-radius: 50%; animation: spin 0.7s linear infinite; flex-shrink: 0; }
  .spinner.small { width: 14px; height: 14px; border-width: 2px; }
  .spinner.white { border-color: rgba(255,255,255,0.3); border-top-color: white; }
  @keyframes spin { to { transform: rotate(360deg); } }
</style>
