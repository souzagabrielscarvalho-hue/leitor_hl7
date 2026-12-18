# Como verificar problemas nas integrações das máquinas

Guia técnico operacional do suporte — BH-5100, CA-150, Coagmaster, MEK7300, PKL 125, URIT-5160, URIT-8021A e
VIDA S1600. Atualizado em 17/12/2026 (Leitor HL7 9.1.2, painel `leitor.exe`). A versão em PDF para o suporte é gerada a
partir do mesmo conteúdo.

**Por onde começar**

| Sintoma | Onde olhar |
|---|---|
| A Atividade de Integração mostra recusa (o resultado chegou, mas não foi gravado) | Seção 2 |
| Nada novo chega ao sistema (problema no computador ou na ligação com a máquina) | Seção 3 |
| Chegou, mas faltam itens no laudo (cadastro do atributo ou código diferente na máquina) | Seção 2 |

---

## 1. Como o interfaceamento funciona hoje

**Máquina** (lê o tubo e transmite) → **Computador da unidade** (Leitor HL7 recebe e guarda em `gerados/`) →
**Vida Exame** (localiza a etiqueta e valida o exame) → **Laudo** (grava nos atributos de origem Interface).

Algumas máquinas também fazem a **consulta por etiqueta**: ao ler o tubo, perguntam ao sistema quais exames fazer. A
máquina se liga ao computador por **cabo serial (USB)** ou pela **rede (TCP)**; na rede, ela conecta no IP do
computador, na porta configurada na tela LIS dela. A rede é a forma mais estável, porque não sofre com o USB
desligando sozinho.

- **Leitor universal (`leitor.exe`)** — instalação atual: um programa só, com painel (janela roxa "Leitor HL7"), para
  todas as máquinas do computador. Cada máquina roda num processo separado; fechar a janela do painel **não** para as
  máquinas.
- **Executável por máquina (antigo)** — `bh5100.exe`, `mek7300.exe` etc., ainda presentes em algumas unidades.
  Funciona igual, mas sem painel: diagnóstico pelo health check e pelas pastas (seções 3.3 a 3.6).

| Máquina | Área | Conexão padrão | Consulta por etiqueta | Health check | Pasta na Área de Trabalho |
|---|---|---|---|---|---|
| **BH-5100** (URIT) | Hemograma + gráficos | Serial COM3 · 9600 (ou TCP 5100) | Não | `localhost:8080` | `AnalisadorBH5100` |
| **CA-150** (URIT) | Bioquímica | TCP 5150 (só rede) | Sim | `localhost:8085` | `AnalisadorCA150` |
| **Coagmaster** (Wama) | Coagulação | Serial COM4 · 115200 (ou TCP 5200) | Não | `localhost:8081` | `AnalisadorCoagmaster` |
| **MEK7300** (Nihon Kohden) | Hemograma | Serial COM5 · 9600 (ou TCP 7300) | Não | `localhost:8082` | `AnalisadorMEK7300` |
| **PKL 125** | Bioquímica | Serial COM3 · 19200 (ou TCP 5125) | Sim | `localhost:8083` | `AnalisadorPKL125` |
| **URIT-5160** (URIT) | Hemograma + gráficos | TCP 5160 (ou serial COM5) | Não | `localhost:8087` | `AnalisadorURIT5160` |
| **URIT-8021A** (URIT) | Bioquímica | TCP 8021 (ou serial COM7) | Sim (botão Download) | `localhost:8086` | `AnalisadorURIT8021` |
| **VIDA S1600** (Vida Biotec.) | Bioquímica | Serial COM5 · 9600 (ou TCP 1600) | Não | `localhost:8084` | `AnalisadorVIDAS1600` |

Health check: abra `http://localhost:<porta>/health` no navegador do próprio computador da máquina.

---

## 2. Verificando na plataforma (Atividade de Integração)

Em **Laboratório Interno → Atividade de integração**, na franquia, ficam todas as tentativas de envio das máquinas,
com o motivo de cada recusa. As mensagens mais comuns:

