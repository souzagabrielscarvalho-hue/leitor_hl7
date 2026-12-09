# Changelog

Versão única para todos os leitores, definida em `shared/versao.py`. Ela aparece na abertura do
`analisador_<maquina>.log` e no `GET /health`.

## 7.9.0 - 2026-12-09

- Ping: botão **Consultar etiqueta** no diálogo. Confere a conexão com a unidade sem gravar nada: chama a consulta
  centralizada do lab-apoio (`GET /interfacing/tag`, com o `franchise_credential_id` e o `tag_id`) e lista o
  paciente e os exames pendentes por interfaceamento, com os atributos (código, nome e unidade). A rota vem do
  `consult_url` quando ele já é `/interfacing/tag` (CA-150 e URIT-8021A); nas demais máquinas, sai do `webhook_url`.
  Etiqueta sem procedimento (404) aparece como "conexão OK" com aviso. Na CA-150 e na URIT-8021A, clicar num
  atributo preenche o código do item; na PKL, o exame e o teste; nas outras, o item segue o nome da máquina.
  Enter na etiqueta só consulta (o diálogo não tem mais botão padrão, para não enviar o ping sem querer).
- Fabricantes corrigidos no painel (`shared/maquinas.py`), nas docstrings, no README e nos docs. Vinham do README
  do `HL7_integrator` (junho/2026), sem fonte: a BH-5100 é da URIT (não Mindray), o Coagmaster é da Wama (não
  Teco) e a "VIDAS 1600 (bioMérieux)" é a VIDA S1600, analisador de bioquímica da Vida Biotecnologia; o setor
  dela passa de Imunoensaio para Bioquímica. O id `vidas1600`, as pastas, os exes, os configs e as rotas não mudam.
- Comandos (só no repositório pessoal): `Comandos/enviar_branch_empresa.sh` envia o último commit da branch atual do
  leitor_hl7 para a branch atual do HL7_integrator, sem enviar o pessoal (mostra as branches e os arquivos e pede
  confirmação; `--simular` só mostra). O `_sincronizar_e_enviar_empresa.sh` deixa de apagar o `.gitignore` da empresa.

## 7.8.0 - 2026-12-08

- Os executáveis levam a versão no nome: `leitor v7.8.0.exe`, `ca150 v7.8.0.exe` etc. O build
  (`Comandos/_lib_build.ps1`) lê a versão de `shared/versao.py` e apaga da pasta o exe de versão anterior
  (`test_get_only.exe` fica sem versão). Na atualização pelo painel, o novo é gravado como `leitor vX.Y.Z.exe`, o
  antigo vira `.anterior`, o painel reabre pelo nome novo e o "Iniciar com o Windows" passa a apontar para ele.
  O anexo da release continua `leitor.exe`, o nome que os painéis instalados procuram.
- Painel: `leitor_unidade.json` ao lado do `leitor.exe` (vem no ZIP baixado em Laboratório Interno > Máquinas)
  traz o `franchise_credential_id` da unidade, que passa a preencher a máquina nova ao adicioná-la. Config que já
  existe nunca é trocado; UUID inválido é ignorado. Teste: `tests/test_unidade_pacote.py`.
- Painel: botão **Ping** na página de cada máquina. Simula o envio de um exame pela máquina: monta um exame
  teste (etiqueta, exame, item e valor, com padrões por máquina) no mesmo formato que o leitor dela manda e
  envia pela rota da própria máquina (`webhook_url` do config salvo, com o `franchise_credential_id`). Sem rota
  nova no lab-apoio: o envio é tratado como qualquer outro, grava o valor se a etiqueta tiver o exame e fica na
  Atividade de Integração como tentativa da máquina. O diálogo mostra a resposta da rota (200 sem `data` é
  recusa, como no envio de verdade), o que foi enviado e a rota. Lógica em `shared/painel/ping.py` (sem Qt),
  testes em `tests/test_ping.py`.
- Painel: a opção pré-selecionada na lista dos combos (ex.: Adicionar máquina) ficava com texto escuro sobre o roxo
  forte, ilegível. Os combos passam a sair de `tema.combo()`, com `QStyledItemDelegate`, e a lista segue as regras
  `::item` do tema (realce em `destaque_suave` com o texto normal, nos temas claro e escuro).

## 7.7.0 - 2026-12-08

