# Estado das máquinas integradas

Atualizado em 02/12/2026. A PKL não aparece aqui porque ainda funciona no modelo antigo.

## Como funciona

Em cada unidade, um programa roda no computador ligado à máquina. Ele recebe os resultados da máquina e os envia
para o sistema, que preenche o laudo pela etiqueta do tubo.

A máquina pode se ligar ao computador de duas formas:

- **Cabo serial (USB):** o cabo vai direto da máquina ao computador.
- **Rede:** a máquina e o computador ficam na mesma rede (cabo de rede ou roteador). Essa forma é mais estável,
  porque não sofre com o cabo USB desligando sozinho.

Algumas máquinas também fazem a **consulta por etiqueta**: depois de ler o tubo, a máquina pergunta ao sistema quais
exames fazer, e ninguém precisa digitá-los.

## Resumo

| Máquina | Área | Cabo serial | Rede | Consulta por etiqueta | Situação |
|---|---|---|---|---|---|
| BH5100 | Hemograma | Sim | Sim | Não | Em uso |
| CA-150 | Bioquímica | Não | Sim | Sim | Em uso |
| Coagmaster | Coagulação | Sim | Não | Não | Em uso (TP e TTPA) |
| MEK7300 | Hemograma | Sim | Não | Não | Em uso |
| URIT-5160 | Hemograma | Sim | Sim | Não | Recém-instalada |
| URIT-8021A | Bioquímica | Sim | Sim | Sim, mas ainda não confirmada | Em uso |
| VIDAS 1600 | Imunoensaio | Sim | Não | Não | Pronta |

## Observações por máquina

- **BH5100:** também envia os gráficos do hemograma. O controle de qualidade feito pela manhã, sem etiqueta, aparece
  como erro "Etiqueta não encontrada" na Atividade de Integração. É esperado e pode ser ignorado.
- **CA-150:** funciona só pela rede. Consulta por etiqueta e envio de resultados funcionando.
- **Coagmaster:** TP e TTPA vão para o laudo. FIB, TT e Heparina ainda não estão cadastrados no sistema e não são
  gravados.
- **MEK7300:** funcionando pelo cabo serial.
- **URIT-5160:** instalada em 02/12/2026, ligada pela rede. Também envia os gráficos do hemograma. Estamos
  acompanhando os primeiros resultados.
- **URIT-8021A:** o envio de resultados funciona. A consulta por etiqueta ainda não foi vista funcionando na unidade:
  no programa da URIT, ela é feita pelo botão **Download** (não pelo Enviar). Também funciona em computadores com
  Windows 7.
- **VIDAS 1600:** pronta, ligada pelo cabo serial.

## Problemas mais comuns

- **Resultado não chegou ao laudo:** confira na Atividade de Integração. Quase sempre a etiqueta está errada, não foi
  cadastrada ou o tubo foi lido sem etiqueta.
- **Exame que não aparece no laudo:** o exame precisa estar cadastrado no sistema para receber o resultado da máquina.
- **Aviso "Conexão perdida" no computador:** o cabo ou a rede caiu por mais de 5 minutos. Verifique a ligação e abra o
  programa de novo. Os resultados que ainda não tinham sido enviados vão quando o programa é aberto.

## Pendências

- URIT-8021A: confirmar a consulta por etiqueta na unidade.
- BH5100: parar de mostrar o controle de qualidade como erro.
- Coagmaster: cadastrar FIB, TT e Heparina no sistema.
- PKL: passar para o modelo atual.
