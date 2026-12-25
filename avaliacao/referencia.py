"""Remonta o conjunto de referência e grava avaliacao/brutos.json. Precisa de ffmpeg.

A lista cita o endereço de cada arquivo; nada é redistribuído aqui. Cada item vira duas versões com o mesmo
formato para reais e gerados, sem metadados: "original" e "rede" (tamanho e compressão de rede social)."""
import io, json, subprocess as sp, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).parent.parent))
from aidetector.modelo import Detector

RAIZ = Path(__file__).parent
DADOS = RAIZ / "dados"
QUADROS = 8


def baixar(i):
    q = DADOS / "bruto" / i["id"]
    if not q.exists():
        q.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(i["url"], timeout=60) as r:
            q.write_bytes(r.read())
    return q


def jpeg(im, q):
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q, subsampling=2)
    return Image.open(b).convert("RGB")


def limitar(im, lado):
    k = lado / max(im.size)
    return im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS) if k < 1 else im


def foto(q):
    im = ImageOps.exif_transpose(Image.open(q)).convert("RGB")
    r = jpeg(limitar(im, 1080), 75)
    r = r.resize((round(r.width * .9), round(r.height * .9)), Image.BICUBIC)
    return {"original": [jpeg(limitar(im, 1600), 92)], "rede": [jpeg(r, 70)]}


def video(q, corta_topo):
    # Corta o texto "AI Creations" que uma das fontes grava no alto do quadro.
    corte = "crop=iw:ih*0.86:0:ih*0.14," if corta_topo else ""
    dur = float(sp.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", q],
                       capture_output=True, text=True, check=True).stdout)
    dur, origem, saida = min(dur, 10), q, {}
    for cond, lado, args in (("original", 720, ["-crf", "20"]), ("rede", 640, ["-crf", "31", "-r", "30"])):
        d = DADOS / cond / q.stem
        d.mkdir(parents=True, exist_ok=True)
        esc = f"scale='if(gt(iw,ih),-2,min({lado},iw))':'if(gt(iw,ih),min({lado},ih),-2)',scale=trunc(iw/2)*2:trunc(ih/2)*2"
        sp.run(["ffmpeg", "-v", "error", "-y", "-i", origem, "-t", str(dur), "-an", "-vf", (corte if cond == "original" else "") + esc,
                "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", *args, d / "v.mp4"], check=True)
        sp.run(["ffmpeg", "-v", "error", "-y", "-i", d / "v.mp4", "-vf", f"fps={QUADROS / max(dur, .4):.4f}", "-frames:v", str(QUADROS),
                "-qmin", "1", "-q:v", "2", d / "%02d.jpg"], check=True)
        saida[cond] = [Image.open(f).convert("RGB") for f in sorted(d.glob("*.jpg"))]
        origem = d / "v.mp4"
    return saida


def main(modelos):
    dets, T = [Detector(m) for m in modelos], []

    def um(i):
        try:
            q = baixar(i)
            v = foto(q) if i["tipo"] == "imagem" else video(q, i["fonte"] == "omnihuman")
        except Exception as e:
            print(f"pulado {i['id']}: {type(e).__name__}", file=sys.stderr)
            return
        for cond, ims in v.items():
            if ims:
                T.append({"tipo": i["tipo"], "condicao": cond, "y": i["y"], "fonte": i["fonte"], "grupo": i["grupo"],
                          "brutos": [sum(map(d.bruto, ims)) / len(ims) for d in dets]})

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(um, json.loads((RAIZ / "lista.json").read_text(encoding="utf-8"))))
    (RAIZ / "brutos.json").write_text(json.dumps(T, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