- Junta as duas linhas que existiam desde a 7.3.0: a do leitor universal com painel (7.4.0 a 7.6.0, branch
  `Fix-Regras`) e a da `main` (7.3.1 e a 7.4.0 com a URIT-5160). Por isso há duas entradas 7.4.0 abaixo.
- URIT-5160 no leitor universal: entra no registro `shared/maquinas.py` (Hemograma, HL7/MLLP TCP ou serial) e no
  `pathex`/`hiddenimports` do `universal/leitor.spec` e do `universal/spec_comum.py`.
- VIDAS 1600: a porta TCP padrão passa de 5160 para 1600, porque a 5160 é da URIT-5160, que pode rodar no mesmo PC.
  O `build/vidas1600/config_vidas1600.json` ganha `modo`, `tcp_host` e `tcp_port`.
- PKL 125 reescrita conforme o manual da PPC 125 (ASTM E1381/E1394), agora nos dois sentidos:
  - enlace com ENQ/ACK/NAK/EOT, checksum conferido em cada frame (NAK e reenvio quando não confere), frames
    intermediários (ETB) acima de 240 caracteres e prioridade da máquina quando as duas pontas pedem a linha;
  - pergunta da máquina (`Q`): o programa consulta o lab-apoio e responde com o pedido (`H`, `P`, um `O` por teste e
    `L`), conferindo o ACK de cada frame (até 6 reenvios); etiqueta sem pedido recebe só ENQ e EOT;
  - resultados gravados por etiqueta em `gerados/`, com vírgula decimal; no envio, o exame de cada teste vem da
    consulta ao lab-apoio, e o teste que não está no pedido da etiqueta fica de fora (✗ no log);
  - `depara_codigos` vale no resultado e no pedido;
  - chave nova `consult_url` (padrão: a própria rota `/api/integration/pkl-125`); config sem ela usa o `webhook_url`,
    então os configs instalados continuam valendo;
  - saem a thread de consulta periódica, o TXT de depuração e o estado global do módulo.
