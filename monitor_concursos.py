"""Monitor de concursos públicos (AM e nacional) com alertas no Telegram."""

import html
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit

import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

ARQUIVO_ESTADO = Path(__file__).resolve().parent / "concursos_vistos.json"
TIMEOUT = 20

# Máximo de alertas por execução. O excedente não é marcado como visto
# e sai na execução seguinte.
MAX_ALERTAS = 30

# True = alerta somente itens da área de TI. False = alerta tudo e destaca TI.
FILTRAR_POR_AREA = False
FILTRO_AREA = [
    "ti", "tecnologia da informacao", "tecnologia", "informatica",
    "desenvolvedor", "sistemas", "dados", "analista de ti",
    "analista de sistemas",
]

FONTES = [
    "https://www.pciconcursos.com.br/concursos/am",
    "https://www.pciconcursos.com.br/concursos/nacional",
    "https://www.acheconcursos.com.br/concursos-amazonas",
    "https://concursosnobrasil.com/concursos/am/",
    "https://concursos.estrategia.com/portal/concursos-am/",
    "https://blog.grancursosonline.com.br/concursos-amazonas-am/",
    "https://folha.qconcursos.com/",
    "https://conhecimento.fgv.br/concursos",
    "https://www.cebraspe.org.br/concursos",
    "https://www.concursosfcc.com.br/",
    "https://www.cesgranrio.org.br/",
    "https://www.institutoaocp.org.br/",
]

# Nas páginas das bancas, o texto do link costuma ser só o nome do órgão.
BANCAS = (
    "conhecimento.fgv.br", "www.cebraspe.org.br", "www.concursosfcc.com.br",
    "www.cesgranrio.org.br", "www.institutoaocp.org.br",
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9",
}

EMOJIS = {
    "ABERTO": "🟢",
    "IMINENTE": "🟡",
    "EM ANDAMENTO": "🔵",
    "ENCERRADO": "🔴",
    "ATUALIZAÇÃO": "ℹ️",
}


