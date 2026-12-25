# aidetector

Recebe um link, um vídeo ou uma foto e devolve um score "x% IA", com o critério à vista: razão de verossimilhança, intervalo, posição do arquivo entre reais e gerados conhecidos e o erro medido do detector.

Roda no próprio computador, sem GPU e sem mandar o arquivo para terceiros. Um percentual alto é indício, não laudo pericial.

## Usar

**Windows:** baixe este repositório (botão **Code**, **Download ZIP**), extraia e abra `iniciar.bat`. Na primeira vez ele instala as bibliotecas e baixa cerca de 710 MB de modelos.

Precisa do Python 3.11 a 3.14; o 3.15 ainda não serve, porque falta nele uma das bibliotecas (onnxruntime). Se faltar, abra o Terminal e rode:

```
winget install Python.Python.3.14
```

**Linux e macOS:**

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m aidetector --rede
```

O programa abre a página no navegador e mostra um segundo endereço para o celular na mesma rede Wi-Fi (libere o Python em "redes privadas" se o Windows perguntar). Para responder no terminal: `python -m aidetector foto.jpg`. Com uma pasta de fotos suas, `python -m aidetector pasta` conta quantas passam de 50%, que é o falso positivo no seu material.

Links usam o [yt-dlp](https://github.com/yt-dlp/yt-dlp). O Instagram limita o acesso sem login e às vezes recusa; nesse caso, salve o vídeo e envie o arquivo. Baixe só o que você pode baixar pelos termos de cada site.

## Como o score é calculado

1. **Procedência.** Lê assinatura C2PA, etiqueta chinesa AIGC, IPTC e prompt gravado em PNG. Se o arquivo se declara gerado por IA, o score vai a 95% ou 99% e o motivo aparece. Não achar nada não muda o score.
2. **Pixels.** Dois detectores abertos avaliam a foto, ou 8 quadros distribuídos do vídeo. Em vídeo vale a média, porque quadros vizinhos não são evidências independentes.
3. **Calibração.** Uma regressão logística por condição (foto ou vídeo, arquivo original ou cópia de rede social) transforma os valores brutos em razão de verossimilhança. Ela não passa de um terço do número de reais da referência (regra de três), para o programa não afirmar mais do que a amostra permite.
4. **Pós-teste.** Parte de 50% antes do teste, ajustável na página.

Espectro de Fourier, mapas de borda e ELA ficaram de fora: não achei validação deles como teste isolado de IA, e a cruz no espectro aparece em foto comum.

## Erro medido

Medido em 25/12/2026, com corte em 50% e validação cruzada separada por cena:

| Material | Reais / gerados | AUC | Sensibilidade | Especificidade |
|---|---|---|---|---|
| Foto, arquivo original | 527 / 193 | 0,97 | 90% (85 a 93) | 93% (91 a 95) |
| Foto, cópia de rede social | 527 / 193 | 0,95 | 84% (78 a 88) | 90% (87 a 92) |
| Vídeo, arquivo original | 47 / 169 | 0,95 | 88% (82 a 92) | 89% (77 a 95) |
| Vídeo, cópia de rede social | 47 / 169 | 0,88 | 81% (74 a 86) | 83% (70 a 91) |

**Fora do que a calibração conhece, piora.** Em cópia de rede social, deixando uma fonte inteira de fora por vez, a sensibilidade caiu a 50% nos vídeos do Wan 2.2 e a especificidade a 70% nas fotos de câmera. A página mostra o pior gerador e a pior fonte real junto do resultado.

**Procedência, em teste à parte:** pegou os 26 vídeos do Veo com assinatura C2PA e os 69 do Wan com etiqueta AIGC, sem alarme falso em 293 fotos e 24 vídeos reais.

Tabela completa, com o acerto em cada fonte: [avaliacao/RESULTADOS.md](avaliacao/RESULTADOS.md).

## Limites

- **Score baixo não prova que é real.** Gerador novo e compressão apagam os sinais.
- **Referência pequena e enviesada.** Os reais são sobretudo de câmeras e celulares antigos; os gerados vêm de poucos geradores de 2025 e 2026 (GPT Image 2, Nano Banana, Sora 2, Veo 3, Wan 2.2, OmniHuman). Não há Kling 3, Seedance 2 nem Midjourney.
- **Medida provavelmente otimista.** A dupla de detectores foi escolhida entre cinco neste mesmo conjunto, e não há como saber se eles viram parte dele no treino.
- **Foto real só editada por IA escapa.** Num [teste de terceiros](https://github.com/nfghbxfg/AIImageDetector-Offline/tree/main/docs) com 60 imagens, várias desse tipo, o AUC caiu a 0,69 (OpenFake) e 0,48 (Ateeqq).
- **Não medido:** filtro de beleza, celular recente, captura de tela, rosto trocado e voz clonada.
- **A cópia de rede social é simulada** com redução e recompressão; não passou pelo Instagram.

## Refazer a medida

```
python avaliacao/referencia.py openfake ateeqq
python avaliacao/calibrar.py avaliacao/brutos.json openfake ateeqq
```

Precisa de `ffmpeg` e `scikit-learn`. `avaliacao/lista.json` cita cada arquivo pelo endereço de origem, em versão fixa; nenhum é redistribuído aqui, e alguns repositórios de origem não declaram licença. Para calibrar com material seu, acrescente itens à lista.

## Licenças

O código é MIT. Os modelos são baixados na primeira execução, com conferência de SHA-256, e seguem as próprias licenças:

| Modelo | Licença | Origem |
|---|---|---|
| OpenFake SwinV2 | CC BY-NC 4.0 no [projeto de origem](https://github.com/vicliv/OpenFake): **sem uso comercial** | conversão ONNX de [AIImageDetector-Offline](https://github.com/nfghbxfg/AIImageDetector-Offline), que não declara a licença do peso |
| Ateeqq ai-vs-human (SigLIP) | Apache-2.0 | mesma conversão |

Para uso comercial, tire `openfake` da calibração e refaça a medida só com `ateeqq`.
