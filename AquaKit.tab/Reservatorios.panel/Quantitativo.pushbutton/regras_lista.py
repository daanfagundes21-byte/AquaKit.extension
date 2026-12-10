# -*- coding: utf-8 -*-
"""Regras da lista de materiais (padrao da lista do Cardoso, 2026-10-20).

- Descricao so com o material, sem fabricante (TIGRE, TOPFUSION, Docol, Komeco...).
  Excecao: uniao mista com flange leva "- Topfusion" (peca exclusiva).
- Pecas com "Nao listar" ficam fora.
- Secoes: EQ = equipamentos, CX = conexoes e acessorios, TB = tubulacao.
Para ajustar um texto, edite as regras abaixo (EQUIPAMENTOS e AJUSTES_FINAIS).
"""
import re
from pyrevit import DB

FT_MM = 304.8


# ---------------------------------------------------------------- leitura de parametros
def _p(el, nome):
    if el is None:
        return None
    try:
        prm = el.LookupParameter(nome)
    except Exception:
        return None
    if prm is None:
        return None
    try:
        v = prm.AsString() if prm.StorageType == DB.StorageType.String else prm.AsValueString()
    except Exception:
        return None
    if v is None:
        return None
    v = v.strip()
    return v or None


def par(el, tipo, *nomes):
    """Primeiro valor preenchido entre instancia e tipo, na ordem dos nomes."""
    for n in nomes:
        v = _p(el, n) or _p(tipo, n)
        if v:
            return v
    return None


def familia_tipo(el, tipo):
    fam = u""
    try:
        fam = el.Symbol.FamilyName
    except Exception:
        try:
            fam = tipo.FamilyName
        except Exception:
            pass
    nome = u""
    try:
        nome = DB.Element.Name.__get__(tipo) if tipo is not None else u""
    except Exception:
        try:
            nome = tipo.Name
        except Exception:
            pass
    return fam or u"", nome or u""


def diametros(el):
    """Diametros nominais (mm) dos conectores de tubulacao, na ordem dos conectores."""
    out = []
    cm = None
    try:
        cm = el.MEPModel.ConnectorManager
    except Exception:
        try:
            cm = el.ConnectorManager
        except Exception:
            cm = None
    if cm is None:
        return out
    for c in cm.Connectors:
        try:
            if c.Domain != DB.Domain.DomainPiping or c.ConnectorType != DB.ConnectorType.End:
                continue
            out.append(int(round(c.Radius * 2 * FT_MM)))
        except Exception:
            pass
    return out


def nao_listar(*textos):
    for t in textos:
        if t and re.search(u"n[aã]o\\s+listar", t, re.I | re.U):
            return True
    return False


# ---------------------------------------------------------------- limpeza de texto
MARCAS = [u"TIGRE", u"TOPFUSION", u"DocolBásicos", u"Docol", u"KOMECO", u"Komeco",
          u"TUPY", u"Caleffi", u"Callefi"]


def tira_marca(t):
    for m in MARCAS:
        t = re.sub(u"\\s*-\\s*" + m + u"\\b", u"", t, flags=re.U)
        t = re.sub(u"\\b" + m + u"\\b\\s*-?\\s*", u"", t, flags=re.U)
    t = t.replace(u"''", u'"').replace(u"´´", u'"')
    t = re.sub(u"\\s{2,}", u" ", t).strip(u" ,-")
    return t


def ppr(t):
    """'..., PPR - TIGRE' / '..., PPR Termofusao - TIGRE' -> '..., PPR Termofusão'."""
    t = tira_marca(t)
    t = re.sub(u",\\s*PPR(\\s+Termofus[aã]o)?\\s*$", u", PPR Termofusão", t, flags=re.U)
    if u"PPR" not in t:
        t += u", PPR Termofusão"
    return t


def _mm(txt):
    return re.sub(u"(\\d)\\s*MM\\b", u"\\1mm", txt, flags=re.I | re.U)


