# Usage scenarios

Personas come from the target users in the PACT analysis: dental students at different levels and the demonstrators
who teach them. Each scenario names the sensors involved and the context that changes the interface.

## A. Mahmoud, second-year student, first session (beginner)

**Context:** Evening, studying alone at his laptop. He has never used gesture controls. His iPhone is in his pocket.

1. Mahmoud opens Session setup and taps **Start Bluetooth**. On his iPhone he opens Settings → Bluetooth.
2. He taps **Discover devices**. A radar animation runs for about ten seconds and lists nearby devices with signal
   bars; his iPhone is at the top. He taps **Link**, types his name and keeps the level *Beginner*.
3. A full-screen greeting appears: "Welcome, Mahmoud · identified by Mahmoud's iPhone · UserID DV-7F3A21". The context
   bar now shows his name and *Evening*, and the Studio suggests a short quiz.
4. He starts the camera. His skeleton and both hands (21 points each) appear over the live video. He chooses
   **Continue with hand controls** and opens tooth 16.
5. He makes a fist with his left hand and turns the molar; with his right hand he moves the dental mirror and watches
   the reflection. Pinching with both hands and spreading them zooms in.
6. He points his right index finger and draws a circle in the air. A green trail follows his fingertip; "○ Next layer ·
   DollarPy 0.62" flashes and the enamel layer appears. Because he is a beginner, the text stays simple.
7. He draws a V. DentaVerse reads the enamel description aloud.
8. After a minute of continuous mid-air work a banner suggests resting his arms. He chooses **Take a break**; the
   scene pauses and keeps the tooth exactly where it was.
9. He finishes, writes a reflection, and runs the molar quiz with hints. His score is saved to his own journal and the
   leaderboard.

**Success:** Mahmoud is recognised without typing a password, controls the tooth and layers with his hands, gets help
that matches a beginner, and finds his score and reflection under his own name.

## B. Sara, final-year student (experienced)

**Context:** Afternoon, the same laptop, Sara's own phone.

1. Sara links her phone with the level *Experienced*. If Mahmoud's session is unsaved, DentaVerse asks whether to save
   it first.
2. Her guidance is shorter and asks about relationships ("Describe how dentin surrounds the pulp space"); each layer
   adds detail such as ameloblasts and odontoblasts.
3. Her quiz has no hints and a 20-second timer per question. Mahmoud's notes never appear in her journal.

**Success:** The same tooth produces different content because the identified learner is different.

## C. Dr. Nour, demonstrator, small-group teaching

**Context:** A classroom display. Three students stand behind her, about 1.5 m from the screen.

1. The camera sees three faces. After a moment the banner reads "3 people watching · presentation mode": labels grow,
   long text is trimmed and private notes are hidden.
2. When Dr. Nour steps back to point at the screen, the distance chip reads "≈145 cm · far" and the interface scales up.
3. She draws a Z to pause on a useful viewpoint and asks the group to name the layer.

**Success:** The display stays readable from a distance and never exposes personal notes to the audience.

## D. Stepping away

**Trigger:** Mahmoud leaves the desk with the scene open.

1. After four seconds with nobody in view, DentaVerse pauses and keeps the specimen, tool and layer.
2. If phone presence is on and his iPhone is out of range, the workspace locks: "Mahmoud's phone moved away".
3. When he comes back the session resumes with "Welcome back, Mahmoud". Old gestures are never replayed.

**Success:** No one else can continue his session while he is away, and he loses nothing.

## E. When things go wrong

- **Accidental stroke:** a straight line or a scribble is recognised as "not a command" and ignored.
- **Unclear shape:** "Closest shape was V but not clearly enough; draw it once more, a little slower."
- **Hand leaves the frame:** manipulation freezes, the scene is kept, and a clear message explains how to resume.
- **No phone found:** the panel explains how to make an iPhone discoverable; mouse and keyboard remain available.
- **Camera unavailable:** the reason is shown and every action remains possible with mouse and keyboard.
- **Worker disconnects:** its status chip turns offline, gesture control pauses, and the browser reconnects to a fresh snapshot.
