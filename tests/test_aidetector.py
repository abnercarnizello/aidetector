import http.client, io, json, math, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import av
import numpy as np
from PIL import Image

from aidetector import __main__ as app, analise, midia, procedencia, score

CAL = {"coef": [0, 1], "boot": [[0, .9], [0, 1.1]], "n_real": 300, "n_ia": 150}


class Score(unittest.TestCase):
    def test_pre_teste_de_50_devolve_a_calibracao(self):
        self.assertAlmostEqual(score.calcular([1.2], CAL)["score"], 1 / (1 + math.exp(-1.2)))

    def test_pre_teste_desloca_como_bayes(self):
        r = score.calcular([math.log(9)], CAL, pre_teste=.1)
        self.assertAlmostEqual(r["score"], .5)

    def test_teto_pela_amostra(self):
        r = score.calcular([50], CAL)
        self.assertAlmostEqual(r["lr"], 100)
        self.assertTrue(r["no_teto"])
        self.assertAlmostEqual(1 / score.calcular([-50], CAL)["lr"], 50)

    def test_calibracao_publicada_tem_os_quatro_blocos(self):
        c = score.carregar()
        for n in ("imagem_original", "imagem_rede", "video_original", "video_rede"):
            self.assertEqual(len(c["blocos"][n]["coef"]), 1 + len(c["modelos"]), n)
            self.assertGreater(c["blocos"][n]["auc"], .5, n)


class Arquivos(unittest.TestCase):
    def setUp(self):
        self.p = tempfile.TemporaryDirectory()
        self.dir = Path(self.p.name)
        self.addCleanup(self.p.cleanup)

    def foto(self, nome="a.jpg", lado=300, **k):
        q = self.dir / nome
        Image.fromarray(np.random.default_rng(0).integers(0, 255, (lado, lado, 3), np.uint8)).save(q, **k)
        return q

    def video(self):
        q = self.dir / "v.mp4"
        with av.open(str(q), "w") as c:
            s = c.add_stream("mpeg4", rate=10)
            cc = s.codec_context
            cc.width, cc.height, cc.pix_fmt = 128, 96, "yuv420p"
            for i in range(30):
                for pk in s.encode(av.VideoFrame.from_ndarray(np.full((96, 128, 3), i * 8, np.uint8), "rgb24")):
                    c.mux(pk)
            for pk in s.encode():
                c.mux(pk)
        return q

    def test_foto_sem_procedencia(self):
        r = procedencia.ler(self.foto())
        self.assertIsNone(r["fixa"])

    def test_etiqueta_aigc_e_iptc(self):
        for marca in (b'AIGC {"Label":"1","ContentProducer":"x"}',
                      b"http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"):
            q = self.foto()
            q.write_bytes(q.read_bytes() + marca)
            self.assertEqual(procedencia.ler(q)["fixa"]["score"], .95)

    def test_prompt_em_png(self):
        from PIL.PngImagePlugin import PngInfo
        i = PngInfo()
        i.add_text("parameters", "a cat, Steps: 20")
        self.assertIsNotNone(procedencia.ler(self.foto("a.png", pnginfo=i))["fixa"])

    def test_video_devolve_quadros_em_ordem(self):
        m = midia.abrir(self.video())
        t = [q[0] for q in m["quadros"]]
        self.assertEqual((m["tipo"], len(t), t), ("video", midia.N_QUADROS, sorted(t)))

    def test_arquivo_invalido_e_rede_interna(self):
        q = self.dir / "x.bin"
        q.write_bytes(b"nada")
        with self.assertRaises(midia.ErroMidia):
            midia.abrir(q)
        for u in ("http://127.0.0.1/a.jpg", "file:///etc/passwd", "texto"):
            with self.assertRaises(midia.ErroMidia):
                midia.baixar(u, self.dir)


class Servidor(unittest.TestCase):
    def setUp(self):
        class Falso:
            m = {"titulo": "falso", "licenca": "MIT"}
            bruto = staticmethod(lambda im: 0.3)
        analise._det.update({n: Falso for n in score.carregar()["modelos"]})
        app.Pedido.hosts = {"127.0.0.1"}
        self.s = ThreadingHTTPServer(("127.0.0.1", 0), app.Pedido)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)

    def pedir(self, rota, corpo=b"", metodo="POST", **cab):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port)
        c.request(metodo, rota, corpo, cab)
        r = c.getresponse()
        return r.status, r.read()

    def test_chave_e_host_obrigatorios(self):
        self.assertEqual(self.pedir("/", metodo="GET")[0], 403)
        self.assertEqual(self.pedir("/arquivo?k=errada", b"x")[0], 403)
        self.assertEqual(self.pedir(f"/?k={app.CHAVE}", metodo="GET", Host="exemplo.com")[0], 403)
        self.assertEqual(self.pedir(f"/?k={app.CHAVE}", metodo="GET")[0], 200)

    def test_envio_e_mapa(self):
        b = io.BytesIO()
        Image.new("RGB", (200, 200), "red").save(b, "JPEG")
        st, r = self.pedir(f"/arquivo?k={app.CHAVE}", b.getvalue())
        r = json.loads(r)
        self.assertEqual((st, r["tipo"]), (200, "imagem"))
        self.assertTrue(0 < r["score"] < 1)
        b = score.carregar()["blocos"]["imagem_rede"]["por_fonte"]
        self.assertEqual(r["referencia"]["pior_ia"][0], min(a for a, n, y in b.values() if y == 1 and n >= 10))
        self.assertEqual(self.pedir(f"/mapa?k={app.CHAVE}")[0], 200)
        self.assertEqual(self.pedir(f"/arquivo?k={app.CHAVE}", b"lixo")[0], 422)


if __name__ == "__main__":
    unittest.main()
