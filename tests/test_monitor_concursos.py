import sys
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import monitor_concursos as mc


HTML_FIXTURE = b"""
<html>
  <head><title>Portal Concursos</title></head>
  <body>
    <nav>
      <a href="/concursos-abertos">Concursos Abertos</a>
    </nav>
    <main>
      <div class="item">
        <a href="/edital/prefeitura-manaus-ti-2026#topo">
          Edital publicado para Analista de TI na Prefeitura de Manaus
        </a>
        <span>Inscricoes abertas com 12 vagas</span>
      </div>
      <div class="item">
        <a href="/noticia/banca-definida-tj-am">
          Concurso TJ-AM tem banca definida para 2026
        </a>
      </div>
      <div class="item">
        <a href="/cursos/preparatorio-concurso">
          Curso preparatorio para concursos
        </a>
      </div>
      <div class="item">
        <a href="/menu">Ver todos</a>
      </div>
    </main>
    <footer>
      <a href="/edital-rodape">Edital de rodape ignorado</a>
    </footer>
  </body>
</html>
"""


def test_normalizar_remove_acentos_e_espacos():
    assert mc.normalizar("  Inscrições   ABERTAS — Seleção  ") == "inscricoes abertas selecao"


def test_classificar_prioridade_e_fallback():
    assert mc.classificar("Concurso homologado em 2026", "") == "ENCERRADO"
    assert mc.classificar("Edital publicado com vagas", "") == "ABERTO"
    assert mc.classificar("Banca definida para certame", "") == "IMINENTE"
    assert mc.classificar("Gabarito preliminar divulgado", "") == "EM ANDAMENTO"
    assert mc.classificar("Comunicado geral do orgao", "") == "ATUALIZA\u00c7\u00c3O"


def test_extrair_itens_filtra_lixo_e_classifica_com_fixture_html():
    itens = mc.extrair_itens(HTML_FIXTURE, "https://exemplo.gov.br/concursos")
    assert len(itens) == 2

    primeiro = itens[0]
    assert primeiro["link"] == "https://exemplo.gov.br/edital/prefeitura-manaus-ti-2026"
    assert primeiro["status"] == "ABERTO"
    assert primeiro["area_ti"] is True

    segundo = itens[1]
    assert segundo["link"] == "https://exemplo.gov.br/noticia/banca-definida-tj-am"
    assert segundo["status"] == "IMINENTE"
    assert segundo["area_ti"] is False


def test_coletar_mockado_registra_falhas_sem_interromper(monkeypatch):
    monkeypatch.setattr(
        mc,
        "FONTES",
        ["https://ok.example.com/concursos", "https://erro.example.com/concursos"],
    )

    def fake_get(url, headers=None, timeout=None, verify=None):
        if "erro" in url:
            raise mc.requests.RequestException("timeout simulado")
        resp = MagicMock()
        resp.content = HTML_FIXTURE
        resp.raise_for_status.return_value = None
        return resp

    monkeypatch.setattr(mc.requests, "get", fake_get)

    itens, falhas = mc.coletar()
    assert len(itens) == 2
    assert falhas == ["https://erro.example.com/concursos"]


def test_formatar_falhas_escapa_html():
    texto = mc.formatar_falhas(["https://exemplo.com/a&b<tag>"])
    assert "N\u00e3o consegui ler estas fontes" in texto
    assert "https://exemplo.com/a&amp;b&lt;tag&gt;" in texto