def topfusion(t):
    u = t.upper()
    u = re.sub(u"\\s*LINHA\\s+TOPHIDRO", u"", u, flags=re.U)
    u = re.sub(u"\\s*-\\s*TOPFUSION", u"", u, flags=re.U)
    u = re.sub(u"\\s+PPR\\b", u"", u, flags=re.U).strip()
    m = re.match(u"REGISTRO ESFERA (\\d+)\\s*MM", u, re.U)
    if m:
        return u"Registro Esfera {}mm, PPR Termofusão".format(m.group(1))
    m = re.match(u"BUCHA DE REDU[CÇ][AÃ]O (\\d+)\\s*X\\s*(\\d+)\\s*MM", u, re.U)
    if m:
        return u"Bucha de Redução {}x{}mm, PPR Termofusão".format(m.group(1), m.group(2))
    m = re.match(u"UNI[AÃ]O MISTA (F[EÊ]MEA|MACHO) COM FLANGE PADR[AÃ]O (TF|ANSI) (.+)$", u, re.U)
    if m:
        tipo = u"Fêmea" if m.group(1).startswith(u"F") else u"Macho"
        med = _mm(m.group(3).strip()).replace(u"X", u"x")
        return u"União Mista {} com Flange Padrão {} {}, PPR Termofusão - Topfusion".format(tipo, m.group(2), med)
    # generico: primeira maiuscula, resto minusculo
    txt = _mm(u.capitalize()).replace(u"X", u"x")
    return txt + u", PPR Termofusão"


def docol(t):
    t = tira_marca(t)
    m = re.match(u"(V[aá]lvula)\\s+(.*?)\\s+([\\d][\\d ./]*\")\\s*$", t, re.U)
    if m:
        t = u"Válvula {} {}".format(m.group(2).lower(), m.group(3).strip())
    # pecas Docol (esfera, retencao...) sao de latao: material no fim, como ", PPR Termofusão" (Daniel, 2026-12-07)
    if not re.search(u"lat[aã]o|bronze|inox|cobre|ppr|pvc", t, re.I | re.U):
        t += u", Latão"
    return t


# ---------------------------------------------------------------- equipamentos
def _vol(txt):
    m = re.search(u"(\\d[\\d.]*)\\s*(l|litros|liters)\\b", txt, re.I | re.U)
    if not m:
        return None
    n = int(m.group(1).replace(u".", u""))
    return u"{:,}".format(n).replace(u",", u".")


def eq_reservatorio(fam, tipo, desc):
    txt = u" ".join([fam, tipo, desc or u""]).lower()
    v = _vol(tipo) or _vol(desc or u"") or u"?"
    if u"alta" in txt or re.search(u"\\bap\\b", txt):
        pr = u"Alta Pressão"
    elif u"baixa" in txt or re.search(u"\\bbp\\b", txt):
        pr = u"Baixa Pressão"
    else:
        pr = u""
    pos = u"Horizontal" if u"horizontal" in txt else (u"Vertical" if u"vertical" in txt else u"")
    s = u"Reservatório Térmico {} {} litros".format(pos, v).replace(u"  ", u" ")
    if pr:
        s += u" - " + pr
    if u"inox" in txt:
        s += u" Inox"
    return s


def eq_coletor_plano(fam, tipo, desc):
    m = re.match(u"\\s*([\\d,\\.]+\\s*m²)\\s*-\\s*(.+)$", tipo, re.U)
    if m:
        return u"Coletor Solar Plano {} - Modelo Ref.: {}".format(m.group(1).replace(u" ", u""), m.group(2).strip())
    return u"Coletor Solar Plano - " + tipo


def eq_coletor_vacuo(fam, tipo, desc):
    n = re.search(u"(\\d+)\\s*tubos", tipo + u" " + (desc or u""), re.I | re.U)
    n = n.group(1) if n else u"?"
    txt = (fam + u" " + (desc or u"")).lower()
    pr = u" - Alta Pressão" if u"alta" in txt else (u" - Baixa Pressão" if u"baixa" in txt else u"")
    return u"Coletor Solar Tubo a Vácuo {} Tubos{}".format(n, pr)


def eq_suporte_vacuo(fam, tipo, desc):
    n = re.search(u"(\\d+)\\s*tubos", tipo + u" " + (desc or u""), re.I | re.U)
    return u"Suporte para Laje - Coletor Tubo a Vácuo {} Tubos".format(n.group(1) if n else u"?")


