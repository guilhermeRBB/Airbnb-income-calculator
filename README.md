# Painel Airbnb — Simulador de Renda & Calendário

Painel 100% offline e sem login para o dono do imóvel simular renda (anual em %,
mensal em dias exatos) e visualizar os "buracos" do calendário a partir de um link
iCal do Airbnb (somente-leitura). NÃO acessa a conta do Airbnb, NÃO faz scraping,
NÃO envia nenhum dado para lugar nenhum.

## Arquivos
- `index.html` — o painel (HTML+CSS+JS puro, sem dependências). Abra no navegador.
- `serve.py` — servidor local mínimo e SEGURO que faz o link iCal funcionar sem
  trava de CORS (proxy com allowlist + proteção SSRF). Opcional: só use se quiser
  carregar o link iCal direto pelo botão.
- `ical_parser.py`, `calendar_demo.py`, `revenue.py`, `notifier.py` — módulos Python
  de apoio (lógica do iCal e da receita), usados nos testes.
- `sample.ics` — calendário de exemplo (demonstração).

## Como abrir (modo simples, sem servidor)
Dê duplo-clique no `index.html`. O painel funciona offline. Para carregar o link
iCal, use a aba "📋 Colar texto" (abra o link no navegador, Ctrl+A, Ctrl+C, cole)
ou "📂 Subir arquivo .ics".

## Como abrir (com servidor — botão de link iCal funciona direto)
1. Instale Python 3.
2. Na pasta do projeto:
   python serve.py
3. Abra http://localhost:8000 no navegador.
4. Cole o link iCal (Configurações do anfitrião → Calendário → Exportar) e clique
   em "Carregar".

O `serve.py` faz proxy SÓ do link iCal, e está endurecido contra SSRF (ver SECURITY.md).

## Segurança
Leia o `SECURITY.md` antes de publicar isto em qualquer servidor acessível pela web.
O `serve.py` NUNCA deve ser exposto em `0.0.0.0` sem um proxy reverso com TLS e
autenticação na frente.
