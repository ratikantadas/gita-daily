"""Copies the Bhagavad-gita recitation audio (Hugging Face dataset Akpro047/Bhagavad-Gita_Audio, Apache-2.0)
into one FLAC tar per chapter, for the GITA For YOUth reel pipeline. Run by .github/workflows/hf-audio.yml."""
import io, json, os, tarfile
import numpy as np, pyarrow.parquet as pq, soundfile as sf
from huggingface_hub import hf_hub_download

OUT = "out"
meta, i = {}, 0
for k in range(15):
    p = hf_hub_download("Akpro047/Bhagavad-Gita_Audio", f"data/train-{k:05d}-of-00015.parquet", repo_type="dataset")
    pf = pq.ParquetFile(p)
    for batch in pf.iter_batches(batch_size=8):
        for row in batch.to_pylist():
            sid = str(row["shloka_id"]).strip()
            ch = int(sid.split("_")[0])
            data, sr = sf.read(io.BytesIO(row["audio"]["bytes"]))
            if data.ndim > 1:
                data = data.mean(axis=1)
            d = f"{OUT}/ch{ch:02d}"
            os.makedirs(d, exist_ok=True)
            sf.write(f"{d}/rec-{sid}.flac", data.astype(np.float32), sr, format="FLAC", subtype="PCM_16")
            meta.setdefault(ch, []).append({"i": i, "id": sid, "sa": row["sanskrit"], "tr": row["transliteration"], "sr": sr, "sec": round(len(data) / sr, 2)})
            i += 1
    os.remove(p)
    print("shard", k, "rows so far", i, flush=True)

for ch, rows in sorted(meta.items()):
    d = f"{OUT}/ch{ch:02d}"
    json.dump(rows, open(f"{d}/meta-ch{ch:02d}.json", "w"), ensure_ascii=False, indent=0)
    with tarfile.open(f"{OUT}/hf-ch{ch:02d}.tar", "w") as t:
        t.add(d, arcname=f"ch{ch:02d}")
    print("chapter", ch, len(rows), "verses", os.path.getsize(f"{OUT}/hf-ch{ch:02d}.tar") // 1048576, "MB", flush=True)
