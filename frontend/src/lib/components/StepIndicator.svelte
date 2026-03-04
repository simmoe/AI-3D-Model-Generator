<script lang="ts">
  import type { WizardStep } from '$lib/stores/wizard';

  export let current: WizardStep;

  const steps: { n: WizardStep; label: string; icon: string }[] = [
    { n: 1, label: 'Skitse',   icon: '1' },
    { n: 2, label: 'Koncept',  icon: '2' },
    { n: 3, label: 'Opdel',    icon: '3' },
    { n: 4, label: 'Design',   icon: '4' },
    { n: 5, label: 'Saml',     icon: '5' },
    { n: 6, label: 'Print',    icon: '6' }
  ];
</script>

<div class="step-indicator">
  {#each steps as step, i}
    <div class="step" class:active={current === step.n} class:done={current > step.n}>
      <div class="step-bubble">
        {#if current > step.n}
          <span class="check">✓</span>
        {:else}
          <span class="icon">{step.icon}</span>
        {/if}
      </div>
      <span class="step-label">{step.label}</span>
    </div>
    {#if i < steps.length - 1}
      <div class="connector" class:filled={current > step.n}></div>
    {/if}
  {/each}
</div>

<style>
  .step-indicator {
    display: flex;
    align-items: center;
    gap: 0;
    padding: 8px 0;
  }
  .step {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 6px;
    flex-shrink: 0;
  }
  .step-bubble {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--surface2);
    border: 2px solid var(--border);
    font-size: 16px;
    transition: all 0.2s;
  }
  .step.active .step-bubble {
    background: var(--accent-dim);
    border-color: var(--accent);
    box-shadow: 0 0 0 4px rgba(99,102,241,0.12);
  }
  .step.done .step-bubble {
    background: var(--success);
    border-color: var(--success);
  }
  .check { color: white; font-weight: bold; font-size: 16px; }
  .step-label {
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.05em;
    color: var(--text-muted);
    text-transform: uppercase;
  }
  .step.active .step-label { color: var(--accent-hover); }
  .step.done .step-label { color: var(--success); }
  .connector {
    flex: 1;
    height: 2px;
    background: var(--border);
    margin-bottom: 24px;
    transition: background 0.2s;
    min-width: 24px;
  }
  .connector.filled { background: var(--success); }
</style>
