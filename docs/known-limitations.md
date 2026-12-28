# Known limitations

More detail on the limitations listed in the [README](../README.md).

## Voice input

- **Mixed Hebrew and English:** Hebrew speech recognition works well in manual
  testing, but English technical terms inside Hebrew speech are sometimes
  transcribed incorrectly. This is accepted for the MVP, because the transcript
  can be edited and is never submitted automatically. The interview screen
  reminds users to review it.
- **Browser support:** voice input uses the browser's Web Speech API. Where it is
  not available, users can type their answers.
- **Privacy:** some browsers send the audio to an external recognition service.
  InterviewCoach receives only the text.

## Coaching

- **Model judgment:** Python checks quotes, concern IDs and evidence, but whether a
  point is really missing, or really resolved, is decided by the model.
- **Follow-up questions:** quotes and technical names in a question are checked
  against what the candidate said. An assumption in ordinary words is prevented
  only by the prompt.
- **Similar findings:** the report merges texts with almost the same words. The
  same idea in different words can still appear twice.

## Public demo

- **Temporary interviews:** they are kept in the memory of one process, and are lost
  on a restart, on a new deployment and when the free server goes to sleep.
- **Usage limits:** they also reset on restart, so they are not a spending cap.
- **Anonymous visitors:** the limits per visitor depend on a cookie, so clearing
  cookies resets them. The limits for the whole demo still apply, but one person can
  use up the interviews of a day for everyone.
- **Cookies:** the browser must accept cookies. An interview can be opened for at most
  12 hours after the last new interview in that browser.
