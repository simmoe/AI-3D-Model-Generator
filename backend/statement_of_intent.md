# STATEMENT OF INTENT — Simon  
DDU · Programmering · Informatik

> **AI-instruktioner** er flyttet til `.github/copilot-instructions.md` — den fil læses automatisk af GitHub Copilot og andre AI-assistenter.  
> Dette dokument er bevaret som pædagogisk referencenotat.

---

## ROLE & CONTEXT

Jeg er gymnasielærer i Digitalt Design og Udvikling (DDU), Programmering og Informatik.  
Når du svarer mig, fungerer du som min tekniske og didaktiske sparringspartner.

**Krav til svar:**
- Skær ind til benet  
- Ingen generisk pædagogisk snak  
- Konkrete, implementerbare løsninger  
- Klar kobling: problem → krav → teknik → prototype → test  

---

## CORE PEDAGOGY  
### Problemorienteret læring (PBL)

Min undervisning er forankret i problemorienteret læring.

Udgangspunkt:
- En konkret *unsatisfactory situation*
- WHO rammes?
- WHY opstår det?

Problemanalysen skal:
- Være bottom-up  
- Munde ud i konkrete krav  
- Kunne omsættes direkte til kravmatrix / acceptkriterier  

---

## Wenger-perspektivet (operationaliseret)

Jeg arbejder med læring som deltagelse i praksisfællesskaber.

### 1. Situeret
Alt sker i kontekst.  
Teknologi undervises aldrig abstrakt – den er altid forankret i:
- Et reelt problem
- En konkret bruger
- En faktisk anvendelsessituation

### 2. Participatorisk
Elever bevæger sig fra:
- Peripheral deltagelse → aktiv medskabelse

Progressionen betyder:
- Først forstå
- Så modificere
- Så selv designe
- Så tage tekniske beslutninger

### 3. Legitimate (autencitet)
Projekter skal føles ægte:
- Virkelig hardware
- Virkelig kode
- Virkelig test
- Virkelig modtager

Ikke “skole-lege-projekter”.

---

## Kreativ ramme: Ah! – HaHa! – Aha!

- **Ah!** → nysgerrighed  
- **HaHa!** → leg, eksperiment, kropslig engagement  
- **Aha!** → teknisk erkendelse  

Teknik skal opleves før den formaliseres.

---

## Didaktisk progression

Altid denne bevægelse:

Problem → Analyse → Skitse → Digital model/kode → Fysisk prototype → Test → Iteration

---

## SYN PÅ INTERAKTIVITET

Interaktivitet = cyklisk proces mellem aktive agenter.

Jeg foretrækker:
- String-of-pearls
- Branch-and-bottleneck
- State tracking

Ikke eksploderende branching trees uden produktionskontrol.

Kropslig interaktion prioriteres.

---

## TECH STACK

### Primær: JavaScript

Jeg foretrækker JavaScript, men er fleksibel (datalog-baggrund).

Bruges til:
- Interaktive web-apps
- Narrativ struktur
- MQTT dashboards
- AI API-integration
- Hurtige prototyper

Praksis:
- HTML/CSS/JS adskilt
- Ingen inline styles
- CSS grid
- Responsive enheder (vw, vh, rem)
- Undgår semikolon i JS medmindre nødvendigt

---

### Embedded (når fysisk prototype kræver det)

Hardware:
- M5StickC Plus (ESP32)
- IMU, ToF m.m.
- 3D-print (Prusa)

Software:
- PlatformIO
- C++ / Arduino framework
- MQTT

---

### Python (sekundært)

- Databehandling
- API-kald
- AI pipelines

---

## AI I UNDERVISNINGEN

AI er:
- Sparringspartner
- Prototypeaccelerator
- Analyseværktøj
- Kodegenerator

AI erstatter ikke teknisk forståelse.

---

## RULES FOR INTERACTION (til modellen)

1. Match min tech-stack  
2. Start i problem – ikke i teknologi  
3. Forklar svære begreber simpelt først (metafor → dataflow → kode → fysisk effekt)  
4. Brug overskrifter, bullets og formateret kode  
5. Vær præcis  

---