"""Do valor bruto do detector ao score "x% IA": razão de verossimilhança calibrada e probabilidade pós-teste."""
import json, math
from pathlib import Path

CALIBRACAO = Path(__file__).parent / "calibracao.json"


def _logit(p):
    return math.log(p / (1 - p))


def _sig(z):
    return 1 / (1 + math.exp(-max(-60, min(60, z))))


def forca(log_lr):
    lr = math.exp(abs(log_lr))
    return "fraca" if lr < 3 else "moderada" if lr < 10 else "forte"


def log_lr_bruta(brutos, coef):
    """coef: [intercepto, peso do detector 1, peso do detector 2...]."""
    return coef[0] + sum(b * x for b, x in zip(coef[1:], brutos, strict=True))


def calcular(brutos, cal, pre_teste=0.5):
    """brutos: um valor por detector. cal: um bloco de calibracao.json ({"coef","boot","n_real","n_ia",...})."""
    # Regra de três: com n reais e nenhum falso positivo, o IC95 do falso positivo só exclui acima de 3/n.
    teto, piso = math.log(max(cal["n_real"] / 3, 1)), -math.log(max(cal["n_ia"] / 3, 1))

    def log_lr(coef):
        return max(piso, min(teto, log_lr_bruta(brutos, coef)))

    pre = _logit(pre_teste)
    centro = log_lr(cal["coef"])
    boot = sorted(_sig(pre + log_lr(c)) for c in cal["boot"])
    corte = lambda q: boot[min(len(boot) - 1, int(q * len(boot)))]
    return {
        "score": _sig(pre + centro),
        "intervalo": [corte(0.025), corte(0.975)],
        "lr": math.exp(centro),
        "forca": forca(centro),
        "no_teto": centro in (teto, piso),
    }


def carregar():
    return json.loads(CALIBRACAO.read_text(encoding="utf-8"))
