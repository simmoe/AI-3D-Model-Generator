# DDU 3D Wizard — Eksperimentel prototype

**Status: Afsluttet som forskningseksperiment (marts 2026)**

Et forsog paa at bygge en sammenhaengende pipeline fra haandtegnet skitse til fysisk 3D-print, drevet af AI-modeller. Udviklet som undervisningsvaerktoj til DDU (Digitalt Design og Udvikling) paa gymnasieniveau.

Projektet naede langt nok til at afsloere fundamentale begraensninger i den nuvaerende generation af AI-modeller — og det er i sig selv et vaerdifuldt resultat.

---

## Intentionen

Ideen var enkel og ambitioes:

```
Skitse  ->  AI-render  ->  Dekomponering  ->  CAD-kode  ->  STL  ->  Slice  ->  Print
```

En elev tegner en skitse i haanden. AI genererer et flot konceptbillede. En anden AI analyserer billedet og opdeler produktet i printbare dele. For hver del genererer en LLM parametrisk Python-kode (build123d) der kan kompileres til en praecis STL-fil. Filen repareres, slices og sendes direkte til en 3D-printer via USB.

Hele flowet i een webapplikation. Ingen forudgaaende CAD-erfaring nødvendig.

---

## Hvad der virker

**Trin 1-3 fungerer godt:**

| Trin | Funktion | Status |
|---|---|---|
| 1 — Skitse | Upload foto eller tegn direkte i browseren | Fungerer |
| 2 — AI-render | nano-banana-pro (Gemini 3 Pro) genererer flot konceptbillede fra skitsen | Fungerer |
| 3 — Dekomponering | GPT-4o analyserer billedet og foreslaar opdeling i dele med interfaces og delte maal | Fungerer |

Billedgenereringen er overbevisende. Dekomponeringen med shared_parameters og interface-specifikationer er elegant. Naar GPT-4o ser et konceptbillede af en kop med laag, returnerer den to dele med praecise lip_fit-specifikationer og delte diametermaal.

**Trin 5-6 fungerer ogsaa:**

| Trin | Funktion | Status |
|---|---|---|
| 5 — Samling | 3D-preview af alle dele, STL-download, tjekliste | Fungerer (naar STL eksisterer) |
| 6 — Print | Mesh-reparation via trimesh, slicing via PrusaSlicer CLI, USB-print via pyserial | Fungerer |

---

## Hvor det bryder sammen

**Trin 4 er det kritiske skridt — og det er her eksperimentet rammer muren.**

Opgaven: GPT-4o modtager en delbeskrivelse, et konceptbillede og interface-krav, og skal generere build123d Python-kode der producerer en praecis, printbar STL-fil.

### Problemet i en saetning

LLM'er er gode til at skrive kode der *kompilerer*. De er daarlige til at skrive kode der producerer den *rigtige form*.

### Konkrete observationer

**1. Formen matcher ikke billedet**
Naar en elev tegner en organisk vase med boelgende sider, genererer GPT-4o typisk en simpel cylinder med en fillet paa toppen. Modellen har ingen reel spatial reasoning — den oversaetter sproget "boelgende sider" til den enkleste geometri den kender.

**2. Build123d er for eksotisk**
Build123d er et relativt niche Python CAD-bibliotek. GPT-4o's traeningsdata indeholder langt mindre build123d-kode end f.eks. OpenSCAD. Resultatet er hyppige API-fejl:
- `export_stl` kaldt som metode i stedet for modulfunktion
- `offset()` forvekslet med `shell()`
- `fillet()` med for stor radius der crasher geometrikernen
- Forkerte parameter-navne (`length` i stedet for `width` paa SlotOverall)

Vi byggede en teknik-reference (`b123d_techniques.py`) med verificerede kodemonstre og injicerede den i system-prompten. Det hjalp paa kompileringsfejl, men ikke paa formmatching.

**3. Iterativ forfining loser det ikke**
Refine-loopet (elev giver feedback -> GPT-4o justerer kode) producerer variationer over den samme grundlaeggende geometri. Modellen "forstaar" ikke at flytte et haandtag 5mm til venstre — den tilfojer i stedet en ny cylinder og haaber det ligner.

