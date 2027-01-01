#!/usr/bin/env python3
"""Purrfil.

Gera um SVG animado de uma gata passeando pelo gráfico de contribuições
do GitHub. Python puro, sem dependências: só a biblioteca padrão.

Uso rápido:
    python3 purrfil.py gerar --demo --usuario exemplo
    python3 purrfil.py gerar --usuario SEU_USUARIO   (precisa de GITHUB_TOKEN)
    python3 purrfil.py alimentar --usuario visitante
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

VERSAO = "1.1.0"

USUARIO_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
COR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
ESPERA_ENTRE_PEIXES = timedelta(hours=1)

PALETAS = {
    "claro": {
        "fundo": "#ffffff",
        "borda": "#d0d7de",
        "titulo": "#1f2328",
        "texto": "#59636e",
        "celulas": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
    },
    "escuro": {
        "fundo": "#0d1117",
        "borda": "#30363d",
        "titulo": "#e6edf3",
        "texto": "#9198a1",
        "celulas": ["#151b23", "#033a16", "#196c2e", "#2ea043", "#56d364"],
    },
}

MESES = ["jan", "fev", "mar", "abr", "mai", "jun",
         "jul", "ago", "set", "out", "nov", "dez"]


@dataclass(frozen=True)
class Dia:
    data: date
    contribuicoes: int

    @property
    def dia_da_semana(self) -> int:
        """0 = domingo, como no gráfico do GitHub."""
        return (self.data.weekday() + 1) % 7


@dataclass(frozen=True)
class Estatisticas:
    total: int
    dias_ativos: int
    sequencia_atual: int
    maior_sequencia: int
    melhor_dia: Dia | None
    ultimo_dia_ativo: Dia | None


def validar_usuario(usuario: str) -> str:
    usuario = usuario.strip().lstrip("@")
    if not USUARIO_RE.match(usuario):
        raise ValueError(f"nome de usuário inválido: {usuario!r}")
    return usuario


def validar_cor(cor: str) -> str:
    if not COR_RE.match(cor.strip()):
        raise ValueError(f"cor inválida (use o formato #rrggbb): {cor!r}")
    return cor.strip().lower()


# ---------------------------------------------------------------------------
# Dados
# ---------------------------------------------------------------------------

def dados_demo(usuario: str, fim: date | None = None, semanas: int = 53) -> list[Dia]:
    """Um ano fictício e determinístico, para testar sem token."""
    fim = fim or date.today()
    inicio = fim - timedelta(days=semanas * 7 - 1)
    # Volta até o domingo para a grade fechar certinha.
    inicio -= timedelta(days=(inicio.weekday() + 1) % 7)
    rng = random.Random(f"gata:{usuario}")
    dias: list[Dia] = []
    atual = inicio
    folego = 0  # dias seguidos de embalo
    while atual <= fim:
        semana_util = atual.weekday() < 5
        chance = 0.72 if semana_util else 0.34
        if folego >= 4:
            chance += 0.18
        if rng.random() < chance:
            base = rng.randint(1, 6) if semana_util else rng.randint(1, 3)
            if rng.random() < 0.07:  # um dia de mutirão
                base += rng.randint(7, 14)
            dias.append(Dia(atual, base))
            folego += 1
        else:
            dias.append(Dia(atual, 0))
            folego = 0
        atual += timedelta(days=1)
    return dias


CONSULTA_GRAPHQL = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def extrair_dias(resposta: dict, hoje: date | None = None) -> list[Dia]:
    """Lê a resposta da API GraphQL e devolve os dias em ordem."""
    hoje = hoje or date.today()
    try:
        semanas = (
            resposta["data"]["user"]["contributionsCollection"]
            ["contributionCalendar"]["weeks"]
        )
    except (KeyError, TypeError) as erro:
        raise ValueError("resposta da API do GitHub em formato inesperado") from erro
    dias: list[Dia] = []
    for semana in semanas:
        for item in semana.get("contributionDays", []):
            data = date.fromisoformat(item["date"])
            if data > hoje:  # a grade inclui o resto da semana atual
                continue
            dias.append(Dia(data, max(0, int(item["contributionCount"]))))
    dias.sort(key=lambda d: d.data)
    if not dias:
        raise ValueError("a API não devolveu nenhum dia de contribuição")
    return dias


def buscar_contribuicoes(usuario: str, token: str) -> list[Dia]:
    corpo = json.dumps(
        {"query": CONSULTA_GRAPHQL, "variables": {"login": usuario}}
    ).encode("utf-8")
    pedido = urllib.request.Request(
        "https://api.github.com/graphql",
        data=corpo,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"purrfil/{VERSAO}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(pedido, timeout=30) as resposta:
            dados = json.loads(resposta.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        raise RuntimeError(
            f"o GitHub respondeu {erro.code} ao buscar as contribuições "
            f"de {usuario}. Confira o token e o nome de usuário."
        ) from erro
    except urllib.error.URLError as erro:
        raise RuntimeError(f"não consegui falar com o GitHub: {erro.reason}") from erro
    if dados.get("errors"):
        mensagens = "; ".join(e.get("message", "?") for e in dados["errors"])
        raise RuntimeError(f"o GitHub recusou a consulta: {mensagens}")
    return extrair_dias(dados)


def carregar_arquivo(caminho: Path) -> list[Dia]:
    """Aceita a resposta GraphQL salva ou uma lista [{data, contribuicoes}]."""
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    if isinstance(dados, dict) and "data" in dados:
        return extrair_dias(dados)
    if isinstance(dados, list):
        dias = [
            Dia(date.fromisoformat(item["data"]), max(0, int(item["contribuicoes"])))
            for item in dados
        ]
        dias.sort(key=lambda d: d.data)
        if not dias:
            raise ValueError("o arquivo não tem nenhum dia")
        return dias
    raise ValueError("formato de arquivo não reconhecido")


# ---------------------------------------------------------------------------
# Estatísticas e humor
# ---------------------------------------------------------------------------

def estatisticas(dias: list[Dia]) -> Estatisticas:
    total = sum(d.contribuicoes for d in dias)
    ativos = [d for d in dias if d.contribuicoes > 0]

    maior = corrida = 0
    for dia in dias:
        corrida = corrida + 1 if dia.contribuicoes > 0 else 0
        maior = max(maior, corrida)

    # Sequência atual: se hoje ainda está zerado, ela não quebra por isso.
    indice = len(dias) - 1
    if indice >= 0 and dias[indice].contribuicoes == 0:
        indice -= 1
    atual = 0
    while indice >= 0 and dias[indice].contribuicoes > 0:
        atual += 1
        indice -= 1

    return Estatisticas(
        total=total,
        dias_ativos=len(ativos),
        sequencia_atual=atual,
        maior_sequencia=maior,
        melhor_dia=max(dias, key=lambda d: d.contribuicoes, default=None),
        ultimo_dia_ativo=ativos[-1] if ativos else None,
    )


def humor(stats: Estatisticas, dias: list[Dia], estado: dict,
          agora: datetime | None = None) -> str:
    agora = agora or datetime.now(timezone.utc)
    ultima = estado.get("ultima_refeicao")
    if ultima:
        try:
            quando = datetime.fromisoformat(ultima)
            if quando.tzinfo is None:
                quando = quando.replace(tzinfo=timezone.utc)
            if agora - quando < timedelta(hours=6):
                return "de barriga cheia, ronronando"
        except ValueError:
            pass
    if stats.sequencia_atual >= 14:
        return "em chamas, caçando ratinhos sem parar"
    if stats.sequencia_atual >= 7:
        return "animada, de olho nos verdinhos"
    if stats.sequencia_atual >= 1:
        return "acordada e passeando pela grade"
    if stats.ultimo_dia_ativo and dias:
        parados = (dias[-1].data - stats.ultimo_dia_ativo.data).days
        if parados <= 3:
            return "sonolenta, esperando o próximo commit"
    return "dormindo em cima do teclado"


# ---------------------------------------------------------------------------
# Estado: peixes e alimentadores
# ---------------------------------------------------------------------------

def estado_vazio() -> dict:
    return {
        "versao": 1,
        "peixes": 0,
        "alimentadores": {},
        "ultima_refeicao": None,
        "ultima_pessoa": None,
        "ultimos_por_pessoa": {},
    }


def carregar_estado(caminho: Path | None) -> dict:
    if caminho is None or not caminho.exists():
        return estado_vazio()
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    estado = estado_vazio()
    estado.update(dados)
    return estado


def salvar_estado(caminho: Path, estado: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(estado, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=caminho.parent, delete=False
    ) as temporario:
        temporario.write(texto)
        nome = temporario.name
    os.replace(nome, caminho)


def alimentar(estado: dict, usuario: str,
              agora: datetime | None = None) -> tuple[dict, bool]:
    """Dá um peixe. Devolve (estado, contou). Um peixe por pessoa por hora."""
    usuario = validar_usuario(usuario)
    agora = agora or datetime.now(timezone.utc)
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=timezone.utc)

    ultimos = estado.setdefault("ultimos_por_pessoa", {})
    anterior = ultimos.get(usuario)
    if anterior:
        try:
            quando = datetime.fromisoformat(anterior)
            if quando.tzinfo is None:
                quando = quando.replace(tzinfo=timezone.utc)
            if agora - quando < ESPERA_ENTRE_PEIXES:
                return estado, False
        except ValueError:
            pass

    estado["peixes"] = int(estado.get("peixes", 0)) + 1
    alimentadores = estado.setdefault("alimentadores", {})
    alimentadores[usuario] = int(alimentadores.get(usuario, 0)) + 1
    estado["ultima_refeicao"] = agora.isoformat()
    estado["ultima_pessoa"] = usuario
    ultimos[usuario] = agora.isoformat()
    return estado, True


def maior_alimentador(estado: dict) -> tuple[str, int] | None:
    alimentadores = estado.get("alimentadores") or {}
    if not alimentadores:
        return None
    usuario, peixes = max(alimentadores.items(), key=lambda item: item[1])
    return usuario, int(peixes)


def eh_pedido_de_peixe(titulo: str) -> bool:
    titulo = titulo.strip().lower()
    return (
        "🐟" in titulo
        or "alimentar a gata" in titulo
        or "peixe pra gata" in titulo
        or "peixe para a gata" in titulo
        or "feed the cat" in titulo
    )


# ---------------------------------------------------------------------------
# Desenho do SVG
# ---------------------------------------------------------------------------

CELULA = 12
PASSO = 15
ORIGEM_X = 40
ORIGEM_Y = 62
LARGURA = 880
ALTURA = 224


def posicoes(dias: list[Dia]) -> dict[date, tuple[int, int]]:
    """data -> (coluna, linha) na grade."""
    resultado: dict[date, tuple[int, int]] = {}
    if not dias:
        return resultado
    primeiro_domingo = dias[0].data - timedelta(days=dias[0].dia_da_semana)
    for dia in dias:
        coluna = (dia.data - primeiro_domingo).days // 7
        linha = dia.dia_da_semana
        resultado[dia.data] = (coluna, linha)
    return resultado


def centro(coluna: int, linha: int) -> tuple[float, float]:
    return (
        ORIGEM_X + coluna * PASSO + CELULA / 2,
        ORIGEM_Y + linha * PASSO + CELULA / 2,
    )


def rota_da_gata(dias: list[Dia]) -> list[Dia]:
    """A gata visita a grade coluna por coluna, descendo e subindo."""
    grade = posicoes(dias)
    por_coluna: dict[int, list[Dia]] = {}
    for dia in dias:
        por_coluna.setdefault(grade[dia.data][0], []).append(dia)
    rota: list[Dia] = []
    for coluna in sorted(por_coluna):
        semana = sorted(por_coluna[coluna], key=lambda d: d.dia_da_semana)
        if rota:
            # Entra na semana pela ponta mais perto de onde a gata está.
            # Isso importa na última semana, que costuma vir incompleta.
            linha_atual = rota[-1].dia_da_semana
            if abs(semana[-1].dia_da_semana - linha_atual) < abs(
                semana[0].dia_da_semana - linha_atual
            ):
                semana.reverse()
        rota.extend(semana)
    return rota


def niveis(dias: list[Dia]) -> dict[date, int]:
    """Nível 0-4 de cada dia, pelos quartis dos dias ativos."""
    ativos = sorted(d.contribuicoes for d in dias if d.contribuicoes > 0)
    if not ativos:
        return {d.data: 0 for d in dias}

    def quartil(fracao: float) -> int:
        return ativos[min(len(ativos) - 1, int(fracao * len(ativos)))]

    cortes = [quartil(0.25), quartil(0.5), quartil(0.75)]
    resultado = {}
    for dia in dias:
        if dia.contribuicoes == 0:
            resultado[dia.data] = 0
        else:
            resultado[dia.data] = 1 + sum(dia.contribuicoes > c for c in cortes)
    return resultado


def _escurecer(cor: str, fator: float) -> str:
    r, g, b = (int(cor[i:i + 2], 16) for i in (1, 3, 5))
    return "#{:02x}{:02x}{:02x}".format(
        int(r * fator), int(g * fator), int(b * fator)
    )


def desenho_da_gata(cor: str) -> str:
    """A gata, de frente, centrada em (0, 0). Mede uns 34x34."""
    escura = _escurecer(cor, 0.72)
    clara = "#fff7ed"
    return f"""
    <g class="gata">
      <animateTransform attributeName="transform" type="translate"
        values="0 0; 0 -1.6; 0 0" dur="0.45s" repeatCount="indefinite"/>
      <path d="M11 9 Q22 7 21 -4 Q20.6 -9 16.5 -9.5" fill="none"
        stroke="{escura}" stroke-width="4.4" stroke-linecap="round">
        <animateTransform attributeName="transform" type="rotate"
          values="-7 11 9; 9 11 9; -7 11 9" dur="1.3s" repeatCount="indefinite"/>
      </path>
      <ellipse cx="0" cy="8.5" rx="11.5" ry="9" fill="{cor}"/>
      <ellipse cx="0" cy="11" rx="6.4" ry="5.6" fill="{clara}"/>
      <g fill="{cor}">
        <ellipse cx="-6.5" cy="16.6" rx="3.6" ry="2.4">
          <animate attributeName="cy" values="16.6;15.2;16.6" dur="0.45s"
            repeatCount="indefinite"/>
        </ellipse>
        <ellipse cx="6.5" cy="16.6" rx="3.6" ry="2.4">
          <animate attributeName="cy" values="15.2;16.6;15.2" dur="0.45s"
            repeatCount="indefinite"/>
        </ellipse>
      </g>
      <path d="M-10.5 -6 L-12.5 -16 L-3.5 -11 Z" fill="{cor}"/>
      <path d="M10.5 -6 L12.5 -16 L3.5 -11 Z" fill="{cor}"/>
      <path d="M-9.6 -8.4 L-10.8 -13.6 L-5.6 -10.8 Z" fill="#f9a8d4"/>
      <path d="M9.6 -8.4 L10.8 -13.6 L5.6 -10.8 Z" fill="#f9a8d4"/>
      <circle cx="0" cy="-4" r="11.5" fill="{cor}"/>
      <g stroke="{escura}" stroke-width="1.7" stroke-linecap="round">
        <path d="M-4.5 -14.2 L-4 -11.4"/>
        <path d="M0 -15 L0 -12"/>
        <path d="M4.5 -14.2 L4 -11.4"/>
      </g>
      <ellipse cx="0" cy="0.4" rx="6.6" ry="5" fill="{clara}"/>
      <g fill="#1f2328">
        <ellipse cx="-4.6" cy="-5" rx="1.55" ry="2.1">
          <animate attributeName="ry" values="2.1;2.1;0.25;2.1"
            keyTimes="0;0.92;0.96;1" dur="3.4s" repeatCount="indefinite"/>
        </ellipse>
        <ellipse cx="4.6" cy="-5" rx="1.55" ry="2.1">
          <animate attributeName="ry" values="2.1;2.1;0.25;2.1"
            keyTimes="0;0.92;0.96;1" dur="3.4s" repeatCount="indefinite"/>
        </ellipse>
      </g>
      <circle cx="-5.1" cy="-5.8" r="0.55" fill="#ffffff"/>
      <circle cx="4.1" cy="-5.8" r="0.55" fill="#ffffff"/>
      <path d="M-1.5 -1.6 L1.5 -1.6 L0 0.2 Z" fill="#ec4899"/>
      <path d="M0 0.2 Q-0.2 2 -2.4 1.9 M0 0.2 Q0.2 2 2.4 1.9" fill="none"
        stroke="#1f2328" stroke-width="1" stroke-linecap="round"/>
      <circle cx="-8.2" cy="-0.6" r="2" fill="#f9a8d4" opacity="0.65"/>
      <circle cx="8.2" cy="-0.6" r="2" fill="#f9a8d4" opacity="0.65"/>
      <g stroke="{escura}" stroke-width="0.9" stroke-linecap="round" opacity="0.75">
        <path d="M-7 -1.8 L-13.5 -2.8"/>
        <path d="M-7 0.4 L-13.2 1.2"/>
        <path d="M7 -1.8 L13.5 -2.8"/>
        <path d="M7 0.4 L13.2 1.2"/>
      </g>
    </g>"""


def desenho_do_ratinho() -> str:
    return """
    <g class="ratinho">
      <animateTransform attributeName="transform" type="translate"
        values="0 0; 2.5 -2.2; 5 0; 2.5 -2.2; 0 0" dur="1.1s"
        repeatCount="indefinite"/>
      <path d="M-5 2 Q-11 3 -12.5 -1.5" fill="none" stroke="#f9a8d4"
        stroke-width="1.6" stroke-linecap="round"/>
      <ellipse cx="0" cy="1" rx="6.4" ry="4.4" fill="#9ca3af"/>
      <circle cx="5.6" cy="-0.6" r="3.6" fill="#9ca3af"/>
      <circle cx="4.2" cy="-4" r="2.2" fill="#9ca3af"/>
      <circle cx="4.2" cy="-4" r="1.1" fill="#f9a8d4"/>
      <circle cx="6.8" cy="-1.4" r="0.85" fill="#1f2328"/>
      <circle cx="9.3" cy="0.4" r="0.9" fill="#ec4899"/>
    </g>"""


def desenho_do_peixe(x: float, y: float, atraso: float) -> str:
    return f"""
    <g transform="translate({x:.0f} {y:.0f})">
      <animateTransform attributeName="transform" type="translate" additive="sum"
        values="0 0; 0 -3; 0 0" dur="1.8s" begin="{atraso:.1f}s"
        repeatCount="indefinite"/>
      <path d="M-8 0 Q-2 -5.5 5 0 Q-2 5.5 -8 0 Z" fill="#38bdf8"/>
      <path d="M5 0 L10.5 -4.4 L10.5 4.4 Z" fill="#0284c7"/>
      <circle cx="-4.4" cy="-0.8" r="1.1" fill="#0c4a6e"/>
    </g>"""


def trecho_vazio_mais_longo(dias: list[Dia]) -> Dia | None:
    """O dia do meio da maior sequência sem contribuições (cama da gata)."""
    melhor: tuple[int, int] = (0, 0)  # começo, tamanho
    comeco = tamanho = 0
    for indice, dia in enumerate(dias):
        if dia.contribuicoes == 0:
            if tamanho == 0:
                comeco = indice
            tamanho += 1
            if tamanho > melhor[1]:
                melhor = (comeco, tamanho)
        else:
            tamanho = 0
    if melhor[1] < 3:
        return None
    return dias[melhor[0] + melhor[1] // 2]


def gerar_svg(
    dias: list[Dia],
    usuario: str,
    tema: str = "claro",
    nome_gata: str = "Gata",
    cor_gata: str = "#f59e0b",
    estado: dict | None = None,
    duracao: float = 40.0,
    agora: datetime | None = None,
) -> str:
    if tema not in PALETAS:
        raise ValueError(f"tema desconhecido: {tema!r} (use claro ou escuro)")
    if not dias:
        raise ValueError("sem dias para desenhar")
    estado = estado or estado_vazio()
    paleta = PALETAS[tema]
    stats = estatisticas(dias)
    grade = posicoes(dias)
    nivel = niveis(dias)
    rota = rota_da_gata(dias)
    duracao = max(6.0, float(duracao))

    # Quando a gata passa por cada dia, em fração da volta.
    passagem = {dia.data: indice / max(1, len(rota) - 1)
                for indice, dia in enumerate(rota)}

    partes: list[str] = []
    partes.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{LARGURA}" '
        f'height="{ALTURA}" viewBox="0 0 {LARGURA} {ALTURA}" role="img">'
    )
    descricao = (
        f"{nome_gata}, a gata do Purrfil no perfil de @{usuario}: "
        f"{stats.total} contribuições no último ano, sequência atual de "
        f"{stats.sequencia_atual} dias, {int(estado.get('peixes', 0))} "
        f"peixes recebidos. Ela está {humor(stats, dias, estado, agora)}."
    )
    partes.append(f"<title>{escape(descricao)}</title>")
    partes.append(
        "<style>"
        "text { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; }"
        "@media (prefers-reduced-motion: reduce) {"
        "  animate, animateTransform, animateMotion { display: none; }"
        "}"
        "</style>"
    )
    partes.append(
        f'<rect x="0.5" y="0.5" width="{LARGURA - 1}" height="{ALTURA - 1}" '
        f'rx="12" fill="{paleta["fundo"]}" stroke="{paleta["borda"]}"/>'
    )

    # Título e humor.
    partes.append(
        f'<text x="24" y="30" font-size="17" font-weight="700" '
        f'fill="{paleta["titulo"]}">{escape(nome_gata)} no perfil '
        f'de @{escape(usuario)}</text>'
    )
    partes.append(
        f'<text x="{LARGURA - 24}" y="30" font-size="12.5" text-anchor="end" '
        f'fill="{paleta["texto"]}">{escape(humor(stats, dias, estado, agora))}</text>'
    )

    # Rótulos dos meses e dos dias da semana.
    vistos: set[tuple[int, int]] = set()
    for dia in dias:
        chave = (dia.data.year, dia.data.month)
        if chave in vistos or dia.data.day > 7:
            continue
        vistos.add(chave)
        coluna, _ = grade[dia.data]
        x, _ = centro(coluna, 0)
        if x < LARGURA - 30:
            partes.append(
                f'<text x="{x - CELULA / 2:.0f}" y="{ORIGEM_Y - 8}" '
                f'font-size="10" fill="{paleta["texto"]}">'
                f'{MESES[dia.data.month - 1]}</text>'
            )
    for linha, rotulo in ((1, "seg"), (3, "qua"), (5, "sex")):
        _, y = centro(0, linha)
        partes.append(
            f'<text x="{ORIGEM_X - 6}" y="{y + 3.5:.0f}" font-size="9.5" '
            f'text-anchor="end" fill="{paleta["texto"]}">{rotulo}</text>'
        )

    # As células. Cada uma dá uma piscada quando a gata passa por cima.
    for dia in dias:
        coluna, linha = grade[dia.data]
        x = ORIGEM_X + coluna * PASSO
        y = ORIGEM_Y + linha * PASSO
        fracao = passagem[dia.data]
        antes = max(0.0, fracao - 0.004)
        depois = min(1.0, fracao + 0.004)
        rotulo = (
            f"{dia.data.strftime('%d/%m/%Y')}: {dia.contribuicoes} "
            f"{'contribuição' if dia.contribuicoes == 1 else 'contribuições'}"
        )
        partes.append(
            f'<rect x="{x}" y="{y}" width="{CELULA}" height="{CELULA}" rx="3" '
            f'fill="{paleta["celulas"][nivel[dia.data]]}">'
            f"<title>{escape(rotulo)}</title>"
            f'<animate attributeName="opacity" '
            f'values="1;1;0.25;1;1" '
            f'keyTimes="0;{antes:.4f};{fracao:.4f};{depois:.4f};1" '
            f'dur="{duracao:.0f}s" repeatCount="indefinite"/>'
            f"</rect>"
        )

    # A cama: um "zzz" no meio do maior trecho vazio.
    cama = trecho_vazio_mais_longo(dias)
    if cama is not None:
        coluna, linha = grade[cama.data]
        x, y = centro(coluna, linha)
        partes.append(
            f'<text x="{x:.0f}" y="{y + 3:.0f}" font-size="11" '
            f'font-weight="700" text-anchor="middle" fill="{paleta["texto"]}">'
            f'z<animate attributeName="opacity" values="0.25;1;0.25" '
            f'dur="2.6s" repeatCount="indefinite"/></text>'
        )

    # O ratinho mora no melhor dia do ano.
    if stats.melhor_dia and stats.melhor_dia.contribuicoes > 0:
        coluna, linha = grade[stats.melhor_dia.data]
        x, y = centro(coluna, linha)
        partes.append(
            f'<g transform="translate({x + 4:.0f} {y - 8:.0f})">'
            f"{desenho_do_ratinho()}</g>"
        )

    # A rota da gata.
    pontos = []
    for dia in rota:
        coluna, linha = grade[dia.data]
        x, y = centro(coluna, linha)
        pontos.append((x, y))
    origem_x, origem_y = pontos[0]
    caminho = "M " + " L ".join(
        f"{x - origem_x:.0f} {y - origem_y:.0f}" for x, y in pontos
    )
    partes.append(
        f'<g transform="translate({origem_x:.0f} {origem_y:.0f})"><g>'
        f'<animateMotion dur="{duracao:.0f}s" repeatCount="indefinite" '
        f'path="{caminho}"/>'
        f"{desenho_da_gata(cor_gata)}</g></g>"
    )

    # Rodapé com os números e os peixes.
    peixes = int(estado.get("peixes", 0))
    campeao = maior_alimentador(estado)
    rodape = (
        f"{stats.total} contribuições · {stats.dias_ativos} dias ativos · "
        f"sequência atual de {stats.sequencia_atual} "
        f"{'dia' if stats.sequencia_atual == 1 else 'dias'} · "
        f"maior sequência de {stats.maior_sequencia} "
        f"{'dia' if stats.maior_sequencia == 1 else 'dias'}"
    )
    partes.append(
        f'<text x="24" y="{ALTURA - 34}" font-size="12.5" '
        f'fill="{paleta["texto"]}">{escape(rodape)}</text>'
    )
    if campeao:
        texto_peixes = (
            f"{peixes} {'peixe recebido' if peixes == 1 else 'peixes recebidos'} · "
            f"quem mais alimentou: @{campeao[0]} ({campeao[1]})"
        )
    elif peixes:
        texto_peixes = (
            f"{peixes} {'peixe recebido' if peixes == 1 else 'peixes recebidos'}"
        )
    else:
        texto_peixes = "nenhum peixe ainda: abra uma issue com 🐟 para alimentar"
    partes.append(
        f'<text x="24" y="{ALTURA - 14}" font-size="12.5" '
        f'fill="{paleta["texto"]}">{escape(texto_peixes)}</text>'
    )
    if peixes:
        for indice in range(min(3, peixes)):
            partes.append(
                desenho_do_peixe(LARGURA - 44 - indice * 30, ALTURA - 22,
                                 indice * 0.4)
            )

    partes.append("</svg>")
    return "\n".join(partes) + "\n"


# ---------------------------------------------------------------------------
# Linha de comando
# ---------------------------------------------------------------------------

def comando_gerar(args: argparse.Namespace) -> int:
    usuario = validar_usuario(args.usuario)
    cor = validar_cor(args.cor_gata)
    estado = carregar_estado(Path(args.estado) if args.estado else None)

    if args.demo:
        fim = date.fromisoformat(args.fim) if args.fim else None
        dias = dados_demo(usuario, fim=fim)
    elif args.arquivo:
        dias = carregar_arquivo(Path(args.arquivo))
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print(
                "erro: defina GITHUB_TOKEN para buscar as contribuições, "
                "ou use --demo para testar com dados fictícios.",
                file=sys.stderr,
            )
            return 2
        dias = buscar_contribuicoes(usuario, token)

    pasta = Path(args.pasta_saida)
    pasta.mkdir(parents=True, exist_ok=True)
    temas = ["claro", "escuro"] if args.tema == "ambos" else [args.tema]
    for tema in temas:
        svg = gerar_svg(
            dias,
            usuario=usuario,
            tema=tema,
            nome_gata=args.nome_gata,
            cor_gata=cor,
            estado=estado,
            duracao=args.duracao,
        )
        nome = "purrfil-claro.svg" if tema == "claro" else "purrfil-escuro.svg"
        destino = pasta / nome
        destino.write_text(svg, encoding="utf-8")
        print(f"gerado: {destino} ({len(svg.encode('utf-8')) // 1024} KB)")
    stats = estatisticas(dias)
    print(
        f"{stats.total} contribuições, sequência atual de "
        f"{stats.sequencia_atual} dias, humor: "
        f"{humor(stats, dias, estado)}"
    )
    return 0


def comando_alimentar(args: argparse.Namespace) -> int:
    caminho = Path(args.estado)
    estado = carregar_estado(caminho)
    agora = (
        datetime.fromisoformat(args.agora) if args.agora
        else datetime.now(timezone.utc)
    )
    estado, contou = alimentar(estado, args.usuario, agora)
    if contou:
        salvar_estado(caminho, estado)
        resumo = (
            f"🐟 Obrigado, @{validar_usuario(args.usuario)}! A gata comeu "
            f"o peixe e ronronou. Total de peixes recebidos: "
            f"{estado['peixes']}.\n"
        )
    else:
        resumo = (
            f"🐱 @{validar_usuario(args.usuario)}, a gata já comeu um peixe "
            f"seu há menos de uma hora. Ela agradece, mas barriga de gata "
            f"tem limite: tente de novo mais tarde.\n"
        )
    print(resumo, end="")
    if args.resumo:
        Path(args.resumo).write_text(resumo, encoding="utf-8")
    return 0


def comando_eh_pedido(args: argparse.Namespace) -> int:
    return 0 if eh_pedido_de_peixe(args.titulo) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gata",
        description="Uma gata passeando pelo seu gráfico de contribuições.",
    )
    parser.add_argument("--versao", action="version",
                        version=f"purrfil {VERSAO}")
    sub = parser.add_subparsers(dest="comando", required=True)

    gerar = sub.add_parser("gerar", help="gera os SVGs claro e escuro")
    gerar.add_argument("--usuario", required=True, help="usuário do GitHub")
    gerar.add_argument("--nome-gata", default="Gata", help="nome da gata")
    gerar.add_argument("--cor-gata", default="#f59e0b",
                       help="cor da gata no formato #rrggbb")
    gerar.add_argument("--tema", choices=["claro", "escuro", "ambos"],
                       default="ambos")
    gerar.add_argument("--pasta-saida", default="dist")
    gerar.add_argument("--estado", default=None,
                       help="arquivo JSON com os peixes (opcional)")
    gerar.add_argument("--duracao", type=float, default=40.0,
                       help="segundos de uma volta completa pela grade")
    gerar.add_argument("--demo", action="store_true",
                       help="usa um ano fictício, sem falar com o GitHub")
    gerar.add_argument("--arquivo", default=None,
                       help="lê os dias de um arquivo JSON em vez da API")
    gerar.add_argument("--fim", default=None,
                       help="último dia da demo, no formato AAAA-MM-DD")
    gerar.set_defaults(funcao=comando_gerar)

    comer = sub.add_parser("alimentar", help="registra um peixe de um visitante")
    comer.add_argument("--usuario", required=True)
    comer.add_argument("--estado", default="data/estado.json")
    comer.add_argument("--resumo", default=None,
                       help="grava a mensagem de agradecimento neste arquivo")
    comer.add_argument("--agora", default=None,
                       help="momento do peixe em ISO 8601 (para testes)")
    comer.set_defaults(funcao=comando_alimentar)

    pedido = sub.add_parser(
        "eh-pedido", help="sai com código 0 se o título pede um peixe"
    )
    pedido.add_argument("--titulo", required=True)
    pedido.set_defaults(funcao=comando_eh_pedido)

    args = parser.parse_args(argv)
    try:
        return args.funcao(args)
    except (ValueError, RuntimeError) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
