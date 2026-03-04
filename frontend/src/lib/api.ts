const BASE = '/api'

// Standard timeout for kortvarige kald (15s), lange AI-kald (90s), og billedgenerering med retries (5min)
const DEFAULT_TIMEOUT = 15_000
const AI_TIMEOUT = 90_000
const IMAGE_GEN_TIMEOUT = 300_000

function timeoutSignal(ms: number): AbortSignal {
  const controller = new AbortController()
  setTimeout(() => controller.abort(), ms)
  return controller.signal
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail ?? 'Ukendt fejl fra serveren')
  }
  return res.json()
}

// ── Trin 2: Renderer referencebillede ──────────────────────────────────
export async function renderReference(
  imageBase64: string,
  prompt: string
): Promise<{ rendered_image_b64: string; revised_prompt: string; mime?: string; model?: string; nano_error?: string }> {
  return handleResponse(
    await fetch(`${BASE}/generate/render-reference`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image_base64: imageBase64, prompt })
    })
  )
}

// ── Trin 2: Juster eksisterende referencebillede ───────────────────────
export async function tweakReference(
  existingImageB64: string,
  tweakPrompt: string,
  originalPrompt: string = ''
): Promise<{ rendered_image_b64: string; revised_prompt: string; mime?: string; model?: string }> {
  return handleResponse(
    await fetch(`${BASE}/generate/tweak-reference`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        existing_image_b64: existingImageB64,
        tweak_prompt: tweakPrompt,
        original_prompt: originalPrompt
      }),
      signal: timeoutSignal(AI_TIMEOUT)
    })
  )
}

// ── Trin 2: Generer konceptmodel (3D) ───────────────────────────────────
export async function generateFromImage(
  imageBase64: string,
  prompt: string
): Promise<{ task_id: string }> {
  return handleResponse(
    await fetch(`${BASE}/generate/image-to-3d`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image_base64: imageBase64, prompt })
    })
  )
}

export async function pollGenerationStatus(taskId: string): Promise<{
  status: string
  progress: number
  model_url: string | null
  thumbnail_url: string | null
}> {
  return handleResponse(
    await fetch(`${BASE}/generate/status/${taskId}`)
  )
}

// ── Trin 2: AI-forbedring af prompt ────────────────────────────────────
export async function enhanceDesignPrompt(
  userPrompt: string,
  hasSketch: boolean
): Promise<{ enhanced_prompt: string }> {
  return handleResponse(
    await fetch(`${BASE}/generate/enhance-design-prompt`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_prompt: userPrompt, has_sketch: hasSketch })
    })
  )
}

// ── Trin 3: Komponentbibliotek ──────────────────────────────────────────
export async function listComponents(): Promise<{ components: Record<string, unknown>[] }> {
  return handleResponse(
    await fetch(`${BASE}/design/components`)
  )
}

// ── Trin 3: AI-dekomponering ────────────────────────────────────────────
export async function decomposeProduct(
  productDescription: string,
  selectedComponents: string[],
  conceptImageB64?: string
): Promise<{
  parts: { name: string; description: string; role: string; components: string[]; suggested_dimensions?: Record<string, number>; interfaces?: { connects_to: string; type: string; parameters?: Record<string, number>; description?: string }[] }[]
  shared_parameters?: Record<string, number>
  assembly_notes: string
  print_notes: string
  design_summary?: string
}> {
  return handleResponse(
    await fetch(`${BASE}/design/decompose`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_description: productDescription,
        selected_components: selectedComponents,
        concept_image_b64: conceptImageB64 ?? null
      }),
      signal: timeoutSignal(AI_TIMEOUT)
    })
  )
}

// ── Trin 3: Render konceptbillede for en enkelt del ─────────────────────
export async function renderPartConcept(
  partName: string,
  partDescription: string,
  partRole: string,
  productDescription: string,
  conceptImageB64?: string
): Promise<{
  part_name: string
  part_image_b64: string
  mime: string
  prompt_used: string
}> {
  return handleResponse(
    await fetch(`${BASE}/design/render-part-concept`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        part_name: partName,
        part_description: partDescription,
        part_role: partRole,
        product_description: productDescription,
        concept_image_b64: conceptImageB64 ?? null
      }),
      signal: timeoutSignal(IMAGE_GEN_TIMEOUT)
    })
  )
}

// ── Trin 4: Generer enkelt del (OpenSCAD + STL) ────────────────────────
export async function generatePart(
  partSpec: { name: string; description: string; role: string; components: string[]; interfaces?: { connects_to: string; type: string; parameters?: Record<string, number>; description?: string }[] },
  productContext: string,
  wallThickness: number = 2.0,
  tolerance: number = 0.3,
  selectedComponents: string[] = [],
  conceptImageB64?: string,
  sharedParameters: Record<string, number> = {}
): Promise<{
  scad_code: string
  stl_url: string | null
  compile_log: string
  compile_success: boolean
  part_name: string
}> {
  return handleResponse(
    await fetch(`${BASE}/design/generate-part`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        part_spec: partSpec,
        product_context: productContext,
        wall_thickness: wallThickness,
        tolerance,
        selected_components: selectedComponents,
        concept_image_b64: conceptImageB64 ?? null,
        shared_parameters: sharedParameters
      }),
      signal: timeoutSignal(AI_TIMEOUT)
    })
  )
}

// ── Trin 4: Forfin del med feedback ─────────────────────────────────────
export async function refinePart(
  scadCode: string,
  feedback: string,
  partSpec: { name: string; description: string; role: string; components: string[] }
): Promise<{
  scad_code: string
  stl_url: string | null
  compile_log: string
  compile_success: boolean
  part_name: string
}> {
  return handleResponse(
    await fetch(`${BASE}/design/refine-part`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        scad_code: scadCode,
        feedback,
        part_spec: partSpec
      }),
      signal: timeoutSignal(AI_TIMEOUT)
    })
  )
}

// ── Trin 4: Kompiler raa OpenSCAD-kode ──────────────────────────────────
export async function compileScad(
  scadCode: string,
  filename?: string
): Promise<{ success: boolean; stl_url: string | null; log: string }> {
  return handleResponse(
    await fetch(`${BASE}/design/compile`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ scad_code: scadCode, filename })
    })
  )
}

// ── Trin 6: Reparer mesh ────────────────────────────────────────────────
export async function repairModel(modelUrl: string): Promise<{
  repaired_url: string
  report: string
}> {
  return handleResponse(
    await fetch(`${BASE}/repair/mesh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model_url: modelUrl })
    })
  )
}

// ── Trin 6: Slice ───────────────────────────────────────────────────────
export interface SliceInfo {
  print_time?: string
  layers?: number
  filament_mm?: number
  filament_g?: number
}

export async function sliceModel(modelPath: string, settings: Record<string, unknown> = {}): Promise<{
  gcode_url: string
  info: SliceInfo
}> {
  return handleResponse(
    await fetch(`${BASE}/printer/slice`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model_path: modelPath, settings })
    })
  )
}

export async function listPrinters(): Promise<{ ports: string[] }> {
  return handleResponse(await fetch(`${BASE}/printer/ports`))
}

export async function startPrint(gcodeUrl: string, port: string): Promise<{ message: string }> {
  return handleResponse(
    await fetch(`${BASE}/printer/print`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ gcode_url: gcodeUrl, port })
    })
  )
}

export async function getPrintStatus(): Promise<{
  status: string
  progress: number
  message: string
}> {
  return handleResponse(await fetch(`${BASE}/printer/status`))
}