**4. Interface-dimensioner holder ikke**
Selvom shared_parameters definerer praecise maal (f.eks. `body_outer_diameter = 80`, `tolerance = 0.3`), producerer LLM'en ofte kode hvor de faktiske dimensioner afviger. Et laag der skulle have indvendig diameter 80.3mm ender med 82mm fordi modellen "afrunder" i sin interne repraesentation.

---

## Teknologi-stak

| Lag | Teknologi | Rolle |
|---|---|---|
| Frontend | SvelteKit + TypeScript | 6-trins wizard UI |
| 3D viewer | Three.js 0.160 | STL-preview i browseren |
| Backend | FastAPI (Python 3.11) | API, CAD-kompilering, filhaandtering |
| Billedgenerering | Replicate: nano-banana-pro (primaer), FLUX-dev (fallback) | Konceptrender fra skitse |
| Dekomponering | OpenAI GPT-4o (vision) | Analyse af billede -> delspecifikationer |
| CAD-generering | OpenAI GPT-4o + build123d | Python-kode -> STL |
| Mesh-reparation | trimesh + scipy | Lukker huller, fikser normaler |
| Slicing | PrusaSlicer CLI | STL -> G-code |
| Printer | pyserial (USB) | Direkte print fra browser |

### API-forbrug og pris

| Model | Brug | Pris pr. kald |
|---|---|---|
| nano-banana-pro | Konceptrender + del-render | ~$0.15 (1K oploesning) |
| FLUX-dev | Fallback-render, tweak | ~$0.03 |
| GPT-4o | Decompose, generate-part, refine-part | ~$0.02-0.08 |
| GPT-4o-mini | Oversaettelse DK -> EN | ~$0.001 |

Et fuldt gennemlob (skitse -> alle dele genereret) koster typisk $0.50-1.50 afhaengigt af antal dele.

---

## Arkitektur

```
DDU 3D/
|-- frontend/                    SvelteKit UI
|   |-- src/
|       |-- lib/
|       |   |-- api.ts                    API-klient med timeout-haandtering
|       |   |-- stores/wizard.ts          Global state (parts, images, step)
|       |   |-- components/
|       |       |-- DrawingCanvas.svelte   Tegne-canvas
|       |       |-- ModelViewer.svelte     Three.js STL-viewer
|       |       |-- GCodePreview.svelte    G-code visualisering
|       |       |-- StepIndicator.svelte   Navigationsbar
|       |       |-- steps/
|       |           |-- Step1Upload.svelte      Skitse-upload/tegning
|       |           |-- Step2Render.svelte      AI-konceptbillede
|       |           |-- Step3Decompose.svelte   Dekomponering i dele
|       |           |-- Step4Design.svelte      CAD-kodegenerering (flaskehalsen)
|       |           |-- Step5Assembly.svelte    Samlet preview
|       |           |-- Step6Print.svelte       Repair + slice + print
|       |-- routes/
|           |-- +page.svelte              Wizard-container
|-- backend/                     FastAPI
    |-- main.py                           CORS, static files, router-mounting
    |-- routers/
    |   |-- design.py                     Decompose, render-part, generate-part, compile
    |   |-- generate.py                   Render-reference, tweak, image-to-3d
    |   |-- repair.py                     Trimesh mesh-reparation
    |   |-- printer.py                    PrusaSlicer CLI + pyserial
    |-- components/
        |-- library.json                  Elektronik-komponentbibliotek (Arduino, sensorer)
        |-- b123d_techniques.py           Verificerede build123d kodemonstre
```

---

## Hvad vi laerte

### 1. AI-billedgenerering er langt foran AI-kodegenerering til geometri

Trin 2 (skitse -> render) og trin 3 (render -> dekomponering) virker overraskende godt. nano-banana-pro kan tage en boerneskitse og producere et overbevisende produktrender. GPT-4o's vision-kapacitet kan analysere billedet og returnere strukturerede delspecifikationer.

Men i det oejeblik man beder en LLM om at *producere* praecis 3D-geometri som kode, kollapser kvaliteten. Der er et fundamentalt gap mellem at *beskrive* en form og at *konstruere* den matematisk.

