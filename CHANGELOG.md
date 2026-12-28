# Changelog

Versão única para todos os leitores, definida em `shared/versao.py`. Ela aparece na abertura do
`analisador_<maquina>.log` e no `GET /health`.

Numeração recalculada em 09/12/2026. A primeira versão numerada tinha começado em 7.0.0 sem relação com o
histórico; agora cada commit que muda o que é entregue (código, `.exe` ou config de `build/`) recebe a sua versão,
pela regra de `shared/versao.py`: MAJOR quando muda a instalação (config obrigatório, rota no lab-apoio, porta ou
protocolo padrão), MINOR para função nova e PATCH para correção. Merges, documentação, scripts, testes e
recompilações sem mudança de código não sobem a versão. O começo é o commit inicial (1.0.0, 18/05/2026), as antigas
7.0.0 a 7.9.0 viraram 8.0.0 a 9.0.0 e a tabela commit a commit está em `docs/historico-versoes.md`.

## 9.2.0 - 2026-12-28

MINOR: a atualização pelo painel reinicia as máquinas em execução.

- Depois de instalar, o painel reabre sozinho na versão nova e reinicia as máquinas que estavam abertas; as paradas
  continuam paradas. O que estiver em `gerados/` é enviado em seguida. Vale já na atualização para esta versão. Se
  alguma não reiniciar, o painel avisa qual e por quê.
- Corrigida a causa do erro `Could not find a suitable TLS CA certificate bundle`: a máquina usava a pasta temporária
  (`_MEI...`) do painel, apagada quando ele fechava, e deixava de enviar. Agora cada máquina tem a sua.
- Parar uma máquina encerra o programa e o carregador do `.exe`, que agora são dois processos.

## 9.1.6 - 2026-12-28

PATCH: todas as máquinas enviam o decimal com vírgula.

- BH5100, URIT-5160, MEK7300, CA-150 e VIDA S1600 ainda mandavam ponto (ex.: `182.4`). No Vida, ponto é separador de
  milhar: um resultado com três casas, como `1.012`, seria lido como 1012. Agora sai `182,4` e `1,012`, com `*`, `<` e
  H/L mantidos. As contagens absolutas do hemograma continuam com ponto de milhar (`4.090`).
- BH5100 e URIT-5160 não arredondam mais para 1 casa: vão todas as casas que a máquina mandou (`*13.44L` sai
  `*13,44L`, antes `*13.4L`; PCT `0.184` saía `0.2`). Só o percentual calculado pelo leitor, quando a máquina não o
  manda, tem 1 casa.
- Contagem com sobra decimal sai `4.090,5` (antes `4.090.5`).
- MEK7300: a multiplicação por 1000 não deixa mais sobra de ponto flutuante (1.005 virava 1004.9999999999999).
- Resultados já gravados no lab-apoio não mudam.

## 9.1.5 - 2026-12-23

PATCH: a BH5100 e a URIT-5160 convertem o resultado que chega com `*`.

- Com `*` no valor (ex.: WBC `*4.09`, em 10^9/L), a conta falhava e o resultado seguia sem multiplicar por 1000. Agora
  sai `*4.090`, com o `*` e as flags H/L mantidos. Vale para WBC, plaquetas e os diferenciais absolutos.
- Os outros campos com `*` (ex.: HGB) voltam a ser arredondados, e o percentual que a máquina não manda é calculado,
  também com o `*`.
- Leitura toda zerada com `*` passa a ser tratada como branco/controle, igual à sem `*`.
- Valor só de asteriscos (`*****`) continua como veio. Resultados já gravados no lab-apoio não mudam.

## 9.1.4 - 2026-12-21

PATCH: a VIDA S1600 não descarta mais o resultado de paciente que chega com o MSH-16 vazio.

- O leitor só aceitava o MSH-16 igual a `0` ou ausente. Vazio, o resultado era tratado como calibração/controle:
  ficava fora de `gerados/` e a máquina não recebia o ACK. Agora vazio vale `0`, como na CA-150 e na URIT-8021A.
- Calibração (1) e controle (2) continuam ignorados.

## 9.1.3 - 2026-12-18

PATCH: a PKL volta a achar a etiqueta da pergunta feita pelo **Receber** da tela Informação LIS.

- Nesse fluxo, a PKL 200 manda o ID Paciente digitado no 2º componente do espécime (`Q|1|^181220262843^...`), com o
  1º (Sample ID) vazio. O leitor só lia o 1º, registrava "etiqueta (vazia: modo S.No)" e respondia sem pedido (visto
  em Siqueira Campos em 18/12/2026). Agora, com o 1º vazio, vale o 2º, como no PklBridge antigo. O mesmo vale para o
  `O.3` dos resultados.