- Painel com as cores da Vida Exame: roxo (`#490052`) e branco, barra de título roxa e ícone novo: o robô de uma roda
  ("Mono wheel robot", de Delapouite, game-icons.net, licença CC BY 3.0) em branco sobre o fundo roxo. Verde só para
  o que está correto (máquina rodando e conectada, último envio aceito, sem erros) e vermelho para erro ou parada
  (máquina parada, sem resposta, sem conexão com o analisador ou com erro no envio). O âmbar fica para "Iniciando" e
  para exames aguardando envio. Máquina rodando sem o analisador conectado aparece como "Sem conexão" (antes, "Em
  execução" em amarelo), e a conexão no status, como OFFLINE.
- Painel: um ícone só. O ícone pequeno da barra de título do Windows sai (a barra de tarefas e o Alt+Tab continuam
  com ele) e fica o logo, maior (42 px), na barra roxa do painel.
- A pasta `Analisador<MAQUINA>` vai para a Área de Trabalho que o Windows informa (KnownFolder), também quando ela
  está no OneDrive ou redirecionada; antes era sempre `~\Desktop`, que nesses PCs fica escondida. O log do painel
  (`LeitorHL7`) segue a mesma regra.
- Build: o `coagmaster.exe` vai para `build/Coagmaster`, junto do `config_coagmaster.json` e na pasta que o back
  baixa. Ele ia para `build/coagmaster` (outra pasta no WSL), e as unidades seguiam baixando o exe de 18/11.
- Log: o envio de imagem ao S3 e o arquivo criado em `gerados/` pelo MEK7300 passam a ter o `✓` (saem em verde no
  painel, como os outros registros de sucesso).

## 7.6.0 - 2026-11-30

- Pasta raiz: as pastas de trabalho das máquinas (`Analisador<MAQUINA>` com `gerados/`, `enviados/`, `logs/` e o
  `analisador_<maquina>.log`) ficam **sempre na Área de Trabalho**, independentemente da pasta raiz. A pasta raiz
  agora só muda onde ficam os `config_<maquina>.json`, o `leitor_painel.json` e o log do painel (`<raiz>\Painel`).
  Trocar a raiz copia só os configs; não move mais os exames pendentes de `gerados/`. O painel não oferece mais a
  opção de pôr os dados das máquinas na raiz (textos do assistente, de Configurações > Pasta raiz e das notas
  ajustados). Removida a variável `LEITOR_HL7_DADOS_DIR`; `config_loader.pasta_dados()` retorna sempre a Área de
  Trabalho.

## 7.5.0 - 2026-11-27

- Painel: o de-para de códigos de exame agora é editado na interface, sem abrir o JSON na mão. Aparece na seção
  "Códigos de exame" do config, só nas máquinas que o aplicam (CA-150, URIT-8021A e PKL). O botão "Editar códigos…"
  abre uma tabela de dois campos por linha (código na máquina → código no Vida), com adicionar e remover; o resumo
  mostra quantos códigos estão convertidos. Ao salvar, espaços são retirados e o painel recusa par pela metade,
  código da máquina repetido ou valor que não seja uma lista de pares (`shared/painel/config.py`, `janela.py`).
- Para o editor aparecer, a URIT-8021A e o PKL passam a declarar `depara_codigos` (vazio) nos `CONFIG_DEFAULTS`,
  como a CA-150 já fazia. O comportamento dos leitores não muda: o de-para continua lido pela base e aplicado no
  envio e na consulta; configs sem a chave seguem com de-para vazio.

## 7.4.0 - 2026-11-27 (linha do leitor universal)

- Leitor universal `leitor.exe` (`universal/leitor.py`): um .exe para todas as máquinas, com painel em janela
  nativa (Qt Widgets, PySide6). O painel lista as máquinas adicionadas neste computador, edita o
  `config_<maquina>.json` em formulário, inicia, para e reinicia cada uma e mostra o estado (pelo `GET /health`), os
  exames em `gerados/` e o log ao vivo. Abrir o .exe de novo traz a janela aberta para a frente. Ícone próprio
  (`universal/icone/leitor.svg`). Dependência nova: `PySide6-Essentials`.
- Painel: "Adicionar equipamento" escolhe o modelo, a pasta do arquivo de configuração e os parâmetros. Se a pasta já
  tem o `config_<maquina>.json`, ele é usado como está, sem ser sobrescrito. A lista e a pasta de cada máquina ficam
  em `leitor_painel.json`; configs que já existem ao lado do .exe entram na lista sozinhos. "Remover da lista" mantém o
  arquivo. A máquina aberta pelo painel lê o config da pasta dela (variável `LEITOR_HL7_CONFIG_DIR`, que só o painel
  define; sem ela, os .exe de cada máquina continuam lendo ao lado do .exe).
- Painel: clicar na versão (canto inferior direito) abre o menu com "Sobre esta versão" (trecho do CHANGELOG) e
  "Verificar atualização". A versão nova vem da última release do GitHub (`souzagabrielscarvalho-hue/leitor_hl7`,
  anexo `leitor.exe`); o download é conferido pelo SHA-256 publicado (sem SHA-256, não instala), o executável atual
  fica como `leitor.exe.anterior` e o painel reabre na versão nova. As máquinas abertas seguem na versão anterior até
  serem reiniciadas.
- Painel: portas virtuais (com0com, VSPE, Eltima...) aparecem na lista. Além do pyserial, o painel lê o registro
  `HARDWARE\DEVICEMAP\SERIALCOMM` e os nomes `COMn` do Windows (`QueryDosDevice`).
- Cada máquina continua em processo próprio (`leitor.exe --maquina <id>`), com o mesmo comportamento do .exe dela:
  log em `Desktop\Analisador<MAQUINA>`, watchdog e popup de queda. Fechar o painel não para as máquinas. O painel tem
  log próprio em `Desktop\LeitorHL7\leitor_painel.log`.
- Painel: valida o config antes de salvar (UUID da unidade, nada de `XXXX...`; o `webhook_url` só pode trocar o host,
  nunca a rota da máquina) e não deixa iniciar máquina sem config válido.
- Painel: tela "Portas seriais" com o que o Windows informa de cada porta (descrição, fabricante, VID:PID, número de
  série, posição USB), as máquinas configuradas em cada uma e, sob demanda, se outro programa está usando a porta.
  O painel lembra o adaptador USB de cada máquina (`leitor_painel.json`) e, se o Windows trocar o número da COM,
  sugere a COM nova.
- Os .exe de cada máquina continuam sendo gerados e funcionando como antes. Cada módulo de máquina agora expõe
  `MACHINE_ID`, `MACHINE_NAME`, `HEALTH_PORT`, `CONFIG_DEFAULTS` e `criar_analisador()`.
- `GET /health` (todas as máquinas): novo campo `pid`, e `port_open` passa a ser atualizado pelo watchdog também nas
  máquinas sem `SerialListener` (antes ficava sempre `false` na BH5100, CA-150, Coagmaster, URIT-8021A e VIDAS).
  Em TCP, `port_open` é a máquina conectada agora.
- Serial ou TCP em todas as máquinas: Coagmaster, MEK7300, PKL e VIDAS 1600 ganham `"modo": "tcp"` (a máquina
  conecta neste PC em `tcp_host:tcp_port`), como a CA-150, a URIT-8021A e a BH5100 (7.2.0, TCP próprio) já tinham. O protocolo não muda: a
  conexão TCP (`shared/conexao_tcp.py`) se comporta como uma porta serial para os mesmos laços de leitura, inclusive
  o ASTM bidirecional do PKL. Configs existentes ganham `modo: "serial"`, `tcp_host` e `tcp_port` sozinhos ao abrir
  e continuam na serial. Portas TCP padrão: Coagmaster 5200, MEK7300 7300, PKL 5125, VIDAS 1600 5160.
  Queda em TCP segue a regra da serial (envia `gerados/`, popup, encerra); antes da primeira conexão e conexão
  substituída não são queda; porta TCP ocupada avisa com `_popup_sem_travar` e tenta de novo.
- Painel: configuração só com administrador. Salvar, adicionar, remover equipamento e trocar a porta sugerida pedem a
  senha mestra (o núcleo recusa também, não só a tela). A senha fica no código só como hash PBKDF2-SHA256
  (`shared/painel/acesso.py`, definida com `python3 -m shared.painel.acesso`); sem hash no build, a edição fica
  bloqueada. A sessão termina após 15 min sem alterações ou ao fechar o painel; 5 senhas erradas bloqueiam por 60 s.
  Ver, iniciar e parar continuam livres.
- Painel: botão "Configurações" na barra de título, com Tema (seguir o sistema, claro, escuro; fica em
  `leitor_painel.json`), entrar/sair como administrador, abrir a pasta do programa e versão/atualização. O indicador
  "Somente leitura"/"Administrador" mostra o acesso atual. Campos bloqueados aparecem apagados.
- Painel: Configurações > "Pasta raiz do programa". Uma pasta para tudo o que o leitor grava: configs,
  `leitor_painel.json`, as pastas `Analisador<MAQUINA>` (antes sempre na Área de Trabalho) e o log do painel
  (`<raiz>\Painel`). Ao trocar, os configs e a lista são copiados (sem sobrescrever o que já houver na pasta nova) e
  os exames pendentes de `gerados/` vão junto; o histórico fica na pasta antiga. Exige administrador e as máquinas
  paradas. A escolha fica em `leitor_raiz.json`, ao lado do `leitor.exe`; sem ele, nada muda. A base lê a pasta de
  dados de `LEITOR_HL7_DADOS_DIR` (`config_loader.pasta_dados()`).
- Painel: primeira abertura neste computador (sem `leitor_raiz.json`) abre um assistente antes da janela: 1) senha
  de administrador; 2) pasta raiz do programa (sugestão `C:\LeitorHL7`), com "Procurar…", "Criar nova pasta…" ou
  "Não usar pasta raiz". Fechar o assistente fecha o painel, que pergunta de novo na próxima vez. Ao ligar com o
  Windows nunca pergunta; build sem senha mestra pula o assistente.
