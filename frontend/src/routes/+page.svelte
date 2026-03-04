<script lang="ts">
  import { wizard } from '$lib/stores/wizard'
  import StepIndicator from '$lib/components/StepIndicator.svelte'
  import Step1Upload from '$lib/components/steps/Step1Upload.svelte'
  import Step2Render from '$lib/components/steps/Step2Render.svelte'
  import Step3Decompose from '$lib/components/steps/Step3Decompose.svelte'
  import Step4Design from '$lib/components/steps/Step4Design.svelte'
  import Step5Assembly from '$lib/components/steps/Step5Assembly.svelte'
  import Step6Print from '$lib/components/steps/Step6Print.svelte'
</script>

<div class="app-shell">
  <header class="app-header">
    <div class="header-inner">
      <div class="logo">
        <span class="logo-icon">⬡</span>
        <span class="logo-text">DDU <strong>3D Wizard</strong></span>
      </div>
      <button class="btn btn-secondary reset-btn" on:click={() => wizard.reset()}>
        ↺ Start forfra
      </button>
    </div>
  </header>

  <main class="wizard-main">
    <StepIndicator current={$wizard.step} />

    <div class="step-container">
      {#if $wizard.step === 1}
        <Step1Upload />
      {:else if $wizard.step === 2}
        <Step2Render />
      {:else if $wizard.step === 3}
        <Step3Decompose />
      {:else if $wizard.step === 4}
        <Step4Design />
      {:else if $wizard.step === 5}
        <Step5Assembly />
      {:else if $wizard.step === 6}
        <Step6Print />
      {/if}
    </div>
  </main>
</div>

<style>
  .app-shell {
    min-height: 100vh;
    display: flex;
    flex-direction: column;
  }
  .app-header {
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 0 24px;
    height: 60px;
    flex-shrink: 0;
    position: sticky;
    top: 0;
    z-index: 10;
  }
  .header-inner {
    max-width: 1100px;
    margin: 0 auto;
    height: 100%;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .logo {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 16px;
    color: var(--text);
  }
  .logo-icon {
    font-size: 22px;
    color: var(--accent);
  }
  .reset-btn {
    padding: 6px 14px;
    font-size: 13px;
  }
  .wizard-main {
    flex: 1;
    max-width: 1100px;
    width: 100%;
    margin: 0 auto;
    padding: 32px 24px 64px;
    display: flex;
    flex-direction: column;
    gap: 32px;
  }
  .step-container {
    flex: 1;
  }
</style>
