"""Download the CLIP model once and run a real test inference on the bundled sample images.

    python scripts/download_clip.py

After this succeeds, start Samriddhi normally – the top bar shows "AI: CLIP loaded" after the first analysis.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from backend.config import Config  # noqa: E402


def main():
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except ImportError:
        sys.exit("torch / transformers are not installed. Run install_ai.bat or: pip install -r requirements-ai.txt")
    Config.AI_MODE = "clip"
    from backend.ai.classifier import analyze, clip_engine
    t = time.time()
    print(f"Loading {Config.CLIP_MODEL} (downloads ~600 MB on first run) ...")
    if not clip_engine.available():
        sys.exit(f"CLIP could not be loaded: {clip_engine.error}")
    print(f"Loaded in {time.time() - t:.1f}s – {clip_engine.status}\n")
    for f in sorted((ROOT / "sample_images").glob("*.jpg")):
        img = Image.open(f)
        r = analyze(title="", description="", selected_category="other", images=[(f.name, img, None, f.name)])
        top = r["images"][0]["clip"]
        print(f"{f.name:34s} -> {r['suggested_label']:34s} {r['confidence']:.1%}  "
              f"P(irrelevant)={top['irrelevant_probability']:.2f}  ({r['inference_ms']} ms)")
    print("\nNote: the sample images are synthetic drawings; real photos give much more meaningful results.")


if __name__ == "__main__":
    main()
