# Monitor de Concursos Públicos

[![CI](https://github.com/PetBr1995/robo-scraping-concursos/actions/workflows/ci.yml/badge.svg)](https://github.com/PetBr1995/robo-scraping-concursos/actions/workflows/ci.yml)
[![Monitor](https://github.com/PetBr1995/robo-scraping-concursos/actions/workflows/monitor_concursos.yml/badge.svg)](https://github.com/PetBr1995/robo-scraping-concursos/actions/workflows/monitor_concursos.yml)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Robô em Python que monitora **12 fontes de concursos e bancas** (Amazonas e nacionais), classifica automaticamente o estágio de cada edital, busca o PDF oficial para concursos abertos, prioriza oportunidades da **área de TI** e envia alertas no Telegram via GitHub Actions.

> Python bot that monitors 12 public-service exam portals and exam boards (Amazonas & Brazil), classifies each notice by stage, fetches official exam PDFs for open calls, prioritizes IT roles, and sends Telegram alerts on a GitHub Actions schedule.

![Preview dos alertas no Telegram](robo-concursos-preview.gif)

## Arquitetura

```mermaid
flowchart LR
    Cron["GitHub Actions\n09:00 e 18:00 (Manaus)"] --> Scraper["monitor_concursos.py\nRequests + BeautifulSoup"]
    Scraper --> Class["Classificação de Estágio\n+ Prioridade Área TI"]
    Class --> Diff{"Diff com\nconcursos_vistos.json"}
    Diff -->|Novidades| PDF["Busca PDF do Edital\n(se ABERTO)"]
    PDF --> TG["Telegram Bot API\n(retry HTTP 429)"]
    TG --> State["Commit automático\nconcursos_vistos.json"]
    Scraper -.->|Timeout / Erro| Warn["formatar_falhas()\n+ ::warning:: no Actions"]
```

## Decisões de engenharia e resiliência

- **Zero infraestrutura (custo zero):** o histórico de links já enviados é versionado no próprio repositório (`concursos_vistos.json`) com commit automático pelo `github-actions[bot]`, dispensando banco de dados externo.
- **Tolerância a falhas parciais:** se alguma das 12 fontes cair ou der timeout, o coletor não interrompe as demais — registra `::warning::` no GitHub Actions e envia um resumo das fontes que falharam no Telegram (`formatar_falhas()`).
- **Classificação + busca inteligente de PDF:** separa cada item em `ABERTO`, `IMINENTE`, `EM ANDAMENTO`, `ENCERRADO` ou `ATUALIZAÇÃO`, prioriza vagas de TI (`MAX_ALERTAS = 30` por execução) e extrai links diretos de PDFs de edital descartando retificações, gabaritos e anos antigos.
- **Segurança e rate limit:** trata respostas `HTTP 429` respeitando `retry_after` e mantém verificação SSL ativa nas chamadas com o token do Telegram.
- **Testes automatizados offline:** suíte `pytest` com fixtures HTML e mock de rede rodando no CI a cada push/PR.

## Fork em 3 minutos

1. Faça um **Fork** deste repositório.
2. Em **Settings → Secrets and variables → Actions**, cadastre os secrets abaixo:

| Secret | Descrição | Obrigatório |
| --- | --- | --- |
| `TELEGRAM_TOKEN` | Token gerado pelo `@BotFather` | Sim |
| `TELEGRAM_CHAT_ID` | ID do chat ou canal que receberá os alertas | Sim |

3. Ative os workflows na aba **Actions** (o agendamento roda às **09:00 e 18:00**, horário de Manaus, ou manualmente via `workflow_dispatch`).

## Como rodar localmente

```bash
pip install -r requirements.txt
TELEGRAM_TOKEN=seu_token TELEGRAM_CHAT_ID=seu_chat python monitor_concursos.py
```

Para executar os testes unitários:

```bash
pip install pytest
python -m pytest -v
```