- Painel: Configurações > "Iniciar com o Windows" registra o `leitor.exe --ao-ligar` em
  `HKCU\...\CurrentVersion\Run`. Ao entrar no Windows, o painel abre minimizado e inicia as máquinas marcadas com
  "Iniciar ao ligar" (caixa no cabeçalho de cada máquina; marcada por padrão) que estejam paradas e com config
  pronto. Exige administrador.
- Build (`Comandos/`): alvo `leitor` (`build.sh leitor`, e primeiro no `build.sh todas`) e cache do PyInstaller
  por exe em `build_cache\<nome>` (sem `--clean`, reaproveitado no build seguinte; `LEITOR_BUILD_LIMPO=1` compila do
  zero). Mostra o tempo de cada exe.
- Releases: `Comandos/release.sh` confere VERSAO, CHANGELOG e o commit já enviado e cria a tag `vX.Y.Z` no
  repositório pessoal; o workflow `.github/workflows/release.yml` roda os testes, compila o `leitor.exe` no Windows,
  confere que ele abre e publica a release só com o `leitor.exe` (SHA-256 no `digest` do anexo e no texto), de onde o painel das unidades
  atualiza. `.github/` não vai para a empresa.
## 7.4.0 - 2026-11-30 (linha da `main`: URIT-5160)

