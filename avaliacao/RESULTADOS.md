# Erro medido, 25/12/2026

Detectores: openfake, ateeqq. Validação cruzada de 5 partes, separada por cena. Corte em 50%. IC95 de Wilson.

| Material | Reais | Gerados | AUC | Sensibilidade | Especificidade | Sens. com espec. 95% | Brier | Erro de calibração |
|---|---|---|---|---|---|---|---|---|
| imagem, original | 527 | 193 | 0.97 | 90% (85% a 93%) | 93% (91% a 95%) | 87% | 0.065 | 0.031 |
| imagem, rede | 527 | 193 | 0.95 | 84% (78% a 88%) | 90% (87% a 92%) | 79% | 0.091 | 0.022 |
| video, original | 47 | 169 | 0.95 | 88% (82% a 92%) | 89% (77% a 95%) | 82% | 0.084 | 0.038 |
| video, rede | 47 | 169 | 0.88 | 81% (74% a 86%) | 83% (70% a 91%) | 51% | 0.144 | 0.082 |

## Acerto em cada fonte, com a fonte inteira fora da calibração

| Material | Fonte | Classe | n | Acerto |
|---|---|---|---|---|
| imagem, original | câmeras e celulares | real | 277 | 94% |
| imagem, original | GPT Image 2, coleção A | gerado | 51 | 86% |
| imagem, original | GPT Image 2, coleção B | gerado | 114 | 90% |
| imagem, original | ImageNet | real | 250 | 89% |
| imagem, original | Nano Banana | gerado | 28 | 89% |
| imagem, rede | câmeras e celulares | real | 277 | 70% |
| imagem, rede | GPT Image 2, coleção A | gerado | 51 | 78% |
| imagem, rede | GPT Image 2, coleção B | gerado | 114 | 87% |
| imagem, rede | ImageNet | real | 250 | 99% |
| imagem, rede | Nano Banana | gerado | 28 | 89% |
| video, original | câmeras e celulares | real | 12 | 83% |
| video, original | CoTracker | real | 8 | 100% |
| video, original | Immich | real | 3 | 100% |
| video, original | Intel | real | 17 | 76% |
| video, original | OmniHuman | gerado | 62 | 92% |
| video, original | SAM 2 | real | 7 | 100% |
| video, original | Self-Forcing | gerado | 32 | 100% |
| video, original | Sora 2 | gerado | 13 | 77% |
| video, original | Veo 3 | gerado | 34 | 76% |
| video, original | Wan 2.2 | gerado | 28 | 79% |
| video, rede | câmeras e celulares | real | 12 | 75% |
| video, rede | CoTracker | real | 8 | 100% |
| video, rede | Immich | real | 3 | 67% |
| video, rede | Intel | real | 17 | 76% |
| video, rede | OmniHuman | gerado | 62 | 86% |
| video, rede | SAM 2 | real | 7 | 100% |
| video, rede | Self-Forcing | gerado | 32 | 100% |
| video, rede | Sora 2 | gerado | 13 | 69% |
| video, rede | Veo 3 | gerado | 34 | 79% |
| video, rede | Wan 2.2 | gerado | 28 | 50% |
