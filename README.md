# Audio-first episode pipeline

1. Add repository Actions secrets `GEMINI_API_KEY` and `GROQ_API_KEY` in **Settings → Secrets and variables → Actions**. Enable Actions and allow workflow write access to repository contents. Install `ffmpeg` and the packages in `requirements-audio.txt` for local use.
2. Create an episode branch, for example `episodes/nov-28-topic`. Add or change `voiceover_config.json` at the root or inside an episode directory, then push it. The legacy `generate_voiceover.py` input remains supported. A push changing exactly one voiceover input runs the pipeline; if several change together, select one through **Actions → Audio pipeline → Run workflow** and enter its path in `script_path`. Manual runs use the selected branch. Pushes to `main` do not trigger it.
3. The fixed executor `scripts/run_tts.py` reads the JSON config, uses `GEMINI_API_KEY`, writes `output/narration.wav` and `output/clean_transcript.txt`, and reuses validated chunks from `output/chunks/`. Legacy generators must produce the same outputs and manage their own chunk reuse. Gemini model availability, quotas and billing depend on the account and current provider limits.
4. The workflow aligns words with Groq, commits the transcript, beats, timecoded script and manifest to the same branch, and publishes the WAV as a pre-release asset. Branch protection must permit the Actions bot to push, and the branch must not advance during processing; a rejected push requires a rerun. GitHub Actions may replace an older pending run in the same concurrency group, even though running jobs are not canceled.

From a clone with `git` and authenticated `gh`, downstream automation can run:

```sh
python scripts/fetch_episode.py --branch episodes/nov-28-topic --out ./local_episode
# For a script in an episode subdirectory, add: --work-dir path/to/episode
```

This downloads the four lightweight files and `narration.wav`. Access to private repositories requires credentials with repository and release access. Audio release tags replace `/` with `-`; choose branch names whose resulting slugs are unique (for example, `a/b` and `a-b` collide). Release audio is overwritten on reruns, so consumers should use the manifest and audio from the same completed run. Failed or canceled runs may leave a release updated before metadata is committed.

Word boundaries and ~4-second beat targets depend on Whisper output and natural speech; long words, pauses and the final beat can exceed the requested range. Beat `start`/`end` describe speech, while clip durations include the leading, between-beat and trailing silence. The first clip starts at audio time zero; subsequent clips start at each beat's `start`.

## Config-driven voiceover

Save `voiceover_config.json` on an episode branch (or upload the same JSON content to the Drive inbox as `<date>-<slug>.json`):

```json
{
  "schema_version": 1,
  "model": "gemini-3.8-flash-tts",
  "voice": "Koda",
  "blocks": [
    {"style": "clear, engaging documentary narrator, steady pace", "text": "Spoken narration text."}
  ]
}
```

For local use, install `requirements-audio.txt`, set `GEMINI_API_KEY` in the environment, and run:

```sh
python scripts/run_tts.py --config voiceover_config.json --out-dir output
```

The executor currently accepts only `gemini-3.8-flash-tts`. Each narration block must be at most 600 words. It permits at most 10 uncached requests per invocation, waits at least 22 seconds between completed requests, and does not automatically retry failed calls. This is a per-run limit, not a shared daily quota tracker; other runs and applications can consume the same project quota. The config is episode data, not executable code. Do not put API keys in it. The old script route is retained for compatibility and executes Python with access to the Gemini secret; use it only for trusted scripts.

## How the full documentary pipeline fits together

This is the intended end-to-end workflow. **Only the GitHub Actions audio pipeline and its helpers are included in this repository.** The scheduled Gemini tasks, named skills and visual tools, credentials, scheduling, and Drive upload must be set up separately and verified in the environment that runs them.

### 1. Scheduled Gemini Task 1: research, script, and push

The first scheduled task would use `crayon-capital-formula` to research and select a fresh topic and write the documentary script. It would then use `gemini-tts-director` to turn that script into a `voiceover_config.json` containing narration blocks and delivery styles.

To start GitHub Actions, the task needs to create an episode branch such as `episodes/nov-28-topic` and push the config to it. If the task's environment has no GitHub connector but does support Git or GitHub's API and outbound access, it can authenticate using a fine-grained GitHub personal access token restricted to this repository with **Contents: read and write** permission. Store the token as a secret in the task environment, never in the script or repository. The task and its GitHub access are not configured here.

