import { writable, derived } from 'svelte/store'

export type WizardStep = 1 | 2 | 3 | 4 | 5 | 6

export type GenerationStatus = 'idle' | 'pending' | 'processing' | 'succeeded' | 'failed'

export interface RenderEntry {
  prompt: string
  imageUrl: string
  timestamp: Date
}

// Komponent fra backend-biblioteket
export interface ComponentInfo {
  id: string
  name: string
  category: string
  description: string
  dimensions: { width: number; depth: number; height: number; unit: string }
  mounting?: Record<string, unknown>
  ports?: Record<string, unknown>[]
  display?: Record<string, unknown>
}

// Interface mellem to dele (fra AI-dekomponering)
export interface PartInterface {
  connects_to: string
  type: string  // lip_fit, snap_fit, screw_post, press_fit, sliding_fit
  parameters?: Record<string, number>
  description?: string
}

// En del af produktet (fra AI-dekomponering)
export interface PartSpec {
  name: string
  description: string
  role: string
  components: string[]
  suggested_dimensions?: { width?: number; depth?: number; height?: number }
  interfaces?: PartInterface[]
}

// En genereret del med OpenSCAD-kode og STL
export interface GeneratedPart {
  spec: PartSpec
  scadCode: string | null
  stlUrl: string | null
  compileLog: string
  compileSuccess: boolean
  status: 'idle' | 'generating' | 'done' | 'error'
  revisions: number
}

export interface WizardState {
  step: WizardStep

  // Trin 1 -- Skitse
  sketchDataUrl: string | null
  sketchFile: File | null
  initialPrompt: string

  // Trin 2 -- Koncept (render + 3D preview)
  renderStatus: 'idle' | 'rendering' | 'done' | 'error'
  renderedReferenceUrl: string | null
  revisedPrompt: string | null
  renderHistory: RenderEntry[]
  currentRenderPrompt: string
  generationTaskId: string | null
  generationStatus: GenerationStatus
  generationProgress: number
  conceptModelUrl: string | null
  modelThumbnailUrl: string | null

  // Trin 3 -- Opdel (dekomponering + komponentvalg)
  selectedComponents: string[]
  productDescription: string
  designSummary: string
  parts: PartSpec[]
  partConceptImages: Record<string, string>  // part.name → data:image URL
  sharedParameters: Record<string, number>  // Delte maal mellem dele (fra decompose)
  assemblyNotes: string
  printNotes: string
  decomposeStatus: 'idle' | 'loading' | 'done' | 'error'

  // Trin 4 -- Design (parametrisk CAD per del)
  generatedParts: GeneratedPart[]
  activePartIndex: number
  wallThickness: number
  tolerance: number

  // Trin 5 -- Saml (preview + validering)
  assemblyValid: boolean
  assemblyErrors: string[]

  // Trin 6 -- Print (repair + slice + print)
  repairStatus: 'idle' | 'repairing' | 'done' | 'error'
  repairedUrls: Record<string, string>
  repairReports: Record<string, string>
  sliceStatus: 'idle' | 'slicing' | 'done' | 'error'
  gcodeUrl: string | null
  sliceInfo: { print_time?: string; layers?: number; filament_mm?: number; filament_g?: number } | null
  printStatus: 'idle' | 'printing' | 'done' | 'error'
  printProgress: number
  printMessage: string | null
}

