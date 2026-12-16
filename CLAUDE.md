# Guia para IA: leitor_hl7

Leitores das máquinas de laboratório (BH5100, CA-150, Coagmaster, MEK7300, PKL, URIT-5160, URIT-8021A, VIDA S1600). Cada leitor vira um `.exe`
(PyInstaller) que roda no Windows ao lado da máquina, lê os resultados (serial ou TCP) e envia ao lab-apoio.

Responda, comente o código e escreva commits em português do Brasil.

## Onde trabalhar

- Este repositório (público) é onde os leitores são **criados e testados**. O `HL7_integrator` (empresa) só recebe o
  código quando tudo estiver pronto e funcionando, e só quando o usuário pedir.
- A IA não cria branch, não faz commit nem push: deixa as alterações no working tree e sugere o texto do commit.
- As telas **Laboratório Interno > Máquinas** (`/laboratory/machines`) e **Atividade de integração** baixam um ZIP
  com o `leitor.exe` da **última release** (SHA-256 conferido; sem release, o `build/leitor/leitor vX.Y.Z.exe` da `main`)
  e o `leitor_unidade.json` com o `franchise_credential_id` da unidade (`config.ARQUIVO_UNIDADE`), que preenche
  a máquina nova no painel (`back_vida_exame/config/laboratory_machines.php`). Nada de `.exe` ou
  `config_<maquina>.json` por máquina nas telas: com `config_*.json` ao lado do exe, o painel adiciona a máquina
  sozinho (`Painel._descobrir`).
- O leitor universal (`universal/leitor.py`, `build/leitor/leitor.exe`) roda o painel em janela nativa Qt
  (PySide6 Widgets, `shared/painel/janela.py` e `tema.py`; a lógica sem Qt fica em `nucleo.py`) e abre cada máquina
  em processo próprio com `--maquina <id>`. Nada de tela web. Cores no padrão Vida Exame (roxo `#490052` e branco):
  verde só para o que está correto e vermelho para erro ou parada (`classe_estado`); cor nova entra nas duas paletas
  de `tema.py`, nunca fixa na janela. Máquina nova entra no registro `shared/maquinas.py`,
  no `hiddenimports` do `universal/leitor.spec` e precisa expor `MACHINE_ID`, `MACHINE_NAME`, `HEALTH_PORT`,
  `CONFIG_DEFAULTS` e `criar_analisador()` no módulo.
- Versões novas chegam às unidades pelas releases do GitHub (`REPOSITORIO` em `shared/painel/atualizacao.py`):
  tag `vX.Y.Z` com o anexo `leitor.exe` (o painel exige o SHA-256: o do campo `digest` que o GitHub publica). A tag sai do
  `Comandos/release.sh` e o `.github/workflows/release.yml` compila e publica. Publicar é externo e só com pedido
  do usuário.
- Toda máquina aceita serial ou TCP (`"modo"`, `tcp_host`, `tcp_port` no config). O TCP genérico está em
  `shared/conexao_tcp.py` (servidor que se comporta como porta serial para os laços da base); a CA-150, a URIT e a
  BH5100 têm o TCP próprio delas. Máquina nova ganha as duas formas e uma porta TCP padrão diferente das outras.
- Alterar configuração no painel exige a senha mestra (`shared/painel/acesso.py`). Nem a senha nem o hash ficam no
  repositório: o hash PBKDF2 vem da variável de ambiente `LEITOR_HASH_SENHA` (no `~/.bashrc` e no secret do GitHub) e
  o `universal/leitor.spec` o embute no `.exe`. O `.exe` ignora a variável do Windows, senão o operador definiria a
  própria senha. A senha em texto nunca vai para arquivo, commit, teste ou log.
- O painel fala a língua de quem opera a máquina: a aba Status abre com a frase de `shared/painel/textos.py`
  (`situacao`: o que está acontecendo e o que fazer). Termo técnico (HTTP, PID, chave do config, pasta) fica em
  "Detalhes técnicos" ou "Avançado", nunca à vista. Ação que grava em etiqueta pede confirmação.