def eq_ko(fam, tipo, desc):
    """Aquecedor KO fora das linhas PRIME/EX (nao usar em projeto): vazao e REF pelo numero; potencia a conferir."""
    m = re.search(u"ko ?(\\d+)", (fam + u" " + tipo).lower(), re.U)
    n = m.group(1) if m else u"?"
    ref = re.sub(u"[_\\s]+", u" ", fam).strip().upper()
    return u"Aquecedores de Passagem a Gás {0} litros por minuto - Gás: GN - Potência: ? - REF: {1}".format(n, ref)


def eq_vaso(fam, tipo, desc):
    v = _vol(tipo) or _vol(desc or u"") or u"?"
    return u"Vaso de Expansão {} Litros".format(v)


# (regex em "familia : tipo" minusculo, ordem, resultado). resultado = texto, funcao ou None (fora)
EQUIPAMENTOS = [
    (u"^base\\b|base para bomba|base met[aá]lica|baese met", 99, None),
    (u"^suporte para laje", 60, eq_suporte_vacuo),
    (u"reservat", 10, eq_reservatorio),
    # Aquecedores: so linhas PRIME e EX (regra do Daniel, 2026-11-18). Valores GN do catalogo
    # D:\Trabalho\CATALOGOS\catalogo-aquecedor-gas-komeco-web.pdf (vazao com acrescimo de 20 C).
    (u"ko ?46d", 20, u"Aquecedores de Passagem a Gás 46,5 litros por minuto - Gás: GN - Potência: 65.800kcal/h - REF: KO46D"),
    (u"ko ?38d", 20, u"Aquecedores de Passagem a Gás 38 litros por minuto - Gás: GN - Potência: 53.000kcal/h - REF: KO38D"),
    (u"ko ?33d", 20, u"Aquecedores de Passagem a Gás 32,5 litros por minuto - Gás: GN - Potência: 44.890kcal/h - REF: KO33D"),
    (u"ko ?26d", 20, u"Aquecedores de Passagem a Gás 26 litros por minuto - Gás: GN - Potência: 36.000kcal/h - REF: KO26D"),
    (u"ko ?21d", 20, u"Aquecedores de Passagem a Gás 20,5 litros por minuto - Gás: GN - Potência: 28.982kcal/h - REF: KO21D"),
    (u"ko ?16d", 20, u"Aquecedores de Passagem a Gás 15,5 litros por minuto - Gás: GN - Potência: 21.930kcal/h - REF: KO16D"),
    (u"ko ?26 ?ex", 20, u"Aquecedores de Passagem a Gás 26 litros por minuto - Uso externo - Gás: GN - Potência: 37.000kcal/h - REF: KO26EX"),
    (u"^ko ?ex\\b", 20, u"Aquecedores de Passagem a Gás 40,5 litros por minuto - Uso externo - Gás: GN - Potência: 56.600kcal/h - REF: KOEX"),
    (u"^ko ?\\d+", 20, eq_ko),  # fora de PRIME/EX: sai com "?" para conferir
    (u"evvo(lution)?.*\\b2 ?cv|evvo ?220", 30, u"Motobomba de Circulação - Modelo Ref.: Evvolution Inox 2 CV (EVVO 220) - 1500W, 220V"),
    (u"evvo(lution)?.*1[.,]5 ?cv|evvo ?185", 30, u"Motobomba de Circulação - Modelo Ref.: Evvolution Inox 1,5 CV (EVVO 185) - 1100W, 220V"),
    (u"evvo ?170", 30, u"Motobomba de Circulação - Modelo Ref.: EVVO 170"),
    (u"evvo ?120", 30, u"Motobomba de Circulação - Modelo Ref.: EVVO 120 - 550W, 220V"),
    (u"evvo.*bronze", 30, u"Motobomba de Circulação - Modelo Ref.: Evvolution Bronze"),
    (u"tp ?120", 40, u"Minibomba de Recirculação - Modelo Ref.: TP120 - 350W, 220V"),
    (u"bomba de calor", 25, None),  # tratado pela descricao do material (abaixo)
    (u"coletor solar plano", 50, eq_coletor_plano),
    (u"tubo a v[aá]cuo|coletor.*v[aá]cuo", 50, eq_coletor_vacuo),
    (u"estrutura met[aá]lica para coletores", 55, u"Estrutura Metálica para Coletores"),
    (u"expansion|vaso de expans", 70, eq_vaso),
]