### 2. GitHub Actions: voiceover and alignment

A push to an episode branch that changes `voiceover_config.json` or legacy `generate_voiceover.py` triggers `.github/workflows/audio_pipeline.yml`. Its path filter prevents the workflow's output commits from triggering it again. The workflow also supports manual runs.

- **Voiceover job:** Runs the fixed executor for JSON configs or the legacy episode generator using the `GEMINI_API_KEY` repository secret. It expects `output/narration.wav` and `output/clean_transcript.txt`. The workflow caches `output/chunks/` for retries; the generator must actually save and reuse chunks for this to reduce repeated TTS requests.
- **Transcribe job:** Runs `scripts/align_audio.py` with the `GROQ_API_KEY` secret. Groq Whisper supplies word timings, which the helper groups into roughly four-second visual beats. It writes `output/beats.json` and `output/timecoded_script.txt`.
- **Delivery:** The workflow uploads `narration.wav` to a GitHub pre-release, for example `audio-episodes-nov-28-topic`, and records its URL and other details in `output/pipeline_manifest.json`. It commits the manifest, transcript, beats, and timecoded script to the same branch with `[skip ci]`. The WAV stays out of Git history. Release access still depends on repository visibility and authentication.

### 3. Scheduled Gemini Task 2: visuals, sound, and video

A separately configured second task could start 20–30 minutes after Task 1, or use an email-based trigger **if its scheduling environment supports one**. A fixed delay does not guarantee the GitHub run has finished; the task should check for successful completion and the expected outputs before rendering.

The intended sequence is:

1. Pull the episode branch's `beats.json`, `timecoded_script.txt`, `clean_transcript.txt`, and `pipeline_manifest.json`, then download `narration.wav` from its release. The included `scripts/fetch_episode.py` can do this with authenticated `git` and `gh`.
2. Invoke `crayon-code-kit` on the beats and timecoded script to create `scenes.json`, including a `visual_tag` for each beat and a planned 40–50% custom templates and variations. This design can map beats directly to scenes without a separate prose image-prompt step, if the installed kit supports that workflow.
3. Render 1080p PNGs with `renderer.py`; plan and mix offline CC0 spot sound effects with `plan_sfx.py` and `mix_audio.py` to produce `final_audio.wav`; then build the audio-synced MP4 with `motion.py` or `animate.py --audio final_audio.wav --beats beats.json`.
4. Upload the finished video to Google Drive, using access configured in the task environment.

These names and commands describe the intended integration; availability, exact interfaces, sound-effect licensing, rendering, and Drive upload still need to be checked in the separate visual-production environment.

## Drive episode inbox

Put a completed JSON config named `<date>-<slug>.json` (for example `nov-28-salad-oil.json`) or a legacy Python file `<date>-<slug>.py` in the public Drive folder `15x_KMQ3kTsMlTHWPZb8gFejkVGPttwIj`. The poller converts its filename to `episodes/nov-28-salad-oil` and skips it if that branch already exists. Keep folder access **Anyone with the link: Viewer**; only trusted accounts should have edit access. Episode content is publicly readable.

The Drive poller runs every 30 minutes and can also be started manually with an optional folder ID. It selects at most one unprocessed file per run. If multiple unprocessed files are present, it selects the first by slug in alphabetical order; this does not necessarily select the newest upload. Scheduled runs can be delayed; existing branches are treated as processed, so delete or rename an episode branch only if you intend to allow another run. Use unique names and avoid slug collisions. Failed runs that never pushed a branch can be retried; chunk caching helps when the generator supports it. Scheduled runs can retry failed scripts and consume quota.

The generator must create `output/narration.wav` and `output/clean_transcript.txt`. If the transcript is missing, the workflow can derive it from a literal `BLOCKS` list of `(style, narration)` pairs, stripping angle-bracket cues. This fallback does not check whether generated speech matches that text. The workflow commits the WAV and lightweight outputs to the episode branch; unlike the direct-push workflow, the Drive workflow stores the WAV in Git history. Its `audio_manifest.json` and `pipeline_manifest.json` include the raw GitHub audio URL.

The AST filter blocks selected imports and patterns but is **not a sandbox**. The downloaded Python executes with access to `GEMINI_API_KEY`; run only scripts from trusted editors. Never place secrets in the public folder. The Drive upload and the Google Drive polling format need end-to-end verification.