- O log da pergunta mostra o `Q.3` recebido, e o de amostra sem etiqueta mostra o `O.3`, para conferir o formato em
  campo.

## 9.1.2 - 2026-12-16

PATCH: a tela "Sobre o Leitor HL7" não mostra mais o endereço do repositório.

- Saíram o link do topo e o botão "Abrir página da release". Verificar, baixar e instalar continuam iguais.
- Se o download falhar, a tela diz o que conferir; o detalhe técnico fica no log do painel.

## 9.1.1 - 2026-12-16

PATCH: ajustes no painel novo da 9.1.0 (Status com frases, "Avançado", adicionar em passos, Testar conexão).

- O aviso "Máquina iniciada" (e os outros de sucesso) some sozinho em 6 s, em vez de ficar junto de um estado que já
  mudou. Erros continuam na tela.
- Ao iniciar, parar ou reiniciar, a tela mostra "Iniciando/Parando/Reiniciando a <máquina>…", sem passar por "está
  parada" no meio do reinício.
- Nas confirmações de Parar e Remover da lista, o botão já selecionado é "Cancelar": Enter não para a máquina.

## 9.1.0 - 2026-12-16

MINOR: painel do `leitor.exe` mais simples. Nada muda na comunicação com as máquinas nem nos configs.

- **Status:** abre com uma frase que diz o que está acontecendo e o que fazer (`shared/painel/textos.py`), com o botão
  da ação ao lado (Iniciar, Reiniciar, Abrir configuração, Ver log). Ficam à vista Enviados hoje, Aguardando envio e
  Última atividade; o resto vai para "Detalhes técnicos", recolhido. O topo conta as máquinas **conectadas**.
- **Cabeçalho:** Testar conexão, Iniciar ou Reiniciar (conforme o estado) e o menu "⋯", com Parar, Iniciar ao ligar e
  Remover da lista.
- **Configuração:** à vista só o tipo de conexão, a porta e a velocidade; o resto fica em "Avançado", que abre sozinho
  quando um campo dele tem erro. Ao salvar com a máquina rodando, aparece "Reiniciar agora".
- **Adicionar equipamento:** três passos (modelo, conexão, testar e concluir), com a senha pedida na entrada. O
  último passo pode iniciar a máquina.
- **Testar conexão** (antigo Ping): consultar a etiqueta é a ação principal e não grava nada. O envio do exame teste
  fica recolhido e pede confirmação, porque pode gravar na etiqueta.
- **Senha mestra:** trocada, e o hash saiu do código. Vem da variável de ambiente `LEITOR_HASH_SENHA` no build e vai
  embutido no `.exe`, que ignora a variável do Windows. Sem ela, o build do leitor para com o aviso. A release no
  GitHub precisa do secret de mesmo nome.

## 9.0.1 - 2026-12-11

PATCH: a PKL em TCP não encerra mais a cada transmissão.

- O programa da PPC 125 conecta ao leitor só no **Enviar dados** (RELATÓRIO) e no **Receber** (PROGRAMAÇÃO > LIS) e
  fecha a conexão no fim. O leitor tratava isso como queda: 5 minutos depois do envio, mostrava o popup "Conexão
  perdida" e encerrava, e o painel ficava com a PKL **Parada** (visto em campo em 11/12/2026).
- Gancho novo na base, `TCP_CONEXAO_POR_TRANSMISSAO` (padrão `False`), ligado só na PKL: o fim da conexão não é
  queda, o log registra "✓ A máquina encerrou a conexão ... ao fim da transmissão" e o `/health` dá `port_open`
  verdadeiro enquanto a porta escuta (painel com ONLINE). Coagmaster, MEK7300 e VIDA S1600 seguem com a regra de
  queda de sempre.
- A abertura do log mostra `Conexão: TCP, porta N` em vez de `Porta Serial: COMx` quando a máquina está em TCP.

## 9.0.0 - 2026-12-09

MAJOR: a VIDAS 1600 muda a porta TCP padrão de 5160 para 1600 (instalação em TCP precisa da porta nova na máquina).
As três partes abaixo saíram no mesmo commit (`55b91c8`) e eram as antigas 7.7.0, 7.8.0 e 7.9.0.

### Ping e fabricantes (antiga 7.9.0)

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

