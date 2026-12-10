# -*- coding: utf-8 -*-
"""Dados de reservatorios Komeco lidos direto da nota do cofre (fonte unica): Reservatorios-Dimensoes-e-Pesos.md.
Chave: (forma, pressao, litros) -> dict(diam, dim, vazio, cheio). forma 'H' (horizontal) ou 'V' (vertical);
pressao 'AP' ou 'BP'. dim = comprimento (H) ou altura (V), em mm."""
import io
import re
from decimal import Decimal, ROUND_HALF_UP

import os

_NOME = u"Reservatorios-Dimensoes-e-Pesos.md"
_COFRE = (u"C:\\Users\\Daniels\\Documents\\Memorias de Trabalho\\06-Conhecimento\\Aquecimento\\" + _NOME)
_EMBUTIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), _NOME)
# Cofre do Daniel (fonte unica) se existir; senao a copia embutida na extensao.
NOTA = _COFRE if os.path.exists(_COFRE) else _EMBUTIDA
SECOES = ((u"Horizontal standard", u"H"), (u"Horizontal Grandes Obras", u"H"), (u"Vertical AP", u"V"))


def _num(s):
    s = re.sub(u"[^0-9,.]", u"", s or u"")
    return float(s.replace(u",", u".")) if s else None


def carrega():
    dados = {}
    forma = None
    with open(NOTA, "rb") as f:
        texto = f.read().decode("utf-8")
    if True:
        for linha in texto.splitlines():
            if linha.startswith(u"#"):
                forma = None
                for chave, v in SECOES:
                    if chave in linha:
                        forma = v
                continue
            if not forma or not linha.startswith(u"|"):
                continue
            c = [x.strip() for x in linha.strip().strip(u"|").split(u"|")]
            m = re.match(u"(\\d+)\\s*L\\s*(AP|BP)", c[0])
            if not m or len(c) < 8:
                continue
            dim = _num(c[5]) if forma == u"V" else _num(c[3])
            dados[(forma, m.group(2), int(m.group(1)))] = {
                u"diam": _num(c[2]), u"dim": dim, u"vazio": _num(c[6]), u"cheio": _num(c[7])}
    return dados


def metros(mm):
    """2975 -> '2,98' (arredonda 0,5 para cima, virgula decimal)."""
    d = (Decimal(str(mm)) / Decimal(1000)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return str(d).replace(u".", u",")


def kg(v):
    """2865.5 -> '2.865,5'; 557.0 -> '557' (ponto de milhar, virgula decimal)."""
    inteiro = int(v)
    frac = v - inteiro
    txt = u"{:,}".format(inteiro).replace(u",", u".")
    if abs(frac) > 1e-9:
        txt += u"," + (u"{:.1f}".format(frac)[2:])
    return txt
