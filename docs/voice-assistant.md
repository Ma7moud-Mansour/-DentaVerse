# Voice start and assistant

DentaVerse opens on a voice screen when a Google AI Studio key is present. Without a key everything works as before.

1. The browser asks for the microphone. Choose **Allow**.
2. Say **Hello DentaVerse**. The Python camera starts.
3. The assistant asks for both open hands. Say "skip" to continue with one hand.
4. The workspace opens as a guest, or as the learner Face ID recognised meanwhile. Say "open tooth 36", "give me the mirror", "show me the nerve", "zoom in", "pause".

## Set up

1. Create a key at https://aistudio.google.com/apikey in a project **without billing**. A key from a billed project is charged even for models that have a free tier.
2. Put it after `GEMINI_API_KEY=` in `.env` in the repository folder. Git ignores that file. Reload the page.

`DENTAVERSE_VOICE=0` turns the assistant off. `DENTAVERSE_VOICE_MODEL` accepts only models that Google listed with a free tier on 2026-12-26: `gemini-4-live` (default, 65,000 tokens a minute, no published daily limit), `gemini-live-1` (20 requests a day) and `gemini-3.8-live`. Google can change these limits. The assistant speaks with the prebuilt voice `Iapetus` (`VOICE` in `backend/assistant.py`).

## How it works

- `frontend/src/voice.js` sends 16 kHz audio only while someone speaks, and nothing while the assistant or the laptop voice is talking. The learner therefore cannot interrupt the assistant by voice.
- `backend/assistant.py` holds the key and the Gemini Live connection. It opens on speech, closes after 75 seconds of silence and resumes the same conversation on the next words.
- Gemini can only choose from the functions in `TOOLS`. Each goes through the same validation as a click. It cannot delete, save, sign in or out, or change accounts, and only the greeting works before "Hello DentaVerse".
- Teaching answers are instructed to use DentaVerse's own lesson text. This is an instruction to the model, not a guarantee.

## Privacy and terms

- Speech goes to Google. Under the terms effective 2026-03-23, free-tier content may be read by reviewers and used to improve Google products, and personal information must not be submitted. The voice screen says this. DentaVerse stores no audio or transcript.
- Users must be 18 or older. Clinical use is not allowed. People in the EEA, UK or Switzerland need the paid service.
- Anyone near the laptop may be heard once the browser remembers the permission. Turn the microphone off with the header button.
- **Research participants:** do not use the free tier with participants before the ethics committee has agreed to this data use.
- The voice start opens a guest workspace even when phone sign-in is on. It never shows a learner's saved work.