- A base comum fica em `shared/base_analisador.py` e serve a todas as máquinas. Não mude o comportamento das outras
  máquinas para atender uma: prefira um gancho (método com padrão vazio) e sobrescreva na máquina.

## Regras obrigatórias

### 1. Todo passo vai para o log de execução

- O log é o arquivo de texto `Desktop\Analisador<MAQUINA>\analisador_<maquina>.log`, gravado pelo `logging`. As
  pastas `Analisador<MAQUINA>` ficam sempre na Área de Trabalho (`config_loader.pasta_dados()`), mesmo com a pasta
  raiz do leitor universal (ela só muda onde ficam os configs e o log do painel). Os dias anteriores (e o trecho de
  abertura) ficam em `logs\`.
- Cada etapa, **com sucesso ou com falha**, deixa uma linha: recebeu da máquina, consultou, respondeu à máquina, a
  máquina confirmou, enviou ao lab-apoio, o que foi gravado e o que ficou de fora. Use `✓` para sucesso e `✗` para
  falha, e cite a etiqueta.
- Não registre "enviado" sem confirmar que a escrita deu certo (ex.: `_escrever` da CA-150 devolve `bool`).
- O `.exe` não tem console: exceção em thread some sem rastro. Envolva as threads com `try/except` e
  `logging.exception`.
- Nada de `print`. `shared/config_loader.py` não usa `logging` (roda antes do `basicConfig`).

### 2. Popup quando a conexão cair, só depois de enviar `gerados/`

- Vale para serial e TCP. Quem cuida é o watchdog da base (`_start_connection_watchdog`):
  1. a conexão cai e o programa tenta reconectar por `CONNECTION_DEADLINE` (5 min);
  2. se não voltar, espera a pasta `gerados/` ser enviada (ou ir para "requisições não enviadas");
  3. só então mostra o popup "Conexão perdida" (com erro e contagem de exames) e encerra.
- Exceção mantida de propósito: se `gerados/` ficar `DRAIN_STALL_TIMEOUT` (15 min) sem diminuir, mostra o popup e
  encerra mesmo assim, informando os pendentes.
- Em TCP, antes da primeira conexão da máquina não é queda, e uma conexão substituída por outra também não.
- Popup que não deve encerrar (ex.: porta TCP ocupada) usa `_popup_sem_travar` e nunca abre dois ao mesmo tempo.
- Toda máquina nova precisa ter teste de queda (veja `tests/test_interfaceamento.py::TestQuedaCOM` e
  `tests/test_ca150.py::TestTCP`, `tests/test_urit8021.py::TestTCP` ou `tests/test_tcp_generico.py`).

### 3. Nunca commitar chave real

- Nos JSONs versionados em `build/`, `franchise_credential_id`, tokens e `pkl_machine_id` vão sempre como
  `XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX` (ou `XXXX...`). Os valores reais ficam só no config ao lado do `.exe`, na
  máquina.
- Antes de cada commit: `git diff --cached` e procure UUIDs/tokens. O mesmo vale para README, docs, testes e logs
  colados.

### 4. Endpoint de teste local nos JSONs

- Cada `build/<maquina>/config_*.json` tem as URLs de produção (`https://apoio.internal.vidaexame.com`) nas chaves
  usadas pelo programa e as de teste local nas chaves `*_teste_local` (`http://localhost:8039`, o lab-apoio no
  Docker).
- O `config_loader` ignora as chaves `*_teste_local`; elas são referência. Para testar localmente, copie o valor para
  a chave principal (`webhook_url`, `consult_url`, `exam_images_url`) no config ao lado do `.exe` de teste.
- Máquina nova: acrescente as duas versões no JSON e a linha na tabela "Testes no ambiente local" do README.
- Teste sempre no lab-apoio local antes de usar produção.

### 5. Sempre deixar o número da versão