const initialState: WizardState = {
  step: 1,

  // Trin 1
  sketchDataUrl: null,
  sketchFile: null,
  initialPrompt: '',

  // Trin 2
  renderStatus: 'idle',
  renderedReferenceUrl: null,
  revisedPrompt: null,
  renderHistory: [],
  currentRenderPrompt: '',
  generationTaskId: null,
  generationStatus: 'idle',
  generationProgress: 0,
  conceptModelUrl: null,
  modelThumbnailUrl: null,

  // Trin 3
  selectedComponents: [],
  productDescription: '',
  designSummary: '',
  parts: [],
  partConceptImages: {},
  sharedParameters: {},
  assemblyNotes: '',
  printNotes: '',
  decomposeStatus: 'idle',

  // Trin 4
  generatedParts: [],
  activePartIndex: 0,
  wallThickness: 2.0,
  tolerance: 0.3,

  // Trin 5
  assemblyValid: false,
  assemblyErrors: [],

  // Trin 6
  repairStatus: 'idle',
  repairedUrls: {},
  repairReports: {},
  sliceStatus: 'idle',
  gcodeUrl: null,
  sliceInfo: null,
  printStatus: 'idle',
  printProgress: 0,
  printMessage: null
}

function createWizardStore() {
  const { subscribe, set, update } = writable<WizardState>(initialState)

  return {
    subscribe,
    goTo: (step: WizardStep) => update(s => ({ ...s, step })),
    next: () => update(s => ({ ...s, step: Math.min(s.step + 1, 6) as WizardStep })),
    prev: () => update(s => ({ ...s, step: Math.max(s.step - 1, 1) as WizardStep })),
    reset: () => set(initialState),

    // Trin 1
    setSketch: (dataUrl: string, file?: File) =>
      update(s => ({ ...s, sketchDataUrl: dataUrl, sketchFile: file ?? null })),
    setInitialPrompt: (prompt: string) =>
      update(s => ({ ...s, initialPrompt: prompt })),

    // Trin 2
    setGeneration: (patch: Partial<WizardState>) =>
      update(s => ({ ...s, ...patch })),

    // Trin 3
    setComponents: (ids: string[]) =>
      update(s => ({ ...s, selectedComponents: ids })),
    toggleComponent: (id: string) =>
      update(s => {
        const has = s.selectedComponents.includes(id)
        return {
          ...s,
          selectedComponents: has
            ? s.selectedComponents.filter(c => c !== id)
            : [...s.selectedComponents, id]
        }
      }),
    setDecomposition: (parts: PartSpec[], assemblyNotes: string, printNotes: string, designSummary?: string, sharedParameters?: Record<string, number>) =>
      update(s => ({
        ...s,
        parts,
        assemblyNotes,
        printNotes,
        designSummary: designSummary || '',
        sharedParameters: sharedParameters || {},
        decomposeStatus: 'done' as const,
        partConceptImages: {},  // Nulstil ved ny dekomponering
        generatedParts: parts.map(spec => ({
          spec,
          scadCode: null,
          stlUrl: null,
          compileLog: '',
          compileSuccess: false,
          status: 'idle' as const,
          revisions: 0
        }))
      })),

    // Trin 3 — konceptbillede per del
    setPartConceptImage: (partName: string, dataUrl: string) =>
      update(s => ({
        ...s,
        partConceptImages: { ...s.partConceptImages, [partName]: dataUrl }
      })),

    // Trin 4
    setActivePart: (index: number) =>
      update(s => ({ ...s, activePartIndex: index })),
    updatePart: (index: number, patch: Partial<GeneratedPart>) =>
      update(s => {
        const parts = [...s.generatedParts]
        parts[index] = { ...parts[index], ...patch }
        return { ...s, generatedParts: parts }
      }),

    // Trin 5+6
    setRepair: (patch: Partial<WizardState>) =>
      update(s => ({ ...s, ...patch })),
    setPrint: (patch: Partial<WizardState>) =>
      update(s => ({ ...s, ...patch }))
  }
}

export const wizard = createWizardStore()

// Alle STL-urls fra genererede dele
export const partStlUrls = derived(wizard, $w =>
  $w.generatedParts
    .filter(p => p.stlUrl && p.compileSuccess)
    .map(p => ({ name: p.spec.name, url: p.stlUrl! }))
)

// Er alle dele genereret OK?
export const allPartsReady = derived(wizard, $w =>
  $w.generatedParts.length > 0 &&
  $w.generatedParts.every(p => p.compileSuccess && p.stlUrl)
)