### 2. Parametrisk CAD kraever spatial reasoning som LLM'er ikke har

At skrive CAD-kode er ikke det samme som at skrive webbapplikationer. En funktion der returnerer forkerte data er let at debugge — output er synligt i en log. En CAD-operation der producerer forkert geometri kraever 3D-visualisering og rummelig forestillingsevne for at diagnosticere. LLM'er mangler denne feedback-loop fuldstaendigt.

### 3. Det paedagogiske potentiale er reelt — men andetsteds

Projektet afslorer en vigtig skelnen for DDU-undervisningen:

- **AI som inspiration** (trin 1-3): Enormt potentiale. En elev kan gaa fra loes ide til konkret designspecifikation paa 5 minutter.
- **AI som konstruktoer** (trin 4): Upaalideligt. Eleverne mister tilliden naar koden fejler gentagne gange med uforstaaeligt output.

Den rigtige paedagogiske vej er sandsynligvis at bruge trin 1-3 som springbraet og derefter laere eleverne *faktisk CAD* (Fusion 360, Onshape, eller TinkerCAD for de yngre) i stedet for at lade AI gaette sig frem.

### 4. Replicate's API-konventioner er inkonsistente

Et konkret teknisk fund: Replicate bruger to forskellige endpoint-moenstre for modeller:
- **Version-baserede** (nano-banana-2, FLUX-dev): `POST /v1/predictions` med `{"version": "hash", ...}`
- **Model-baserede** (nano-banana-pro): `POST /v1/models/{owner}/{name}/predictions` med `{"input": {...}}`

Disse er ikke tydeligt dokumenteret og kostede adskillige timers debugging. `Prefer: wait` headeren har desuden en uannonceret max-vaerdi paa 60 sekunder.

---

## Mulige viderefoersler

Hvis nogen vil bygge videre paa dette, er her de mest lovende retninger:

**Skift fra kodegenerering til constraint-baseret modellering**
I stedet for at bede GPT-4o om at skrive build123d-kode, kunne man lade LLM'en udfylde en parametrisk skabelon med dimensioner. Et bibliotek af foruddefinerede former (cylinder, boks, L-beslag, enclosure) med justerbare parametre ville vaere langt mere paalideligt end fri kodegenerering.

**Brug image-to-3D i stedet for code-to-3D**
Modeller som Trellis, TripoSR og lignende image-to-mesh vaerktoejer producerer polygon-meshes direkte fra billeder. Kvaliteten er bedre end LLM-genereret kode, men meshene er ikke parametriske og ofte ikke printbare uden vasentlig reparation. Vi eksperimenterede med dette tidligt i projektet (se generate.py's image-to-3d endpoint), men besluttede at den parametriske vej havde stoerre potentiale. Det havde den — i teorien.

**Vent paa bedre modeller**
GPT-4o's spatial reasoning er maerkbart bedre end GPT-3.5's var. GPT-5 eller fremtidige specialiserede CAD-modeller vil sandsynligvis lukke gabet yderligere. Kodebasen er klar til at skifte model — det er eet parameter i et API-kald.

---

## Opsaetning (hvis du vil koere det)

### Forudsaetninger

- Node.js >= 18.x
- Python >= 3.11
- PrusaSlicer installeret (til slicing)
- API-noegler til Replicate og OpenAI

### Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Opret .env med noegler
cp .env.example .env
# Rediger .env: OPENAI_API_KEY, REPLICATE_API_KEY

uvicorn main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Aaben http://localhost:5173

---

## Kontekst

Udviklet af Simon, gymnasielaerer i DDU, Programmering og Informatik.

Projektet foelger problemorienteret laering (PBL) og Wengers praksisfaellesskabsteori: teknologi opleves foer den formaliseres. Eleverne skulle bevage sig fra observation -> modifikation -> selvstaendig design.

Pipelinen naede ikke hele vejen. Men de foerste tre trin — fra skitse til struktureret designspecifikation via AI — er en reel paedagogisk gevinst, og den del af koden er vaerd at genbruge.
