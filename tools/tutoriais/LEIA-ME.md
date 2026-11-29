# Prints dos tutoriais do manual

As imagens em `tutoriais/` são tiradas do app real, na ordem em que o processo acontece, com a resposta da IA
**simulada** (`cenas/*.json`) e a gravação na base simulada como bem-sucedida. Nada é gravado de verdade. O texto de
cada passo fica em `manual.py` (`PASSOS_*`); cada passo aponta para um destes arquivos.

Para regerar (precisa do Google Chrome e de `pip install playwright pillow` num ambiente separado):

```
mkdir -p /tmp/sentinela_demo && echo completo > /tmp/cena.txt
DEMO_CENA_ARQ=/tmp/cena.txt SENTINELA_DATA_DIR=/tmp/sentinela_demo \
  streamlit run tools/tutoriais/app_demo.py --server.port 8599 --server.headless true &
DEMO_CENA_ARQ=/tmp/cena.txt python tools/tutoriais/capturar.py
```

Rode com `SENTINELA_VOLUME_DOSSIES` e `SENTINELA_SQL_WAREHOUSE_ID` indefinidas e reinicie o app de demonstração se
apagar a pasta de dados. Os nomes: `a*` fluxo completo, `k*` KYC, `m*` movimentações, `c*` comportamentos, `z*`
preenchimento manual.
