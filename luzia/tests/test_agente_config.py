"""Configuração do modo agente pela CLI (0.5.0): `modelo usar agente sessao` e o padrão sem modelo.json."""

from __future__ import annotations

import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

from luzia import cli, modelo


def rodar(monkeypatch, *argv: str) -> str:
    monkeypatch.setattr(sys, 'argv', ['luzia', *argv])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.main()
    return buf.getvalue()


def test_modelo_usar_agente_sessao_grava_agente(privado, monkeypatch):
    rodar(monkeypatch, 'modelo', 'usar', 'agente', 'sessao')
    assert modelo.config()['provedor'] == 'agente'


def test_diagnostico_nao_mostra_faltando_no_modo_agente(privado, monkeypatch):
    rodar(monkeypatch, 'modelo', 'usar', 'agente', 'sessao')
    saida = rodar(monkeypatch, 'diagnostico')
    assert 'FALTANDO' not in saida


def test_modelo_testar_no_modo_agente_nao_levanta(privado, monkeypatch):
    rodar(monkeypatch, 'modelo', 'usar', 'agente', 'sessao')
    saida = rodar(monkeypatch, 'modelo', 'testar')
    assert 'Traceback' not in saida
    assert saida.strip()


def test_sem_modelo_json_o_padrao_e_o_agente(privado, monkeypatch):
    (privado / 'modelo.json').unlink()
    assert modelo.config()['provedor'] == 'agente'
