"""
Versão dos leitores HL7 (uma só para todas as máquinas).

Siga MAJOR.MINOR.PATCH e anote cada versão no CHANGELOG.md:
- MAJOR: muda o que precisa ser feito na instalação (config, rota, protocolo);
- MINOR: função nova que não exige mudar a instalação;
- PATCH: correção.

A versão aparece na abertura do log (analisador_<maquina>.log) e no GET /health.

Numeração recalculada em 09/12/2026 commit a commit (as antigas 7.x viraram 8.0.0 a 9.0.0):
veja o topo do CHANGELOG.md e docs/historico-versoes.md.
"""

VERSAO = "9.0.0"