- **URIT-5160 (hemograma 5-part-diff):** máquina nova. Leitor `urit-5160/urit5160.py`, HL7 v2.3.1
  em MLLP (`<SB>...<EB><CR>`), seguindo o *Apêndice B – Protocolo de comunicação Externo* do manual.
  O protocolo e os códigos de item são iguais aos do BH5100 (WBC, NEU#/NEU, LYM#/LYM, RBC, HGB,
  HCT, MCV...; código de barras no OBR-3), então o parsing, o cálculo e o envio de imagens
  reaproveitam o mesmo padrão do hemograma.
  - **Conexão:** `.exe` em TCP (default, a tela Transmit do URIT fala por rede — a máquina é o
    cliente e o leitor é o servidor na porta 5160) **ou** serial (`"modo": "serial"`), com o mesmo
    enquadramento MLLP e a mesma regra de queda das demais (envia `gerados/`, mostra o popup e
    encerra). Health check em `http://localhost:8087/health`.
  - **Rota própria** `POST /api/integration/urit-5160` no lab-apoio (regra 6), que grava o
    hemograma com a mesma regra do BH5100 (`ReadBloodCountMachineUrit5160` estende
    `ReadBloodCountMachineBh5100` e só troca o canal de log). Tentativa de integração, canal de log
    e reenvio próprios.
  - **Imagens:** histogramas (RBC, PLT) e scattergrams (WBC, WBC90) em OBX ED (BMP base64), enviados
    ao S3 pelo mesmo fluxo do BH5100. `exam_images_machine_token` vazio desliga o envio (o hemograma
    continua indo normalmente). Tipo `urit5160` acrescentado em `config/exam_images.php`.
  - Build: `Comandos/build_urit5160.ps1`, registro no `$mapa` de `_lib_build.ps1` e na lista do
    `build_todas.ps1`. Download do `.exe`/JSON pela tela *Laboratório Interno > Máquinas*
    (`laboratory_machines.php`).

## 7.3.1 - 2026-11-28