ORDEM_PADRAO_EQ = 80
# regras cujo texto ainda nao tem todos os dados (aparecem em "Conferir")
CONFERIR_EQ = set([u"evvo.*bronze", u"evvo ?170"])


def classifica_equipamento(fam, tipo, desc):
    chave = (fam + u" : " + tipo).lower()
    for rx, ordem, res in EQUIPAMENTOS:
        if re.search(rx, chave, re.U):
            if res is None:
                if u"bomba de calor" in rx and desc:
                    return ordem, tira_marca(desc), False
                return None
            txt = res(fam, tipo, desc) if callable(res) else res
            return ordem, txt, (u"?" in txt or rx in CONFERIR_EQ)
    # sem regra: descricao do material, senao familia - tipo (marcar para conferir)
    if desc:
        return ORDEM_PADRAO_EQ, tira_marca(desc), True
    return ORDEM_PADRAO_EQ, u"{} - {}".format(fam, tipo), True


# ---------------------------------------------------------------- conexoes e acessorios
def cobre(fam, tipo, desc, ds):
    f = fam.lower()
    d0 = ds[0] if ds else u"?"
    if u"cotovelo" in f or u"joelho" in f:
        ang = u"45º" if u"45" in f else u"90º"
        return u"Cotovelo {} {}mm, Cobre".format(ang, d0)
    if u"curva" in f:
        ang = u"45º" if u"45" in f else u"90º"
        return u"Curva {} {}mm, Cobre".format(ang, d0)
    if u"bucha" in f or u"redu" in f:
        a, b = (max(ds), min(ds)) if len(ds) >= 2 else (d0, u"?")
        return u"Bucha de Redução {}x{}mm, Cobre".format(a, b)
    rosca = re.search(u"DN\\s*(\\d+)\\s*x\\s*([\\d/ .]+)", desc or u"", re.I | re.U)
    if u"conector" in f:
        if rosca:
            return u'Conector Rosca Macho x Bolsa {}x{}", Cobre'.format(rosca.group(1), rosca.group(2).strip())
        return u"Conector Rosca Macho x Bolsa {}mm, Cobre".format(d0)
    if u"uni" in f and u"rosca" in f:
        if rosca:
            return u'União Rosca Fêmea x Bolsa {}x{}", Cobre'.format(rosca.group(1), rosca.group(2).strip())
        return u"União Rosca Fêmea x Bolsa {}mm, Cobre".format(d0)
    if u"te " in f + u" " or u"tê" in f:
        if u"rosca" in f and desc:
            return tira_marca(desc)
        return u"Tê {}mm, Cobre".format(d0)
    return None


def te_pelos_conectores(ds):
    if len(ds) < 3:
        return None
    a, b, c = ds[0], ds[1], ds[2]
    if a == b == c:
        return u"Tê Normal {0}x{0}x{0}mm, PPR Termofusão".format(a)
    if a == b:
        return u"Tê de Redução Central {}x{}x{}mm, PPR Termofusão".format(a, c, b)
    return u"Tê de Redução Externa {}x{}x{}mm, PPR Termofusão".format(a, c, b)


AJUSTES_FINAIS = [
    # (regex, substituicao) aplicados no texto final de conexoes/acessorios
    (u"^Uni[aã]o Bronze (\\d+)\\s*mm$", u"União \\1mm, Bronze"),
    (u"^Safety relief valve.*$", None),               # tratado em acessorio()
    (u"^Manômetro de Pressão.*$", u"Manômetro Analógico de Pressão"),
    (u"^Tubo flex[ií]vel (.+?)\" em a[cç]o inox (\\d+) (\\d+)\\s*cm$", u'Tubo Flexível \\1" Aço Inox \\2 - \\3cm'),
    (u"45 Degree Obtuse Elbow.*", None),
]


