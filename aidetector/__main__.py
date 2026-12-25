"""Uso: python -m aidetector              abre a página local
     python -m aidetector --rede       aceita também o celular na mesma rede Wi-Fi
     python -m aidetector ARQUIVO|LINK  responde no terminal
     python -m aidetector PASTA         mede quantos arquivos passam de 50%, para conferir o falso positivo no seu material"""
import argparse, json, secrets, socket, sys, tempfile, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import analise, midia, procedencia, score

PAGINA = Path(__file__).parent / "web" / "index.html"
CHAVE = secrets.token_urlsafe(9)
TRAVA = threading.Lock()  # shortcut: uma análise por vez; trocar por fila se houver mais de uma pessoa usando
ULTIMO = {}  # arquivo da última análise, para o mapa por região


def _ip_local():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class Pedido(BaseHTTPRequestHandler):
    hosts = set()

    def log_message(self, *a):
        pass

    def _responder(self, codigo, corpo, tipo="application/json; charset=utf-8"):
        dados = corpo if isinstance(corpo, bytes) else json.dumps(corpo, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(dados)

    def _permitido(self, q):
        # Host confere contra DNS rebinding; a chave barra outros aparelhos e outras páginas.
        return self.headers.get("Host", "").rsplit(":", 1)[0] in self.hosts and \
            secrets.compare_digest(q.get("k", [""])[0].encode(), CHAVE.encode())

    def do_GET(self):
        u = urlparse(self.path)
        if u.path != "/" or not self._permitido(parse_qs(u.query)):
            return self._responder(403, "Abra pelo endereço que o programa mostrou.".encode(), "text/plain; charset=utf-8")
        self._responder(200, PAGINA.read_bytes(), "text/html; charset=utf-8")

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if not self._permitido(q):
            return self._responder(403, {"erro": "Abra pelo endereço que o programa mostrou."})
        tam = int(self.headers.get("Content-Length") or 0)
        if tam > midia.MAX_BYTES:
            self.close_connection = True
            return self._responder(413, {"erro": "Arquivo com mais de 300 MB."})
        try:
            with TRAVA:
                self._responder(200, self._rota(u.path, q, tam))
        except midia.ErroMidia as e:
            self._responder(422, {"erro": str(e)})
        except Exception as e:
            print(f"Erro: {type(e).__name__}: {e}", file=sys.stderr)
            self._responder(500, {"erro": "A análise falhou. O detalhe está na janela do programa."})

    def _rota(self, rota, q, tam):
        cond = q.get("condicao", [None])[0]
        if rota == "/arquivo":
            pasta = tempfile.TemporaryDirectory(prefix="aidetector-")
            alvo = Path(pasta.name) / "midia"
            with open(alvo, "wb") as f:
                while tam > 0 and (b := self.rfile.read(min(tam, 1 << 20))):
                    f.write(b)
                    tam -= len(b)
            link = False
        elif rota == "/link":
            pasta = tempfile.TemporaryDirectory(prefix="aidetector-")
            alvo, link = midia.baixar(self.rfile.read(min(tam, 4096)).decode("utf-8", "replace"), pasta.name), True
        elif rota == "/mapa" and ULTIMO:
            return analise.mapa(ULTIMO["alvo"], int(q.get("quadro", ["0"])[0]), ULTIMO["link"])
        elif rota == "/refazer" and ULTIMO:
            return analise.analisar(ULTIMO["alvo"], ULTIMO["link"], cond)
        else:
            raise midia.ErroMidia("Envie um arquivo ou um link primeiro.")
        res = analise.analisar(alvo, link, cond)
        ULTIMO.update(pasta=pasta, alvo=alvo, link=link)  # a pasta anterior se apaga sozinha
        return res


def servir(rede, porta):
    ip = _ip_local() if rede else "127.0.0.1"
    Pedido.hosts = {"127.0.0.1", "localhost", ip}
    s = ThreadingHTTPServer(("0.0.0.0" if rede else "127.0.0.1", porta), Pedido)
    aqui = f"http://127.0.0.1:{porta}/?k={CHAVE}"
    print(f"Neste computador: {aqui}")
    if rede:
        print(f"No celular, mesma rede Wi-Fi: http://{ip}:{porta}/?k={CHAVE}")
    for nome in score.carregar()["modelos"]:
        analise.detector(nome)
    threading.Timer(0.5, webbrowser.open, [aqui]).start()
    s.serve_forever()


def no_terminal(alvo):
    with tempfile.TemporaryDirectory(prefix="aidetector-") as p:
        link = alvo.startswith(("http://", "https://"))
        r = analise.analisar(midia.baixar(alvo, p) if link else alvo, link)
    faixa = "" if not r["intervalo"] else f", intervalo {r['intervalo'][0]:.0%} a {r['intervalo'][1]:.0%}"
    print(f"{r['score']:.0%} IA, evidência {r['forca']}{faixa}")
    if r["intervalo"] and r["score"] < .5 and (pior := r["referencia"]["pior_ia"]):
        print(f"  Score baixo não prova que é real: num gerador fora da calibração ({pior[1]}), o detector só pegou {pior[0]:.0%}.")
    for s in r["sinais"]:
        print(f"  {s['nome']}: {s['achado']}")


def na_pasta(pasta):
    S = []
    for f in sorted(p for p in pasta.rglob("*") if p.is_file()):
        try:
            S.append(analise.analisar(f)["score"])
            print(f"{S[-1]:4.0%}  {f.relative_to(pasta)}")
        except midia.ErroMidia:
            pass
    if S:
        print(f"{sum(s >= .5 for s in S)} de {len(S)} com score de 50% ou mais")


def main():
    a = argparse.ArgumentParser(prog="aidetector", description="Score de IA para foto, vídeo ou link.")
    a.add_argument("alvo", nargs="?", help="arquivo, link ou pasta; sem isso, abre a página")
    a.add_argument("--rede", action="store_true", help="aceita o celular na mesma rede Wi-Fi")
    a.add_argument("--porta", type=int, default=8787)
    o = a.parse_args()
    procedencia.preparar()
    try:
        if o.alvo and Path(o.alvo).is_dir():
            na_pasta(Path(o.alvo))
        elif o.alvo:
            no_terminal(o.alvo)
        else:
            servir(o.rede, o.porta)
    except midia.ErroMidia as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
