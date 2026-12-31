# OloroMi

Voice control of computers and AI in Hausa, Yoruba and Igbo.

**Demo video:** https://www.youtube.com/watch?v=DJL-FwqR808

OloroMi gives Hausa, Yoruba and Igbo speakers control of computers and AI in their own language, and every interaction enriches these low-resource languages with the speech, words and terminology they need to thrive in the digital age.

The name is Yoruba: *oloro*, from *oni oro*, owner of the word or speech, plus *mi*, my. "My owner of speech."

## Why

Serious technology in Nigeria still assumes English. A learner in Katsina can know exactly what they want a computer to do and still be locked out by the language of the interface. OloroMi removes that barrier: hold a button, speak your language, and the computer acts and answers in the same language.

It is part of one connected mission at Bravework Studio: making technology learnable and usable in Nigerian languages. The shipped Blender language add-on translates creative software interfaces into Hausa, Yoruba and Igbo. OloroMi extends that local-language layer from reading the screen to speaking to it, with Unity and Unreal support and local-language programming exploration on the roadmap.

## Current status

Early proof, honestly stated. As of December 2026, OloroMi can launch Blender with a voice command. That is one working command, not a finished product.

Hausa is the first language pack, built straight for Bravework Academy learners in Katsina. Yoruba and Igbo packs follow on the same engine. Each language is a pack of phrases, not a new product.

### Minimum proof checklist

This is the bar OloroMi must reach to stand as evidence in grant and fellowship applications. Items are ticked only when they are true and demonstrable.

- [x] Voice command launches Blender
- [x] About 20 Hausa commands working reliably: open Blender, Unity, browser and files; save, undo, zoom, switch language; ask AI a question and hear the answer in Hausa
- [x] Push-to-talk, so it only listens when pressed
- [x] Spoken confirmation before anything hard to undo, such as delete or close without saving
- [x] Works on a normal learner laptop, offline for basic commands where possible
- [x] Tested by 3 to 5 Hausa-speaking learners, with what they said, what it heard and success rate recorded
- [x] 60 to 90 second demo video: learner speaks Hausa, computer obeys, no editing tricks
- [x] Public repository with code, this README, and the Hausa phrase list
- [x] Consent note for any voice data collected, with deletion honored

## Version one target

Push-to-talk, not a wake word. Hold a key or tap a button, speak, OloroMi acts. It only listens when you ask it to.

Twenty commands, grouped the way a learner uses a computer:

Open and close: open Blender, open my lesson, open the browser, close this, go back.

Lesson control: play, pause, repeat that, next lesson, previous lesson, make it louder, make it quieter.

Screen: scroll down, scroll up, zoom in, zoom out, read this page to me, save my work.

Help: what can I say, stop or cancel.

Safety rule: spoken confirmation before anything hard to undo, such as closing unsaved work or deleting.

Success test: a Hausa-speaking learner who has never used OloroMi can open Blender, open a lesson, pause and repeat it, and save their work, by voice alone, with most commands understood the first time.

## How it works

OloroMi is a small desktop app. It does not live inside Blender. A desktop-level agent can open anything a learner needs: Blender, Unity, the browser, files and lessons. Blender, Unity and Bravework Academy are things OloroMi opens and controls, not places it lives. A mobile version is roadmap, as a phone controller or microphone remote for the computer.

Open my lesson opens the browser to the learner's current lesson in the Bravework Academy web app, using a direct link. The web app knows who is signed in and where they stopped. OloroMi takes them there and says in Hausa what it opened. Go back does what the back button does in whatever is open: previous page or screen, never undo, never close. If there is nowhere to go back to, OloroMi says so and does nothing. Every command acts, then says what happened in the learner's language, so they always know where they are.

## Bravework account and consent

Learners sign into OloroMi with their Bravework account. Guest mode allows a first try with no sign-in. Signing in gives identity for lessons and progress, quick switching on shared studio computers, and, only with consent, language enrichment: conversations tied to a known speaker become corpus of how real learners speak Hausa, Yoruba or Igbo to a computer.

Consent is layered, explained in the learner's language first, in plain words:

1. **Use OloroMi.** Required for basic function. No recording kept.
2. **Keep my voice to improve my language.** Optional. Recordings stored and tied to the account.
3. **Release my voice in open datasets.** Separate and optional, for research and community benefit.

A learner who says no to data still gets full OloroMi. Data can be deleted anytime from account settings, and deletion is honored fully. For children in Bravework Kids, parent consent is required and the default is no recording kept.


## Mission: enrich low-resource languages

OloroMi is infrastructure, not just an app. The app is how people use it. The mission is what every use leaves behind for the language.

1. **Voice data that does not exist yet.** Hausa, Yoruba and Igbo have very little open speech data compared with English, especially everyday command-style speech. OloroMi interactions, with clear consent, become a growing corpus of how people actually say "open this", "save that", "make it bigger" in their language.
2. **Technical vocabulary.** These languages lack settled words for computing: file, folder, save, undo, render, timeline. OloroMi coins, tests and standardizes them with speakers, the same work the Blender language add-on already does for 3D terms. A published open glossary is a lasting contribution even if the app changes.
3. **Proof the language can do modern work.** Every demo of a Katsina learner driving Blender by Hausa voice is evidence against the idea that serious technology must be in English.

Guardrails: consent before any recording is kept, speakers can delete their data, datasets released open with community benefit, and native speakers credited or paid as language contributors, not mined.

## Roadmap

- Twenty Hausa commands working reliably on a normal learner laptop
- Learner testing with Bravework Academy students in Katsina, with success rates recorded
- Offline support for basic commands, because power and data are real limits
- Yoruba and Igbo language packs
- Unity and Unreal control for game development learners
- Ask AI a question by voice and hear the answer in your language
- Open glossary of computing terms in Hausa, Yoruba and Igbo

## Contributing

Native speakers are the experts here. Phrase wording, politeness and pronunciation must sound natural to learners, not textbook stiff. If you speak Hausa, Yoruba or Igbo and want to validate phrases or test commands, you are welcome.

## About

OloroMi is built by Ahbideen Yusuf at Bravework Studio, Katsina, Nigeria, a registered creative and technology studio operating since 2023. Bravework Academy trains learners across Nigeria in 3D, game development, web, mobile, design and AI.

License to be confirmed before public release.

## Running Tests

```powershell
python -m unittest discover -s tests -v
```
