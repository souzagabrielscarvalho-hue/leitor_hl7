#!/usr/bin/env bash
# =============================================================================
# enviar_branch_empresa.sh - envia a branch ATUAL do leitor_hl7 (pessoal) para a
# branch ATUAL do clone do HL7_integrator (empresa).
#
# Diferente do "enviar.sh ambos", que copia a pasta de trabalho e antes envia o
# pessoal: aqui vai exatamente o ultimo commit da branch do leitor_hl7 (nada do
# que esta sem commit), e o repositorio pessoal nao e tocado.
#
#   - leitor_hl7 com mudanca sem commit nos arquivos versionados: cancela
#     (commite antes, por exemplo com "enviar.sh pessoal").
#   - HL7_integrator com mudanca sem commit: cancela (nada se mistura).
#   - NAO copia CLAUDE.md, enviar.ps1, build_all.ps1, codigo, Comandos/, .github/
#     nem o .gitignore (cada repo mantem o seu); NAO toca em .git, venv, logs e
#     configs reais da empresa.
#   - remove da empresa os arquivos versionados que nao existem na branch do leitor.
#   - mostra as duas branches e pede confirmacao antes de commitar e enviar.
#
# Uso: enviar_branch_empresa.sh [--simular] [-s|--sim] ["mensagem do commit"]
#   --simular  so mostra o que mudaria na empresa; nao altera nada
#   -s/--sim   nao pede confirmacao
# O caminho do clone da empresa pode ser sobrescrito por LEITOR_HL7_EMPRESA.
# =============================================================================
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DST="${LEITOR_HL7_EMPRESA:-/home/gabriel/Vida-Exame/HL7_integrator}"

URL_EMPRESA="https://github.com/Vida-Exames/HL7_integrator.git"
PADRAO_TOKEN='exam_images_machine_token.{1,6}[A-Za-z0-9]{20,}'
EXCLUIR='^(CLAUDE\.md|enviar\.ps1|build_all\.ps1|codigo|Comandos/|\.github/|\.gitignore)'

SIMULAR=0
CONFIRMAR=1
MSG=""
for arg in "$@"; do
    case "$arg" in
        --simular) SIMULAR=1 ;;
        -s|--sim)  CONFIRMAR=0 ;;
        -h|--help) sed -n '2,24p' "$0"; exit 0 ;;
        *)         MSG="$arg" ;;
    esac
done

[ -d "$DST/.git" ] || { echo "ENVIO CANCELADO: clone da empresa nao encontrado em $DST"; exit 1; }

BR_SRC="$(git -C "$SRC" symbolic-ref --short -q HEAD)" \
    || { echo "ENVIO CANCELADO: HEAD destacado no leitor_hl7."; exit 1; }
BR_DST="$(git -C "$DST" symbolic-ref --short -q HEAD)" \
    || { echo "ENVIO CANCELADO: HEAD destacado no HL7_integrator."; exit 1; }
SHA_SRC="$(git -C "$SRC" rev-parse --short HEAD)"
TITULO_SRC="$(git -C "$SRC" log -1 --format=%s HEAD)"

if [ -n "$(git -C "$SRC" status --porcelain --untracked-files=no)" ]; then
    echo "ENVIO CANCELADO: o leitor_hl7 ($BR_SRC) tem mudancas sem commit."
    echo "  So vai o que esta commitado. Commite antes (ex.: Comandos/enviar.sh pessoal)."
    git -C "$SRC" status --short --untracked-files=no | head -20
    exit 1
fi
if [ -n "$(git -C "$DST" status --porcelain --untracked-files=no)" ]; then
    echo "ENVIO CANCELADO: o HL7_integrator ($BR_DST) tem mudancas sem commit."
    git -C "$DST" status --short --untracked-files=no | head -20
    exit 1
fi

# Token real versionado na branch do leitor: nem copia.
if git -C "$SRC" grep -I -l -E "$PADRAO_TOKEN" HEAD -- . >/dev/null 2>&1; then
    echo "ENVIO CANCELADO: token real em arquivo versionado no leitor_hl7 ($BR_SRC)."
    exit 1
fi

