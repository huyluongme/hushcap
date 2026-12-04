---
name: license-check
description: Checklist before adding or changing any model, Python dependency or bundled native library in hushcap. Use whenever a change touches models.py MODELS, pyproject dependencies, or packaging (what ends up in a release).
---

# License check (hushcap)

The maintainer wants zero licensing ambiguity. A component is acceptable only if every answer
below is clear. If anything is unclear, do not add it — report what you found instead.

## Models

1. Find the **original upstream checkpoint** the converted file comes from. For sherpa-onnx
   releases, read the export script in `k2-fsa/sherpa-onnx/scripts/...` or the docs page in
   `k2-fsa/sherpa` (`docs/source/onnx/pretrained_models/...`) — it names the source.
2. Read the license of that upstream checkpoint (Hugging Face `cardData.license`, model card text,
   NGC page). Accept: MIT, Apache-2.0, BSD, CC-BY-4.0, CC0. Reject: "other", NGC Terms of Use,
   non-commercial (NC), custom/empty license files, ShareAlike on things we bundle.
3. Record it in `ModelSpec.license` as `"<SPDX>, converted from <upstream URL>"`, pin `sha256`
   from the GitHub release asset `digest`, and keep the open-license test in `tests/test_models.py`
   passing.
4. Add the attribution to README "Licenses" and to `packaging/collect_licenses.py` (models section).

Known decisions: Parakeet-TDT 110M (nvidia/parakeet-tdt_ctc-110m, CC-BY-4.0) ✔, Silero VAD (MIT) ✔,
Kroko ASR ✘ (license_name "test", empty LICENSE), NeMo streaming FastConformer 80/480/1040 ms ✘
(NGC Terms of Use).

## Python dependencies / bundled libraries

1. Check the distribution's license metadata and the files in its `*.dist-info/licenses`.
2. Check what native libraries the wheel ships (`*.libs/`, `.dll`, `.so`). LGPL/GPL libraries must
   not end up in release bundles (this is why `soundfile`/libsndfile was removed).
3. After a build, inspect the bundle (`dist/hushcap/_internal` on Windows) for unexpected
   `.dll/.so/.pyd` files and make sure `packaging/collect_licenses.py` covers every component;
   extend `PACKAGES` if needed and rerun it.