### Versão no nome do exe e `leitor_unidade.json` (antiga 7.8.0)

- Os executáveis levam a versão no nome: `leitor v9.0.0.exe`, `ca150 v9.0.0.exe` etc. O build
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

### Junção das linhas, URIT-5160 no leitor universal e porta da VIDAS 1600 (antiga 7.7.0)

- Junta as duas linhas que existiam desde a 8.3.0: a do leitor universal com painel (8.4.0 e 8.5.0, branch
  `Fix-Regras`) e a da `main` (8.4.1, 8.6.0 com a URIT-5160, 8.6.1 e 8.6.2).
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

## 8.6.2 - 2026-12-03

- URIT-8021A: de-para de códigos no `build/urit8021/config_urit8021.json` (`b7c0ae5`).

## 8.6.1 - 2026-12-02

- CA-150: correção do de-para da bilirrubina no `build/ca150/config_ca150.json` (`2c4e63d`).

## 8.6.0 - 2026-11-30

URIT-5160 (linha da `main`, antiga 7.4.0).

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

## 8.5.0 - 2026-11-30

As duas partes abaixo saíram no mesmo commit (`ac40e29`) e eram as antigas 7.5.0 e 7.6.0.

### Pasta raiz e validação dos campos (antiga 7.6.0)

- Pasta raiz: as pastas de trabalho das máquinas (`Analisador<MAQUINA>` com `gerados/`, `enviados/`, `logs/` e o
  `analisador_<maquina>.log`) ficam **sempre na Área de Trabalho**, independentemente da pasta raiz. A pasta raiz
  agora só muda onde ficam os `config_<maquina>.json`, o `leitor_painel.json` e o log do painel (`<raiz>\Painel`).
  Trocar a raiz copia só os configs; não move mais os exames pendentes de `gerados/`. O painel não oferece mais a
  opção de pôr os dados das máquinas na raiz (textos do assistente, de Configurações > Pasta raiz e das notas
  ajustados). Removida a variável `LEITOR_HL7_DADOS_DIR`; `config_loader.pasta_dados()` retorna sempre a Área de
  Trabalho.

### De-para editável no painel (antiga 7.5.0)

- Painel: o de-para de códigos de exame agora é editado na interface, sem abrir o JSON na mão. Aparece na seção
  "Códigos de exame" do config, só nas máquinas que o aplicam (CA-150, URIT-8021A e PKL). O botão "Editar códigos…"
  abre uma tabela de dois campos por linha (código na máquina → código no Vida), com adicionar e remover; o resumo
  mostra quantos códigos estão convertidos. Ao salvar, espaços são retirados e o painel recusa par pela metade,
  código da máquina repetido ou valor que não seja uma lista de pares (`shared/painel/config.py`, `janela.py`).
- Para o editor aparecer, a URIT-8021A e o PKL passam a declarar `depara_codigos` (vazio) nos `CONFIG_DEFAULTS`,
  como a CA-150 já fazia. O comportamento dos leitores não muda: o de-para continua lido pela base e aplicado no
  envio e na consulta; configs sem a chave seguem com de-para vazio.

## 8.4.1 - 2026-11-28

Antiga 7.3.1 (linha da `main`).

