"""
Compatibilidade com Python 3.8 dos módulos que entram no urit8021.exe.

O PC da URIT-8021A roda Windows 7, onde Python 3.9+ não funciona; por isso o
.exe dela é compilado com Python 3.8.10 (Comandos/_lib_build.ps1). Os testes
rodam com o Python do WSL (mais novo), então este arquivo barra o que só
quebraria no .exe:

- sintaxe nova (match, parênteses em with, etc.): ast.parse com feature_version;
- genéricos nativos em anotação (list[str], dict[str, int]...): no 3.8 dão
  TypeError quando avaliados; use typing.List, typing.Dict...;
- union com | em anotação (str | None), idem;
- métodos novos de str (removeprefix/removesuffix).

Rode na raiz do projeto: python -m unittest discover -s tests -v
"""

import ast
import os
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Tudo o que o urit8021.spec empacota do projeto.
ARQUIVOS = [
    "urit-8021/urit8021.py",
    "shared/__init__.py",
    "shared/base_analisador.py",
    "shared/config_loader.py",
    "shared/file_cleanup.py",
    "shared/health_server.py",
    "shared/versao.py",
]

GENERICOS_NATIVOS = {"list", "dict", "tuple", "set", "frozenset", "type"}
METODOS_NOVOS = {"removeprefix", "removesuffix"}


def _anotacoes(arvore: ast.AST):
    for no in ast.walk(arvore):
        if isinstance(no, ast.AnnAssign):
            yield no.annotation
        elif isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if no.returns is not None:
                yield no.returns
            argumentos = no.args
            for arg in argumentos.posonlyargs + argumentos.args + argumentos.kwonlyargs:
                if arg.annotation is not None:
                    yield arg.annotation
            for arg in (argumentos.vararg, argumentos.kwarg):
                if arg is not None and arg.annotation is not None:
                    yield arg.annotation


class TestCompatPython38(unittest.TestCase):

    def _fonte(self, relativo: str) -> str:
        with open(os.path.join(RAIZ, relativo), encoding="utf-8") as f:
            return f.read()

    def test_sintaxe_python38(self) -> None:
        for relativo in ARQUIVOS:
            with self.subTest(arquivo=relativo):
                ast.parse(self._fonte(relativo), relativo, feature_version=(3, 8))

    def test_sem_recursos_de_python39_nas_anotacoes_e_chamadas(self) -> None:
        for relativo in ARQUIVOS:
            arvore = ast.parse(self._fonte(relativo), relativo)
            problemas = []
            for anotacao in _anotacoes(arvore):
                for no in ast.walk(anotacao):
                    if (isinstance(no, ast.Subscript) and isinstance(no.value, ast.Name)
                            and no.value.id in GENERICOS_NATIVOS):
                        problemas.append(f"linha {no.lineno}: {no.value.id}[...] (use typing)")
                    if isinstance(no, ast.BinOp) and isinstance(no.op, ast.BitOr):
                        problemas.append(f"linha {no.lineno}: X | Y em anotação (use Optional/Union)")
            for no in ast.walk(arvore):
                if isinstance(no, ast.Attribute) and no.attr in METODOS_NOVOS:
                    problemas.append(f"linha {no.lineno}: .{no.attr}() é Python 3.9+")
            with self.subTest(arquivo=relativo):
                self.assertEqual(problemas, [], f"{relativo} não roda em Python 3.8 (Windows 7)")


if __name__ == "__main__":
    unittest.main()
