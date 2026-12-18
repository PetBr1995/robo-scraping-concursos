# Monitor de concursos públicos

Robô em Python que acompanha sites de concursos e bancas (Amazonas e nacionais), classifica o estágio de cada notícia e envia as novidades no Telegram, destacando a área de TI.

> Python bot that monitors public-service exam websites, classifies each notice and sends Telegram alerts, scheduled with GitHub Actions.

## Como funciona
- Roda duas vezes por dia pelo GitHub Actions (09:00 e 18:00 em Manaus)
- Classifica cada item (aberto, iminente, em andamento, encerrado ou atualização)
- Para concursos abertos, procura o PDF do edital
- Guarda o que já foi enviado em `concursos_vistos.json`

## Stack
Python · Requests · BeautifulSoup · Telegram Bot API · GitHub Actions

## Como rodar
```bash
pip install -r requirements.txt
TELEGRAM_TOKEN=seu_token TELEGRAM_CHAT_ID=seu_chat python monitor_concursos.py
```
