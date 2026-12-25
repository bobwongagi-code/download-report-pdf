---
name: url-pdf-download-ocr
description: Download and validate a PDF from a user-provided direct link, tracking URL, cloud share or webpage. Use --download-only unless Markdown OCR is requested and PaddleOCR upload is authorized. Explicit invocation is required for untrusted or unattended URL processing.
---

# URL PDF Download OCR

Use this skill when the user gives a URL and wants a local PDF, optionally with Markdown.

## Workflow

1. Save outputs to `~/Downloads` by default unless the user explicitly requests another folder.
2. A user-provided link permits the requested download. Before using cloud OCR, verify that existing
   authorization covers PaddleOCR and the files involved. A cache miss can trigger an upload.
3. For download alone, local-only files or absent upload authorization, use `--download-only`.
   Stop after download if that was all the user requested. For local conversion, pass the saved PDF to
   `pdf-workflow` for local inspection. Ask before uploading if cloud processing is still needed.

## Command

Download only, without OCR, OCR cache lookup or upload:

```bash
python3 scripts/download_and_ocr.py "PASTE_LINK_HERE" --download-only
```

After validation and publication, exit 0 returns JSON with `ok: true`, `pdf_path`, `md_path: null`,
the redacted `resolved_pdf_url` and `metrics.ocr_skipped: true`. This confirms PDF delivery only.

For requested and authorized PaddleOCR conversion, omit `--download-only`:

```bash
python3 scripts/download_and_ocr.py "PASTE_LINK_HERE"
```

HTTPS is required by default. Use `--allow-http` only when the public HTTP origin is known
and plaintext transport is intentional.

Use `--force` only when replacing an existing regular output pair is intentional. Use
`--no-cache`, `--keep-raw`, or `--purge-cache` only when that behavior is explicitly requested.

Optional output directory:

```bash
python3 scripts/download_and_ocr.py "PASTE_LINK_HERE" --download-only --output-dir "/custom/path"
```

Optional PaddleOCR override for authorized OCR:

```bash
python3 scripts/download_and_ocr.py "PASTE_LINK_HERE" --paddle-script "/path/to/vl_caller.py"
```

## Behavior

- Accept direct PDF URLs, redirected download URLs, HubSpot email links, HubSpot tracking links, and HTML pages that expose a PDF link.
- Accept common cloud-share URLs such as Google Drive, Dropbox, SharePoint, OneDrive, Baidu Netdisk, Aliyun Drive, 123Pan, Lanzou, Quark Drive, Weiyun, and Feishu when they can be converted into a direct download URL without interactive login.
- First try the URL as-is.
- Try known provider-specific direct-download rewrites before giving up.
- If the response is HTML instead of PDF, extract likely PDF candidates from the page and retry.
- Handle HubSpot tracking pages by resolving the second-hop tracking URL before downloading the real PDF.
- Preserve the server-provided filename when available; otherwise derive a stable name from the final URL.
- In OCR mode, create a collision-safe Markdown file beside the PDF, for example:
  - `~/Downloads/report.pdf`
  - `~/Downloads/report.ocr.md`
- Existing PDF, Markdown, symlink, and legacy same-stem Markdown paths are never overwritten by default.
- The downloader rejects private/loopback/link-local/reserved destinations, userinfo URLs, plaintext HTTP by default, and cross-origin page candidates.

## Limits

- If the URL requires an authenticated browser session, captcha, extraction code, anti-bot token, or manual button click with no direct downloadable PDF URL in the HTML, surface the blocker clearly.
- Do not fake success when the page does not expose a retrievable PDF.

## PaddleOCR Requirement

Only in authorized OCR mode, use a validated cache entry or the PaddleOCR document parsing script at:

`~/.agents/skills/pdf-to-md/scripts/vl_caller.py`

To make the repository portable, prefer either:

- `--paddle-script "/path/to/vl_caller.py"`
- `URL_PDF_DOWNLOAD_OCR_PADDLE_SCRIPT=/path/to/vl_caller.py`

Use local-file mode with `--file-path` and `--file-type 0`.

When a validated cache entry is available, the PaddleOCR executable does not need to remain installed. If no cache entry is available and PaddleOCR is not configured or returns an error:

- Report the error and any diagnostic or job ID. Follow the `pdf-to-md` error rules for any further OCR
  on the saved PDF. Never automatically resubmit `OCR_OUTCOME_UNKNOWN` or retry the entire download for an OCR error.
- Do not pretend the Markdown conversion succeeded.
- Keep the downloaded PDF if it was already saved.

## Output Rules

- Report the absolute PDF path.
- Report the absolute Markdown path only when published. For `--download-only`, report OCR as skipped.
- Include the structured `metrics` block from the script output when debugging, benchmarking, or reviewing performance.
- Download failures and OCR failures both return structured JSON, so downstream tooling can parse `failure_stage` consistently.
- Failed runs also include `failure_reason`, using coarse categories such as `network`, `network_policy`, `invalid_url`, `timeout`, `authentication_or_interactive`, `invalid_pdf`, `ocr_configuration`, and `ocr_empty_output`.
- If OCR succeeds, mention that both files were created.
- If download succeeds but OCR fails, say that only the PDF was created and include the OCR error.

## Performance Notes

- The downloader uses bounded timeouts and retries.
- Each URL hop is fetched once into bounded staging storage while its response type is determined.
- OCR results are cached by PDF content and OCR identity under the local Codex cache directory, so repeated runs with the same inputs can reuse the existing Markdown output.
- Large PDFs are OCRed through a resumable chunked workflow with persisted job state under the local Codex cache.
- The skill does not treat partial OCR as success; it only emits the final Markdown file after every expected page has explicit validated output.
- Cache hits are accepted only when the page manifest, schema, expiry, PDF digest, Markdown digest, and OCR script identity match.

## Benchmarking

Use the benchmark runner when you want KPI-style measurements across a case list:

```bash
python3 scripts/benchmark.py benchmarks/sample_cases.json
```

Outputs are written under `benchmarks/runs/` by default:

- `results.json`
- `summary.json`
- `summary.md`

The benchmark summary includes:

- overall PDF success and full success counts
- download and OCR failure counts
- p50 and p90 total latency
- OCR cache hit count and hit rate
- rollups by `input_type`
- rollups by resolved `provider`
- failure-reason buckets overall and by provider

Each manifest case can also include:

- `expected_provider`
- `expected_outcome`
- `notes`

Expected outcomes currently normalize to:

- `success`
- `download_failed`
- `ocr_failed`
- `crash`

When these expectations are present, the benchmark also reports regression counts and mismatch reasons such as `provider_mismatch` and `outcome_mismatch`.
