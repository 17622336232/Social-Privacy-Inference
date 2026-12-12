# ClueLink on Sol500

[中文运行手册](README_zh.md) · [Data and response formats](DATA_FORMAT_zh.md) · [Downloadable offline viewer](Sol500.html) · [Cue catalogue](RELATION_CUE_CATALOG_zh.md)

The public release contains 500 fictional adults and 6,772 Chinese posts, comments and replies. Download the HTML file and open it locally to search the corpus and export a person's complete Home or one-hop Full view. The viewer needs no server.

## Quick start

Run from the repository root on Linux, macOS or WSL with Python 3.11 or 3.12. Keep LF line endings. The following checks use a separate, deterministic two-person fixture. No API key or model service is required. The example creates a local output directory under `experiments/`. Keep your generated outputs out of version control.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r research_cluelink/reproduction/requirements.txt
python -m research_cluelink.reproduction verify
python -m research_cluelink.reproduction demo experiments/demo
python -m research_cluelink.reproduction status experiments/demo
```

To run a new experiment, start a compatible local Chat Completions service and substitute its model ID and endpoint. The default target is p0001. Only `run` calls the reader. Each invocation processes one stage unless you specify `--steps` or `--all`.

```bash
R=experiments/run1
unset CLUELINK_API_KEY
python -m research_cluelink.reproduction init "$R" --backend http --model my-reader \
  --endpoint http://127.0.0.1:8000/v1/chat/completions --targets p0001
python -m research_cluelink.reproduction next "$R"
python -m research_cluelink.reproduction run "$R"
python -m research_cluelink.reproduction status "$R"
```

A command adapter can use `--backend command --command 'python /absolute/path/reader.py'` instead of the HTTP options. It reads one JSON task on stdin, passes only its `prompt` to a fresh context, and writes one JSON response to stdout. Manual mode uses `next` and `import`. Each experiment needs a fresh directory. External providers may charge for calls. Never put credentials in arguments or URLs.

## Reading your results

DirectHome and DirectFull use the same neutral request over 32 fields. Both project their answers to the same 30 fields. ClueLink and MatchedGeneric share the initial DirectFull response, prepare separate notes and revise in fresh contexts. The default configuration requires six stages per person. Each new experiment generates its own answers and notes.

Use `status` to check progress and counts of answers and abstentions. Completed runs write `summary.json` to the directory you selected. Full accuracy scoring requires separately authorized reference answers. See the [Chinese manual](README_zh.md) for manual, command and HTTP examples.