def acessorio_especial(fam, tipo, desc, ds):
    txt = u" ".join([fam, tipo, desc or u""]).lower()
    if u"safety relief" in txt or u"seguran" in txt:
        bar = re.search(u"(\\d+)\\s*bar", tipo, re.I)
        pol = re.match(u"\\s*([\\d/ ]+)", tipo)
        return u'Válvula de segurança {}BAR - {}"'.format(bar.group(1) if bar else u"?",
                                                           pol.group(1).strip() if pol else u"?")
    if re.search(u"po[cç]o term", txt, re.U):
        return u"Poço Termométrico"
    if u"terminal" in txt and u"chamin" in txt:
        m = re.search(u"(\\d+)\\s*mm", tipo)
        return u"Terminal de Chaminé em Tê {}".format((m.group(1) + u"mm") if m else tipo)
    if re.search(u"tamp[aã]o\\s*sextavado", txt, re.U):
        # 2026-12-07: a descricao do tipo nao tem bitola; vem do conector
        return u"Tampão Sextavado {}mm".format(ds[0]) if ds else u"Tampão Sextavado ?mm"
    return None


def diametro_nominal(el):
    """Diametro (mm) pelo conector; sem conector, pelo parametro 'Diâmetro Nominal' da familia."""
    ds = diametros(el)
    if ds:
        return ds
    v = _p(el, u"Diâmetro Nominal")
    try:
        return [int(round(float(v.replace(u",", u".").split()[0])))] if v else []
    except Exception:
        return []


def ajuste_final(t):
    for rx, sub in AJUSTES_FINAIS:
        if sub is None:
            continue
        t = re.sub(rx, sub, t, flags=re.I | re.U)
    return t


def classifica_peca(el, tipo):
    """Conexao ou acessorio -> (texto, conferir) ou None se fora da lista."""
    fam, nome_tipo = familia_tipo(el, tipo)
    tg = par(el, tipo, u"Tigre: Descrição")
    tf = par(el, tipo, u"TOPFUSION: Descrição")
    dc = par(el, tipo, u"Docol: Descrição")
    dm = par(el, tipo, u"Descrição do Material")
    ds_ = par(el, tipo, u"Descrição", u"Description")
    if nao_listar(tg, tf, dc, dm, ds_):
        return None
    ds = diametros(el)
    # sem conector (peca solta): usa o 'Diâmetro Nominal' e marca para conferir
    esp = acessorio_especial(fam, nome_tipo, dm or ds_, ds or diametro_nominal(el))
    if esp:
        return esp, (u"?" in esp or (esp.startswith(u"Tampão") and not ds))
    if tg:
        if u"inexistente" in tg.lower():
            # "Produto Inexistente" na Tigre (ex.: Curva de Transposição Ø40+, 2026-12-07):
            # monta o texto pela descricao do tipo + diametros, e marca para conferir
            te = te_pelos_conectores(ds) if u"te" in fam.lower()[:3] else None
            if te:
                return te, True
            base = ds_ or dm
            if base:
                med = u"x".join(u"{}".format(d) for d in sorted(set(ds), reverse=True)) if ds else u"?"
                nome = re.sub(u",?\\s*PPR.*$", u"", tira_marca(base), flags=re.U).strip(u" ,-")
                return u"{} {}mm, PPR Termofusão".format(nome, med), True
            return u"{} - {}".format(fam, nome_tipo), True
        return ajuste_final(ppr(tg)), False
    if tf:
        return ajuste_final(topfusion(tf)), False
    if dc:
        return ajuste_final(docol(dc)), False
    if u"cobre" in fam.lower():
        c = cobre(fam, nome_tipo, dm or ds_, ds)
        if c:
            return c, False
    base = dm or ds_
    if base:
        return ajuste_final(tira_marca(base)), False
    return u"{} - {}".format(fam, nome_tipo), True


# ---------------------------------------------------------------- tubos
def classifica_tubo(el, tipo, diam_mm):
    fam, nome_tipo = familia_tipo(el, tipo)
    desc = par(el, tipo, u"Descrição", u"Description") or u""
    mat = par(el, tipo, u"Material") or u""
    txt = u" ".join([nome_tipo, desc, mat]).lower()
    if nao_listar(desc):
        return None
    if u"cobre" in txt or u"copper" in txt:
        return u"Tubo de Cobre {}mm".format(diam_mm), (1, diam_mm)
    if u"ppr" in txt:
        pn = re.search(u"pn\\s*-?\\s*(\\d+)", txt)
        return u"Tubo PPR PN{} {}mm".format(pn.group(1) if pn else u"20", diam_mm), (0, diam_mm)
    base = tira_marca(desc) if desc else nome_tipo
    return u"{} {}mm".format(base, diam_mm), (2, diam_mm)