| Mensagem | O que significa | O que fazer |
|---|---|---|
| `Etiqueta não encontrada, verifique se ela está correta` (hemogramas) ou `Etiqueta X não encontrada na unidade` (bioquímica). Em registros antigos: `Procedure with tag_identifier: not found` | A etiqueta não existe na unidade: digitada errada, lida em dobro (ex.: `301120263700301120263707`), de outra unidade ou é um **controle de qualidade** | Confira a etiqueta na requisição. Se for controle (abaixo), ignore |
| `Etiqueta vazia` ou "sem código de barras" no log | A amostra foi cadastrada na máquina digitando o ID, sem ler o código de barras do tubo | Na CA-150/URIT, deixar ligada a leitura automática do código de barras e não digitar o ID |
| `Procedimento já foi liberado` | O laudo já estava liberado; a máquina não sobrescreve resultado liberado | Se precisar do valor novo, desfazer a liberação e reenviar |
| Exame chegou, mas alguns itens não aparecem no laudo | O item não tem atributo com origem **Interface** no exame da unidade, ou o código da máquina é diferente do código do Vida | Cadastrar o atributo com origem Interface ou ajustar o de-para (`depara_codigos` no config, ver `docs/depara-codigos.md`) |
| Coagmaster: `Teste 'FIB' ... não tem exame/atributo cadastrado` | FIB, TT e Heparina ainda não estão cadastrados no sistema; só TP e TTPA vão ao laudo | Esperado por enquanto; pode ser ignorado |

> **Como reconhecer controle de qualidade (CQ):** amostra sem etiqueta real, com número sequencial (`0000001`,
> `0000002`…), valores quase iguais todo dia, caracteres `?` ou resultados impossíveis em paciente (WBC = 0; HGB
> presente com RBC = 0; diferencial 99,9% / 0%). O BH-5100 roda o CQ toda manhã sem etiqueta e ele aparece como
> "Etiqueta não encontrada": **é esperado e não deve ser reenviado como paciente**. Barcode só de zeros e CQ marcado
> pela própria máquina (CA-150) já não são enviados.

---

## 3. Quando a integração não envia nenhum exame

Se a unidade diz que o interfaceamento parou e a Atividade de Integração **não mostra nada novo**, o problema está no
computador ligado à máquina ou na ligação entre os dois. Siga na ordem.

### 3.1. Abrir o painel do Leitor HL7

Dois cliques no `leitor.exe` (atalho na Área de Trabalho ou na pasta do programa). Se ele já estiver aberto, a janela
existente vem para a frente. A lista à esquerda mostra as máquinas deste computador, e o topo conta quantas estão
**conectadas**. Cores: **verde** = tudo certo; **âmbar** = iniciando ou com resultados aguardando envio;
**vermelho** = parada, sem resposta, sem conexão ou com erro no envio.

A aba **Status** de cada máquina abre com uma frase do que está acontecendo, o que fazer e o botão da ação
(`shared/painel/textos.py`):

| Frase no painel | O que fazer |
|---|---|
| "Tudo certo com a &lt;máquina&gt;." | Leitor funcionando. Se o exame não chegou, volte à seção 2 (etiqueta e cadastro) |
| "N resultados aguardando envio." | Normal por alguns segundos. Se o número não diminui, é internet ou servidor |
| "…ainda não foi configurada." | **Configurar** (alterar pede a senha de administrador) |
| "A &lt;máquina&gt; está parada e não recebe resultados." | Clique em **Iniciar** |
| "O leitor da &lt;máquina&gt; não está respondendo." | Clique em **Reiniciar**. Se repetir, veja o motivo na aba **Log** |
| "O leitor está aberto, mas a &lt;máquina&gt; não está conectada." | Serial: máquina ligada e cabo na porta COM indicada. Rede: cabo de rede e IP/porta de destino na tela LIS da máquina (seção 3.6) |
| "A máquina está conectada, mas o último envio ao Vida Exame falhou." | Confira a internet do computador e o motivo na aba **Log** |
| "…a configuração precisa de ajuste." | **Abrir configuração** e corrigir o campo indicado |