- URIT-8021: `.exe` compatível com **Windows 7** (32 e 64 bits). O build passava a usar Python 3.13,
  que não roda no Windows 7. Agora `Comandos/_lib_build.ps1` compila as máquinas da lista
  `$MaquinasWin7` (hoje só `urit8021`) com Python 3.8.10 32-bit portátil (NuGet `pythonx86`, em
  `%LOCALAPPDATA%\leitor_hl7\`) e as dependências fixadas em `requirements-win7.txt`. As demais
  máquinas continuam com o Python de sempre. O mesmo `.exe` roda no Windows 7, 8, 10 e 11.
- `shared/file_cleanup.py`: anotações `list[str]` trocadas por `typing.List[str]`; teste
  `tests/test_compat_py38.py` impede código que não roda em Python 3.8 nos módulos da URIT-8021.
- `build/urit8021/config_urit8021.json`: `depara_codigos` com os itens da 8021A cujo código difere
  do `attribute_code` do Vida.

## 7.3.0 - 2026-11-27

- De-para de códigos de exame configurável, agora na **base** (todas as máquinas), pela chave
  `depara_codigos` do config, no formato `{"código da máquina": "código do Vida"}`, ex.:
  `{"HDLE": "HDL"}`. Resolve o caso de itens de Sistema Fechado da URIT (ex.: `HDLE`), cujo código
  não pode ser alterado na máquina, sem precisar recriar o item.
  - **Envio (todas):** antes do POST ao lab-apoio, troca o código da máquina pelo do Vida nos
    resultados que trazem lista `results` com o código em `code` (CA-150, URIT-8021) ou `test` (PKL).
    Payloads de hemograma (BH5100, MEK7300, VIDAS1600), que não têm código por item em `results`,
    passam inalterados.
  - **Consulta (quem busca por etiqueta):** CA-150 e URIT-8021 traduzem o código do atributo do Vida
    para o código da máquina antes de montar o DSR (senão a máquina não reconhece o exame).
  - Códigos iguais nos dois lados não precisam entrar no mapa. A chave é lida de qualquer
    `config_<maquina>.json` e, se faltar, é acrescentada vazia automaticamente.

## 7.2.0 - 2026-11-26

- Modo TCP opcional na BH5100 (`"modo": "tcp"`, porta padrão 5100); default continua serial.
  Em TCP a máquina é o cliente e o leitor (PC) é o servidor, como na CA-150 e na URIT-8021,
  tirando o cabo serial da jogada (fim das quedas de COM por suspensão de USB). O ACK^R01 passa
  a sair pela conexão ativa nos dois modos. Queda de conexão TCP segue a mesma regra: espera
  `gerados/` ser enviada antes do popup e do encerramento.

## 7.1.1 - 2026-11-26

- BH5100: corrige o `ValueError: substring not found` no parsing serial (`detect_complete_message`).
  Um `EB` órfão antes do `SB` no buffer (frame parcial/ruído deixado por uma queda da COM) fazia o
  loop serial ficar preso reprocessando o mesmo lixo (rajadas de `Erro no loop serial` ~1x/s). Agora
  usa `str.find`, descarta o lixo anterior ao `SB` e ignora frames inválidos (`EB` sem `CR`).
- Log de envio (todas as máquinas): quando o lab-apoio recusa por regra de negócio (HTTP 400, ex.:
  etiqueta não cadastrada/inválida), a linha deixa de dizer "após N tentativas" e passa a indicar a
  causa real, citando a etiqueta, orientando a corrigir antes de reenviar.

## 7.1.0 - 2026-11-24

- URIT-8021A (bioquímica): leitor novo `urit8021.exe`, pelo "Urit HL7 LIS Interface Dev Reference Manual".
  TCP na porta 8021 (padrão) ou serial (`"modo": "serial"`), com consulta por etiqueta
  (`GET /api/interfacing/tag`) e envio para `POST /api/integration/urit-8021`, endpoint próprio no lab-apoio
  (tentativa `urit8021` na Atividade de Integração e log `storage/logs/urit8021.log`).
- URIT-8021A: o ACK^R01 leva o Sample ID (OBR.3) no MSA.2, como manda o manual; os valores vão com vírgula
  (`11.8` → `11,8`); o `null` da DLL da URIT conta como vazio; resultado sem código de barras não é enviado.
- URIT-8021A: consulta por período (sem etiqueta) responde `QAK|SR|NF` com o motivo no log.
- URIT-8021A: o manual não prevê imagem (os OBX são `NM`). OBX com base64 (`ED`) fica fora dos resultados e
  vai para o log.
- Depende do lab-apoio com a rota `POST /api/integration/urit-8021`.

## 7.0.1 - 2026-11-24

- Coagmaster: um arquivo por teste em `gerados/` (`<etiqueta>_<teste>_<nº>.txt`). Antes o nome era só a
  etiqueta, e o TTPA apagava o TP do mesmo tubo se os dois chegassem antes do envio.
- Coagmaster: os valores vão com vírgula, como a máquina imprime (antes `INR`, `%` e `RELAÇÃO` iam com ponto).
- Coagmaster: a porcentagem no formato do manual (`%:   81,4 %`, com espaço antes do `%`) era perdida, e o `AP`
  do TP nunca chegava ao laudo.
- Coagmaster: TT deixou de ir para `TCO` (Tempo de Coagulação) e teste desconhecido deixou de cair em `COAGU`.
  O `ExamCode` agora é só informativo: o lab-apoio escolhe os procedimentos da etiqueta pelo teste (TP → TAP e
  COAGU; TTPA → KPTT e COAGU). FIB, TT e Hep ainda não têm atributo no sistema e são recusados com o motivo no log.
- Coagmaster: exame sem ID impresso é ignorado com `✗` no log (antes o número do exame era enviado como etiqueta).
- Coagmaster: o log mostra cada atributo gravado no laudo e os que ficaram de fora.
- Depende do lab-apoio com o `ReadBloodCountMachineCoagmaster` novo (atributos `TAP`, `AP`, `RNI`,
  `Controle`/`Control` e `KPTT`).

## 7.0.0 - 2026-11-24

Primeira versão numerada.

- CA-150 (URIT, bioquímica): leitor novo por TCP na porta 5150, com consulta por etiqueta
  (`GET /api/interfacing/tag`) e envio para `POST /api/integration/ca-150`.
- Log: cada etapa com sucesso ou falha (consulta, resposta à máquina, confirmação da máquina, o que o lab-apoio
  gravou e o que ficou de fora). Erros em threads vão para o log.
- Queda da conexão (serial e TCP): popup e encerramento só depois de enviar `gerados/`.
- Configs em `build/` com chaves `*_teste_local` (lab-apoio local em `http://localhost:8039`) e sem chaves reais.
- Versão no log de abertura e no health check.
