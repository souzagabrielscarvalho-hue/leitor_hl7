# Histórico de versões do leitor_hl7

Numeração recalculada em 09/12/2026, commit a commit, pela regra de `shared/versao.py` (veja o topo do
`CHANGELOG.md`). Ordem: data do commit. "—" = não muda a versão (merge, documentação, scripts, testes,
configs de exemplo ou recompilação sem mudança de código).

| Data | Commit | Tipo | Versão | O que mudou |
|---|---|---|---|---|
| 2026-05-18 11:42 | `2a7f088` | inicial | 1.0.0 | Leitores BH5100, Coagmaster e VIDAS 1600; bh5100.exe |
| 2026-05-18 11:43 | `8da358f` | — | — | README inicial do GitHub |
| 2026-05-18 11:47 | `6c90e16` | — | — | bh5100.exe no versionamento (mesmo código) |
| 2026-05-19 10:50 | `483303c` | PATCH | 1.0.1 | BH5100: COM5 → COM3 (fixa no código) e spec do PyInstaller |
| 2026-05-19 10:55 | `c6f21c0` | — | — | recompilação do bh5100.exe |
| 2026-05-19 12:40 | `0e5e9e7` | PATCH | 1.0.2 | BH5100: correção do parser HL7 |
| 2026-05-19 14:12 | `788d0a9` | — | — | recompilação do bh5100.exe |
| 2026-05-19 14:15 | `2e09715` | — | — | exe na pasta executavel/ |
| 2026-05-19 14:37 | `7c5b9a7` | PATCH | 1.0.3 | BH5100: simplifica leitura/movimentação de arquivos (tira rejeitados e safe_move) |
| 2026-05-19 14:39 | `a1f72b2` | — | — | executáveis |
| 2026-05-19 14:46 | `5278c22` | PATCH | 1.0.4 | bh5100.exe corrigido |
| 2026-05-20 09:17 | `e76f440` | PATCH | 1.0.5 | BH5100: etiqueta no OBR-3 e campos RDW_SD e P_LCR |
| 2026-05-26 14:19 | `9434d8f` | MINOR | 1.1.0 | coagmaster.exe: primeiro executável do Coagmaster |
| 2026-05-26 14:27 | `c3da5bb` | PATCH | 1.1.1 | coagmaster.exe com pyserial e requests |
| 2026-06-01 08:15 | `7c4ba7b` | MINOR | 1.2.0 | BH5100 calcula percentuais; Coagmaster reconecta a serial e envia para produção; simulador COM |
| 2026-06-01 15:46 | `ea3609b` | MINOR | 1.3.0 | Coagmaster: reenvio automático e pasta de não enviados |
| 2026-06-01 15:47 | `7b61f50` | MINOR | 1.4.0 | BH5100: reenvio automático e pasta de não enviados |
| 2026-06-02 08:36 | `d886c5e` | PATCH | 1.4.1 | Coagmaster: parse de %, INR e controle; exame FALHOU não é enviado |
| 2026-06-02 08:36 | `d18e192` | — | — | recompilação do coagmaster.exe |
| 2026-06-02 15:33 | `2592bdb` | — | — | merge |
| 2026-06-02 16:01 | `97446f7` | — | — | .gitignore e limpeza de artefatos |
| 2026-06-02 16:04 | `6969a79` | — | — | .gitignore dos dist/ |
| 2026-06-03 08:42 | `d0a8110` | MINOR | 1.5.0 | limpeza automática de arquivos (shared/file_cleanup) |
| 2026-06-03 08:46 | `38349a1` | — | — | README |
| 2026-06-03 08:58 | `5268707` | PATCH | 1.5.1 | specs sem UPX e caminho do ícone |
| 2026-06-03 10:53 | `d867fe5` | PATCH | 1.5.2 | BH5100 na COM7; rotação de log por cópia |
| 2026-06-08 16:49 | `b3b581e` | MINOR | 1.6.0 | MEK7300: máquina nova (MEK7300service.exe) |
| 2026-06-08 17:17 | `67617e9` | PATCH | 1.6.1 | MEK7300: resposta 200 com erro do webhook (fonte do mek7300.py) |
| 2026-06-08 17:21 | `3e8746a` | PATCH | 1.6.2 | MEK7300: zero a mais no início da etiqueta |
| 2026-06-08 17:22 | `cd5b451` | PATCH | 1.6.3 | MEK7300: NE, LY, EO, BA × 1000 |
| 2026-06-08 17:35 | `12cec5d` | PATCH | 1.6.4 | MEK7300: × 1000 com asterisco no fim |
| 2026-06-09 08:47 | `a27a14e` | PATCH | 1.6.5 | MEK7300: sem console e UPX; unidade só no corpo do envio |
| 2026-06-09 09:00 | `f56affe` | — | — | recompilação do mek7300 |
| 2026-06-09 09:11 | `b26553e` | PATCH | 1.6.6 | MEK7300: tira a correção de etiqueta |
| 2026-06-09 09:23 | `3d8f117` | PATCH | 1.6.7 | MEK7300: logs de debug |
| 2026-06-09 09:28 | `35a2293` | PATCH | 1.6.8 | MEK7300: volta a correção de etiqueta |
| 2026-06-09 11:03 | `bf8b3d4` | PATCH | 1.6.9 | BH5100: valida a resposta do webhook e recusa QC/calibração |
| 2026-06-09 11:14 | `8c1671d` | PATCH | 1.6.10 | exe recompilado com pyserial (venv) |
| 2026-06-09 11:30 | `0d86144` | PATCH | 1.6.11 | BH5100: COM7 → COM3 |
| 2026-06-09 15:29 | `448479f` | MAJOR | 2.0.0 | MEK7300: rota nova /api/integration/mek7300/v2 (exige a rota no lab-apoio) |
| 2026-06-09 15:36 | `dea1258` | PATCH | 2.0.1 | mek7300.spec sem UPX |
| 2026-06-09 16:29 | `4927d7b` | PATCH | 2.0.2 | todos os exes recompilados com pyserial |
| 2026-06-09 17:19 | `bb55ace` | — | — | recompilação do mek7300 |
| 2026-06-10 10:54 | `d8f9a50` | PATCH | 2.0.3 | MEK7300: MO × 1000 e unidade de volta ao corpo do envio |
| 2026-06-10 11:06 | `468fad6` | — | — | README |
| 2026-06-10 11:47 | `53b7ba8` | PATCH | 2.0.4 | mek7300.spec: pathex e hiddenimports (ModuleNotFoundError) |
| 2026-06-10 12:24 | `8cd8725` | PATCH | 2.0.5 | MEK7300: tira o 0 inicial da etiqueta |
| 2026-06-10 16:14 | `c48bc38` | PATCH | 2.0.6 | MEK7300: COM5 e outra unidade (fixas no código) |
| 2026-06-10 17:15 | `004319d` | PATCH | 2.0.7 | MEK7300: volta COM4 e a unidade original |
| 2026-06-11 13:58 | `b60a26d` | MAJOR | 3.0.0 | config externo config_<máquina>.json (porta, unidade, webhook): a instalação passa a ter o JSON |
| 2026-06-11 14:18 | `174b9d6` | — | — | exes e JSONs de configuração em build/ |
| 2026-06-12 09:28 | `fa60f99` | PATCH | 3.0.1 | MEK7300: MO × 1000 |
| 2026-06-12 13:03 | `3e963b4` | PATCH | 3.0.2 | MEK7300: fecha a serial no erro para se recuperar |
| 2026-06-12 15:05 | `8b7c268` | MINOR | 3.1.0 | separador de milhar (MEK7300, BH5100); VIDAS 1600 reescrito com HL7 e imagens |
| 2026-06-12 15:57 | `31285e9` | PATCH | 3.1.1 | MEK7300: RDW_CV → RDWCV |
| 2026-06-13 11:57 | `be14eb4` | PATCH | 3.1.2 | MEK7300: sufixo ? e watchdog de inatividade (60 s) |
| 2026-06-13 12:01 | `dabcbfd` | — | — | recompilação do mek7300 |
| 2026-06-14 02:07 | `4ee5768` | PATCH | 3.1.3 | MEK7300: keep-alive, log de status e timeout |
| 2026-06-15 15:13 | `fdca0d6` | MINOR | 3.2.0 | PKL-125: máquina nova; configs do PKL e da VIDAS 1600 |
| 2026-06-16 16:30 | `0524cde` | PATCH | 3.2.1 | PKL: parser ASTM não processava os frames |
| 2026-06-16 16:33 | `6bb1a60` | — | — | recompilação do pkl.exe |
| 2026-06-16 16:36 | `f0a214e` | PATCH | 3.2.2 | pkl.exe com pyserial |
| 2026-06-16 16:46 | `873dcd5` | MINOR | 3.3.0 | PKL: consulta por etiqueta (registros Q) |
| 2026-06-22 15:57 | `8bdeb9e` | MINOR | 3.4.0 | base comum (BaseAnalisador) e health check (GET /health) |
| 2026-06-22 16:01 | `5c3e7b1` | PATCH | 3.4.1 | hiddenimports (serial, requests); exes em build/ |
| 2026-06-22 16:01 | `f215e24` | — | — | limpeza de exes antigos |
| 2026-06-22 16:03 | `c858562` | — | — | limpeza de exes duplicados |
| 2026-06-22 16:09 | `e41e7be` | PATCH | 3.4.2 | exes recompilados com o Python do venv |
| 2026-06-22 16:12 | `574b559` | PATCH | 3.4.3 | mek7300.exe recompilado do zero com serial |
| 2026-06-22 16:22 | `51a1c8d` | PATCH | 3.4.4 | log só com os eventos importantes |
| 2026-06-22 16:26 | `91e8a9d` | PATCH | 3.4.5 | exes recompilados e organizados em subpastas com o JSON |
| 2026-06-26 16:45 | `cb81ba6` | PATCH | 3.4.6 | reabre a serial depois de erros ClearCommError |
| 2026-06-26 16:46 | `24c8565` | — | — | script de build |
| 2026-06-26 16:47 | `ca30f5e` | — | — | script de build |
| 2026-06-26 16:53 | `777fb8d` | — | — | anotações (codigo) |
| 2026-06-26 17:38 | `92c3559` | — | — | recompilação |
| 2026-07-18 10:28 | `a6d00c2` | PATCH | 3.4.7 | Coagmaster: código por tipo de exame (TP → TAP, TTPA → KPTT...) |
| 2026-07-18 10:37 | `9f0aa11` | PATCH | 3.4.8 | Coagmaster: parse revisto |
| 2026-07-20 22:27 | `00b90a5` | PATCH | 3.4.9 | Coagmaster: um .txt por exame recebido pela serial |
| 2026-08-04 15:30 | `dd1645a` | PATCH | 3.4.10 | BH5100 e MEK7300: RDW_CV → RDW |
| 2026-08-04 15:34 | `8193d5b` | PATCH | 3.4.11 | BH5100: LY, MO, NE, EO, BA × 1000 |
| 2026-08-12 16:58 | `f6ed6fa` | PATCH | 3.4.12 | Coagmaster: código COAG |
| 2026-09-09 10:40 | `5b67983` | PATCH | 3.4.13 | serial reconecta sem desistir |
| 2026-09-22 15:07 | `f3ee39a` | MAJOR | 4.0.0 | PKL: consulta muda de /pkl-125/orders?specimen_id para /pkl-125?tag_id (rota nova) |
| 2026-09-22 15:33 | `f91db89` | — | — | mascara a unidade nos configs do repositório |
| 2026-09-23 07:47 | `1c5119f` | MINOR | 4.1.0 | PKL: pkl_machine_id na consulta (várias PKL) |
| 2026-09-23 08:27 | `c24d06c` | PATCH | 4.1.1 | PKL: etiqueta no campo certo e EOT |
| 2026-09-23 08:47 | `c6874f7` | PATCH | 4.1.2 | pkl.exe com console |
| 2026-09-23 08:49 | `48d7658` | — | — | recompilação do pkl.exe |
| 2026-09-23 08:58 | `117213c` | PATCH | 4.1.3 | log: console_logging e webhook_url seguro |
| 2026-09-23 09:02 | `8b9949c` | — | — | recompilação |
| 2026-09-23 09:27 | `24c4f5b` | MINOR | 4.2.0 | test_get_only.exe: ferramenta de teste da consulta do PKL |
| 2026-09-23 09:29 | `97f1ad9` | — | — | recompilação |
| 2026-09-23 13:59 | `18921ec` | — | — | recompilação |
| 2026-10-13 15:32 | `e054614` | MINOR | 4.3.0 | conexão serial limitada a 5 min (2 tentativas/min) e encerramento |
| 2026-10-13 15:37 | `950c9cf` | PATCH | 4.3.1 | BH5100: extração das imagens ED (Base64 no OBX-5[4]) |
| 2026-10-13 15:40 | `c3ca562` | — | — | recompilação |
| 2026-10-14 14:51 | `095e25c` | PATCH | 4.3.2 | VIDAS 1600: restaura fonte e exe apagados |
| 2026-10-30 17:17 | `d9e77fb` | MINOR | 4.4.0 | envio das imagens de exame para o laudo (exam_images_*, opcional) |
| 2026-11-04 11:47 | `df98bc5` | — | — | config de exemplo do BH5100 com imagens |
| 2026-11-05 15:50 | `d55e825` | PATCH | 4.4.1 | token de imagens por máquina, uploader restaurado, popup de queda da COM |
| 2026-11-05 16:26 | `ca4d77b` | — | — | recompilação |
| 2026-11-05 16:33 | `e048e04` | — | — | merge |
| 2026-11-05 16:43 | `880b5c5` | — | — | recompilação |
| 2026-11-05 16:45 | `291c465` | — | — | merge |
| 2026-11-05 16:46 | `d03bf1f` | — | — | merge |
| 2026-11-05 16:48 | `3ec707a` | — | — | URLs do config de exemplo |
| 2026-11-05 16:49 | `322c855` | — | — | URLs do config de exemplo |
| 2026-11-09 10:51 | `8b113cc` | MINOR | 4.5.0 | CA Series: máquina nova e simulador |
| 2026-11-09 11:00 | `3935a8d` | — | — | exes do CA Series e spec do simulador |
| 2026-11-09 11:25 | `0bbad6b` | — | — | simulador do CA Series |
| 2026-11-09 11:34 | `c678957` | MAJOR | 5.0.0 | CA Series: envio pela rota da VIDAS 1600 (rota trocada no config) |
| 2026-11-09 11:53 | `4c955ff` | PATCH | 5.0.1 | 200 sem resultado gravado vira recusa |
| 2026-11-09 18:45 | `4d87ca8` | MAJOR | 6.0.0 | CA Series: rota própria /api/integration/ca-series |
| 2026-11-09 18:46 | `53aac07` | — | — | recompilação do CA Series |
| 2026-11-10 00:02 | `26961f5` | — | — | config do CA Series (porta e unidade) |
| 2026-11-18 10:10 | `52f897b` | MAJOR | 7.0.0 | CA Series removida (máquina e rota deixam de existir) |
| 2026-11-18 10:45 | `4fdb63b` | — | — | merge |
| 2026-11-23 10:36 | `007a6ff` | MINOR | 7.1.0 | CA-150: máquina nova (bioquímica) |
| 2026-11-23 15:48 | `48d8c38` | PATCH | 7.1.1 | CA-150: logs da comunicação TCP |
| 2026-11-24 08:44 | `fcd7217` | MAJOR | 8.0.0 | CA-150 passa a TCP na porta 5150 (antes serial/5100); versão no log e no /health; chaves *_teste_local |
| 2026-11-24 08:44 | `e7268db` | — | — | merge |
| 2026-11-24 08:54 | `9b1702c` | — | — | recompilação (antiga 7.0.0) |
| 2026-11-24 08:55 | `ce33dee` | — | — | merge |
| 2026-11-24 10:05 | `9639806` | PATCH | 8.0.1 | Coagmaster: um arquivo por teste, vírgula, AP e códigos (antiga 7.0.1) |
| 2026-11-25 08:14 | `93107b0` | MINOR | 8.1.0 | URIT-8021A: máquina nova (antiga 7.1.0) |
| 2026-11-26 11:47 | `0ee9d24` | PATCH | 8.1.1 | BH5100: parsing serial e log de recusa por etiqueta (antiga 7.1.1) |
| 2026-11-26 14:20 | `fa407fe` | — | — | recompilação |
| 2026-11-26 15:28 | `06f2a97` | — | — | scripts de build e envio |
| 2026-11-26 15:28 | `544000d` | — | — | scripts |
| 2026-11-26 15:38 | `6fc2846` | MINOR | 8.2.0 | BH5100: modo TCP opcional (antiga 7.2.0) |
| 2026-11-26 15:46 | `f0fb20e` | — | — | scripts de build e envio |
| 2026-11-26 15:47 | `0dd5c0e` | — | — | CLAUDE.md |
| 2026-11-27 14:21 | `0d72104` | MINOR | 8.3.0 | de-para de códigos de exame na base (antiga 7.3.0) |
| 2026-11-27 15:26 | `34ad6cd` | MINOR | 8.4.0 | leitor universal (leitor.exe + painel), TCP opcional em todas as máquinas (antiga 7.4.0) |
| 2026-11-27 15:50 | `75bd2ab` | — | — | release só com o leitor.exe (workflow) |
| 2026-11-27 16:19 | `5c95710` | — | — | merge |
| 2026-11-28 21:05 | `5ed6ac9` | PATCH | 8.4.1 | urit8021.exe para Windows 7 e de-para inicial (antiga 7.3.1) |
| 2026-11-30 10:42 | `ac40e29` | MINOR | 8.5.0 | painel: de-para editável, pasta raiz, validação dos campos (antigas 7.5.0 e 7.6.0) |
| 2026-11-30 15:42 | `210d6dd` | MINOR | 8.6.0 | URIT-5160: máquina nova (antiga 7.4.0 da main) |
| 2026-12-02 17:19 | `2c4e63d` | PATCH | 8.6.1 | CA-150: de-para da bilirrubina |
| 2026-12-03 14:31 | `b7c0ae5` | PATCH | 8.6.2 | URIT-8021: de-para no config |
| 2026-12-08 16:08 | `5b703f1` | — | — | merge |
| 2026-12-08 16:09 | `9ed61aa` | — | — | merge |
| 2026-12-09 11:35 | `55b91c8` | MAJOR | 9.0.0 | leitor universal completo; VIDAS 1600 muda a porta TCP padrão de 5160 para 1600; exe com versão no nome; ping (antigas 7.7.0, 7.8.0, 7.9.0) |
| 2026-12-09 11:36 | `b8922f1` | — | — | teste da regra 11 |

Total: 146 commits; 8 MAJOR, 22 MINOR, 60 PATCH, 1 inicial e 55 sem versão.