- **Testar conexão** consulta uma etiqueta no sistema **sem gravar nada**: confirma internet, unidade e exames
  pendentes da etiqueta. "Enviar resultado de teste" fica recolhido e pede confirmação, porque **grava** o valor se a
  etiqueta tiver o exame.
- **Log** mostra o log ao vivo: ✓ verde deu certo; ✗ / ERROR vermelho é erro.
- **Portas seriais** lista as COM do computador, mostra qual máquina usa cada uma e sugere a COM nova quando o Windows
  troca o número do adaptador.
- Parar, "Iniciar ao ligar o computador" e "Remover da lista" ficam no menu **⋯**.

> **Senha de administrador:** ver, iniciar, parar e reiniciar são livres. Salvar configuração, adicionar ou remover
> máquina e trocar a porta sugerida pedem a senha mestra; a sessão expira após 15 min sem alterações.

### 3.2. Verificar se o programa está rodando

Abra o Gerenciador de Tarefas (`Ctrl+Shift+Esc`):

- **Leitor universal:** processos `leitor vX.Y.Z.exe` (ex.: `leitor v9.1.2.exe`), um do painel e um para cada máquina
  iniciada (linha de comando `--maquina ca150` etc.).
- **Instalação antiga:** `bh5100.exe`, `ca150.exe`, `coagmaster.exe`, `mek7300.exe`, `pkl.exe`, `urit5160.exe`,
  `urit8021.exe`, `vidas1600.exe` (podem ter a versão no nome, ex.: `ca150 v9.0.0.exe`).

> ⚠️ **Não rode a mesma máquina duas vezes:** leitor universal e .exe antigo ao mesmo tempo disputam a mesma porta
> COM/TCP e a mesma porta de health check, e um deles fica sem conexão.

### 3.3. Verificar o health check

No navegador do próprio computador, abra `http://localhost:<porta>/health` (tabela da seção 1). O painel mostra os
mesmos dados em **Status → Detalhes técnicos**.

```json
{
  "version": "9.1.2",
  "machine": "BH5100",
  "port_open": true,
  "com_port": "COM3",
  "baud_rate": 9600,
  "bytes_received": 12345,
  "messages_processed": 89,
  "errors_consecutive": 0,
  "files_pending": 0,
  "files_sent_today": 87,
  "last_activity_seconds_ago": 12,
  "last_webhook_status": 200,
  "uptime_seconds": 3600
}
```

- **`port_open`** `false`: a máquina não está conectada (cabo, porta COM ou rede).
- **`errors_consecutive`** > 0 ou **`last_webhook_status`** fora de 200–299: os últimos envios ao sistema falharam.
- **`files_pending`**: resultados em `gerados/` aguardando envio. Se não diminui, é internet ou servidor.
- **`messages_processed`** = 0 com o programa no ar há muito tempo: a máquina não está transmitindo.
- **`version`**: versão do leitor daquela máquina (deve ser a mesma do painel).

Se a página não abre, o programa daquela máquina não está rodando: inicie pelo painel (ou pelo .exe antigo).

### 3.4. Verificar as pastas e o log

Na **Área de Trabalho** (inclusive quando ela está no OneDrive) fica a pasta `Analisador<MÁQUINA>`, sem espaço (ex.:
`AnalisadorBH5100`, `AnalisadorCA150`):

| Subpasta / arquivo | Conteúdo |
|---|---|
| `gerados/` | Resultados recebidos da máquina, aguardando envio |
| `enviados/` | Resultados aceitos pelo sistema |
| `requisições não enviadas/` | Resultados recusados ou que falharam após todas as tentativas (não são reenviados sozinhos) |
| `logs/` | Arquivo diário de enviados e não enviados, e rotações antigas do log |
| `analisador_<máquina>.log` | Log principal (o mesmo da aba Log do painel) |