def normalizar(texto):
    """Minúsculas, sem acentos e com espaços simples."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def padrao(termos):
    """Regex que casa os termos apenas como palavras inteiras."""
    return re.compile(r"\b(?:" + "|".join(termos) + r")\b")


RELEVANTE = padrao([
    "concursos?", "edital", "editais", "inscric(?:ao|oes)", "bancas?", "vagas?",
    "selec(?:ao|oes)", "certames?", "processos? seletivos?", "gabaritos?",
    "resultados?",
])
# Menus, atalhos e cursos à venda que não são novidade de concurso.
IGNORAR_TITULO = re.compile(
    r"^(?:ver todos|informar concurso|concursos?|resultados|faca aqui sua inscricao"
    r"|concursos (?:abertos|previstos|amazonas|20\d\d)|dicas para concursos"
    r"|questoes de concursos|comece a estudar .*)$"
)
IGNORAR_LINK = re.compile(r"//questoes\.|/cursos/|/apostilas")

AREA = padrao([re.escape(normalizar(t)) for t in FILTRO_AREA])

# A ordem importa: vale a primeira regra que casar.
REGRAS_STATUS = [
    ("ENCERRADO", padrao(["encerrad[oa]s?", "fechad[oa]s?", "homologad[oa]s?",
                          "homologacao", "finalizad[oa]s?"])),
    ("ABERTO", padrao([
        "abert[oa]s?", "inscricoes abertas", "edital publicado",
        "abrem? (?:concursos?|inscricoes|processos?|selecao|[\\d.]+ vagas)",
        "(?:sai|lanca) (?:dois )?(?:edital|editais)",
        "prorrogam? (?:as )?inscricoes",
    ])),
    ("IMINENTE", padrao(["previst[oa]s?", "autorizad[oa]s?", "autoriza", "comissao formada",
                         "banca definida", "iminente", "solicitad[oa]s?", "ploa"])),
    ("EM ANDAMENTO", padrao(["em andamento", "gabaritos?", "resultados?",
                             "convocacao", "convocacoes", "provas?",
                             "retificacao", "retificado"])),
    # "até" só conta antes de uma data, para não pegar "salários de até R$".
    ("ABERTO", padrao([r"ate (?:o dia )?\d{1,2}(?:/\d{1,2}| de [a-z]+)"])),
]


def classificar(titulo, contexto):
    """Infere o estágio pelo texto do link e, se não bastar, pelo contexto."""
    for texto in (normalizar(titulo), normalizar(contexto)):
        for status, regra in REGRAS_STATUS:
            if regra.search(texto):
                return status
    return "ATUALIZAÇÃO"


def contexto_do_link(tag):
    """Texto do bloco que envolve o link, desde que o bloco seja só dele."""
    pai = tag.parent
    if pai is None or len(pai.find_all("a", href=True)) > 1:
        return ""
    texto = pai.get_text(" ", strip=True)
    return texto if len(texto) <= 300 else ""


def extrair_itens(conteudo, fonte):
    sopa = BeautifulSoup(conteudo, "html.parser")
    for lixo in sopa(["script", "style", "noscript", "nav", "header", "footer"]):
        lixo.decompose()

    itens = []
    for tag in sopa.find_all("a", href=True):
        href = tag["href"].strip()
        titulo = " ".join(tag.get_text(" ", strip=True).split())
        if len(titulo) < 8:
            titulo = " ".join(tag.get("title", "").split())
        if len(titulo) < 8 or href.startswith("#"):
            continue
        if href.lower().startswith(("javascript:", "mailto:", "tel:", "whatsapp:")):
            continue

        link = urldefrag(urljoin(fonte, href)).url
        if not link.startswith(("http://", "https://")):
            continue

        if IGNORAR_LINK.search(link) or IGNORAR_TITULO.match(normalizar(titulo)):
            continue

        contexto = contexto_do_link(tag)
        texto = normalizar(f"{titulo} {contexto}")
        pagina_de_banca = urlsplit(fonte).netloc in BANCAS and "/concursos/" in link
        if not (pagina_de_banca or RELEVANTE.search(texto)):
            continue

        area_ti = bool(AREA.search(texto))
        if FILTRAR_POR_AREA and not area_ti:
            continue

        status = classificar(titulo, contexto)
        itens.append({
            "chave": f"{link}|{status}|{normalizar(titulo)}",
            "link": link,
            "status": status,
            "titulo": titulo,
            "fonte": fonte,
            "area_ti": area_ti,
        })
    return itens


def coletar():
    """Coleta todas as fontes. A falha de uma não interrompe as demais."""
    itens = {}
    falhas = []
    for fonte in FONTES:
        try:
            resposta = requests.get(fonte, headers=HEADERS, timeout=TIMEOUT, verify=False)
            resposta.raise_for_status()
            encontrados = extrair_itens(resposta.content, fonte)
        except Exception as erro:
            print(f"[ERRO] {fonte}: {erro}")
            print(f"::warning::Fonte não lida: {fonte}")
            falhas.append(fonte)
            continue
        print(f"[OK]   {fonte}: {len(encontrados)} itens")
        for item in encontrados:
            itens.setdefault(item["chave"], item)
    return list(itens.values()), falhas


# Documentos que costumam vir junto do edital, mas não são ele.
NAO_E_EDITAL = re.compile(r"retificac|resultado|gabarito|convocac|homologac|apostila")


def buscar_edital(link):
    """Procura os PDFs de edital na página do item (até 3).

    Só considera links diretos para PDF. Downloads protegidos por CAPTCHA
    (caso do PCI Concursos) ficam de fora.
    """
    if urlsplit(link).path.lower().endswith(".pdf"):
        return []
    try:
        resposta = requests.get(link, headers=HEADERS, timeout=TIMEOUT, verify=False)
        resposta.raise_for_status()
        sopa = BeautifulSoup(resposta.content, "html.parser")
    except Exception as erro:
        print(f"[ERRO] edital em {link}: {erro}")
        return []

    ano_minimo = time.localtime().tm_year - 1
    encontrados = []
    for tag in sopa.find_all("a", href=True):
        url = urldefrag(urljoin(resposta.url, tag["href"].strip())).url
        partes = urlsplit(url)
        if partes.scheme not in ("http", "https") or not partes.path.lower().endswith(".pdf"):
            continue
        arquivo = partes.path.rsplit("/", 1)[-1]
        nome = normalizar(f"{tag.get_text(' ', strip=True)} {tag.get('title', '')} {arquivo}")
        if "edital" not in nome or NAO_E_EDITAL.search(nome):
            continue
        anos = [int(ano) for ano in re.findall(r"(?<!\d)20\d\d(?!\d)", nome)]
        if anos and max(anos) < ano_minimo:
            continue
        if url not in encontrados:
            encontrados.append(url)

    # Muitos editais na mesma página indicam uma lista, sem como saber qual é o certo.
    return encontrados if len(encontrados) <= 3 else []


def enviar_telegram(mensagem):
    """Envia a mensagem. Sem credenciais, apenas imprime no console."""
    token = os.environ.get("TELEGRAM_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print(f"\n--- alerta (Telegram não configurado) ---\n{mensagem}")
        return True

    for _ in range(3):
        try:
            # A verificação SSL fica ligada aqui, porque a URL leva o token.
            resposta = requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": mensagem, "parse_mode": "HTML",
                      "disable_web_page_preview": True},
                timeout=TIMEOUT,
            )
            if resposta.status_code == 429:
                time.sleep(resposta.json()["parameters"]["retry_after"] + 1)
                continue
            if resposta.ok:
                time.sleep(1)
                return True
            print(f"[ERRO] Telegram {resposta.status_code}: {resposta.text}")
            return False
        except (requests.RequestException, ValueError, KeyError) as erro:
            # A mensagem da exceção pode conter a URL com o token.
            print(f"[ERRO] Telegram: {type(erro).__name__}")
            return False
    return False


def formatar_alerta(item):
    destaque = "🔥 <b>[ÁREA TI]</b>\n" if item["area_ti"] else ""
    editais = item.get("editais", [])
    edital = "".join(
        f"📄 <a href='{html.escape(url)}'>Baixar edital"
        f"{f' {numero}' if len(editais) > 1 else ''} (PDF)</a>\n"
        for numero, url in enumerate(editais, 1)
    )
    return (
        f"{EMOJIS[item['status']]} <b>{item['status']} — Concurso Detectado!</b>\n"
        f"{destaque}\n"
        f"📌 <b>Título:</b> {html.escape(item['titulo'][:300])}\n"
        f"{edital}"
        f"🔗 <a href='{html.escape(item['link'])}'>Acessar edital / notícia</a>\n"
        f"🌐 <i>Fonte: {html.escape(item['fonte'])}</i>"
    )


def formatar_falhas(fontes):
    """Lista as fontes que não puderam ser lidas, para conferência manual."""
    linhas = "\n".join(f"• {html.escape(fonte)}" for fonte in fontes)
    return f"⚠️ <b>Não consegui ler estas fontes. Confira manualmente:</b>\n{linhas}"


def salvar_estado(vistos):
    ARQUIVO_ESTADO.write_text(
        json.dumps(sorted(vistos), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def main():
    itens, sem_leitura = coletar()
    aviso = f"\n\n{formatar_falhas(sem_leitura)}" if sem_leitura else ""
    if not itens:
        if sem_leitura:
            enviar_telegram(formatar_falhas(sem_leitura))
        print("[ERRO] Nenhum item coletado; estado mantido como está.")
        return 1

    if not ARQUIVO_ESTADO.exists():
        confirmado = enviar_telegram(
            "✅ <b>Monitor de concursos ativado</b>\n\n"
            f"{len(itens)} links salvos como base. "
            "A partir de agora você receberá apenas as novidades."
            f"{aviso}"
        )
        if not confirmado:
            return 1
        salvar_estado({item["chave"] for item in itens})
        return 0

    vistos = set(json.loads(ARQUIVO_ESTADO.read_text(encoding="utf-8")))
    novos = [item for item in itens if item["chave"] not in vistos]
    print(f"{len(novos)} novidade(s).")
    if not novos:
        return 0

    # TI primeiro, para não ficar retida pelo limite por execução.
    novos.sort(key=lambda item: not item["area_ti"])
    falhas = 0
    for item in novos[:MAX_ALERTAS]:
        if item["status"] == "ABERTO":
            item["editais"] = buscar_edital(item["link"])
        if enviar_telegram(formatar_alerta(item)):
            vistos.add(item["chave"])
        else:
            falhas += 1

    # Só junto de novidades, para não repetir o aviso duas vezes por dia.
    if sem_leitura:
        enviar_telegram(formatar_falhas(sem_leitura))

    salvar_estado(vistos)
    if len(novos) > MAX_ALERTAS:
        print(f"{len(novos) - MAX_ALERTAS} alerta(s) ficaram para a próxima execução.")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
