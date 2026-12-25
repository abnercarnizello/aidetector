"""Junta mídia, procedência, detector e calibração num resultado só."""
import base64, hashlib, io
from datetime import date

from PIL import Image

from . import midia, modelo, procedencia, score

_det = {}


def detector(nome):
    if nome not in _det:
        _det[nome] = modelo.Detector(nome)
    return _det[nome]


def _mini(im, lado=360):
    im = im.copy()
    im.thumbnail((lado, lado))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def _pior(bloco, y, minimo=10):
    """[acerto, fonte] do gerador (y=1) ou da fonte real (y=0) que mais errou quando ficou fora da calibração."""
    return min(([a, f] for f, (a, n, classe) in bloco["por_fonte"].items() if classe == y and n >= minimo), default=None)


def analisar(caminho, veio_de_link=False, condicao=None, pre_teste=0.5):
    cal = score.carregar()
    m = midia.abrir(caminho, veio_de_link)
    if condicao in ("original", "rede"):
        m["condicao"], m["por"] = condicao, "escolhido por você"
    dets, bloco = [detector(n) for n in cal["modelos"]], cal["blocos"][f"{m['tipo']}_{m['condicao']}"]
    brutos = [[d.bruto(im) for d in dets] for _, im in m["quadros"]]
    # Quadros vizinhos não são evidências independentes: entra a média, calibrada por vídeo.
    media = [sum(c) / len(c) for c in zip(*brutos)]
    res = score.calcular(media, bloco, pre_teste)
    proc = procedencia.ler(caminho)
    res["score_pixels"] = res["score"]
    if proc["fixa"]:
        res.update(score=proc["fixa"]["score"], intervalo=None, forca="forte", motivo=proc["fixa"]["motivo"])
    with open(caminho, "rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    return {
        **res, "brutos": media, "pre_teste": pre_teste, "tipo": m["tipo"], "condicao": m["condicao"], "por": m["por"],
        "largura": m["largura"], "altura": m["altura"], "duracao": m.get("duracao"),
        "sinais": proc["sinais"], "editado": proc["editado"],
        "quadros": [{"t": t, "score": score.calcular(b, bloco, pre_teste)["score"], "mini": _mini(im)}
                    for (t, im), b in zip(m["quadros"], brutos)],
        "referencia": {k: bloco[k] for k in ("n_real", "n_ia", "auc", "sens", "esp", "sens95", "reais", "gerados")}
        | {"pior_ia": _pior(bloco, 1), "pior_real": _pior(bloco, 0)},
        "modelos": [{"nome": d.m["titulo"], "licenca": d.m["licenca"]} for d in dets], "calibrado_em": cal["data"],
        "sha256": sha, "data": date.today().isoformat(),
    }


def mapa(caminho, indice=0, veio_de_link=False, n=5):
    """Quanto a log-razão cai quando cada célula é coberta pela cor média: onde os detectores reagiram."""
    cal, m = score.carregar(), midia.abrir(caminho, veio_de_link)
    _, im = m["quadros"][max(0, min(indice, len(m["quadros"]) - 1))]
    coef, dets = cal["blocos"][f"{m['tipo']}_{m['condicao']}"]["coef"], [detector(x) for x in cal["modelos"]]
    valor = lambda x: score.log_lr_bruta([d.bruto(x) for d in dets], coef)
    base, cor, (w, h) = valor(im), im.resize((1, 1), Image.BOX).getpixel((0, 0)), im.size

    def coberta(l, c):
        x = im.copy()
        x.paste(cor, (c * w // n, l * h // n, (c + 1) * w // n, (l + 1) * h // n))
        return round(base - valor(x), 3)

    return {"celulas": [[coberta(l, c) for c in range(n)] for l in range(n)], "mini": _mini(im, 720)}