- A versão é uma só para todos os leitores, em `shared/versao.py` (`VERSAO`), no formato MAJOR.MINOR.PATCH. A atual
  é **9.1.2**. A numeração foi recalculada commit a commit em 09/12/2026 (as antigas 7.x viraram 8.0.0 a 9.0.0;
  tabela em `docs/historico-versoes.md`): use o mesmo critério ao subir a versão.
- Toda mudança que gera `.exe` novo sobe a versão (MAJOR: muda a instalação, como config, rota ou protocolo;
  MINOR: função nova; PATCH: correção) e ganha uma entrada no `CHANGELOG.md`.
- A versão aparece na abertura do log (`Analisador <MAQUINA> - Serviço de Integração - versão X.Y.Z`) e no
  `GET /health` (`version`). Não remova esses pontos.
- Depois de subir a versão, recompile os `.exe` afetados para que eles mostrem o número novo.
- O nome do `.exe` leva a versão (`leitor v8.0.0.exe`, `ca150 v8.0.0.exe`): o build grava assim e apaga o de versão
  anterior. O anexo da release continua `leitor.exe` (`NOME_ANEXO`), porque é o que os painéis instalados procuram;
  quem põe a versão no nome é o painel ao instalar (`atualizacao.instalar`). Teste: `tests/test_regras.py`.

### 6. Sempre criar e utilizar um endpoint separado para cada máquina

- Cada máquina envia para a sua própria rota no lab-apoio (`POST /api/integration/<maquina>`), com o seu
  `IntegrationNameEnum` (tentativa na Atividade de Integração), canal de log e reenvio em
  `IntegrationAttemptController`. Nunca aponte o `webhook_url` de uma máquina para a rota de outra, mesmo com o
  mesmo payload.
- Se a regra de gravação for igual à de outra máquina, reaproveite o service (ex.: `IntegrationUrit8021Service`
  estende `IntegrationCa150Service` e só troca o canal de log), mas mantenha rota, controller e tentativa próprios.
- Máquina nova: crie a rota e o teste no lab-apoio (`tests/Feature/Integration<Maquina>Test.php`) junto com o leitor,
  e use essa rota no `webhook_url` do `config_defaults` e do `build/<maquina>/config_*.json`.

### 7. Sempre criar o código para compilar a máquina nova e compilá-la junto às demais

- Ao criar uma máquina nova, crie também o script para compilá-la: adicione `Comandos/build_<maquina>.ps1`
  (seguindo os existentes), registre a máquina no mapa `$mapa` de `Comandos/_lib_build.ps1` (nome do
  analisador -> pasta do spec) e inclua-a na lista `$maquinas` de `Comandos/build_todas.ps1`.
- Assim a máquina nova é compilada tanto sozinha (`build.sh <maquina>`) quanto junto com todas as outras
  (`build.sh todas`). Toda máquina deve aparecer no build de todas; nunca deixe uma máquina de fora.
- O leitor universal é o alvo `leitor` (`Comandos/build_leitor.ps1`, `universal/leitor.spec` -> `build/leitor/`).
  Máquina nova também entra no `hiddenimports` do `universal/leitor.spec`.

### 8. Pasta `Analisador<MAQUINA>` sempre na Área de Trabalho

- Vale para o leitor universal e para todas as máquinas: `gerados/`, `enviados/`, `requisições não enviadas/`,
  `logs/` e o `analisador_<maquina>.log` ficam em `<Área de Trabalho>\Analisador<MAQUINA>`, com ou sem pasta raiz.
- O caminho sai só de `config_loader.pasta_dados()`, que pede ao Windows a Área de Trabalho de verdade (KnownFolder;
  ela pode estar no OneDrive ou redirecionada) e usa `~\Desktop` quando não dá (ou nos testes, com HOME trocado).
  Máquina nova usa o `_setup_dirs` da base e nunca monta esse caminho sozinha. Teste: `tests/test_regras.py`.

### 9. `.exe` e JSON de apoio sempre juntos