| O que você vê nas pastas | Onde está o problema |
|---|---|
| `gerados/` acumulando e `enviados/` parado | No envio: internet ou servidor |
| Nenhuma pasta recebe nada novo | Na ligação com a máquina: cabo, porta COM, rede ou tela LIS |
| Arquivos novos em `requisições não enviadas/` | Recusa do sistema ou falha de envio: motivo no log e na Atividade de Integração |

**Reenviar um resultado** (depois de corrigir a etiqueta ou o cadastro): use o botão de reenvio na Atividade de
Integração (quando disponível para a máquina) ou mova o arquivo de `requisições não enviadas/` de volta para
`gerados/` com o programa rodando. Nos HL7 de bioquímica sem etiqueta, dá para corrigir o OBR-2 com a etiqueta antes
de mover. Arquivos com mais de 30 dias são apagados automaticamente.

Log do painel (não das máquinas): `Desktop\LeitorHL7\leitor_painel.log` ou, com pasta raiz, `<raiz>\Painel`.

### 3.5. Onde ficam o programa e a configuração

**Leitor universal:**

- **Configurações → Abrir a pasta do programa** abre a pasta.
- `config_<máquina>.json`, `leitor_painel.json` (lista de máquinas) e `leitor_unidade.json` (unidade, vem no ZIP de
  **Laboratório Interno → Máquinas**) ficam na **pasta raiz** ou, sem ela, ao lado do `leitor.exe`.
- Altere pela aba **Configuração**: à vista, conexão, porta e velocidade; o resto em **Avançado**. Com a máquina
  rodando, clique em **Reiniciar agora**.
- **Configurações → Iniciar com o Windows** abre o painel minimizado e inicia as máquinas com "Iniciar ao ligar o
  computador" marcado no menu ⋯.

**Instalação antiga:**

- O .exe e o `config_<máquina>.json` ficam na pasta de inicialização do Windows: `Win+R` → `shell:startup`
  (`C:\Users\<usuário>\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup`).
- Para reiniciar: feche o processo no Gerenciador de Tarefas e abra o .exe de novo.

Exemplo de configuração:

```jsonc
{
    "modo": "serial",                  // "serial" ou "tcp"
    "com_port": "COM3",                // vale no modo serial
    "baud_rate": 9600,
    "tcp_host": "0.0.0.0",             // modo tcp: escuta em todas as placas de rede
    "tcp_port": 5100,                  // modo tcp: a máquina conecta no IP deste PC nesta porta
    "franchise_credential_id": "f47d9a16-...",
    "webhook_url": "https://apoio.internal.vidaexame.com/api/integration/bh5100?franchise_credential_id=...",
    "depara_codigos": {"HDLE": "HDL"}   // opcional: código da máquina → código do Vida
}
```

CA-150, URIT-8021A e PKL também têm `consult_url` (consulta por etiqueta). BH-5100 e URIT-5160 têm `exam_images_url` e
`exam_images_machine_token` (envio dos gráficos; token vazio só desliga as imagens, o hemograma continua indo).

### 3.6. Conferir a ligação com a máquina

**Cabo serial (USB):**

- A COM do config precisa ser a do adaptador USB-serial: confira em **Gerenciador de Dispositivos → Portas (COM e
  LPT)** ou na tela **Portas seriais** do painel, que também diz se outro programa está usando a porta.
- Trocar a entrada USB pode mudar o número da COM: o painel sugere a nova; aceite (pede a senha) e reinicie a máquina.
- As COM da tabela são só valores iniciais; vale a que o Windows mostra.

**Rede (TCP):**

- Na tela LIS da máquina: IP do servidor = **IP deste computador**, porta = `tcp_port` do config. Software da máquina
  no mesmo computador: `127.0.0.1`.
- Fixe o IP do computador (reserva no roteador ou IP manual) e libere a porta no **Firewall do Windows**.
- Na URIT-5160, mudar o IP exige reiniciar a máquina. Na PKL, a conexão só abre no **Enviar dados** ou no
  **Receber**; fechar no fim é normal.