- URIT-8021: `.exe` compatível com **Windows 7** (32 e 64 bits). O build passava a usar Python 3.13,
  que não roda no Windows 7. Agora `Comandos/_lib_build.ps1` compila as máquinas da lista
  `$MaquinasWin7` (hoje só `urit8021`) com Python 3.8.10 32-bit portátil (NuGet `pythonx86`, em
  `%LOCALAPPDATA%\leitor_hl7\`) e as dependências fixadas em `requirements-win7.txt`. As demais
  máquinas continuam com o Python de sempre. O mesmo `.exe` roda no Windows 7, 8, 10 e 11.
- `shared/file_cleanup.py`: anotações `list[str]` trocadas por `typing.List[str]`; teste
  `tests/test_compat_py38.py` impede código que não roda em Python 3.8 nos módulos da URIT-8021.
- `build/urit8021/config_urit8021.json`: `depara_codigos` com os itens da 8021A cujo código difere
  do `attribute_code` do Vida.

## 8.4.0 - 2026-11-27

Leitor universal (branch `Fix-Regras`, antiga 7.4.0).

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
  conecta neste PC em `tcp_host:tcp_port`), como a CA-150, a URIT-8021A e a BH5100 (8.2.0, TCP próprio) já tinham. O protocolo não muda: a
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
## 8.3.0 - 2026-11-27

Antiga 7.3.0.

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

## 8.2.0 - 2026-11-26

Antiga 7.2.0.

- Modo TCP opcional na BH5100 (`"modo": "tcp"`, porta padrão 5100); default continua serial.
  Em TCP a máquina é o cliente e o leitor (PC) é o servidor, como na CA-150 e na URIT-8021,
  tirando o cabo serial da jogada (fim das quedas de COM por suspensão de USB). O ACK^R01 passa
  a sair pela conexão ativa nos dois modos. Queda de conexão TCP segue a mesma regra: espera
  `gerados/` ser enviada antes do popup e do encerramento.

## 8.1.1 - 2026-11-26

Antiga 7.1.1.

- BH5100: corrige o `ValueError: substring not found` no parsing serial (`detect_complete_message`).
  Um `EB` órfão antes do `SB` no buffer (frame parcial/ruído deixado por uma queda da COM) fazia o
  loop serial ficar preso reprocessando o mesmo lixo (rajadas de `Erro no loop serial` ~1x/s). Agora
  usa `str.find`, descarta o lixo anterior ao `SB` e ignora frames inválidos (`EB` sem `CR`).
- Log de envio (todas as máquinas): quando o lab-apoio recusa por regra de negócio (HTTP 400, ex.:
  etiqueta não cadastrada/inválida), a linha deixa de dizer "após N tentativas" e passa a indicar a
  causa real, citando a etiqueta, orientando a corrigir antes de reenviar.

## 8.1.0 - 2026-11-25

Antiga 7.1.0.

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

## 8.0.1 - 2026-11-24

Antiga 7.0.1.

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

## 8.0.0 - 2026-11-24

Antiga 7.0.0, a primeira versão com número no código. MAJOR: a CA-150 passa a TCP na porta 5150 (era serial, porta
5100), com a consulta por etiqueta.

- CA-150 (URIT, bioquímica): leitor novo por TCP na porta 5150, com consulta por etiqueta
  (`GET /api/interfacing/tag`) e envio para `POST /api/integration/ca-150`.
- Log: cada etapa com sucesso ou falha (consulta, resposta à máquina, confirmação da máquina, o que o lab-apoio
  gravou e o que ficou de fora). Erros em threads vão para o log.
- Queda da conexão (serial e TCP): popup e encerramento só depois de enviar `gerados/`.
- Configs em `build/` com chaves `*_teste_local` (lab-apoio local em `http://localhost:8039`) e sem chaves reais.
- Versão no log de abertura e no health check.

## Versões reconstruídas (antes do número no código)

Sem número no código na época: cada versão abaixo é um commit, classificado pelo que mudou. As 7.x daqui
não são as antigas 7.x (essas viraram 8.0.0 a 9.0.0).

## 7.1.1 - 2026-11-23

- CA-150: logs da comunicação TCP (`48d8c38`, PATCH).

## 7.1.0 - 2026-11-23

- CA-150: máquina nova (bioquímica) (`007a6ff`, MINOR).

## 7.0.0 - 2026-11-18

- CA Series removida (máquina e rota deixam de existir) (`52f897b`, MAJOR).

## 6.0.0 - 2026-11-09

- CA Series: rota própria /api/integration/ca-series (`4d87ca8`, MAJOR).

## 5.0.1 - 2026-11-09

- 200 sem resultado gravado vira recusa (`4c955ff`, PATCH).

## 5.0.0 - 2026-11-09

- CA Series: envio pela rota da VIDAS 1600 (rota trocada no config) (`c678957`, MAJOR).

## 4.5.0 - 2026-11-09

- CA Series: máquina nova e simulador (`8b113cc`, MINOR).

## 4.4.1 - 2026-11-05

- token de imagens por máquina, uploader restaurado, popup de queda da COM (`d55e825`, PATCH).

## 4.4.0 - 2026-10-30

- envio das imagens de exame para o laudo (exam_images_*, opcional) (`d9e77fb`, MINOR).

## 4.3.2 - 2026-10-14

- VIDAS 1600: restaura fonte e exe apagados (`095e25c`, PATCH).

## 4.3.1 - 2026-10-13

- BH5100: extração das imagens ED (Base64 no OBX-5[4]) (`950c9cf`, PATCH).

## 4.3.0 - 2026-10-13

- conexão serial limitada a 5 min (2 tentativas/min) e encerramento (`e054614`, MINOR).

## 4.2.0 - 2026-09-23

- test_get_only.exe: ferramenta de teste da consulta do PKL (`24c4f5b`, MINOR).

## 4.1.3 - 2026-09-23

- log: console_logging e webhook_url seguro (`117213c`, PATCH).

## 4.1.2 - 2026-09-23

- pkl.exe com console (`c6874f7`, PATCH).

## 4.1.1 - 2026-09-23

- PKL: etiqueta no campo certo e EOT (`c24d06c`, PATCH).

## 4.1.0 - 2026-09-23

- PKL: pkl_machine_id na consulta (várias PKL) (`1c5119f`, MINOR).

## 4.0.0 - 2026-09-22

- PKL: consulta muda de /pkl-125/orders?specimen_id para /pkl-125?tag_id (rota nova) (`f3ee39a`, MAJOR).

## 3.4.13 - 2026-09-09

- serial reconecta sem desistir (`5b67983`, PATCH).

## 3.4.12 - 2026-08-12

- Coagmaster: código COAG (`f6ed6fa`, PATCH).

## 3.4.11 - 2026-08-04

- BH5100: LY, MO, NE, EO, BA × 1000 (`8193d5b`, PATCH).

## 3.4.10 - 2026-08-04

- BH5100 e MEK7300: RDW_CV → RDW (`dd1645a`, PATCH).

## 3.4.9 - 2026-07-20

- Coagmaster: um .txt por exame recebido pela serial (`00b90a5`, PATCH).

## 3.4.8 - 2026-07-18

- Coagmaster: parse revisto (`9f0aa11`, PATCH).

## 3.4.7 - 2026-07-18

- Coagmaster: código por tipo de exame (TP → TAP, TTPA → KPTT...) (`a6d00c2`, PATCH).

## 3.4.6 - 2026-06-26

- reabre a serial depois de erros ClearCommError (`cb81ba6`, PATCH).

## 3.4.5 - 2026-06-22

- exes recompilados e organizados em subpastas com o JSON (`91e8a9d`, PATCH).

## 3.4.4 - 2026-06-22

- log só com os eventos importantes (`51a1c8d`, PATCH).

## 3.4.3 - 2026-06-22

- mek7300.exe recompilado do zero com serial (`574b559`, PATCH).

## 3.4.2 - 2026-06-22

- exes recompilados com o Python do venv (`e41e7be`, PATCH).

## 3.4.1 - 2026-06-22

- hiddenimports (serial, requests); exes em build/ (`5c3e7b1`, PATCH).

## 3.4.0 - 2026-06-22

- base comum (BaseAnalisador) e health check (GET /health) (`8bdeb9e`, MINOR).

## 3.3.0 - 2026-06-16

- PKL: consulta por etiqueta (registros Q) (`873dcd5`, MINOR).

## 3.2.2 - 2026-06-16

- pkl.exe com pyserial (`f0a214e`, PATCH).

## 3.2.1 - 2026-06-16

- PKL: parser ASTM não processava os frames (`0524cde`, PATCH).

## 3.2.0 - 2026-06-15

- PKL-125: máquina nova; configs do PKL e da VIDAS 1600 (`fdca0d6`, MINOR).

## 3.1.3 - 2026-06-14

- MEK7300: keep-alive, log de status e timeout (`4ee5768`, PATCH).

## 3.1.2 - 2026-06-13

- MEK7300: sufixo ? e watchdog de inatividade (60 s) (`be14eb4`, PATCH).

## 3.1.1 - 2026-06-12

- MEK7300: RDW_CV → RDWCV (`31285e9`, PATCH).

## 3.1.0 - 2026-06-12

- separador de milhar (MEK7300, BH5100); VIDAS 1600 reescrito com HL7 e imagens (`8b7c268`, MINOR).

## 3.0.2 - 2026-06-12

- MEK7300: fecha a serial no erro para se recuperar (`3e963b4`, PATCH).

## 3.0.1 - 2026-06-12

- MEK7300: MO × 1000 (`fa60f99`, PATCH).

## 3.0.0 - 2026-06-11

- config externo config_<máquina>.json (porta, unidade, webhook): a instalação passa a ter o JSON (`b60a26d`, MAJOR).

## 2.0.7 - 2026-06-10

- MEK7300: volta COM4 e a unidade original (`004319d`, PATCH).

## 2.0.6 - 2026-06-10

- MEK7300: COM5 e outra unidade (fixas no código) (`c48bc38`, PATCH).

## 2.0.5 - 2026-06-10

- MEK7300: tira o 0 inicial da etiqueta (`8cd8725`, PATCH).

## 2.0.4 - 2026-06-10

- mek7300.spec: pathex e hiddenimports (ModuleNotFoundError) (`53b7ba8`, PATCH).

## 2.0.3 - 2026-06-10

- MEK7300: MO × 1000 e unidade de volta ao corpo do envio (`d8f9a50`, PATCH).

## 2.0.2 - 2026-06-09

- todos os exes recompilados com pyserial (`4927d7b`, PATCH).

## 2.0.1 - 2026-06-09

- mek7300.spec sem UPX (`dea1258`, PATCH).

## 2.0.0 - 2026-06-09

- MEK7300: rota nova /api/integration/mek7300/v2 (exige a rota no lab-apoio) (`448479f`, MAJOR).

## 1.6.11 - 2026-06-09

- BH5100: COM7 → COM3 (`0d86144`, PATCH).

## 1.6.10 - 2026-06-09

- exe recompilado com pyserial (venv) (`8c1671d`, PATCH).

## 1.6.9 - 2026-06-09

- BH5100: valida a resposta do webhook e recusa QC/calibração (`bf8b3d4`, PATCH).

## 1.6.8 - 2026-06-09

- MEK7300: volta a correção de etiqueta (`35a2293`, PATCH).

## 1.6.7 - 2026-06-09

- MEK7300: logs de debug (`3d8f117`, PATCH).

## 1.6.6 - 2026-06-09

- MEK7300: tira a correção de etiqueta (`b26553e`, PATCH).

## 1.6.5 - 2026-06-09

- MEK7300: sem console e UPX; unidade só no corpo do envio (`a27a14e`, PATCH).

## 1.6.4 - 2026-06-08

- MEK7300: × 1000 com asterisco no fim (`12cec5d`, PATCH).

## 1.6.3 - 2026-06-08

- MEK7300: NE, LY, EO, BA × 1000 (`cd5b451`, PATCH).

## 1.6.2 - 2026-06-08

- MEK7300: zero a mais no início da etiqueta (`3e8746a`, PATCH).

## 1.6.1 - 2026-06-08

- MEK7300: resposta 200 com erro do webhook (fonte do mek7300.py) (`67617e9`, PATCH).

## 1.6.0 - 2026-06-08

- MEK7300: máquina nova (MEK7300service.exe) (`b3b581e`, MINOR).

## 1.5.2 - 2026-06-03

- BH5100 na COM7; rotação de log por cópia (`d867fe5`, PATCH).

## 1.5.1 - 2026-06-03

- specs sem UPX e caminho do ícone (`5268707`, PATCH).

## 1.5.0 - 2026-06-03

- limpeza automática de arquivos (shared/file_cleanup) (`d0a8110`, MINOR).

## 1.4.1 - 2026-06-02

- Coagmaster: parse de %, INR e controle; exame FALHOU não é enviado (`d886c5e`, PATCH).

## 1.4.0 - 2026-06-01

- BH5100: reenvio automático e pasta de não enviados (`7b61f50`, MINOR).

## 1.3.0 - 2026-06-01

- Coagmaster: reenvio automático e pasta de não enviados (`ea3609b`, MINOR).

## 1.2.0 - 2026-06-01

- BH5100 calcula percentuais; Coagmaster reconecta a serial e envia para produção; simulador COM (`7c4ba7b`, MINOR).

## 1.1.1 - 2026-05-26

- coagmaster.exe com pyserial e requests (`c3da5bb`, PATCH).

## 1.1.0 - 2026-05-26

- coagmaster.exe: primeiro executável do Coagmaster (`9434d8f`, MINOR).

## 1.0.5 - 2026-05-20

- BH5100: etiqueta no OBR-3 e campos RDW_SD e P_LCR (`e76f440`, PATCH).

## 1.0.4 - 2026-05-19

- bh5100.exe corrigido (`5278c22`, PATCH).

## 1.0.3 - 2026-05-19

- BH5100: simplifica leitura/movimentação de arquivos (tira rejeitados e safe_move) (`7c5b9a7`, PATCH).

## 1.0.2 - 2026-05-19

- BH5100: correção do parser HL7 (`0e5e9e7`, PATCH).

## 1.0.1 - 2026-05-19

- BH5100: COM5 → COM3 (fixa no código) e spec do PyInstaller (`483303c`, PATCH).

## 1.0.0 - 2026-05-18

- Leitores BH5100, Coagmaster e VIDAS 1600; bh5100.exe (`2a7f088`, INICIAL).