[ -z "$MSG" ] && MSG="Sincroniza com leitor_hl7 ($BR_SRC @ $SHA_SRC) - $(date '+%Y-%m-%d %H:%M:%S')"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Arquivos da branch do leitor (menos os pessoais) e os versionados na empresa.
git -C "$SRC" -c core.quotepath=off ls-tree -r --name-only HEAD | grep -vE "$EXCLUIR" | sort > "$TMP/src.txt"
git -C "$DST" -c core.quotepath=off ls-files | grep -vE "$EXCLUIR" | sort > "$TMP/dst.txt"
comm -13 "$TMP/src.txt" "$TMP/dst.txt" > "$TMP/remover.txt"

# Conteudo exato do ultimo commit da branch do leitor.
mkdir "$TMP/arvore"
git -C "$SRC" archive HEAD | tar -x -C "$TMP/arvore"

tr '\n' '\0' < "$TMP/src.txt" \
    | rsync -a --checksum --from0 --files-from=- --dry-run --itemize-changes "$TMP/arvore/" "$DST/" \
    | grep -E '^>f' | cut -c13- > "$TMP/copiar.txt" || true

echo "================================================================"
echo " DE:   leitor_hl7      branch $BR_SRC ($SHA_SRC: $TITULO_SRC)"
echo " PARA: HL7_integrator  branch $BR_DST"
echo "================================================================"
echo "Arquivos novos ou alterados na empresa: $(wc -l < "$TMP/copiar.txt")"
sed 's/^/  + /' "$TMP/copiar.txt" | head -40
echo "Arquivos removidos da empresa: $(wc -l < "$TMP/remover.txt")"
sed 's/^/  - /' "$TMP/remover.txt" | head -40

if [ ! -s "$TMP/copiar.txt" ] && [ ! -s "$TMP/remover.txt" ]; then
    echo "EMPRESA: ja esta igual a $BR_SRC; nada para enviar."
    exit 0
fi
if [ "$SIMULAR" = 1 ]; then
    echo "SIMULACAO: nada foi alterado."
    exit 0
fi
if [ "$CONFIRMAR" = 1 ]; then
    read -r -p "Commitar e enviar para HL7_integrator/$BR_DST? [s/N] " resp
    case "$resp" in s|S|sim|SIM) ;; *) echo "Cancelado: nada foi alterado."; exit 1 ;; esac
fi

# 1) Copia o conteudo da branch do leitor. Se falhar, desfaz a copia na empresa.
if ! tr '\n' '\0' < "$TMP/src.txt" | rsync -a --checksum --from0 --files-from=- "$TMP/arvore/" "$DST/"; then
    echo "ENVIO CANCELADO: a copia para a empresa falhou; desfazendo."
    git -C "$DST" checkout -q -- . || true
    # Apaga so os arquivos novos que esta copia criou (nao mexe em venv, configs e logs).
    comm -23 "$TMP/src.txt" "$TMP/dst.txt" | while IFS= read -r arq; do
        [ -n "$arq" ] && rm -f -- "$DST/$arq"
    done
    exit 1
fi

# 2) Remove da empresa o que nao existe na branch do leitor.
while IFS= read -r arq; do
    [ -n "$arq" ] || continue
    git -C "$DST" rm -q --ignore-unmatch -- "$arq" >/dev/null 2>&1 || true
done < "$TMP/remover.txt"

cd "$DST"
git add -A

if git grep -I -l -E "$PADRAO_TOKEN" --cached >/dev/null 2>&1; then
    echo "ENVIO CANCELADO (empresa): token real em arquivo versionado."
    git reset -q
    exit 1
fi

if git diff --cached --quiet; then
    echo "EMPRESA: nada mudou depois da copia; nada para commitar."
    exit 0
fi
git commit -q -m "$MSG"
echo "EMPRESA: commit \"$MSG\" criado em $BR_DST."

echo "EMPRESA: enviando $BR_DST para o HL7_integrator..."
git push "$URL_EMPRESA" "HEAD:refs/heads/$BR_DST"
echo ">>> leitor_hl7/$BR_SRC enviado para HL7_integrator/$BR_DST."