- O `.exe` de cada máquina lê o `config_<maquina>.json` da própria pasta (`config_loader._get_app_dir`).
- Em `build/`, cada `.exe` fica na mesma pasta do seu `config_<maquina>.json` (ou `.example.json`), que é a pasta
  que o back baixa (`back_vida_exame/config/laboratory_machines.php`). A Coagmaster é `build/Coagmaster` (C
  maiúsculo; o `_lib_build.ps1` tem o mapa `$pastaBuild`). Nunca crie duas pastas que só mudam maiúscula e
  minúscula: no Windows elas são a mesma e no WSL separam o `.exe` do JSON. Teste: `tests/test_regras.py`.

### 10. Log com verde no que deu certo e vermelho no erro

- Envio e etapas corretas levam `✓` e saem em verde na aba Log do painel; falhas levam `✗` (ou nível
  ERROR/CRITICAL) e saem em vermelho; `⚠`/WARNING em âmbar. Quem pinta é o `RealceLog` (`janela.py`), com as
  cores `console_ok`/`console_erro` de `tema.py`.
- O `.log` em si é texto puro (o Bloco de Notas não mostra cor): por isso a marca `✓`/`✗` é obrigatória em toda
  linha de sucesso ou falha. Teste: `tests/test_painel.py::TestCoresDoEstado`.

### 11. Máquina nova só entra no leitor.exe depois de passar no próprio `<maquina>.exe`

- A máquina nova nasce como leitor próprio (`<pasta>/<maquina>.py` + `<maquina>.spec` + `Comandos/build_<maquina>.ps1`,
  regra 7) e é compilada sozinha em `build/<pasta>/<maquina> vX.Y.Z.exe`, ao lado do `config_<maquina>.json`.
- Só depois que esse `.exe` passar em **todos** os testes abaixo ela entra no leitor universal (registro
  `shared/maquinas.py`, `hiddenimports` do `universal/leitor.spec` e do `universal/spec_comum.py`):
  1. a suíte inteira (`python3 -m unittest discover -s tests`) passa, com os testes próprios da máquina (parse,
     envio, consulta quando houver) e o teste de queda (regra 2);
  2. o `.exe` abre no Windows, grava a abertura do log com a versão (regra 5) e responde o `GET /health`;
  3. com a máquina (ou o simulador/COM virtual dela) ligada ao `.exe`, nos modos serial e TCP: recebe o resultado,
     grava em `gerados/`, envia para a rota própria do lab-apoio **local** (regra 4/6), o resultado aparece na
     etiqueta e a tentativa na Atividade de integração, com `✓`/`✗` no log (regras 1 e 10);
  4. máquina com consulta: a pergunta da máquina é respondida com os exames da etiqueta (e etiqueta sem pedido
     responde sem travar);
  5. a queda da conexão segue a regra 2 (reconecta, esvazia `gerados/` e só então mostra o popup).
- A IA não roda o `.exe` nem a máquina: entrega a lista acima para o usuário validar e só adiciona a máquina ao
  `leitor.exe` quando ele confirmar que o `<maquina>.exe` passou. Quem compila é o usuário (`Comandos/build.sh`).
- `tests/test_regras.py::TestMaquinaAntesDoLeitor` confere a parte que dá para checar no repositório: toda máquina
  do registro tem spec, script de build, entrada no build de todas, `.exe` próprio em `build/` e teste próprio.

## Testes e build

- Testes (WSL, na raiz): `python3 -m unittest discover -s tests`. O teste de imagem da BH5100 precisa do Pillow
  (sem ele, fica pulado).
- Os testes usam servidor HTTP, serial e TCP locais; nada sai da máquina.
- Mudou código de uma máquina: recompile o `.exe` e atualize `build/<maquina>/<maquina>.exe`. O build e o
  envio ficam em `Comandos/` e rodam no terminal do VSCode (WSL): `Comandos/build.sh <maquina|todas>`
  (chama o PyInstaller no Windows via `powershell.exe`) e `Comandos/enviar.sh <pessoal|ambos>` (git do WSL).
  O arquivo `codigo` tem os comandos prontos.
- Manuais em PDF: extraia o texto com
  `python3 -I ~/.claude/tools/pdf/extrair_pdf.py "<arquivo.pdf>" <saida.txt>`.