### 3.7. Popup "Conexão perdida"

Vale para serial e rede. Se a máquina fica **mais de 5 minutos** sem conexão, o programa termina de enviar o que está
em `gerados/` (espera no máximo 15 min), mostra o popup "Conexão perdida" com a porta, o erro e a contagem de exames
enviados e pendentes, e encerra depois do OK. Na rede, antes da primeira conexão da máquina não conta como queda.
Corrija o cabo ou a rede e inicie de novo (painel → **Iniciar**). O que ficou pendente é enviado na próxima abertura.

---

## 4. Problemas comuns e soluções

| Problema | Causa provável | Solução |
|---|---|---|
| "Etiqueta não encontrada" na Atividade de Integração | Etiqueta errada, lida em dobro, de outra unidade ou controle de qualidade | Conferir a etiqueta; se for CQ (seção 2), ignorar |
| Nenhum exame chega na plataforma | Máquina parada no painel ou programa fechado | Painel → Iniciar/Reiniciar; conferir "Iniciar ao ligar o computador" |
| "…não está conectada" / `port_open: false` | Cabo solto, COM errada, máquina desligada ou IP/porta errados na tela LIS | Seção 3.6 |
| Resultados aguardando envio / `gerados/` acumulando | Sem internet ou servidor fora | Conferir a internet; Testar conexão no painel; o envio retoma sozinho |
| Arquivos em `requisições não enviadas/` | Recusa do sistema (etiqueta, procedimento liberado) ou falha após as tentativas | Ver o motivo no log; corrigir e reenviar (seção 3.4) |
| Exame no laudo, mas faltando itens | Atributo sem origem Interface ou código diferente na máquina | Cadastrar o atributo ou ajustar `depara_codigos` |
| Bioquímica sem etiqueta (OBR-2 vazio) | Amostra cadastrada digitando o ID | Ligar a leitura automática do código de barras na máquina |
| URIT-8021A não recebe os exames da etiqueta | Usou "Enviar" ou consulta por hora | No "HL7 LIS", desmarcar "Pesquisar por hora", informar o código de barras e clicar em **Download** |
| "Falha ao abrir porta serial" ou ClearCommError no log | COM inexistente, em uso por outro programa ou falha do driver USB | Conferir em Portas seriais; fechar o outro programa; reconectar o cabo. O programa tenta reconectar por até 5 min |
| Erro 401/403/404 "Franchise not found" | `franchise_credential_id` errado no config | Conferir com o suporte e corrigir pelo painel |
| Painel não deixa salvar | Sessão de administrador expirou | Entrar de novo com a senha mestra |
| Versão desatualizada | — | Clicar na versão (canto inferior direito) → Verificar atualização. Máquinas abertas mudam de versão ao reiniciar |

---

## 5. Checklist de verificação rápida

1. ☐ A Atividade de Integração mostra recusa? Leia o motivo (seção 2) antes de mexer no computador.
2. ☐ O painel mostra a máquina em verde ("Tudo certo")? Se não, siga a frase e o botão da aba Status.
3. ☐ Há um único programa por máquina? Nada de .exe antigo junto do leitor universal.
4. ☐ O health check responde e `port_open` está `true`? (`http://localhost:80XX/health`)
5. ☐ `gerados/` tem arquivos parados? Se sim, o problema é no envio (internet ou servidor).
6. ☐ Nenhuma pasta recebe nada há muito tempo? Se sim, o problema é na ligação com a máquina.
7. ☐ Serial: o cabo está firme e a COM do config é a do Gerenciador de Dispositivos?
8. ☐ Rede: o IP do computador não mudou, a porta está certa na tela LIS e liberada no Firewall?
9. ☐ "Testar conexão" no painel consulta uma etiqueta real da unidade sem erro?
10. ☐ O log (aba Log ou `analisador_<máquina>.log`) mostra erros recentes (✗ / ERROR)?
