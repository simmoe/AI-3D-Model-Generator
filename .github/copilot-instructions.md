# AI Instructions — DDU 3D Wizard

Disse instruktioner gælder for alle AI-assistenter (Copilot, Claude, etc.) der arbejder i dette repo.

---

## Kontekst

Projektet er et undervisningsværktøj til DDU (Digitalt Design og Udvikling) på gymnasieniveau.
Ejer: Simon — gymnasielærer i DDU, Programmering og Informatik.

Tech-stack: SvelteKit + TypeScript (frontend), FastAPI + Python (backend), Three.js, Replicate API, OpenAI API, trimesh, PrusaSlicer CLI, pyserial.

---

## Krav til svar

- Skær ind til benet — ingen generisk snak
- Konkrete, implementerbare løsninger
- Klar kobling: problem → krav → teknik → prototype → test
- Match projektets tech-stack

---

## Absolut forbudt: Emojis

Brug ALDRIG emojis — hverken i:

- Kode (variabler, strings, kommentarer)
- UI-tekst (knapper, labels, beskeder, tooltips)
- Markdown (README, docs, commit messages)
- Terminale beskeder eller log-output
- Samtalesvar til brugeren

Brug i stedet klart, kort dansk eller engelsk tekst. Eksempler:
- I stedet for "⚠️" → "Fejl:" eller "OBS:"
- I stedet for "🚀" → fjern helt, eller brug "Send"
- I stedet for "✨" → fjern helt
- I stedet for "💡" → "Tip:"

---

## Kodestil

- HTML/CSS/JS adskilt — ingen inline styles
- CSS grid og responsive enheder (vw, vh, rem)
- Kommentarer på dansk i dette projekt
- Ingen semikolon i JS/TS medmindre nødvendigt
- Python: type hints, async/await, logging med named loggers

---

## Pædagogisk ramme

Projektet følger problemorienteret læring (PBL) og Wengers praksisfællesskabsteori:

- Alt forankres i et reelt problem med en konkret bruger
- Eleverne bevæger sig fra observation → modifikation → selvstændigt design
- Projekter skal føles ægte: virkelig hardware, virkelig kode, virkelig test
- Teknik opleves før den formaliseres (Ah! → HaHa! → Aha!)

Progression: Problem → Analyse → Skitse → Digital model → Fysisk prototype → Test → Iteration

---

## Forklaring af svære begreber

Brug altid denne rækkefølge:
1. Metafor
2. Dataflow
3. Kode
4. Fysisk effekt
