# Audio-first episode pipeline

1. Add repository Actions secrets `GEMINI_API_KEY` and `GROQ_API_KEY` in **Settings → Secrets and variables → Actions**. Enable Actions and allow workflow write access to repository contents. Install `ffmpeg` and the pinned packages in `requirements-audio.txt` for local use.
2. Create an episode branch, for example `episodes/nov-28-topic`. Add or change `generate_voiceover.py` at the root or inside an episode directory, then push it. A push changing exactly one such script runs the pipeline; if several change together, select one through **Actions → Audio pipeline → Run workflow** and enter `script_path`. Manual runs use the selected branch. Pushes to `main` do not trigger it.
3. Your generator must use `GEMINI_API_KEY`, write nonempty `output/narration.wav` and `output/clean_transcript.txt` relative to its own directory, and store/reuse partial chunks under `output/chunks/`. The cache preserves those chunks but cannot make a generator resumable by itself. No voiceover generator or TTS model configuration is included; supply and test your own. Gemini model availability, quotas and billing depend on the account and current provider limits.
4. The workflow aligns words with Groq, commits the transcript, beats, timecoded script and manifest to the same branch, and publishes the WAV as a pre-release asset. Branch protection must permit the Actions bot to push, and the branch must not advance during processing; a rejected push requires a rerun. GitHub Actions may replace an older pending run in the same concurrency group, even though running jobs are not canceled.

From a clone with `git` and authenticated `gh`, downstream automation can run:

```sh
python scripts/fetch_episode.py --branch episodes/nov-28-topic --out ./local_episode
# For a script in an episode subdirectory, add: --work-dir path/to/episode
```

This downloads the four lightweight files and `narration.wav`. Access to private repositories requires credentials with repository and release access. Audio release tags replace `/` with `-`; choose branch names whose resulting slugs are unique (for example, `a/b` and `a-b` collide). Release audio is overwritten on reruns, so consumers should use the manifest and audio from the same completed run. Failed or canceled runs may leave a release updated before metadata is committed.

Word boundaries and ~4-second beat targets depend on Whisper output and natural speech; long words, pauses and the final beat can exceed the requested range. Beat `start`/`end` describe speech, while clip durations include the leading, between-beat and trailing silence. The first clip starts at audio time zero; subsequent clips start at each beat's `start`.
