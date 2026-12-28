# Known limitations

Notes to include in the future README.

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
